# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""KSUN UV125D clone driver.

Transport, page map, channel codec and settings were traced from KSUN's
UV125D programming software (RadioType "UV TD" V1.01, native MFC). See
docs/KSUN_UV125D_PROTOCOL.md. The session is the Baofeng UV-17 family one
with the identity word PROGRUV; the channel layout is different.
"""

from __future__ import annotations

import logging
import struct
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettings,
    RadioSettingValueBoolean,
    RadioSettingValueList,
    RadioSettingValueString,
)

LOG = logging.getLogger(__name__)

BAUD_RATE = 57600
ACK = b"\x06"
BUSY = b"\x15"
PAGE_SIZE = 0x1000
SHORT_TIMEOUT = 0.5
DATA_TIMEOUT = 2.0

# Logical blocks in the order of the CPS image. Each one is a 4 KiB page the
# radio may keep anywhere in flash; its last byte is the marker. Marker 0x02
# (tuning data) is left out: the CPS does not write it either.
CHANNEL_MARKERS = (0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B)
NAME_MARKERS = (0x24, 0x25, 0x26)
SETTINGS_MARKER = 0x04
OPTIONAL_MARKERS = (0x06, 0x03, 0x07)
MARKERS = (
    CHANNEL_MARKERS + NAME_MARKERS + (SETTINGS_MARKER,) + OPTIONAL_MARKERS
)
REQUIRED_MARKERS = CHANNEL_MARKERS + NAME_MARKERS + (SETTINGS_MARKER,)
# A radio with few channels may not have its last channel or name pages yet:
# an owner's radio with 33 channels had no 1A and 1B (2026-12-29, mailbox UID
# 1905). Those channels are then left out. A gap before a page that exists
# still stops the clone.
GROWING_MARKERS = (CHANNEL_MARKERS, NAME_MARKERS)
MEM_SIZE = len(MARKERS) * PAGE_SIZE
MAX_PAGES = 0x100

CHANNEL_COUNT = 1000
RECORD_SIZE = 24
FIRST_PAGE_CHANNELS = 167
PAGE_CHANNELS = 170
NAME_BASE = 0x6000
NAME_STRIDE = 11
NAME_SIZE = 10
NAMES_PER_PAGE = 372
SETTINGS_BASE = 0x9000

# The record the CPS stores in an unused channel: high power, wide, in scan.
EMPTY_RECORD = (
    b"\xFF" * 12 + bytes((0x0A, 0x00, 0x01, 0x00, 0x00)) + bytes(7)
)

RX_BAND = (108_000_000, 560_000_000)
TX_BAND = (136_000_000, 560_000_000)
STEPS = [2.5, 5.0, 6.25, 10.0, 12.5, 20.0, 25.0, 50.0]

# The CPS names the levels but gives no wattage.
POWER_LEVELS = (
    chirp_common.PowerLevel("Low"),
    chirp_common.PowerLevel("Middle"),
    chirp_common.PowerLevel("High"),
)

OFF_ON = ["Off", "On"]
PTT_ID = ["Off", "Start of TX", "End of TX", "Start and end"]
SCRAMBLER = ["Off", "Scrambler 1", "Scrambler 2", "Scrambler 3"]
TX_OPTION = ["Normal", "Reverse frequency", "Talk around"]
WIDTHS = ["Narrow", "Middle", "Wide"]
KEY_FUNCTIONS = [
    "None", "Monitor", "Frequency sweep", "Scan", "Voltage", "Alarm",
    "Scrambler", "FM radio", "NOAA", "Call", "Flashlight",
]
DISPLAY_MODES = ["Frequency", "Name", "Frequency and name"]
WORK_MODES = ["VFO", "Memory"]
REPEATER_TAIL = ["Off"] + ["%i ms" % ms for ms in range(100, 1001, 100)]


def _item(name, label, offset, options, shift, bits=1):
    return name, label, offset, options, shift, (1 << bits) - 1


def _byte(name, label, offset, options):
    return name, label, offset, options, 0, 0xFF


# name, label, offset in the settings page, options, shift, mask
SETTING_GROUPS = (
    ("Basic", (
        _byte("squelch_a", "Squelch, band A", 0x4B,
              [str(level) for level in range(10)]),
        _byte("squelch_b", "Squelch, band B", 0x4C,
              [str(level) for level in range(10)]),
        _byte("timeout", "Transmit time-out", 0x40,
              ["Off"] + ["%i seconds" % s for s in range(15, 601, 15)]),
        _byte("vox", "VOX level", 0x42,
              ["Off"] + [str(level) for level in range(1, 10)]),
        _byte("vox_delay", "VOX delay", 0x41,
              ["%.1f seconds" % (t / 10) for t in range(5, 21)]),
        _item("save", "Battery save", 0x43,
              ["Off", "1:1", "1:2", "1:3", "1:4"], 4, 4),
        _item("dual_standby", "Dual standby", 0x46, OFF_ON, 6),
        _item("current_band", "Current band", 0x46, ["A", "B"], 0),
        _item("work_a", "Work mode, band A", 0x4D, WORK_MODES, 0),
        _item("work_b", "Work mode, band B", 0x4E, WORK_MODES, 0),
        _item("tail", "CTCSS tail elimination", 0x45, OFF_ON, 2),
        _byte("tail_revert", "Repeater tail elimination", 0x47,
              REPEATER_TAIL),
        _byte("tail_delay", "Repeater tail delay", 0x48, REPEATER_TAIL),
        _byte("alert_tone", "Repeater call tone", 0x49,
              ["1000 Hz", "1450 Hz", "1750 Hz", "2100 Hz"]),
        _item("noise_reduction", "Noise reduction", 0x5E, OFF_ON, 0, 2),
        _item("fm_enabled", "FM radio", 0x46, OFF_ON, 1),
        _item("fm_interrupt", "FM radio can be interrupted", 0x46,
              OFF_ON, 7),
        _item("weather", "Weather alert", 0x45, OFF_ON, 4),
    )),
    ("Display and sound", (
        _item("boot_screen", "Start-up screen", 0x00,
              ["Logo", "Message", "Voltage"], 0, 2),
        _item("display_a", "Channel display, band A", 0x4D,
              DISPLAY_MODES, 1, 3),
        _item("display_b", "Channel display, band B", 0x4E,
              DISPLAY_MODES, 1, 3),
        _byte("backlight_time", "Backlight time", 0x44,
              ["Always on"] + ["%i seconds" % s for s in range(1, 21)]),
        _byte("brightness", "Backlight brightness", 0x4A,
              [str(level) for level in range(1, 6)]),
        _byte("menu_exit", "Menu exit time", 0x4F,
              ["Off"] + ["%i seconds" % s for s in range(1, 31)]),
        _item("language", "Language", 0x43, ["Chinese", "English"], 1),
        _item("beep", "Key beep", 0x45, OFF_ON, 7),
        _item("voice", "Voice prompt", 0x46, OFF_ON, 5),
        _item("power_on_tone", "Power-on tone", 0x43, OFF_ON, 0),
        _item("roger", "Roger beep", 0x5C,
              ["Off", "Tone", "1200", "Name"], 3, 2),
        _item("auto_lock", "Automatic key lock", 0x45, OFF_ON, 6),
        _item("vibration", "Vibration", 0x45, OFF_ON, 3),
        _item("alarm_sound", "Alarm sound", 0x46, OFF_ON, 2),
        _item("alarm_mode", "Alarm mode", 0x46,
              ["On site", "Send sound", "Send code"], 3, 2),
    )),
    ("Keys", tuple(
        _byte(name, label, 0x50 + index, KEY_FUNCTIONS)
        for index, (name, label) in enumerate((
            ("p1_short", "P1, short press"),
            ("p1_long", "P1, long press"),
            ("p2_short", "P2, short press"),
            ("p2_long", "P2, long press"),
            ("tk_short", "Top key, short press"),
            ("tk_long", "Top key, long press"),
        ))
    )),
)

# name: label, offset in the settings page, characters
TEXT_SETTINGS = {
    "boot_text_1": ("Start-up message, line 1", 0x10, 10),
    "boot_text_2": ("Start-up message, line 2", 0x20, 10),
}
ZONE_NAMES = {
    "zone_%i" % (zone + 1): (
        "Zone %i name (channels %i-%i)"
        % (zone + 1, zone * 100 + 1, zone * 100 + 100),
        0x200 + zone * 16,
        12,
    )
    for zone in range(10)
}


def channel_offset(number):
    """Record offset of channel 1-1000 in the image (CPS 0x424790)."""
    index = number - 1
    if index < FIRST_PAGE_CHANNELS:
        return 0x40 + index * RECORD_SIZE
    page, slot = divmod(index - FIRST_PAGE_CHANNELS, PAGE_CHANNELS)
    return (page + 1) * PAGE_SIZE + slot * RECORD_SIZE


def name_offset(number):
    """Name offset of channel 1-1000 in the image (CPS 0x426D70)."""
    index = number - 1
    return NAME_BASE + index * NAME_STRIDE + index // NAMES_PER_PAGE * 4


def missing_markers(present):
    """Markers that must be there, given the ones that are."""
    missing = [] if SETTINGS_MARKER in present else [SETTINGS_MARKER]
    for group in GROWING_MARKERS:
        last = max((i for i, m in enumerate(group) if m in present), default=0)
        missing += [m for m in group[:last + 1] if m not in present]
    return sorted(missing)


def usable_channels(present):
    """Channels 1-N whose record and name page both exist."""
    pages = sum(marker in present for marker in CHANNEL_MARKERS)
    names = sum(marker in present for marker in NAME_MARKERS)
    return min(
        CHANNEL_COUNT,
        FIRST_PAGE_CHANNELS + (pages - 1) * PAGE_CHANNELS,
        names * NAMES_PER_PAGE,
    )


def decode_frequency(raw):
    """Little-endian BCD in 10 Hz units; None for an unused field."""
    digits = bytes(raw[::-1]).hex()
    if raw[3] > 0x99 or not digits.isdigit():
        return None
    return int(digits) * 10


def encode_frequency(hertz):
    return bytes.fromhex("%08d" % (hertz // 10))[::-1]


def decode_tone(raw):
    low, high = raw
    if high == 0xFF:
        return "", None, None
    if high >= 0x80:
        digits = "%x%02x" % (high & 0x0F, low)
        if not digits.isdigit() or int(digits) not in chirp_common.ALL_DTCS_CODES:
            return "", None, None
        return "DTCS", int(digits), "R" if high >= 0xC0 else "N"
    digits = "%02x%02x" % (high, low)
    if not digits.isdigit() or not int(digits):
        return "", None, None
    return "Tone", int(digits) / 10.0, None


def encode_tone(mode, value, polarity):
    if mode == "Tone":
        if not 65.0 <= value <= 260.0:
            raise errors.InvalidValueError(
                "CTCSS tones must be between 65.0 and 260.0 Hz"
            )
        return bytes.fromhex("%04d" % round(value * 10))[::-1]
    if mode == "DTCS":
        digits = "%03d" % value
        flag = 0xC0 if polarity == "R" else 0x80
        return bytes((int(digits[1:], 16), flag | int(digits[0])))
    return b"\xFF\xFF"


def _set_timeout(pipe, timeout):
    try:
        pipe.timeout = timeout
    except Exception:
        pass


class _Session:
    """One programming session, in the order of the CPS worker (0x41A820)."""

    def __init__(self, pipe):
        self.pipe = pipe
        self.chunk = 0x40
        self.pages = ()

    def _send(self, data):
        try:
            self.pipe.write(bytes(data))
        except Exception as exc:
            raise errors.RadioError(
                "Could not send data to the UV125D"
            ) from exc

    def _receive(self, size, timeout=SHORT_TIMEOUT):
        deadline = time.monotonic() + timeout
        data = bytearray()
        _set_timeout(self.pipe, 0.05)
        while len(data) < size and time.monotonic() < deadline:
            data.extend(self.pipe.read(size - len(data)))
        return bytes(data)

    def _ask(self, data, size, timeout=SHORT_TIMEOUT):
        self._send(data)
        return self._receive(size, timeout)

    def _confirm(self):
        if self._ask(ACK, 1) != ACK:
            raise errors.RadioError("The UV125D did not confirm a data block")

    def open(self, writing):
        for name, value in (
            ("baudrate", BAUD_RATE), ("bytesize", 8), ("parity", "N"),
            ("stopbits", 1),
        ):
            setattr(self.pipe, name, value)
        reset = getattr(self.pipe, "reset_input_buffer", None)
        if reset:
            reset()

        for _attempt in range(3):
            reply = self._ask(b"PSEARCH", 8)
            if len(reply) == 8 and reply[:1] == ACK:
                LOG.debug("UV125D PSEARCH reply %s", reply.hex(" "))
                break
        else:
            raise errors.RadioNoResponse(
                "The UV125D did not answer. Switch the radio off and on, "
                "close the KSUN software, check that the cable is pushed "
                "fully in, and check the selected port."
            )

        reply = self._ask(b"PASSSTA", 3)
        if len(reply) != 3 or reply[:1] != b"P":
            raise errors.RadioError(
                "The UV125D gave an unexpected status reply (%s)"
                % (reply.hex(" ") or "no data")
            )
        if reply[1 if writing else 2] == 0xA5:
            raise errors.RadioError(
                "This UV125D is locked with a programming password. Remove "
                "the CPS %s lock with the KSUN software first."
                % ("write" if writing else "read")
            )

        reply = self._ask(b"SYSINFO", 1)
        if reply != ACK:
            raise errors.RadioError(
                "The UV125D is busy or its battery is low (%s)"
                % (reply.hex() or "no data")
            )
        for address in (0x00, 0x10, 0x20):
            self._info(bytes((0x56, 0x00, address, 0x0A, 0x0D)))
        version = self._info(bytes((0x56, 0, 0, 0, 0x04)))
        # CPS 0x41AD28: digit 0 or 1 at byte 11 means 64-byte blocks.
        if len(version) > 11 and version[11] > ord("1"):
            self.chunk = 0x80
        self.pages = self._page_range(
            self._info(bytes((0x56, 0, 0, 0, 0x0A)))
        )

        self._send(b"\xFF\xFF\xFF\xFF\x0C")
        if self._ask(b"PROGRUV", 1) != ACK:
            raise errors.RadioError(
                "This radio did not identify as a KSUN UV125D. Check the "
                "selected model."
            )
        if len(self._ask(b"\x02", 8)) != 8 or self._ask(ACK, 1) != ACK:
            raise errors.RadioError(
                "The UV125D did not finish entering programming mode"
            )

    def _info(self, command):
        header = self._ask(command, 3)
        if len(header) != 3 or header[0] != 0x56 or header[2] > 0x40:
            raise errors.RadioError(
                "The UV125D gave an unexpected information reply (%s)"
                % (header.hex(" ") or "no data")
            )
        payload = self._receive(header[2])
        if len(payload) != header[2]:
            raise errors.RadioError("The UV125D information reply was cut off")
        self._confirm()
        LOG.debug("UV125D info %s: %s", command.hex(" "), payload.hex(" "))
        return payload

    @staticmethod
    def _page_range(payload):
        if len(payload) < 7:
            raise errors.RadioError(
                "The UV125D did not report where its memory is"
            )
        # CPS 0x41B0DA: two little-endian addresses, in 4 KiB pages.
        first = (payload[1] >> 4) + (payload[2] << 4)
        last = max(first, (payload[5] >> 4) + (payload[6] << 4))
        last = min(last, MAX_PAGES - 1)
        if first < 1 or first > last:
            raise errors.RadioError(
                "The UV125D reported an unusable memory range (%s)"
                % payload.hex(" ")
            )
        return range(first, last + 1)

    def read(self, address, size):
        command = b"R" + address.to_bytes(3, "little") + bytes((size,))
        reply = self._ask(command, size + 5, DATA_TIMEOUT)
        if len(reply) != size + 5:
            raise errors.RadioError(
                "The UV125D stopped answering at %05X" % address
            )
        # The CPS checks the address only; this family may answer W for R.
        if reply[1:4] != command[1:4]:
            raise errors.RadioError(
                "The UV125D answered for the wrong address at %05X" % address
            )
        self._confirm()
        return reply[5:]

    def write(self, address, data):
        command = b"W" + address.to_bytes(3, "little") + bytes((len(data),))
        reply = self._ask(command + bytes(data), 1, DATA_TIMEOUT)
        if reply != ACK:
            raise errors.RadioError(
                "The UV125D %s the block at %05X. Read the radio again "
                "before the next write."
                % ("was busy at" if reply == BUSY else "did not accept",
                   address)
            )

    def locate(self):
        """Map marker -> physical page; the first page with a marker wins."""
        found = {}
        for page in self.pages:
            marker = self.read(page * PAGE_SIZE + PAGE_SIZE - 1, 1)[0]
            if marker in MARKERS:
                found.setdefault(marker, page)
        missing = missing_markers(found)
        if missing:
            raise errors.RadioError(
                "The UV125D memory map is incomplete (missing %s). Write the "
                "radio once with the KSUN software, then try again. Nothing "
                "was changed." % ", ".join("%02X" % m for m in missing)
            )
        return found


@directory.register
class KSUNUV125D(
    chirp_common.CloneModeRadio,
    chirp_common.ExperimentalRadio,
):
    """KSUN UV125D."""

    VENDOR = "KSUN"
    MODEL = "UV125D"
    BAUD_RATE = BAUD_RATE
    NEEDS_COMPAT_SERIAL = False
    WANTS_DTR = True
    WANTS_RTS = True
    _memsize = MEM_SIZE

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "The UV125D driver is experimental. It was built from KSUN's "
            "programming software and has not been tried on a radio yet. "
            "Read the radio and save an unedited backup before writing."
        )
        prompts.pre_download = (
            "Connect the programming cable, switch the radio on, and close "
            "the KSUN software so it releases the port."
        )
        prompts.pre_upload = (
            "Keep an unedited backup from the KSUN software and from "
            "NewChirp. NewChirp never writes the radio's tuning data. Do not "
            "switch the radio off or unplug the cable during the write."
        )
        return prompts

    @classmethod
    def match_model(cls, filedata, filename):
        raw, _metadata = chirp_common.CloneModeRadio._strip_metadata(filedata)
        return cls._valid(raw)

    @staticmethod
    def _valid(raw):
        if len(raw) != MEM_SIZE:
            return False
        # A page the radio did not have is stored blank, marker included.
        return not missing_markers(KSUNUV125D._pages(raw)) and all(
            raw[index * PAGE_SIZE + PAGE_SIZE - 1] in (marker, 0xFF)
            for index, marker in enumerate(MARKERS)
            if marker in REQUIRED_MARKERS
        )

    @staticmethod
    def _pages(raw):
        return {
            marker for index, marker in enumerate(MARKERS)
            if raw[index * PAGE_SIZE + PAGE_SIZE - 1] == marker
        }

    def _channel_count(self):
        if self._mmap is None:
            return CHANNEL_COUNT
        return usable_channels(self._pages(self._packed()))

    def process_mmap(self):
        if not self._valid(self._packed()):
            raise errors.InvalidDataError("This is not a KSUN UV125D image")

    def _packed(self):
        if self._mmap is None:
            raise errors.RadioError("Load or download an image first")
        return self._mmap.get_packed()

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_settings = True
        rf.has_bank = False
        rf.has_tuning_step = False
        rf.has_ctone = True
        rf.has_rx_dtcs = True
        rf.has_cross = True
        rf.can_odd_split = True
        rf.memory_bounds = (1, self._channel_count())
        rf.valid_bands = [RX_BAND]
        rf.valid_modes = ["FM", "NFM"]
        rf.valid_duplexes = ["", "-", "+", "split", "off"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = [
            "Tone->Tone", "Tone->DTCS", "DTCS->Tone", "DTCS->", "->Tone",
            "->DTCS", "DTCS->DTCS",
        ]
        rf.valid_dtcs_codes = list(chirp_common.ALL_DTCS_CODES)
        rf.valid_skips = ["", "S"]
        rf.valid_power_levels = list(POWER_LEVELS)
        rf.valid_name_length = NAME_SIZE
        rf.valid_characters = chirp_common.CHARSET_ASCII
        rf.valid_tuning_steps = list(STEPS)
        return rf

    # -- channels --------------------------------------------------------

    def _record(self, number):
        count = self._channel_count()
        if not 1 <= number <= count:
            raise errors.InvalidValueError(
                "Channel must be between 1 and %i%s" % (
                    count, "" if count == CHANNEL_COUNT else
                    " on this radio. Its memory for the later channels has "
                    "not been set up yet"
                )
            )
        start = channel_offset(number)
        return bytes(self._packed()[start:start + RECORD_SIZE])

    def get_raw_memory(self, number):
        return repr(self._record(number))

    @staticmethod
    def _text(stored):
        stored = stored.split(b"\x00", 1)[0].split(b"\xFF", 1)[0]
        return stored.decode("gb18030", "replace").rstrip()

    def get_memory(self, number):
        record = self._record(number)
        mem = chirp_common.Memory()
        mem.number = number
        rx_hz = decode_frequency(record[0:4])
        if not rx_hz:
            mem.empty = True
            return mem

        mem.freq = rx_hz
        tx_hz = decode_frequency(record[4:8])
        if record[12] & 0x80 or not tx_hz or rx_hz < TX_BAND[0]:
            mem.duplex = "off"
        elif tx_hz != rx_hz:
            delta = tx_hz - rx_hz
            if abs(delta) > 70_000_000:
                mem.duplex, mem.offset = "split", tx_hz
            else:
                mem.duplex = "+" if delta > 0 else "-"
                mem.offset = abs(delta)

        chirp_common.split_tone_decode(
            mem, decode_tone(record[10:12]), decode_tone(record[8:10])
        )
        width = min((record[12] >> 2) & 3, 2)
        mem.mode = "FM" if width else "NFM"
        mem.power = POWER_LEVELS[min(record[12] & 3, 2)]
        mem.skip = "" if record[14] & 0x01 else "S"
        start = name_offset(number)
        mem.name = self._text(bytes(self._packed()[start:start + NAME_SIZE]))
        mem.extra = self._extra(record)
        return mem

    @staticmethod
    def _extra(record):
        group = RadioSettingGroup("extra", "Extra")

        def choice(name, label, options, value):
            if value < len(options):
                group.append(RadioSetting(
                    name, label,
                    RadioSettingValueList(options, current_index=value),
                ))

        def switch(name, label, value):
            group.append(RadioSetting(
                name, label, RadioSettingValueBoolean(bool(value))
            ))

        width = (record[12] >> 2) & 3
        if width:
            choice("fm_width", "FM bandwidth", WIDTHS[1:],
                   min(width, 2) - 1)
        choice("ptt_id", "PTT ID", PTT_ID, (record[12] >> 4) & 3)
        switch("busy_lock", "Busy lock", record[12] & 0x40)
        choice("scrambler", "Scrambler", SCRAMBLER, record[13] & 0x0F)
        switch("compander", "Compander", record[13] & 0x10)
        choice("tx_option", "Transmit option", TX_OPTION,
               (record[13] >> 5) & 3)
        switch("hopping", "Frequency hopping", record[14] & 0x02)
        return group

    @staticmethod
    def _transmit(mem):
        rx_hz = int(mem.freq)
        if mem.duplex == "off":
            return None
        if mem.duplex == "split":
            return int(mem.offset)
        if mem.duplex in ("+", "-"):
            return rx_hz + int(mem.offset) * (1 if mem.duplex == "+" else -1)
        return rx_hz

    def _stored_as_is(self, mem, tx_hz):
        """True when the channel keeps the frequencies the radio holds."""
        if self._mmap is None or not (
                1 <= int(mem.number) <= self._channel_count()):
            return False
        record = self._record(int(mem.number))
        return decode_frequency(record[0:4]) == int(mem.freq) and (
            tx_hz is None or decode_frequency(record[4:8]) == tx_hz
        )

    def _frequency_problem(self, mem):
        rx_hz, tx_hz = int(mem.freq), self._transmit(mem)
        if self._stored_as_is(mem, tx_hz):
            return None
        if not RX_BAND[0] <= rx_hz <= RX_BAND[1]:
            return "Receive frequency must be between 108 and 560 MHz"
        if tx_hz is not None and rx_hz < TX_BAND[0]:
            return "Below 136 MHz the UV125D only receives. Set duplex to off"
        if tx_hz is not None and not TX_BAND[0] <= tx_hz <= TX_BAND[1]:
            return "Transmit frequency must be between 136 and 560 MHz"
        for value in (rx_hz, tx_hz):
            if value and value % 2500 and value % 6250:
                return "The UV125D stores frequencies in 2.5 or 6.25 kHz steps"
        return None

    def validate_memory(self, mem):
        messages = super().validate_memory(mem)
        if not mem.empty:
            problem = self._frequency_problem(mem)
            if problem:
                messages.append(chirp_common.ValidationError(problem))
        return messages

    def set_memory(self, mem):
        number = int(mem.number)
        record = bytearray(self._record(number))
        raw = bytearray(self._packed())
        start, name_start = channel_offset(number), name_offset(number)

        if mem.empty or not mem.freq:
            raw[start:start + RECORD_SIZE] = EMPTY_RECORD
            raw[name_start:name_start + NAME_SIZE] = b"\xFF" * NAME_SIZE
            self._mmap = memmap.MemoryMapBytes(bytes(raw))
            return

        problem = self._frequency_problem(mem)
        if problem:
            raise errors.InvalidValueError(problem)
        rx_hz, tx_hz = int(mem.freq), self._transmit(mem)
        if not decode_frequency(record[0:4]):
            record = bytearray(EMPTY_RECORD)

        # A receive-only channel left on its frequency keeps its TX field.
        keep_off = (
            tx_hz is None and decode_frequency(record[0:4]) == rx_hz
            and (record[12] & 0x80 or not decode_frequency(record[4:8])
                 or rx_hz < TX_BAND[0])
        )
        record[0:4] = encode_frequency(rx_hz)
        if tx_hz is not None:
            record[4:8] = encode_frequency(tx_hz)
            record[12] &= 0x7F
        elif keep_off:
            pass
        elif rx_hz < TX_BAND[0]:
            # The CPS stores no transmit frequency below 136 MHz.
            record[4:8] = b"\xFF" * 4
        else:
            record[4:8] = encode_frequency(rx_hz)
            record[12] |= 0x80

        tx_tone, rx_tone = chirp_common.split_tone_encode(mem)
        for offset, tone in ((8, rx_tone), (10, tx_tone)):
            # Keep a stored value the editor could not show.
            if decode_tone(record[offset:offset + 2]) != tone:
                record[offset:offset + 2] = encode_tone(*tone)

        width = (record[12] >> 2) & 3
        if mem.mode == "NFM":
            width = 0
        elif not width:
            width = 2
        power = record[12] & 3
        for index, level in enumerate(POWER_LEVELS):
            if str(level) == str(mem.power) and index != min(power, 2):
                power = index
        record[12] = (record[12] & 0xF0) | (width << 2) | power
        record[14] = (record[14] & 0xFE) | (0 if mem.skip == "S" else 1)
        self._store_extra(record, mem)
        raw[start:start + RECORD_SIZE] = record

        name = (mem.name or "").rstrip()
        stored = bytes(raw[name_start:name_start + NAME_SIZE])
        if self._text(stored) != name:
            raw[name_start:name_start + NAME_SIZE] = self._encode_text(
                name, NAME_SIZE, "Channel name"
            )
        self._mmap = memmap.MemoryMapBytes(bytes(raw))

    @staticmethod
    def _encode_text(text, size, what):
        if not text:
            return b"\xFF" * size
        try:
            encoded = text.encode("gb18030")
        except UnicodeEncodeError as exc:
            raise errors.InvalidValueError(
                "%s has a character this radio cannot store" % what
            ) from exc
        if len(encoded) > size:
            raise errors.InvalidValueError(
                "%s can be at most %i characters" % (what, size)
            )
        return encoded.ljust(size, b"\x00")

    @staticmethod
    def _store_extra(record, mem):
        if not isinstance(mem.extra, RadioSettingGroup):
            return
        for setting in mem.extra:
            name, value = setting.get_name(), setting.value
            if name == "fm_width" and mem.mode == "FM":
                width = WIDTHS.index(str(value))
                if width != min((record[12] >> 2) & 3, 2):
                    record[12] = (record[12] & 0xF3) | (width << 2)
            elif name == "ptt_id":
                record[12] = (record[12] & 0xCF) | (
                    PTT_ID.index(str(value)) << 4
                )
            elif name == "busy_lock":
                record[12] = (record[12] & 0xBF) | (int(bool(value)) << 6)
            elif name == "scrambler":
                record[13] = (record[13] & 0xF0) | SCRAMBLER.index(str(value))
            elif name == "compander":
                record[13] = (record[13] & 0xEF) | (int(bool(value)) << 4)
            elif name == "tx_option":
                record[13] = (record[13] & 0x9F) | (
                    TX_OPTION.index(str(value)) << 5
                )
            elif name == "hopping":
                record[14] = (record[14] & 0xFD) | (int(bool(value)) << 1)

    # -- settings --------------------------------------------------------

    def get_settings(self):
        page = self._packed()[SETTINGS_BASE:SETTINGS_BASE + PAGE_SIZE]
        groups = []
        for index, (title, items) in enumerate(SETTING_GROUPS):
            group = RadioSettingGroup("g%i" % index, title)
            for name, label, offset, options, shift, mask in items:
                value = (page[offset] >> shift) & mask
                if value < len(options):
                    group.append(RadioSetting(
                        name, label,
                        RadioSettingValueList(options, current_index=value),
                    ))
            groups.append(group)
        zones = RadioSettingGroup("zones", "Zone names")
        for target, texts in (
            (groups[1], TEXT_SETTINGS), (zones, ZONE_NAMES)
        ):
            for name, (label, offset, size) in texts.items():
                text = self._text(bytes(page[offset:offset + size]))
                if all(char in chirp_common.CHARSET_ASCII for char in text):
                    target.append(RadioSetting(
                        name, label, RadioSettingValueString(
                            0, size, text, False, chirp_common.CHARSET_ASCII
                        )
                    ))
        return RadioSettings(*groups, zones)

    def set_settings(self, settings):
        raw = bytearray(self._packed())
        known = {item[0]: item for _t, items in SETTING_GROUPS
                 for item in items}
        texts = {**TEXT_SETTINGS, **ZONE_NAMES}

        def apply(element):
            if not isinstance(element, RadioSetting):
                for child in element:
                    apply(child)
                return
            name = element.get_name()
            if name in known:
                _n, _label, offset, options, shift, mask = known[name]
                position = SETTINGS_BASE + offset
                raw[position] = (raw[position] & ~(mask << shift) & 0xFF) | (
                    options.index(str(element.value)) << shift
                )
            elif name in texts:
                label, offset, size = texts[name]
                position = SETTINGS_BASE + offset
                text = str(element.value).rstrip()
                if self._text(bytes(raw[position:position + size])) != text:
                    raw[position:position + size] = self._encode_text(
                        text, size, label
                    )

        apply(settings)
        self._mmap = memmap.MemoryMapBytes(bytes(raw))

    # -- clone -----------------------------------------------------------

    def _progress(self, message, done, total):
        if self.status_fn:
            status = chirp_common.Status()
            status.msg, status.cur, status.max = message, done, total
            self.status_fn(status)

    def sync_in(self):
        session = _Session(self.pipe)
        session.open(writing=False)
        found = session.locate()
        image = bytearray(b"\xFF" * MEM_SIZE)
        done, total = 0, len(found) * PAGE_SIZE
        for index, marker in enumerate(MARKERS):
            if marker not in found:
                # Not on this radio. Left without a marker, never written.
                continue
            for offset in range(0, PAGE_SIZE, session.chunk):
                position = index * PAGE_SIZE + offset
                image[position:position + session.chunk] = session.read(
                    found[marker] * PAGE_SIZE + offset, session.chunk
                )
                done += session.chunk
                self._progress("Cloning from radio", done, total)
        self._mmap = memmap.MemoryMapBytes(bytes(image))
        self.process_mmap()

    def sync_out(self):
        self.process_mmap()
        image = self._packed()
        session = _Session(self.pipe)
        session.open(writing=True)
        # Every page is located before the first byte is written.
        found = session.locate()
        absent = [
            marker for marker in REQUIRED_MARKERS
            if marker in self._pages(image) and marker not in found
        ]
        if absent:
            raise errors.RadioError(
                "This file holds channels this UV125D has no memory set up "
                "for (missing %s). Read this radio and add the channels to "
                "that file. Nothing was changed."
                % ", ".join("%02X" % marker for marker in absent)
            )
        plan = [
            (index, found[marker]) for index, marker in enumerate(MARKERS)
            if marker in found
            and image[index * PAGE_SIZE + PAGE_SIZE - 1] == marker
        ]
        done, total = 0, len(plan) * PAGE_SIZE
        for index, page in plan:
            for offset in range(0, PAGE_SIZE, session.chunk):
                position = index * PAGE_SIZE + offset
                session.write(
                    page * PAGE_SIZE + offset,
                    image[position:position + session.chunk],
                )
                done += session.chunk
                self._progress("Cloning to radio", done, total)
