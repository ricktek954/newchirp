# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental Quansheng UV-K5 profile for F4HWN firmware v4.x.

F4HWN v4.x is the egzumer-based community firmware for the UV-K5 (V1/V2,
8 KB EEPROM). Its hello reply reports "F4HWN v4.3" (owner reports, mailbox
UIDs 1145, 1333 and 1420), so CHIRP's egzumer profile (which wants
"EGZUMER ") refuses it and the stock UV-K5 profile opens it read-only.
The same 4.3 code base was also released for the UV-K1 / UV-K5 V3 as
v4.3.0-v4.3.2; that port maps the identical 8 KB address space onto flash.

Evidence (static, see docs/QUANSHENG_UVK5_F4HWN4_PROTOCOL.md):

- Firmware source armel/uv-k5-firmware-custom tag v4.3 (Makefile
  AUTHOR_STRING_2 "F4HWN", VERSION_STRING_2 "v4.3"; version.c sends
  "F4HWN v4.3" in the 0x0515 hello reply) and
  armel/uv-k1-k5v3-firmware-custom tag v4.3.2 (eeprom_compat.c).
- F4HWN's own CHIRP module for each 4.x release
  (uvk5_egzumer_f4hwn_ver_4_3_0.py SHA-256 fb123e10f99efe89...; 4.0-4.2
  and the K1 v4.3 module share the same MEM_FORMAT).

Layout: 200 channel records of 16 bytes at 0x0000 plus 14 VFO records
(0x0C80, two per band), one attribute byte per channel at 0x0D60 (207
entries: band:3, compander:2, scan lists 1-3), names of 16 bytes at
0x0F50. Calibration is 0x1E00-0x1F8F. F4HWN's module writes 0x0000-0x1CFF
and 0x1FF2-0x1FFF (its own settings); this profile writes only
0x0000-0x1CFF because settings stay hidden, and never calibration.
"""

import importlib
import sys

from chirp import bitwise, chirp_common, directory, errors, memmap
from chirp.drivers import uvk5
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettingValueBoolean,
    RadioSettingValueList,
)

try:
    _UVK5 = sys.modules["newchirp.drivers.newchirp_uvk5"]
except KeyError:
    try:
        _UVK5 = importlib.import_module("newchirp.drivers.newchirp_uvk5")
    except ModuleNotFoundError:
        _UVK5 = importlib.import_module(".newchirp_uvk5", __package__)


FIRMWARE_PREFIX = "F4HWN v4."
MEM_SIZE = 0x2000
PROG_SIZE = 0x1D00
MEM_BLOCK = 0x80
CAL_START = 0x1E00
CHANNEL_COUNT = 200
VFO_COUNT = 14
EMPTY_ATTRIBUTE = 0xFF

# F4HWN's module MEM_FORMAT, channel/attribute/name part, plus the build
# options byte pair it uses to pick the band table.
MEM_FORMAT = """
#seekto 0x0000;
struct {
  ul32 freq;
  ul32 offset;
  u8 rxcode;
  u8 txcode;
  u8 txcodeflag:4,
     rxcodeflag:4;
  u8 modulation:4,
     offsetDir:4;
  u8 __unused0c:1,
     txLock:1,
     busyChLockout:1,
     txpower:3,
     bandwidth:1,
     freq_reverse:1;
  u8 __unused0d:4,
     dtmf_pttid:3,
     dtmf_decode:1;
  u8 step;
  u8 scrambler;
} channel[214];

#seekto 0x0D60;
struct {
  u8 scanlists:3,
     compander:2,
     band:3;
} ch_attr[207];

#seekto 0x0F50;
struct {
  char name[16];
} channelname[200];

#seekto 0x1FF0;
struct {
  u8 ENABLE_DTMF_CALLING:1,
     ENABLE_PWRON_PASSWORD:1,
     ENABLE_TX1750:1,
     ENABLE_ALARM:1,
     ENABLE_VOX:1,
     ENABLE_VOICE:1,
     ENABLE_NOAA:1,
     ENABLE_FMRADIO:1;
  u8 __unused1ff1:1,
     ENABLE_FEAT_F4HWN_RESCUE_OPS:1,
     ENABLE_BANDSCOPE:1,
     ENABLE_AM_FIX:1,
     ENABLE_FEAT_F4HWN_GAME:1,
     ENABLE_RAW_DEMODULATORS:1,
     ENABLE_WIDE_RX:1,
     ENABLE_FLASHLIGHT:1;
} BUILD_OPTIONS;
"""

OFFSET_NONE = 0b00
OFFSET_PLUS = 0b01
OFFSET_MINUS = 0b10

# Firmware ModulationMode_t: FM, AM, USB, then BYP and RAW (raw
# demodulator builds), which CHIRP cannot represent.
MODULATION_USB = 2
MODES = ["FM", "NFM", "AM", "NAM", "USB"]

POWER_LEVELS = list(_UVK5.F4HWN_POWER_LEVELS)
POWER_VALUES = list(_UVK5.F4HWN_POWER_VALUES)
STEPS = list(_UVK5.F4HWN_STEPS)

# F4HWN module BANDS_STANDARD / BANDS_WIDE (MHz), chosen by ENABLE_WIDE_RX.
BANDS_STANDARD = {
    0: (50.0, 76.0),
    1: (108.0, 136.9999),
    2: (137.0, 173.9999),
    3: (174.0, 349.9999),
    4: (350.0, 399.9999),
    5: (400.0, 469.9999),
    6: (470.0, 600.0),
}
BANDS_WIDE = dict(BANDS_STANDARD)
BANDS_WIDE[0] = (18.0, 108.0)
BANDS_WIDE[6] = (470.0, 1300.0)

OFF_ON = ["OFF", "ON"]
PTT_ID = ["OFF", "UP CODE", "DOWN CODE", "UP+DOWN CODE", "APOLLO QUINDAR"]
COMPANDER = ["OFF", "TX", "RX", "TX/RX"]
# Attribute bits 5-7 are scan lists 1, 2 and 3 (firmware misc.h).
SCANLISTS = [
    "None", "List [1]", "List [2]", "List [1, 2]", "List [3]",
    "List [1, 3]", "List [2, 3]", "All List [1, 2, 3]",
]


def _airband(frequency):
    """Nearest airband channel, as CHIRP's stock UV-K5 driver shows it."""
    legal = getattr(uvk5, "_legal_airband_freq", None)
    return legal(frequency) if legal else frequency


def _supported(firmware):
    return str(firmware or "").upper().startswith(FIRMWARE_PREFIX.upper())


def _require_firmware(firmware):
    if _supported(firmware):
        return
    reported = str(firmware or "")
    if reported.upper().startswith("F4HWN"):
        hint = (
            "F4HWN v5.0 and later run only on the UV-K1 / UV-K5 V3; select "
            "\"Quansheng UV-K1 (F4HWN 6.3)\" for F4HWN 6.3 or 7.0."
        )
    elif reported.upper().startswith("EGZUMER "):
        hint = "Select the \"Quansheng UV-K5 (egzumer)\" profile instead."
    else:
        hint = "Select the UV-K5 model that matches the installed firmware."
    raise errors.RadioError(
        "This profile is only for F4HWN v4.x firmware; the radio reports "
        "%r. %s Nothing was written to the radio." % (reported, hint)
    )


def _require_matching_image(radio, firmware):
    """Refuse an image that NewChirp read from another firmware."""
    metadata = getattr(radio, "metadata", None) or {}
    image_firmware = metadata.get("f4hwn_firmware") or metadata.get(
        "uvk5_firmware"
    )
    # Images saved by F4HWN's own CHIRP module carry no firmware string.
    if image_firmware and not _supported(image_firmware):
        raise errors.RadioError(
            "This image was read from firmware %r, not F4HWN v4.x, but the "
            "radio runs %r. Read the radio first and make your changes on "
            "that image; nothing was written." % (image_firmware, firmware)
        )


def _decode_tones(memory, record):
    """Tone fields as F4HWN's module reads them, without changing bytes."""
    def one(flag, code):
        mode = uvk5.TMODES[flag] if flag < len(uvk5.TMODES) else ""
        if mode == "Tone" and code < len(uvk5.CTCSS_TONES):
            return "Tone", uvk5.CTCSS_TONES[code], "N"
        if mode == "DTCS" and code < len(uvk5.DTCS_CODES):
            return "DTCS", uvk5.DTCS_CODES[code], "R" if flag == 3 else "N"
        return "", None, "N"

    chirp_common.split_tone_decode(
        memory,
        one(int(record.txcodeflag), int(record.txcode)),
        one(int(record.rxcodeflag), int(record.rxcode)),
    )


def _encode_tones(memory, record):
    (tx_mode, tx_tone, tx_pol), (rx_mode, rx_tone, rx_pol) = \
        chirp_common.split_tone_encode(memory)

    def one(mode, tone, polarity):
        if mode == "Tone":
            return 1, uvk5.CTCSS_TONES.index(tone)
        if mode == "DTCS":
            return (3 if polarity == "R" else 2), uvk5.DTCS_CODES.index(tone)
        return 0, 0

    record.txcodeflag, record.txcode = one(tx_mode, tx_tone, tx_pol)
    record.rxcodeflag, record.rxcode = one(rx_mode, rx_tone, rx_pol)


def _download(radio):
    serport = radio.pipe
    serport.timeout = 6.0
    status = chirp_common.Status()
    status.cur = 0
    status.max = MEM_SIZE
    status.msg = "Reading F4HWN v4 radio"
    radio.status_fn(status)

    firmware = _UVK5._f4hwn_sayhello(serport)
    _require_firmware(firmware)
    metadata = dict(radio.metadata or {})
    metadata["uvk5_firmware"] = firmware
    metadata["f4hwn_firmware"] = firmware
    radio.metadata = metadata
    radio.F4HWN_FIRMWARE = firmware

    image = bytearray()
    for address in range(0, MEM_SIZE, MEM_BLOCK):
        image.extend(_UVK5._f4hwn_read_memory(serport, address, MEM_BLOCK))
        status.cur = address + MEM_BLOCK
        radio.status_fn(status)
    return memmap.MemoryMapBytes(bytes(image))


def _upload(radio):
    serport = radio.pipe
    serport.timeout = 6.0
    status = chirp_common.Status()
    status.cur = 0
    status.max = PROG_SIZE
    status.msg = "Writing F4HWN v4 radio"
    radio.status_fn(status)

    firmware = _UVK5._f4hwn_sayhello(serport)
    _require_firmware(firmware)
    _require_matching_image(radio, firmware)
    image = radio.get_mmap().get_packed()
    if len(image) != MEM_SIZE:
        raise errors.RadioError(
            "The image is %i bytes, not the %i-byte F4HWN v4 layout; "
            "nothing was written." % (len(image), MEM_SIZE)
        )

    # 0x0000-0x1CFF only: channels, VFOs, attributes, settings, names and
    # DTMF contacts. Calibration (0x1E00+) and the F4HWN settings bytes at
    # 0x1FF2 are never sent.
    for address in range(0, PROG_SIZE, MEM_BLOCK):
        data = bytes(image[address:address + MEM_BLOCK])
        _UVK5._f4hwn_write_memory(serport, address, data)
        status.cur = address + MEM_BLOCK
        radio.status_fn(status)

    uvk5._send_command(serport, b"\xdd\x05\x00\x00")
    status.msg = "Uploaded OK"
    radio.status_fn(status)
    return True


class F4HWN4ModuleImageAlias(chirp_common.Alias):
    """Images saved by F4HWN's own CHIRP module for 4.x.

    uvk5_egzumer_f4hwn_ver_4_3_0.py registers this model with the same
    8 KB layout; it imports wx and cannot load in NewChirp.
    """

    VENDOR = "Quansheng"
    MODEL = "UV-K5 (egzumer + f4hwn)"


@directory.register
@directory.detected_by(uvk5.UVK5Radio)
class QuanshengUVK5F4HWN4(uvk5.UVK5RadioBase):
    """Quansheng UV-K5 running F4HWN v4.x firmware."""

    VENDOR = "Quansheng"
    MODEL = "UV-K5 (F4HWN 4.x)"
    ALIASES = [F4HWN4ModuleImageAlias]
    BAUD_RATE = 38400
    FIRMWARE_VERSION = ""

    @classmethod
    def k5_approve_firmware(cls, firmware):
        return _supported(firmware)

    @classmethod
    def detect_from_serial(cls, pipe):
        _require_firmware(_UVK5._f4hwn_sayhello(pipe))
        return cls

    @classmethod
    def match_model(cls, filedata, filename):
        return False

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "This profile is for UV-K5 radios (and the UV-K1 / UV-K5 V3 "
            "v4.3.x port) running the open-source F4HWN v4.x firmware. It "
            "uses the memory layout from F4HWN's own CHIRP module. Read the "
            "radio and keep that original image before writing. Writing "
            "sends channels and the configuration block only; calibration "
            "is never written. Radio settings are not editable yet."
        )
        prompts.pre_download = (
            "1. Turn the radio on normally (not in flash mode).\n"
            "2. Connect the programming cable firmly.\n"
            "3. Click OK to read the radio."
        )
        prompts.pre_upload = (
            "1. Turn the radio on normally (not in flash mode).\n"
            "2. Connect the programming cable firmly.\n"
            "3. Click OK to write the channels to the radio."
        )
        return prompts

    def _bands(self):
        wide = True
        if getattr(self, "_memobj", None) is not None:
            wide = bool(int(self._memobj.BUILD_OPTIONS.ENABLE_WIDE_RX))
        return BANDS_WIDE if wide else BANDS_STANDARD

    def _vfo_names(self):
        names = []
        for index, (low, high) in self._bands().items():
            label = "F%i(%iM-%iM)" % (index + 1, round(low), round(high))
            names.extend([label + "A", label + "B"])
        return names

    def _find_band(self, frequency):
        mhz = frequency / 1_000_000.0
        for band, (low, high) in self._bands().items():
            if low <= mhz <= high:
                return band
        return None

    def _firmware_band(self, frequency):
        """Band index the firmware itself assigns (FREQUENCY_GetBand)."""
        mhz = frequency / 1_000_000.0
        for band, (low, _high) in sorted(self._bands().items(),
                                         reverse=True):
            if mhz >= low:
                return band
        return 0

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_bank = False
        rf.has_settings = False
        rf.has_comment = False
        rf.has_ctone = True
        rf.has_rx_dtcs = True
        rf.valid_tones = list(uvk5.CTCSS_TONES)
        rf.valid_dtcs_codes = list(uvk5.DTCS_CODES)
        rf.valid_name_length = 10
        rf.valid_power_levels = list(POWER_LEVELS)
        rf.valid_special_chans = self._vfo_names()
        rf.valid_duplexes = ["", "-", "+", "off"]
        rf.valid_skips = [""]
        rf.valid_tuning_steps = sorted(STEPS)
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = [
            "Tone->Tone", "Tone->DTCS", "DTCS->Tone",
            "->Tone", "->DTCS", "DTCS->", "DTCS->DTCS",
        ]
        rf.valid_characters = chirp_common.CHARSET_ASCII
        rf.valid_modes = list(MODES)
        rf.memory_bounds = (1, CHANNEL_COUNT)
        rf.valid_bands = [
            (int(low * 1_000_000), int(round(high * 1_000_000)) + 1)
            for low, high in self._bands().values()
        ]
        return rf

    def sync_in(self):
        self._mmap = _download(self)
        self.process_mmap()

    def sync_out(self):
        _upload(self)

    def process_mmap(self):
        size = len(self._mmap.get_packed())
        if size != MEM_SIZE:
            raise errors.RadioError(
                "This image is %i bytes, not the %i-byte F4HWN v4 layout. "
                "Read the radio with this profile instead." % (size, MEM_SIZE)
            )
        firmware = (self.metadata or {}).get("f4hwn_firmware") or (
            self.metadata or {}).get("uvk5_firmware")
        if firmware and not _supported(firmware):
            raise errors.RadioError(
                "This image was read from firmware %r, not F4HWN v4.x."
                % firmware
            )
        self._memobj = bitwise.parse(MEM_FORMAT, self._mmap)

    def get_raw_memory(self, number):
        return repr(self._memobj.channel[self._index(number)])

    def get_settings(self):
        return []

    def set_settings(self, settings):
        if list(settings.walk()):
            raise errors.InvalidValueError(
                "F4HWN v4 settings editing is not enabled in this profile"
            )
        return self._mmap

    def _index(self, number):
        if isinstance(number, str):
            return CHANNEL_COUNT + self._vfo_names().index(number)
        return int(number) - 1

    @staticmethod
    def _attribute_index(index):
        if index < CHANNEL_COUNT:
            return index
        return CHANNEL_COUNT + (index - CHANNEL_COUNT) // 2

    def validate_memory(self, memory):
        messages = super().validate_memory(memory)
        if memory.empty:
            return messages
        index = self._index(memory.extd_number or memory.number)
        if index >= CHANNEL_COUNT:
            slot = (index - CHANNEL_COUNT) // 2
            if self._find_band(memory.freq) != slot:
                low, high = self._bands()[slot]
                messages.append(chirp_common.ValidationError(
                    "This VFO holds %g-%g MHz only" % (low, high)))
        tx_frequency = memory.freq
        if memory.duplex == "-":
            tx_frequency -= memory.offset
        elif memory.duplex == "+":
            tx_frequency += memory.offset
        elif memory.duplex == "off":
            tx_frequency = None
        if self._find_band(memory.freq) is None:
            messages.append(chirp_common.ValidationError(
                "Receive frequency %.4f MHz is not supported by this radio"
                % (memory.freq / 1_000_000.0)))
        if tx_frequency is not None and \
                self._find_band(tx_frequency) is None:
            messages.append(chirp_common.ValidationError(
                "Transmit frequency %.4f MHz is not supported by this radio"
                % (tx_frequency / 1_000_000.0)))
        return messages

    def get_memory(self, number):
        index = self._index(number)
        memory = chirp_common.Memory()
        memory.number = index + 1
        if isinstance(number, str):
            memory.extd_number = number

        record = self._memobj.channel[index]
        attribute = self._memobj.ch_attr[self._attribute_index(index)]
        memory.power = POWER_LEVELS[0]
        memory.extra = RadioSettingGroup("Extra", "extra")
        memory.empty = int(record.freq) in (0, 0xFFFFFFFF)
        if index < CHANNEL_COUNT and int(attribute.band) > 6:
            # The firmware skips a channel whose band is 7 (0xFF erased).
            memory.empty = True

        if index >= CHANNEL_COUNT:
            memory.name = self._vfo_names()[index - CHANNEL_COUNT]
            memory.immutable = ["name"]
        elif not memory.empty:
            raw = bytes(int(char) for char in
                        self._memobj.channelname[index].name)
            memory.name = raw[:10].split(b"\x00")[0].split(b"\xff")[0] \
                .decode("ascii", "replace").rstrip()

        if not memory.empty:
            memory.freq = _airband(int(record.freq) * 10)
            memory.offset = int(record.offset) * 10
            memory.duplex = {
                OFFSET_MINUS: "-",
                OFFSET_PLUS: "+",
            }.get(int(record.offsetDir), "")
            if memory.duplex == "-" and \
                    int(record.offset) == int(record.freq):
                # TX disabled: transmit frequency 0 (egzumer/F4HWN modules).
                memory.duplex = "off"
                memory.offset = 0
            _decode_tones(memory, record)

            modulation = int(record.modulation)
            if modulation == MODULATION_USB:
                memory.mode = "USB"
            elif modulation < MODULATION_USB:
                memory.mode = MODES[modulation * 2 + int(record.bandwidth)]
            else:
                # BYP/RAW demodulator: shown as FM, kept unless edited.
                memory.mode = "FM"

            step = int(record.step)
            memory.tuning_step = STEPS[step] if step < len(STEPS) else 2.5
            power = int(record.txpower)
            memory.power = POWER_LEVELS[POWER_VALUES.index(power)]

        def pick(value, options):
            value = int(value)
            return value if value < len(options) else 0

        memory.extra.append(RadioSetting(
            "txLock", "TX Lock (TXLock)",
            RadioSettingValueList(OFF_ON, None, pick(record.txLock, OFF_ON))))
        memory.extra.append(RadioSetting(
            "busyChLockout", "Busy Ch Lockout (BusyCL)",
            RadioSettingValueBoolean(bool(int(record.busyChLockout)))))
        memory.extra.append(RadioSetting(
            "frev", "Reverse Frequencies (R)",
            RadioSettingValueBoolean(bool(int(record.freq_reverse)))))
        memory.extra.append(RadioSetting(
            "pttid", "PTT ID",
            RadioSettingValueList(
                PTT_ID, None, pick(record.dtmf_pttid, PTT_ID))))
        if int(self._memobj.BUILD_OPTIONS.ENABLE_DTMF_CALLING):
            memory.extra.append(RadioSetting(
                "dtmfdecode", "DTMF decode (D Decd)",
                RadioSettingValueBoolean(bool(int(record.dtmf_decode)))))
        compander = 0 if memory.empty else pick(
            attribute.compander, COMPANDER)
        memory.extra.append(RadioSetting(
            "compander", "Compander",
            RadioSettingValueList(COMPANDER, None, compander)))
        if index < CHANNEL_COUNT:
            scanlists = 0 if memory.empty else int(attribute.scanlists)
            memory.extra.append(RadioSetting(
                "scanlists", "Scanlists (SList)",
                RadioSettingValueList(SCANLISTS, None, scanlists)))
        return memory

    def set_memory(self, memory):
        index = self._index(memory.number)
        record = self._memobj.channel[index]
        attribute = self._memobj.ch_attr[self._attribute_index(index)]

        if memory.empty:
            if index >= CHANNEL_COUNT:
                raise errors.InvalidValueError(
                    "VFO memories cannot be deleted")
            record.set_raw(b"\xFF" * 16)
            self._memobj.channelname[index].set_raw(b"\xFF" * 16)
            attribute.set_raw(bytes([EMPTY_ATTRIBUTE]))
            return memory

        was_empty = (
            int(record.freq) in (0, 0xFFFFFFFF)
            or (index < CHANNEL_COUNT and int(attribute.band) > 6)
        )
        if was_empty:
            # Firmware defaults for a fresh channel (settings.c
            # SETTINGS_UpdateChannel and RADIO_ConfigureChannel).
            record.set_raw(b"\x00" * 16)
            if index < CHANNEL_COUNT:
                attribute.set_raw(b"\x00")
        if index >= CHANNEL_COUNT and int(attribute.get_raw()[0]) == \
                EMPTY_ATTRIBUTE:
            # 0xFF makes the firmware reset this band's VFOs at power-on.
            attribute.set_raw(b"\x00")
            attribute.band = (index - CHANNEL_COUNT) // 2

        old_modulation = int(record.modulation)
        if memory.mode == "FM" and old_modulation > MODULATION_USB:
            pass  # keep the BYP/RAW demodulator the channel already uses
        elif memory.mode == "USB":
            record.modulation = MODULATION_USB
            record.bandwidth = 1
        else:
            mode_index = MODES.index(memory.mode)
            record.modulation = mode_index // 2
            record.bandwidth = mode_index % 2

        record.freq = memory.freq // 10
        record.offsetDir = {
            "": OFFSET_NONE,
            "-": OFFSET_MINUS,
            "+": OFFSET_PLUS,
            "off": OFFSET_MINUS,
        }[memory.duplex]
        if memory.duplex == "off":
            record.offset = memory.freq // 10
        else:
            record.offset = memory.offset // 10
        record.step = STEPS.index(memory.tuning_step)
        power = memory.power if memory.power in POWER_LEVELS \
            else POWER_LEVELS[0]
        record.txpower = POWER_VALUES[POWER_LEVELS.index(power)]
        _encode_tones(memory, record)
        if index < CHANNEL_COUNT:
            attribute.band = self._firmware_band(memory.freq)
            # As F4HWN's module stores names: space-padded to 10, six NULs.
            name = memory.name[:10].encode("ascii", "replace")
            self._memobj.channelname[index].set_raw(
                name.ljust(10, b" ") + b"\x00" * 6)

        def extra(name, default):
            if name not in memory.extra:
                return default
            value = memory.extra[name].value
            if isinstance(value, RadioSettingValueList):
                return int(value)
            return int(value.get_value())

        record.txLock = extra("txLock", int(record.txLock))
        record.busyChLockout = extra(
            "busyChLockout", int(record.busyChLockout))
        record.freq_reverse = extra("frev", int(record.freq_reverse))
        record.dtmf_pttid = extra("pttid", int(record.dtmf_pttid))
        record.dtmf_decode = extra("dtmfdecode", int(record.dtmf_decode))
        attribute.compander = extra("compander", int(attribute.compander))
        if index < CHANNEL_COUNT:
            attribute.scanlists = extra("scanlists", int(attribute.scanlists))
        return memory
