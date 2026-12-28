# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

"""Wouxun KG-Q10H (experimental) and KG-Q10G clone drivers.

The transport and memory layout were recovered from Wouxun's official
KG-Q10H Programming Software V2.02.02 (20231115) and KG-Q10G Programming
Software V2.03.01 (20231115), which share both. The KG-Q10G is the GMRS
model: other transmit limits, default channels, and a few key actions.
"""

import struct
import time

from chirp import chirp_common
from chirp import directory
from chirp import errors
from chirp import memmap
from chirp.settings import RadioSetting, RadioSettingGroup, RadioSettings
from chirp.settings import RadioSettingValueInteger, RadioSettingValueList
from chirp.settings import RadioSettingValueString


MEM_SIZE = 0x8000
CHANNEL_COUNT = 999
RECORD_SIZE = 16
NAME_SIZE = 12
READ_BLOCK_SIZE = 64
WRITE_BLOCK_SIZE = 32
VALID_FLAG = 0x9E

CHANNEL_BASE = 0x05E0
NAME_BASE = 0x4460
VALID_BASE = 0x7340

SERIAL_RANGE = (0x0340, 0x0440)
PROGRAM_RANGES = (
    (0x0440, 0x0508),  # system settings, 200 bytes
    (0x0540, 0x05C0),  # VFO A/B records, 128 bytes
    (0x05E0, 0x4460),  # 1,000 channel records, 16,000 bytes
    (0x4460, 0x7340),  # 1,000 channel names, 12,000 bytes
    (0x7340, 0x7728),  # channel-present flags, 1,000 bytes
    (0x7740, 0x78A8),  # scan groups, 360 bytes
    (0x78B0, 0x78D8),  # FM presets, 40 bytes
    (0x78E0, 0x7B38),  # call-code records, 600 bytes
    (0x7B40, 0x8000),  # call-code names, 1,200 bytes
)
READ_RANGES = (SERIAL_RANGE,) + PROGRAM_RANGES

IDENT_OFFSET = 0x036C
INTERNAL_MODEL_OFFSET = 0x0382
SOFTWARE_OFFSET = 0x0392
INTERNAL_MODEL = b"KG-Q332"

ENCRYPT_SEED = 0x57
CMD_READ = 0x82
CMD_WRITE = 0x83
CMD_END = 0x81
RETRY_DELAY = 0.24
READ_TIMEOUT = 0.22
WRITE_TIMEOUT = 0.22
RETRIES = 25

RX_BANDS = (
    (50_000_000, 54_000_000),
    (108_000_000, 174_000_000),
    (222_000_000, 225_000_000),
    (320_000_000, 480_000_000),
    (714_000_000, 999_999_999),
)
TX_BANDS = (
    (50_000_000, 54_000_000),
    (144_000_000, 148_000_000),
    (222_000_000, 225_000_000),
    (420_000_000, 450_000_000),
)
AIRBAND = (108_000_000, 136_000_000)
CB_BAND = (26_000_000, 28_000_000)
# The KG-Q10G manual's receive bands. It transmits on GMRS only.
GMRS_RX_BANDS = (CB_BAND, *RX_BANDS)
GMRS_TX = tuple(
    base + index * 12_500
    for base in (462_550_000, 467_550_000)
    for index in range(15)
)
# 467 MHz interstitials (channels 8-14): 0.5 W and narrow, as the CPS
# programs them.
GMRS_LOW = GMRS_TX[16::2]
TUNING_STEPS = (2.5, 5.0, 6.25, 8.33, 10.0, 12.5, 20.0, 25.0, 50.0, 100.0)

POWER_LEVELS = (
    chirp_common.PowerLevel("Low"),
    chirp_common.PowerLevel("Middle"),
    chirp_common.PowerLevel("High"),
    chirp_common.PowerLevel("Ultrahigh"),
)


# System settings, by offset from SETTINGS_BASE, with the CPS's own value
# lists: (name, label, offset, options, value of the first option).
SETTINGS_BASE = 0x0440
PRIORITY_CHANNEL = 24
TEXT_SIZE = 20
TEXT_SETTINGS = {
    "top_message": ("Top message", 137),
    "area_message": ("Area message", 157),
}


def _seconds(count, step=1):
    return ["%i s" % (index * step) for index in range(1, count + 1)]


def _millis(first, last, step):
    return ["%i ms" % (index * step) for index in range(first, last + 1)]


OFF_ON = ["Off", "On"]
LEVELS = [str(index) for index in range(1, 11)]
ENDS = ["Off", "Start", "End", "Both"]
WORK_MODES = ["VFO", "Channel number", "Channel frequency", "Channel name"]
SCAN_RANGES = ["Current band", "Range", "All"]
SIDE_KEYS = [
    "Undefined", "Alarm", "Backlight", "Brightness+", "Favorite",
    "Flashlight", "FM radio", "Display map", "Monitor", "Reverse", "Scan",
    "Scan CTCSS", "Scan DCS", "SOS", "Strobe", "Talkaround", "Weather",
    "Priority select",
]
# The KG-Q10G CPS inserts two actions before the last one.
SIDE_KEYS_Q10G = SIDE_KEYS[:-1] + ["FM/AM", "Channel wizard", SIDE_KEYS[-1]]

SETTING_GROUPS = (
    ("General", (
        ("menu_enable", "Menu available in channel mode", 0, OFF_ON, 0),
        ("battery_save", "Battery save", 1, OFF_ON, 0),
        ("roger", "Roger beep", 2, ENDS, 0),
        ("tot", "Time-out timer", 3, ["Off"] + _seconds(60, 15), 0),
        ("tot_alert", "Time-out pre-alert", 4, ["Off"] + _seconds(10), 0),
        ("vox", "VOX", 7, ["Off"] + LEVELS, 0),
        ("voice", "Voice guide", 9, OFF_ON, 0),
        ("beep", "Beep", 10, OFF_ON, 0),
        ("auto_lock", "Auto lock", 23, OFF_ON, 0),
        ("weather_alert", "Weather alert", 5, OFF_ON, 0),
        ("weather_notice", "Weather alert notification", 6,
         ["Weather", "Icon only", "Tone", "Flash", "Tone and flash"], 0),
        ("squelch_a", "Squelch, area A", 95, ["0"] + LEVELS[:9], 0),
        ("squelch_b", "Squelch, area B", 96, ["0"] + LEVELS[:9], 0),
        ("busy_lock_a", "Busy lockout, area A", 97, OFF_ON, 0),
        ("busy_lock_b", "Busy lockout, area B", 98, OFF_ON, 0),
        ("work_mode_a", "Work mode, area A", 87, WORK_MODES, 0),
        ("work_mode_b", "Work mode, area B", 88, WORK_MODES, 0),
        ("priority_scan", "Priority scan", 26,
         ["Off", "Off while receiving", "Always on"], 0),
    )),
    ("Display", (
        ("backlight", "Backlight", 12,
         ["Always on"] + _seconds(20) + ["Always off"], 0),
        ("bright_active", "Brightness, active", 13, LEVELS, 1),
        ("bright_standby", "Brightness, standby", 14, ["Off"] + LEVELS, 0),
        ("theme", "Theme", 36,
         ["White 1", "White 2", "Black 1", "Black 2", "Cool", "Rain",
          "NotARubi", "Sky", "BTWR", "Candy", "Custom 1", "Custom 2",
          "Custom 3", "Custom 4"], 0),
        ("startup", "Startup display", 15,
         ["Startup display", "Battery voltage"], 0),
        ("battery_display", "Battery indicator", 34,
         ["Icon", "Voltage", "Percent"], 0),
        ("time_display", "Display time", 38, OFF_ON, 0),
        ("time_zone", "Time zone", 39,
         ["GMT%+03d" % hour if hour else "GMT" for hour in range(-12, 13)],
         0),
    )),
    ("Scan and repeater", (
        ("scan_mode", "Scan mode", 11, ["Time", "Carrier", "Search"], 0),
        ("scan_range_a", "VFO scan, area A", 113, SCAN_RANGES, 0),
        ("scan_range_b", "VFO scan, area B", 114, SCAN_RANGES, 0),
        ("scan_tone", "Tone detect while scanning", 32, OFF_ON, 0),
        ("scan_save", "Save scanned tone to", 35, ["RX", "TX", "RX and TX"],
         0),
        ("sub_mute", "Sub-frequency mute", 33,
         ["Off", "Receive", "Transmit", "Receive and transmit"], 0),
        ("repeater_tone", "Repeater tone", 30, OFF_ON, 0),
        ("repeater_hold", "Repeater hold time", 31,
         ["Off"] + _millis(1, 50, 100), 0),
        ("alert_tone", "Alert tone", 22,
         ["1750 Hz", "2100 Hz", "1000 Hz", "1450 Hz"], 0),
    )),
    ("DTMF and GPS", (
        ("ptt_id", "PTT-ID", 16, ENDS, 0),
        ("ptt_id_delay", "PTT-ID delay", 17, _millis(1, 30, 100), 1),
        ("sidetone", "Sidetone", 18,
         ["Off", "Key", "ID code", "Key and ID code"], 0),
        ("dtmf_length", "DTMF transmit time", 19, _millis(5, 50, 10), 5),
        ("dtmf_gap", "DTMF interval time", 20, _millis(5, 50, 10), 5),
        ("ring_time", "Ring time", 21, ["Off"] + _seconds(10), 0),
        ("gps", "GPS", 41, OFF_ON, 0),
        ("gps_receive", "GPS receive", 42, OFF_ON, 0),
        ("gps_send", "GPS send", 40,
         ["Off", "On PTT"] + ["%i min" % index for index in range(1, 11)],
         0),
    )),
)


def encrypt(data, seed=ENCRYPT_SEED):
    """Apply the CPS' chained XOR encoding."""
    if not data:
        return b""
    output = bytearray(len(data))
    output[0] = seed ^ data[0]
    for index in range(1, len(data)):
        output[index] = output[index - 1] ^ data[index]
    return bytes(output)


def decrypt(data, seed=ENCRYPT_SEED):
    """Reverse the CPS' chained XOR encoding."""
    if not data:
        return b""
    output = bytearray(len(data))
    output[0] = seed ^ data[0]
    for index in range(1, len(data)):
        output[index] = data[index] ^ data[index - 1]
    return bytes(output)


def checksum(command, direction, payload):
    """Return the sum used by the CPS for the frame checksum byte."""
    return (
        command
        + direction
        + len(payload)
        + sum(payload)
    ) & 0xFF


def build_frame(command, payload=b""):
    """Build one host-to-radio frame exactly as the CPS does."""
    check = checksum(command, 0xFF, payload)
    plain = payload + bytes((check,))
    return (
        bytes((0x7C, command, 0xFF, len(payload)))
        + encrypt(plain)
    )


def end_frame():
    return build_frame(CMD_END)


def _identity_model(image):
    """Name the radio an image came from, or None.

    The CPS accepts any radio whose internal model is KG-Q332 and never
    enforces the software version (KG-Q10H VCx.xx, KG-Q10G VDx.xx), so the
    display name tells the two radios apart.
    """
    if len(image) != MEM_SIZE:
        return None
    internal = bytes(
        image[INTERNAL_MODEL_OFFSET:INTERNAL_MODEL_OFFSET + 16]
    ).split(b"\x00")[0]
    if internal.rstrip(b"\xff ") != INTERNAL_MODEL:
        return None
    display = bytes(image[IDENT_OFFSET:IDENT_OFFSET + 12])
    for model in ("KG-Q10H", "KG-Q10G"):
        if display.startswith(model.encode("ascii")):
            return model
    return None


def _identity_details(image):
    def field(offset, length):
        raw = bytes(image[offset:offset + length]).rstrip(b"\x00 ")
        text = raw.decode("ascii", errors="replace")
        return text or "<empty>"

    return (
        "display=%s; internal=%s; software=%s"
        % (
            field(IDENT_OFFSET, 12),
            field(INTERNAL_MODEL_OFFSET, 16),
            field(SOFTWARE_OFFSET, 16),
        )
    )


def _decode_tone(word):
    if word in (0, 0xFFFF):
        return "", None, None
    if word & 0x8000:
        value = (word & 0x3FFF) / 10.0
        return ("Tone", value, None) if value else ("", None, None)
    if word & 0x4000:
        raw = word & 0x01FF
        code = int("%03o" % raw)
        polarity = "R" if word & 0x2000 else "N"
        if code in chirp_common.DTCS_CODES:
            return "DTCS", code, polarity
    return "", None, None


def _encode_tone(mode, value, polarity):
    if not mode:
        return 0
    if mode == "Tone":
        tenths = int(round(float(value) * 10))
        if not 650 <= tenths <= 2600:
            raise errors.InvalidValueError(
                "CTCSS must be between 65.0 and 260.0 Hz"
            )
        return 0x8000 | tenths
    if mode == "DTCS":
        if int(value) not in chirp_common.DTCS_CODES:
            raise errors.InvalidValueError(
                "DTCS code %s is not supported" % value
            )
        raw = int(str(int(value)), 8)
        return 0x4000 | (0x2000 if polarity == "R" else 0) | raw
    raise errors.InvalidValueError("Unsupported tone mode %s" % mode)


def _apply_tones(mem, rx_word, tx_word):
    rx_mode, rx_value, rx_polarity = _decode_tone(rx_word)
    tx_mode, tx_value, tx_polarity = _decode_tone(tx_word)
    mem.tmode = ""
    mem.cross_mode = "Tone->Tone"
    mem.dtcs_polarity = "NN"

    if tx_mode == "Tone" and not rx_mode:
        mem.tmode = "Tone"
        mem.rtone = tx_value
    elif tx_mode == rx_mode == "Tone" and tx_value == rx_value:
        mem.tmode = "TSQL"
        mem.rtone = tx_value
        mem.ctone = rx_value
    elif (
        tx_mode == rx_mode == "DTCS"
        and tx_value == rx_value
    ):
        mem.tmode = "DTCS"
        mem.dtcs = tx_value
        mem.rx_dtcs = rx_value
        mem.dtcs_polarity = tx_polarity + rx_polarity
    elif tx_mode or rx_mode:
        mem.tmode = "Cross"
        mem.cross_mode = "%s->%s" % (tx_mode or "", rx_mode or "")
        if tx_mode == "Tone":
            mem.rtone = tx_value
        elif tx_mode == "DTCS":
            mem.dtcs = tx_value
        if rx_mode == "Tone":
            mem.ctone = rx_value
        elif rx_mode == "DTCS":
            mem.rx_dtcs = rx_value
        mem.dtcs_polarity = (
            (tx_polarity if tx_mode == "DTCS" else "N")
            + (rx_polarity if rx_mode == "DTCS" else "N")
        )


def _tones_from_memory(mem):
    tx_mode = rx_mode = ""
    tx_value = rx_value = None
    tx_polarity = rx_polarity = "N"

    if mem.tmode == "Tone":
        tx_mode, tx_value = "Tone", mem.rtone
    elif mem.tmode == "TSQL":
        tx_mode = rx_mode = "Tone"
        tx_value = rx_value = mem.ctone
    elif mem.tmode == "DTCS":
        tx_mode = rx_mode = "DTCS"
        tx_value = mem.dtcs
        rx_value = mem.rx_dtcs or mem.dtcs
        tx_polarity = mem.dtcs_polarity[0]
        rx_polarity = mem.dtcs_polarity[1]
    elif mem.tmode == "Cross":
        tx_mode, rx_mode = (mem.cross_mode or "->").split("->")
        if tx_mode == "Tone":
            tx_value = mem.rtone
        elif tx_mode == "DTCS":
            tx_value = mem.dtcs
            tx_polarity = mem.dtcs_polarity[0]
        if rx_mode == "Tone":
            rx_value = mem.ctone
        elif rx_mode == "DTCS":
            rx_value = mem.rx_dtcs or mem.dtcs
            rx_polarity = mem.dtcs_polarity[1]
    elif mem.tmode:
        raise errors.InvalidValueError(
            "Tone mode %s is not supported" % mem.tmode
        )

    return (
        _encode_tone(rx_mode, rx_value, rx_polarity),
        _encode_tone(tx_mode, tx_value, tx_polarity),
    )


def _in_bands(frequency, bands):
    return any(start <= frequency <= end for start, end in bands)


def _tx_frequency(mem):
    rx_hz = int(mem.freq)
    if mem.duplex == "off":
        return 0
    if mem.duplex in ("", " "):
        return rx_hz
    if mem.duplex == "+":
        return rx_hz + int(mem.offset)
    if mem.duplex == "-":
        return rx_hz - int(mem.offset)
    if mem.duplex == "split":
        return int(mem.offset)
    raise errors.InvalidValueError(
        "Unsupported duplex setting %s" % mem.duplex
    )


@directory.register
class KGQ10HRadio(
    chirp_common.CloneModeRadio,
    chirp_common.ExperimentalRadio,
):
    """Wouxun KG-Q10H."""

    VENDOR = "Wouxun"
    MODEL = "KG-Q10H"
    BAUD_RATE = 115200
    NEEDS_COMPAT_SERIAL = False
    WANTS_DTR = True
    WANTS_RTS = True
    _memsize = MEM_SIZE

    _rx_bands = RX_BANDS
    _am_bands = (AIRBAND,)
    _tx_error = "Transmit frequency is outside the KG-Q10H amateur bands"
    _cps = "V2.02.02 (20231115)"
    _ptt2_high = "Ultrahigh power"
    _side_keys = SIDE_KEYS
    # Repeater menus the KG-Q10G CPS does not offer.
    _repeater_items = (
        ("repeater_mode", "Repeater mode", 27,
         ["Cross-band one way", "Cross-band two way"], 1),
        ("repeater_speaker", "Repeater speaker", 28, OFF_ON, 0),
        ("repeater_ptt", "Repeater PTT", 29, OFF_ON, 0),
    )

    @classmethod
    def _tx_allowed(cls, tx_hz):
        return _in_bands(tx_hz, TX_BANDS)

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "The %s driver is experimental. Its transport and memory layout "
            "were recovered from Wouxun Programming Software %s. Read and "
            "save an unedited backup before writing." % (cls.MODEL, cls._cps)
        )
        prompts.info = (
            "Use a Wouxun K-plug programming cable. The radio uses 115200 "
            "baud, 8 data bits, no parity, one stop bit, DTR, and RTS."
        )
        prompts.pre_download = (
            "Power on the %s, connect the programming cable, and close "
            "the Wouxun programming software so it releases the serial port."
            % cls.MODEL
        )
        prompts.pre_upload = (
            "Keep an unedited image from the Wouxun software and from "
            "NewChirp. NewChirp writes only the nine program-memory regions "
            "written by the OEM CPS and never writes the identity region."
        )
        return prompts

    @classmethod
    def match_model(cls, filedata, filename):
        raw, _metadata = chirp_common.CloneModeRadio._strip_metadata(filedata)
        return _identity_model(raw) == cls.MODEL

    def process_mmap(self):
        self._validated_image()

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_settings = True
        rf.has_ctone = True
        rf.has_rx_dtcs = True
        rf.has_cross = True
        rf.has_tuning_step = False
        rf.has_bank = False
        rf.can_odd_split = True
        rf.valid_skips = ["", "S"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = [
            "Tone->Tone",
            "Tone->DTCS",
            "DTCS->Tone",
            "DTCS->",
            "->Tone",
            "->DTCS",
            "DTCS->DTCS",
        ]
        rf.valid_modes = ["FM", "NFM", "AM"]
        rf.valid_power_levels = list(POWER_LEVELS)
        rf.valid_name_length = NAME_SIZE
        rf.valid_duplexes = ["", "-", "+", "split", "off"]
        rf.valid_bands = list(self._rx_bands)
        rf.valid_characters = chirp_common.CHARSET_ASCII
        rf.memory_bounds = (1, CHANNEL_COUNT)
        rf.valid_tuning_steps = list(TUNING_STEPS)
        return rf

    def _number(self, number):
        number = int(number)
        if not 1 <= number <= CHANNEL_COUNT:
            raise errors.InvalidValueError(
                "Channel must be between 1 and %i" % CHANNEL_COUNT
            )
        return number

    def _record_offset(self, number):
        return CHANNEL_BASE + self._number(number) * RECORD_SIZE

    def _name_offset(self, number):
        return NAME_BASE + self._number(number) * NAME_SIZE

    def _valid_offset(self, number):
        return VALID_BASE + self._number(number)

    def get_raw_memory(self, number):
        offset = self._record_offset(number)
        return repr(self._packed()[offset:offset + RECORD_SIZE])

    def get_memory(self, number):
        number = self._number(number)
        raw = self._packed()
        if raw[self._valid_offset(number)] != VALID_FLAG:
            mem = chirp_common.Memory()
            mem.number = number
            mem.empty = True
            return mem

        offset = self._record_offset(number)
        record = raw[offset:offset + RECORD_SIZE]
        rx_frequency, tx_frequency, rx_tone, tx_tone = struct.unpack_from(
            "<IIHH", record
        )
        if rx_frequency in (0, 0xFFFFFFFF):
            mem = chirp_common.Memory()
            mem.number = number
            mem.empty = True
            return mem

        mem = chirp_common.Memory()
        mem.number = number
        mem.empty = False
        mem.freq = rx_frequency * 10
        if tx_frequency in (0, 0xFFFFFFFF):
            mem.duplex = "off"
            mem.offset = 0
        elif tx_frequency == rx_frequency:
            mem.duplex = ""
            mem.offset = 0
        else:
            delta = abs(int(tx_frequency) - int(rx_frequency)) * 10
            if delta > 70_000_000:
                mem.duplex = "split"
                mem.offset = tx_frequency * 10
            else:
                mem.duplex = "+" if tx_frequency > rx_frequency else "-"
                mem.offset = delta

        power = record[12] & 0x03
        mem.power = POWER_LEVELS[power]
        am_mode = (record[12] >> 2) & 0x03
        mem.mode = "AM" if am_mode else ("FM" if record[13] & 0x01 else "NFM")
        mem.skip = "" if record[13] & 0x20 else "S"
        _apply_tones(mem, rx_tone, tx_tone)

        name_offset = self._name_offset(number)
        stored_name = bytes(raw[name_offset:name_offset + NAME_SIZE])
        mem.name = stored_name.split(b"\x00", 1)[0].decode(
            "gb18030", "replace"
        ).rstrip()
        return mem

    def set_memory(self, mem):
        number = self._number(mem.number)
        raw = bytearray(self._packed())
        offset = self._record_offset(number)
        name_offset = self._name_offset(number)
        valid_offset = self._valid_offset(number)

        if mem.empty or not mem.freq:
            raw[offset:offset + RECORD_SIZE] = bytes(RECORD_SIZE)
            raw[name_offset:name_offset + NAME_SIZE] = bytes(NAME_SIZE)
            raw[valid_offset] = 0
            self._mmap = memmap.MemoryMapBytes(bytes(raw))
            return

        rx_hz = int(mem.freq)
        tx_hz = _tx_frequency(mem)
        if rx_hz % 10 or tx_hz % 10:
            raise errors.InvalidValueError(
                "Station frequencies must use 10 Hz steps"
            )
        if not _in_bands(rx_hz, self._rx_bands):
            raise errors.InvalidValueError(
                "Receive frequency is outside this radio's channel bands"
            )
        if not self._tx_ok(number, tx_hz):
            raise errors.InvalidValueError(self._tx_error)
        if mem.mode not in ("FM", "NFM", "AM"):
            raise errors.InvalidValueError(
                "Mode must be FM, NFM, or AM"
            )
        if _in_bands(rx_hz, (AIRBAND,)) and mem.mode != "AM":
            raise errors.InvalidValueError(
                "Airband receive channels must use AM mode"
            )

        current = bytearray(raw[offset:offset + RECORD_SIZE])
        if current == bytes(RECORD_SIZE):
            current[12] = 0x02
            current[13] = 0x21
            current[14] = 0x01

        rx_tone, tx_tone = _tones_from_memory(mem)
        struct.pack_into(
            "<IIHH",
            current,
            0,
            rx_hz // 10,
            tx_hz // 10,
            rx_tone,
            tx_tone,
        )

        power = 2
        for index, level in enumerate(POWER_LEVELS):
            if level is mem.power or str(level) == str(mem.power):
                power = index
                break
        wide = mem.mode == "FM"
        if self._limited(tx_hz):
            power, wide = 0, False
        # 1 is AM receive; the KG-Q10H also has 2, AM transmit and receive.
        am_mode = 0
        if mem.mode == "AM":
            am_mode = (current[12] & 0x0C) or 0x04
            # AM keeps its stored bandwidth bit; a new AM channel is wide.
            wide = bool(current[13] & 0x01) if current[12] & 0x0C else True
        current[12] = (current[12] & 0xF0) | power | am_mode

        flags = current[13] & ~0x21
        if wide:
            flags |= 0x01
        if mem.skip != "S":
            flags |= 0x20
        current[13] = flags
        raw[offset:offset + RECORD_SIZE] = current
        raw[name_offset:name_offset + NAME_SIZE] = self._name_bytes(
            mem.name,
            bytes(raw[name_offset:name_offset + NAME_SIZE]),
        )
        raw[valid_offset] = VALID_FLAG
        self._mmap = memmap.MemoryMapBytes(bytes(raw))

    def _name_bytes(self, name, previous):
        text = "" if name is None else str(name)
        try:
            encoded = text.encode("gb18030")
        except UnicodeEncodeError as exc:
            raise errors.InvalidValueError(
                "Channel name cannot be stored by this radio"
            ) from exc
        if len(encoded) > NAME_SIZE:
            raise errors.InvalidValueError(
                "Channel name cannot exceed %i stored bytes" % NAME_SIZE
            )
        if any(chr(byte) not in chirp_common.CHARSET_ASCII for byte in encoded):
            if not any(byte >= 0x80 for byte in encoded):
                raise errors.InvalidValueError(
                    "Channel name has a character this radio does not store"
                )
        stored = previous.split(b"\x00", 1)[0].decode(
            "gb18030", "replace"
        ).rstrip()
        if stored == text:
            return previous
        return encoded.ljust(NAME_SIZE, b"\x00")

    def validate_memory(self, mem):
        messages = []
        if mem.empty:
            return super().validate_memory(mem)
        if _in_bands(int(mem.freq), (AIRBAND,)) and mem.mode != "AM":
            messages.append(chirp_common.ValidationError(
                "Airband receive requires AM mode"
            ))
        if not _in_bands(int(mem.freq), self._am_bands) and mem.mode == "AM":
            messages.append(chirp_common.ValidationWarning(
                "AM is receive-only and is not intended for this band"
            ))
        try:
            tx_hz = _tx_frequency(mem)
        except errors.InvalidValueError as exc:
            messages.append(chirp_common.ValidationError(str(exc)))
        else:
            if not self._tx_ok(mem.number, tx_hz):
                messages.append(chirp_common.ValidationError(self._tx_error))
            elif self._limited(tx_hz) and (
                mem.mode == "FM" or str(mem.power or "Low") != "Low"
            ):
                messages.append(chirp_common.ValidationWarning(
                    "GMRS channels 8-14 are stored as NFM and Low power"
                ))
        return messages + super().validate_memory(mem)

    @classmethod
    def _limited(cls, tx_hz):
        """True for a GMRS channel limited to 0.5 W and narrow FM."""
        return False

    def _tx_ok(self, number, tx_hz):
        """Allow this model's bands, or the frequency already stored."""
        if not tx_hz or self._tx_allowed(tx_hz):
            return True
        if self._mmap is None:
            return False
        raw = self._packed()
        if raw[self._valid_offset(number)] != VALID_FLAG:
            return False
        stored = struct.unpack_from(
            "<I", raw[self._record_offset(number):][:8], 4
        )[0]
        return stored * 10 == tx_hz

    # -- settings --------------------------------------------------------

    def get_settings(self):
        raw = self._packed()
        groups = []
        for title, items in self._setting_groups():
            group = RadioSettingGroup("g%i" % len(groups), title)
            for name, label, offset, options, first in items:
                value = raw[SETTINGS_BASE + offset] - first
                if not 0 <= value < len(options):
                    # Not a value the CPS offers: leave it alone.
                    continue
                group.append(RadioSetting(
                    name, label, RadioSettingValueList(
                        options, current_index=value
                    )
                ))
            groups.append(group)
        channel = struct.unpack_from(
            "<H", raw[SETTINGS_BASE + PRIORITY_CHANNEL:][:2]
        )[0]
        if 1 <= channel <= CHANNEL_COUNT:
            groups[0].append(RadioSetting(
                "priority_channel", "Priority channel",
                RadioSettingValueInteger(1, CHANNEL_COUNT, channel),
            ))
        for name, (label, offset) in TEXT_SETTINGS.items():
            stored = self._stored_text(raw, offset)
            if stored is not None:
                groups[1].append(RadioSetting(
                    name, label, RadioSettingValueString(
                        0, TEXT_SIZE, stored, False, chirp_common.CHARSET_ASCII
                    )
                ))
        return RadioSettings(*groups)

    @staticmethod
    def _stored_text(raw, offset):
        start = SETTINGS_BASE + offset
        stored = bytes(raw[start:start + TEXT_SIZE]).split(b"\x00", 1)[0]
        try:
            text = stored.decode("ascii")
        except UnicodeDecodeError:
            return None
        return text if text.isprintable() or not text else None

    def set_settings(self, settings):
        raw = bytearray(self._packed())
        known = {
            item[0]: item
            for _title, items in self._setting_groups() for item in items
        }

        def apply(element):
            if not isinstance(element, RadioSetting):
                for child in element:
                    apply(child)
                return
            name = element.get_name()
            if name in known:
                _name, _label, offset, options, first = known[name]
                raw[SETTINGS_BASE + offset] = (
                    options.index(str(element.value)) + first
                )
            elif name == "priority_channel":
                struct.pack_into(
                    "<H", raw, SETTINGS_BASE + PRIORITY_CHANNEL,
                    int(element.value),
                )
            elif name in TEXT_SETTINGS:
                offset = TEXT_SETTINGS[name][1]
                text = str(element.value).rstrip()
                stored = self._stored_text(raw, offset)
                if stored is None or stored.rstrip() != text:
                    start = SETTINGS_BASE + offset
                    raw[start:start + TEXT_SIZE] = text.encode(
                        "ascii"
                    ).ljust(TEXT_SIZE, b"\x00")

        apply(settings)
        self._mmap = memmap.MemoryMapBytes(bytes(raw))

    @classmethod
    def _setting_groups(cls):
        ptt = [
            "Area A", "Area B", "Main", "Secondary", "Low power",
            cls._ptt2_high, "Call",
        ]
        groups = tuple(
            (title, items + (
                cls._repeater_items if title == "Scan and repeater" else ()
            ))
            for title, items in SETTING_GROUPS
        )
        return groups + ((
            "Keys", (
                ("ptt1", "PTT1", 105, ptt, 0),
                ("ptt2", "PTT2", 106, ptt, 0),
            ) + tuple(
                (name, label, offset, cls._side_keys, 0)
                for name, label, offset in (
                    ("top_short", "Top key, short press", 103),
                    ("top_long", "Top key, long press", 104),
                    ("pf1_short", "PF1, short press", 107),
                    ("pf1_long", "PF1, long press", 108),
                    ("pf2_short", "PF2, short press", 109),
                    ("pf2_long", "PF2, long press", 110),
                )
            ),
        ),)

    def _packed(self):
        if self._mmap is None:
            raise errors.RadioError("Load or download an image first")
        return self._mmap.get_packed()

    def _validated_image(self):
        image = self._packed()
        if len(image) != MEM_SIZE:
            raise errors.InvalidDataError(
                "%s image is %i bytes; expected %i"
                % (self.MODEL, len(image), MEM_SIZE)
            )
        if _identity_model(image) != self.MODEL:
            raise errors.InvalidDataError(
                "The %s model marker is missing or unsupported (%s)"
                % (self.MODEL, _identity_details(image))
            )
        return image

    def _prepare_port(self):
        try:
            self.pipe.baudrate = self.BAUD_RATE
            self.pipe.timeout = READ_TIMEOUT
            self.pipe.write_timeout = 1.0
            self.pipe.dtr = True
            self.pipe.rts = True
        except Exception:
            pass
        reset = getattr(self.pipe, "reset_input_buffer", None)
        if reset:
            reset()
        time.sleep(0.1)

    def _status(self, message, current, total):
        if not self.status_fn:
            return
        status = chirp_common.Status()
        status.msg = message
        status.cur = current
        status.max = total
        self.status_fn(status)

    def _read_exact(self, size, timeout):
        data = bytearray()
        deadline = time.monotonic() + timeout
        while len(data) < size:
            chunk = self.pipe.read(size - len(data))
            if chunk:
                data.extend(chunk)
                continue
            if time.monotonic() >= deadline:
                raise errors.RadioNoResponse()
            time.sleep(0.005)
        return bytes(data)

    def _read_frame(self, timeout):
        header = self._read_exact(4, timeout)
        if header[0] != 0x7C or header[2] != 0x00:
            raise errors.RadioError("Radio sent an unexpected reply")
        encoded = self._read_exact(header[3] + 1, timeout)
        plain = decrypt(encoded)
        payload, received_check = plain[:-1], plain[-1]
        expected_check = checksum(header[1], header[2], payload)
        if received_check != expected_check:
            raise errors.RadioError("Radio reply failed its checksum")
        return header[1], payload

    def _read_block(self, address, size):
        request = build_frame(
            CMD_READ, struct.pack(">HB", address, size)
        )
        last_error = None
        for _attempt in range(RETRIES + 1):
            reset = getattr(self.pipe, "reset_input_buffer", None)
            if reset:
                reset()
            self.pipe.write(request)
            try:
                command, payload = self._read_frame(READ_TIMEOUT)
            except (errors.RadioNoResponse, errors.RadioError) as exc:
                last_error = exc
                time.sleep(RETRY_DELAY)
                continue
            if command != CMD_READ or len(payload) < 2:
                last_error = errors.RadioError(
                    "Radio sent an invalid read reply"
                )
                time.sleep(RETRY_DELAY)
                continue
            returned_address = struct.unpack_from(">H", payload)[0]
            data = payload[2:]
            if returned_address != address:
                last_error = errors.RadioError(
                    "Radio returned address %04X for %04X"
                    % (returned_address, address)
                )
                time.sleep(RETRY_DELAY)
                continue
            if len(data) != size:
                last_error = errors.RadioError(
                    "Radio returned %i bytes for a %i-byte read at %04X"
                    % (len(data), size, address)
                )
                time.sleep(RETRY_DELAY)
                continue
            return data
        raise last_error or errors.RadioNoResponse()

    def _read_ranges(self, ranges, message):
        image = bytearray(b"\xFF" * MEM_SIZE)
        total = sum(end - start for start, end in ranges)
        completed = 0
        for start, end in ranges:
            address = start
            while address < end:
                size = min(READ_BLOCK_SIZE, end - address)
                self._status(message, completed, total)
                image[address:address + size] = self._read_block(address, size)
                address += size
                completed += size
        self._status(message, total, total)
        return image

    def _write_block(self, address, data):
        request = build_frame(
            CMD_WRITE, struct.pack(">H", address) + bytes(data)
        )
        expected = struct.pack(">H", address)
        last_error = None
        for _attempt in range(RETRIES + 1):
            reset = getattr(self.pipe, "reset_input_buffer", None)
            if reset:
                reset()
            self.pipe.write(request)
            try:
                command, payload = self._read_frame(WRITE_TIMEOUT)
            except (errors.RadioNoResponse, errors.RadioError) as exc:
                last_error = exc
                time.sleep(RETRY_DELAY)
                continue
            if command == CMD_WRITE and payload == expected:
                return
            last_error = errors.RadioError(
                "Radio did not acknowledge the block at %04X" % address
            )
            time.sleep(RETRY_DELAY)
        raise last_error or errors.RadioNoResponse()

    def _check_radio(self, identity):
        model = _identity_model(identity)
        if model == self.MODEL:
            return
        if model:
            raise errors.RadioError(
                "This radio is a Wouxun %s. Choose %s as the model and try "
                "again" % (model, model)
            )
        raise errors.RadioError(
            "Radio did not identify as a %s (%s)"
            % (self.MODEL, _identity_details(identity))
        )

    def sync_in(self):
        self._prepare_port()
        try:
            identity = self._read_ranges(
                (SERIAL_RANGE,), "Checking radio identity"
            )
            self._check_radio(identity)
            image = self._read_ranges(PROGRAM_RANGES, "Cloning from radio")
            start, end = SERIAL_RANGE
            image[start:end] = identity[start:end]
            self._mmap = memmap.MemoryMapBytes(bytes(image))
        finally:
            try:
                self.pipe.write(end_frame())
            except Exception:
                pass

    def sync_out(self):
        image = self._validated_image()
        self._prepare_port()
        try:
            identity = self._read_ranges(
                (SERIAL_RANGE,), "Checking radio identity"
            )
            self._check_radio(identity)
            total = sum(end - start for start, end in PROGRAM_RANGES)
            completed = 0
            for start, end in PROGRAM_RANGES:
                address = start
                while address < end:
                    size = min(WRITE_BLOCK_SIZE, end - address)
                    self._status("Cloning to radio", completed, total)
                    self._write_block(
                        address, image[address:address + size]
                    )
                    address += size
                    completed += size
            self._status("Cloning to radio", total, total)
        finally:
            try:
                self.pipe.write(end_frame())
            except Exception:
                pass


@directory.register
class KGQ10GRadio(KGQ10HRadio):
    """Wouxun KG-Q10G, the GMRS model of the same radio."""

    MODEL = "KG-Q10G"

    _rx_bands = GMRS_RX_BANDS
    _am_bands = (AIRBAND, CB_BAND)
    _tx_error = (
        "The KG-Q10G can only transmit on GMRS channels. Set duplex to off "
        "to receive only"
    )
    _cps = "V2.03.01 (20231115)"
    _ptt2_high = "High power"
    _side_keys = SIDE_KEYS_Q10G
    _repeater_items = ()

    @classmethod
    def _tx_allowed(cls, tx_hz):
        return tx_hz in GMRS_TX

    @classmethod
    def _limited(cls, tx_hz):
        return tx_hz in GMRS_LOW

    @classmethod
    def get_prompts(cls):
        # An owner confirmed a read and a channel write that survived a
        # power cycle on 2026-12-28 (mailbox UID 1871).
        prompts = super().get_prompts()
        prompts.experimental = None
        prompts.info += (
            " Save an unedited backup before writing. Editing the radio's "
            "settings has not been tried on a real KG-Q10G yet."
        )
        return prompts
