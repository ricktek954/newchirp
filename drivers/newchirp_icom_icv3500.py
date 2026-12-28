# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""NewChirp Icom IC-V3500 driver.

Traced from Icom's CS-V3500 1.10; see docs/ICV3500_PROTOCOL.md.

The radio reports the IC-2300H's model number (3251 0001) and has the same
memory size, channel table and names. Two things differ from CHIRP's IC-2300H
driver:

* The IC-V3500 has four extra settings at 0x0D and no display colour, so from
  there on every setting is three or four bytes further along. That driver
  would write IC-V3500 settings in the wrong places.
* CS-V3500 stores frequencies in units of 5 or 6.25 kHz, chosen by a flag in
  each channel, never in units of the channel's tuning step.
"""

import logging
import re
import struct
import time

from chirp import chirp_common, directory, errors
from chirp.drivers import ic2300, icf
from chirp.settings import (
    RadioSetting, RadioSettingGroup, RadioSettings,
    RadioSettingValueBoolean, RadioSettingValueInteger,
    RadioSettingValueList, RadioSettingValueString)


LOG = logging.getLogger(__name__)

MODEL_ID = "\x32\x51\x00\x01"
MODEL_TEXT = b"32510001"
MEM_SIZE = 0x18A0
BLOCK_SIZE = 32
END_FRAME = "Icom Inc.C5"  # C5 = number of 32-byte blocks sent
RESULT_TIMEOUT = 15.0

CHANNELS = 200
SPECIALS = ["1A", "1B", "2A", "2B", "3A", "3B", "Call"]
CALL = CHANNELS + SPECIALS.index("Call")
RECORD_SIZE = 16
NAME_LENGTH = 6
FLAGS = 0x1340
BANK_NAMES = 0x1480
COMMENT = 0x14D0
NAME_SHOWN = 0x14E0
VFO = 0x1520
DTMF = 0x1560
DTMF_LENGTH = 24
SETTINGS = 0x1660
# F-1 and F-2 hold their own copies of the settings. CS-V3500 keeps the DTMF
# speed and the selected DTMF memory equal in all three.
SETTINGS_COPIES = (SETTINGS, 0x1740, 0x17C0)
MAP_REVISION = 0x1880
MODEL_FIELD = 0x1888

FLAG_EMPTY = 0x20
FLAG_SKIP = 0x10
NO_BANK = 0x0A
# The default record of CS-V3500: no name, 88.5 Hz tones, 5 kHz, high power.
NEW_RECORD = bytes.fromhex("0000 0000 202020202020 0808 00 00 00 00")
NEW_FLAGS = NO_BANK
EMPTY_FLAGS = FLAG_EMPTY | FLAG_SKIP | NO_BANK

STEPS = [5.0, 6.25, 10.0, 12.5, 15.0, 20.0, 25.0, 30.0, 50.0]
MODES = ["FM", "NFM"]
DUPLEX = ["", "-", "+"]
POLARITY = ["NN", "NR", "RN", "RR"]
CROSS_TX_DTCS = "DTCS->"
TONE_MODES = [("", None), ("Tone", None), ("TSQL", None),
              ("Cross", CROSS_TX_DTCS), ("DTCS", None),
              ("TSQL-R", None), ("DTCS-R", None)]
POWER_LEVELS = [chirp_common.PowerLevel("High", watts=65),
                chirp_common.PowerLevel("Low", watts=5),
                chirp_common.PowerLevel("Mid-L", watts=10),
                chirp_common.PowerLevel("Mid-H", watts=25)]
RX_RANGE = (136000000, 174000000)
MAX_OFFSET = 20000000
CHARSET = ("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 "
           "!\"#$%&'()*+,-./:;<=>?@[\\]^")
DTMF_DIGITS = "0123456789ABCD*#"

_MIC_KEYS = [(1, "LOW/DUP"), (2, "TONE/T-SCAN"), (3, "M.CALL/PRIO"),
             (4, "V.MHz/SCAN"), (5, "BANK/OPT"), (6, "S.MW/MW"),
             (7, "SET/LOCK"), (8, "MONI/ANM")]
MIC_UP = [(9, "MIC-UP")] + _MIC_KEYS
MIC_DOWN = [(10, "MIC-DN")] + _MIC_KEYS
EMERGENCY_CHANNELS = (["VFO"] + ["%d" % n for n in range(CHANNELS)] +
                      SPECIALS)


def _options(*names):
    return list(enumerate(names))


_ON_OFF = "bool"
# (group, offset, key, label, options). Options: (stored value, label) pairs.
SETTING_FIELDS = [
    ("display", 0x11, "dimmer", "Backlight brightness",
     _options("1 (dark)", "2", "3", "4 (bright)")),
    ("display", 0x12, "auto_dimmer", "Auto dimmer",
     _options("Off", "Backlight off", "Level 1", "Level 2", "Level 3")),
    ("display", 0x13, "contrast", "LCD contrast", _options("1", "2", "3", "4")),
    ("display", 0x08, "memory_display", "Memory display",
     _options("Frequency", "Channel number", "Name")),
    ("display", 0x0B, "voltage", "Show voltage at power on", _ON_OFF),
    ("display", 0x00, "beep", "Key beep", _ON_OFF),
    ("basic", 0x01, "tot", "Time-out timer",
     _options("Off", *["%d min" % n for n in range(1, 31)])),
    ("basic", 0x03, "auto_power_off", "Auto power off",
     _options("Off", "30 min", "1 hour", "2 hours")),
    ("basic", 0x15, "mic_gain", "Microphone gain", _options("Low", "High")),
    ("basic", 0x04, "lockout", "Busy lockout",
     _options("Off", "Repeater", "Busy")),
    ("basic", 0x02, "auto_repeater", "Auto repeater (USA version)",
     _options("Off", "Duplex", "Duplex and tone")),
    ("basic", 0x05, "squelch_delay", "Squelch delay",
     _options("Short", "Long")),
    ("basic", 0x06, "squelch_type", "Squelch / attenuator",
     _options("Off", "S-meter squelch", "Attenuator")),
    ("basic", 0x0A, "tone_burst", "Tone burst", _ON_OFF),
    ("basic", 0x17, "wx_alert", "Weather alert (USA version)", _ON_OFF),
    ("keys", 0x27, "mic_up", "Microphone UP key", MIC_UP),
    ("keys", 0x28, "mic_down", "Microphone DN key", MIC_DOWN),
    ("keys", 0x0C, "bank_key", "BANK/OPT key",
     _options("Bank / option", "Emergency", "Temporary volume / option")),
    ("keys", 0x0D, "emergency_channel", "Emergency channel",
     _options(*EMERGENCY_CHANNELS)),
    ("keys", 0x0E, "emergency_volume", "Emergency alert volume",
     _options("Mute", "Maximum")),
    ("keys", 0x0F, "temporary_volume", "Temporary volume",
     _options("0 (mute)", *["%d" % n for n in range(1, 33)])),
    ("scan", 0x25, "scan_edge", "Scan range",
     _options("All", "P1", "P2", "P3")),
    ("scan", 0x14, "scan_pause", "Pause timer",
     _options(*["%d s" % n for n in range(2, 21, 2)], "Hold")),
    ("scan", 0x16, "scan_resume", "Resume timer",
     _options(*["%d s" % n for n in range(6)], "Hold")),
    ("scan", 0x18, "bank_link", "Bank link scan", _ON_OFF),
] + [("scan", 0x19 + n, "link_%s" % "abcdefghij"[n],
      "Scan bank %s" % "ABCDEFGHIJ"[n], _ON_OFF) for n in range(10)] + [
    ("dtmf", 0x07, "dtmf_speed", "DTMF speed",
     _options("100 ms", "200 ms", "300 ms", "500 ms")),
    ("dtmf", 0x26, "dtmf_channel", "Selected DTMF memory",
     _options(*["d%X" % n for n in range(16)])),
]
_MIRRORED = (0x07, 0x26)
_BY_KEY = {field[2]: field for field in SETTING_FIELDS}
_UP_VALUES = {value for value, _label in MIC_UP}
_DOWN_VALUES = {value for value, _label in MIC_DOWN}


def settings_layout(image):
    """Return "IC-V3500", "IC-2300H" or None from the settings block.

    Both radios report the same model number. The microphone key codes are
    never zero, and sit three bytes apart in the two layouts.
    """
    block = bytes(image[SETTINGS:SETTINGS + 0x30])
    if len(block) < 0x30:
        return None
    if (block[0x27] in _UP_VALUES and block[0x28] in _DOWN_VALUES and
            block[0x25] <= 3):
        return "IC-V3500"
    if block[0x24] in _UP_VALUES and block[0x25] in _DOWN_VALUES:
        return "IC-2300H"
    return None


def _file_image(filedata, filename):
    """The radio image inside a raw .img or an Icom .icf file, or None."""
    if len(filedata) == MEM_SIZE:
        return filedata
    if filename.lower().endswith(".icf") and filedata[:4] == b"3251":
        data = b""
        for line in filedata.decode("ascii", "ignore").splitlines()[1:]:
            if line.strip() and not line.startswith("#"):
                data += icf.convert_data_line(line)
        if len(data) == MEM_SIZE:
            return data
    return None


def _units(hertz, sixes):
    unit = 6250 if sixes else 5000
    if hertz % unit:
        raise errors.InvalidValueError(
            "%.5f MHz is not a multiple of %s kHz" %
            (hertz / 1e6, unit / 1000))
    return hertz // unit


def frequency_units(freq, offset):
    """Return the 6.25 kHz flags for frequency and offset, as CS-V3500 does."""
    five = [value % 5000 == 0 for value in (freq, offset)]
    six = [value % 6250 == 0 for value in (freq, offset)]
    if not all(five) and all(six):
        return True, True
    return not five[0], not five[1]


class ICV3500Bank(icf.IcomNamedBank):
    """One of the banks A to J."""

    def get_name(self):
        return self._model._radio.get_bank_name(self.index)

    def set_name(self, name):
        self._model._radio.set_bank_name(self.index, name)


@directory.register
class ICV3500Radio(icf.IcomCloneModeRadio):
    """Icom IC-V3500"""

    VENDOR = "Icom"
    MODEL = "IC-V3500"

    _model = MODEL_ID
    _memsize = MEM_SIZE
    _endframe = END_FRAME
    _ranges = [(0x0000, MEM_SIZE, BLOCK_SIZE)]
    _can_hispeed = False
    _num_banks = 10
    _bank_class = ICV3500Bank

    @classmethod
    def get_prompts(cls):
        rp = chirp_common.RadioPrompts()
        rp.experimental = (
            "IC-V3500 support is new and has not been tested on a radio yet.\n"
            "\n"
            "Read the radio first and save a copy before changing anything.\n"
            "The IC-V3500 and IC-2300H report the same model number, so check "
            "the label: never write an IC-V3500 file to an IC-2300H.")
        rp.pre_download = (
            "1. Turn the radio off.\n"
            "2. Connect the programming cable to the SP jack.\n"
            "3. Turn the radio on.\n"
            "4. Click OK to read the radio.\n")
        rp.pre_upload = (
            "1. Turn the radio off.\n"
            "2. Connect the programming cable to the SP jack.\n"
            "3. Turn the radio on.\n"
            "4. Click OK to write the radio.\n"
            "Do not turn the radio off or unplug the cable while writing.\n")
        return rp

    @classmethod
    def match_model(cls, filedata, filename):
        image = _file_image(filedata, filename)
        return image is not None and settings_layout(image) == "IC-V3500"

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.memory_bounds = (0, CHANNELS - 1)
        rf.valid_special_chans = list(SPECIALS)
        rf.valid_bands = [RX_RANGE]
        rf.valid_modes = list(MODES)
        rf.valid_duplexes = ["", "-", "+", "off"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "TSQL-R", "DTCS-R",
                           "Cross"]
        rf.valid_cross_modes = [CROSS_TX_DTCS]
        rf.valid_dtcs_pols = list(POLARITY)
        rf.valid_tuning_steps = list(STEPS)
        rf.valid_power_levels = list(POWER_LEVELS)
        rf.valid_skips = ["", "S"]
        rf.valid_characters = CHARSET
        rf.valid_name_length = NAME_LENGTH
        rf.has_ctone = True
        rf.has_cross = True
        rf.has_rx_dtcs = False
        rf.has_bank = True
        rf.has_bank_names = True
        rf.has_settings = True
        return rf

    # Serial

    def sync_in(self):
        super().sync_in()
        image = self._mmap.get_packed()
        if len(image) != MEM_SIZE:
            raise errors.RadioError(
                "The radio sent %d bytes instead of %d. Try reading again."
                % (len(image), MEM_SIZE))
        self._check_layout(image)

    @staticmethod
    def _check_layout(image):
        if settings_layout(image) == "IC-2300H":
            raise errors.RadioError(
                "This is an IC-2300H. Please choose Icom IC-2300H instead.")

    def sync_out(self):
        image = self._mmap.get_packed()
        if len(image) != MEM_SIZE or image[MODEL_FIELD:MODEL_FIELD + 8] != \
                MODEL_TEXT or image[MAP_REVISION] > 1:
            raise errors.RadioError(
                "This file is not an IC-V3500 image. Nothing was written.")
        self._check_layout(image)
        self.pipe.baudrate = self.BAUD_RATE
        try:
            self._write_image()
        except errors.RadioError:
            raise
        except Exception as e:
            LOG.exception("IC-V3500 write failed")
            raise errors.RadioError(
                "Failed to communicate with the radio: %s" % e)

    def _write_image(self):
        stream = icf.RadioStream(self.pipe)
        identity = icf.get_model_data(self, stream=stream)
        if identity[:4] != self.get_model():
            raise errors.RadioError(
                "The connected radio is not an IC-V3500. Nothing was written.")
        if len(identity) > 5 and identity[5] > 1:
            raise errors.RadioError(
                "This radio uses a newer memory map (revision %d). "
                "Nothing was written." % identity[5])
        icf.send_clone_frame(self, icf.CMD_CLONE_IN, self.get_model(),
                             raw=True)
        for start, stop, size in self._ranges:
            icf.send_mem_chunk(self, stream, start, stop, size)
        icf.send_clone_frame(self, icf.CMD_CLONE_END, self.get_endframe(),
                             raw=True)
        # CS-V3500 only accepts an OK frame whose first byte is zero.
        deadline = time.monotonic() + RESULT_TIMEOUT
        while time.monotonic() < deadline:
            for frame in stream.get_frames():
                if frame.cmd == icf.CMD_CLONE_OK and frame.payload[:1] == \
                        b"\x00":
                    return
                raise errors.RadioError(
                    "The radio rejected the data. Turn it off and on, then "
                    "read it before writing again.")
        raise errors.RadioError(
            "The radio did not confirm the write. Turn it off and on, then "
            "read it before writing again.")

    # Image

    def process_mmap(self):
        pass

    def _get(self, start, length):
        return bytes(self._mmap[start:start + length])

    def _byte(self, offset):
        return self._get(offset, 1)[0]

    def _put(self, offset, value):
        self._mmap[offset] = bytes([value]) if isinstance(value, int) \
            else bytes(value)

    @staticmethod
    def _index(number):
        if isinstance(number, str):
            return CHANNELS + SPECIALS.index(number)
        if not 0 <= number <= CALL:
            raise errors.InvalidMemoryLocation("No channel %s" % number)
        return number

    def _text(self, offset, length):
        text = self._get(offset, length).decode("latin-1")
        return "".join(c if c in CHARSET else " " for c in text).rstrip()

    @staticmethod
    def _pack_text(text, length):
        text = text.upper()
        return "".join(c if c in CHARSET else " " for c in text)[
            :length].ljust(length).encode("ascii")

    # Banks

    def _get_bank(self, loc):
        if loc >= CALL:
            return None
        bank = self._byte(FLAGS + loc) & 0x0F
        return bank if bank < self._num_banks else None

    def _set_bank(self, loc, bank):
        if loc >= CALL:
            raise errors.RadioError("The call channel cannot be in a bank")
        flags = self._byte(FLAGS + loc) & 0xF0
        self._put(FLAGS + loc, flags | (NO_BANK if bank is None else bank))

    def get_bank_name(self, index):
        return self._text(BANK_NAMES + index * 8, NAME_LENGTH)

    def set_bank_name(self, index, name):
        self._put(BANK_NAMES + index * 8, self._pack_text(name, NAME_LENGTH))

    # Channels

    def get_raw_memory(self, number):
        index = self._index(number)
        flags = "" if index == CALL else " %02x" % self._byte(FLAGS + index)
        return self._get(index * RECORD_SIZE, RECORD_SIZE).hex(" ") + flags

    def _is_empty(self, index):
        return index != CALL and bool(self._byte(FLAGS + index) & FLAG_EMPTY)

    def get_memory(self, number):
        index = self._index(number)
        mem = chirp_common.Memory()
        mem.number = index
        if index >= CHANNELS:
            mem.extd_number = SPECIALS[index - CHANNELS]
        if index == CALL:
            mem.immutable = ["skip"]
        if self._is_empty(index):
            mem.empty = True
            return mem

        raw = self._get(index * RECORD_SIZE, RECORD_SIZE)
        freq, offset = struct.unpack("<HH", raw[:4])
        mem.freq = freq * (6250 if raw[14] & 0x80 else 5000)
        mem.offset = offset * (6250 if raw[14] & 0x40 else 5000)
        mem.name = self._text(index * RECORD_SIZE + 4, NAME_LENGTH)
        if raw[10] < len(chirp_common.TONES):
            mem.rtone = chirp_common.TONES[raw[10]]
        if raw[11] < len(chirp_common.TONES):
            mem.ctone = chirp_common.TONES[raw[11]]
        if raw[12] < len(chirp_common.DTCS_CODES):
            mem.dtcs = chirp_common.DTCS_CODES[raw[12]]
        if raw[13] >> 4 < len(STEPS):
            mem.tuning_step = STEPS[raw[13] >> 4]
        if raw[13] & 0x0F < len(TONE_MODES):
            tmode, cross = TONE_MODES[raw[13] & 0x0F]
            mem.tmode = tmode
            if cross:
                mem.cross_mode = cross
        mem.mode = "NFM" if (raw[14] >> 4) & 3 == 1 else "FM"
        mem.power = POWER_LEVELS[(raw[14] >> 2) & 3]
        mem.dtcs_polarity = POLARITY[raw[15] >> 6]
        if raw[15] & 0x02:
            mem.duplex = "off"
        elif (raw[15] >> 4) & 3 < len(DUPLEX):
            mem.duplex = DUPLEX[(raw[15] >> 4) & 3]
        if index != CALL:
            mem.skip = "S" if self._byte(FLAGS + index) & FLAG_SKIP else ""

        shown = self._byte(NAME_SHOWN + index // 8) >> (index % 8) & 1
        mem.extra = RadioSettingGroup("extra", "Extra")
        for key, label, value in (
                ("show_name", "Show name instead of frequency", shown),
                ("reverse", "Reverse duplex", raw[15] & 0x04),
                ("dtmf", "Send DTMF memory", raw[15] & 0x08)):
            mem.extra.append(RadioSetting(
                key, label, RadioSettingValueBoolean(bool(value))))
        return mem

    def validate_memory(self, mem):
        msgs = super().validate_memory(mem)
        if mem.empty:
            return msgs
        if mem.freq % 5000 and mem.freq % 6250:
            msgs.append(chirp_common.ValidationError(
                "The frequency must be a multiple of 5 or 6.25 kHz"))
        if mem.duplex in ("-", "+"):
            if mem.offset % 5000 and mem.offset % 6250:
                msgs.append(chirp_common.ValidationError(
                    "The offset must be a multiple of 5 or 6.25 kHz"))
            if mem.offset > MAX_OFFSET:
                msgs.append(chirp_common.ValidationError(
                    "The offset cannot be more than 20 MHz"))
        return msgs

    def set_memory(self, mem):
        index = self._index(mem.extd_number or mem.number)
        start = index * RECORD_SIZE
        shown_at = NAME_SHOWN + index // 8
        shown_bit = 1 << (index % 8)
        if mem.empty:
            if index == CALL:
                raise errors.RadioError("The call channel cannot be deleted")
            self._put(start, b"\xFF" * RECORD_SIZE)
            keep = self._byte(FLAGS + index) & 0x80
            self._put(FLAGS + index, keep | EMPTY_FLAGS)
            self._put(shown_at, self._byte(shown_at) & ~shown_bit)
            return

        if self._is_empty(index):
            old = chirp_common.Memory()
            old.empty = True
            raw = bytearray(NEW_RECORD)
            flags = self._byte(FLAGS + index) & 0x80 | NEW_FLAGS
        else:
            old = self.get_memory(index)
            raw = bytearray(self._get(start, RECORD_SIZE))
            flags = None if index == CALL else self._byte(FLAGS + index)

        def changed(*names):
            """Unknown stored codes survive unless the field was edited."""
            return old.empty or any(
                getattr(old, name) != getattr(mem, name) for name in names)

        stored_offset = struct.unpack("<H", raw[2:4])[0] * (
            6250 if raw[14] & 0x40 else 5000)
        offset = mem.offset if mem.duplex in ("-", "+") else stored_offset
        if mem.freq != old.freq or offset != stored_offset or old.empty:
            six_freq, six_offset = frequency_units(mem.freq, offset)
            raw[0:4] = struct.pack("<HH", _units(mem.freq, six_freq),
                                   _units(offset, six_offset))
            raw[14] = raw[14] & 0x3F | six_freq << 7 | six_offset << 6
        if changed("name"):
            raw[4:10] = self._pack_text(mem.name, NAME_LENGTH)
        if changed("rtone"):
            raw[10] = chirp_common.TONES.index(mem.rtone)
        if changed("ctone"):
            raw[11] = chirp_common.TONES.index(mem.ctone)
        if changed("dtcs"):
            raw[12] = chirp_common.DTCS_CODES.index(mem.dtcs)
        if changed("tuning_step"):
            step = STEPS.index(mem.tuning_step) \
                if mem.tuning_step in STEPS else 0
            raw[13] = raw[13] & 0x0F | step << 4
        if changed("tmode") or (mem.tmode == "Cross" and
                                changed("cross_mode")):
            cross = mem.cross_mode if mem.tmode == "Cross" else None
            if (mem.tmode, cross) not in TONE_MODES:
                raise errors.InvalidValueError(
                    "The IC-V3500 does not support cross mode %s" % cross)
            raw[13] = raw[13] & 0xF0 | TONE_MODES.index((mem.tmode, cross))
        if changed("mode"):
            raw[14] = raw[14] & 0xCF | MODES.index(mem.mode) << 4
        if changed("power"):
            power = mem.power or POWER_LEVELS[0]
            nearest = min(range(4),
                          key=lambda n: abs(int(POWER_LEVELS[n]) - int(power)))
            raw[14] = raw[14] & 0xF3 | nearest << 2
        if changed("dtcs_polarity"):
            raw[15] = raw[15] & 0x3F | POLARITY.index(mem.dtcs_polarity) << 6
        if changed("duplex"):
            if mem.duplex == "off":
                raw[15] |= 0x02
            else:
                raw[15] = raw[15] & 0xCD | DUPLEX.index(mem.duplex) << 4

        shown = bool(self._byte(shown_at) & shown_bit) and not old.empty
        if old.empty or (mem.name and not old.name):
            shown = bool(mem.name)
        for setting in mem.extra or []:
            key, value = setting.get_name(), bool(setting.value)
            if key == "reverse":
                raw[15] = raw[15] & ~0x04 | value << 2
            elif key == "dtmf":
                raw[15] = raw[15] & ~0x08 | value << 3
            elif key == "show_name" and not old.empty and \
                    value != bool(old.extra["show_name"].value):
                shown = value

        self._put(start, raw)
        self._put(shown_at, self._byte(shown_at) & ~shown_bit |
                  (shown_bit if shown else 0))
        if flags is not None:
            flags = flags & ~(FLAG_EMPTY | FLAG_SKIP)
            self._put(FLAGS + index,
                      flags | (FLAG_SKIP if mem.skip == "S" else 0))

    # Settings

    def _dtmf_code(self, index):
        start = DTMF + index * 16
        length = min(self._byte(start + 15), DTMF_LENGTH)
        digits = self._get(start, 12).hex()[:length]
        return "".join(DTMF_DIGITS[int(digit, 16)] for digit in digits)

    def _set_dtmf_code(self, index, code):
        code = re.sub(r"\s", "", code.upper())
        if len(code) > DTMF_LENGTH or any(c not in DTMF_DIGITS for c in code):
            raise errors.InvalidValueError(
                "A DTMF code is up to 24 of 0-9, A-D, * and #")
        digits = "".join("%X" % DTMF_DIGITS.index(c) for c in code)
        self._put(DTMF + index * 16,
                  bytes.fromhex(digits.ljust(DTMF_LENGTH, "0")))
        self._put(DTMF + index * 16 + 15, len(code))

    def get_settings(self):
        groups = {
            "basic": RadioSettingGroup("basic", "Basic"),
            "display": RadioSettingGroup("display", "Display and beep"),
            "keys": RadioSettingGroup("keys", "Keys and emergency"),
            "scan": RadioSettingGroup("scan", "Scan and bank link"),
            "dtmf": RadioSettingGroup("dtmf", "DTMF"),
            "names": RadioSettingGroup("names", "Bank names and comment"),
        }
        if settings_layout(self._mmap.get_packed()) != "IC-V3500":
            LOG.warning("IC-V3500 settings block not recognised; hidden")
            return RadioSettings()
        for group, offset, key, label, options in SETTING_FIELDS:
            current = self._byte(SETTINGS + offset)
            if options == _ON_OFF:
                if current > 1:
                    continue
                value = RadioSettingValueBoolean(bool(current))
            else:
                labels = dict(options)
                if current not in labels:
                    LOG.warning("IC-V3500 %s has unknown value %d; hidden",
                                key, current)
                    continue
                value = RadioSettingValueList(
                    [name for _value, name in options],
                    current_index=list(labels).index(current))
            groups[group].append(RadioSetting(key, label, value))
        weather = self._byte(VFO + 0x18)
        if weather <= 9:
            groups["basic"].append(RadioSetting(
                "wx_channel", "Weather channel (USA version)",
                RadioSettingValueInteger(1, 10, weather + 1)))
        for index in range(16):
            groups["dtmf"].append(RadioSetting(
                "dtmf_%d" % index, "DTMF memory d%X" % index,
                RadioSettingValueString(0, DTMF_LENGTH,
                                        self._dtmf_code(index), False,
                                        DTMF_DIGITS)))
        for index in range(10):
            groups["names"].append(RadioSetting(
                "bank_%d" % index, "Bank %s name" % "ABCDEFGHIJ"[index],
                RadioSettingValueString(0, NAME_LENGTH,
                                        self.get_bank_name(index), False,
                                        CHARSET)))
        groups["names"].append(RadioSetting(
            "comment", "Radio comment",
            RadioSettingValueString(0, 16, self._text(COMMENT, 16), False,
                                    CHARSET)))
        return RadioSettings(*groups.values())

    def set_settings(self, settings):
        for element in settings:
            if not isinstance(element, RadioSetting):
                self.set_settings(element)
                continue
            if not element.changed():
                continue
            key, value = element.get_name(), element.value
            if key == "wx_channel":
                self._put(VFO + 0x18, int(value) - 1)
            elif key == "comment":
                self._put(COMMENT, self._pack_text(str(value), 16))
            elif key in _BY_KEY:
                self._set_field(key, value)
            elif key.startswith("bank_"):
                self.set_bank_name(int(key[5:]), str(value))
            elif key.startswith("dtmf_"):
                self._set_dtmf_code(int(key[5:]), str(value))

    def _set_field(self, key, value):
        _group, offset, _key, _label, options = _BY_KEY[key]
        if options == _ON_OFF:
            raw = int(bool(value))
        else:
            raw = {name: stored for stored, name in options}[str(value)]
        bases = SETTINGS_COPIES if offset in _MIRRORED else (SETTINGS,)
        for base in bases:
            self._put(base + offset, raw)


# The IC-2300H reports the same model number. Keep CHIRP's driver for it away
# from IC-V3500 files and radios: it would misplace every setting.
_ic2300_match_model = ic2300.IC2300Radio.match_model.__func__
_ic2300_sync_in = ic2300.IC2300Radio.sync_in


def _match_only_ic2300(cls, filedata, filename):
    image = _file_image(filedata, filename)
    if image is not None and settings_layout(image) == "IC-V3500":
        return False
    return _ic2300_match_model(cls, filedata, filename)


def _read_only_ic2300(self):
    _ic2300_sync_in(self)
    if settings_layout(self._mmap.get_packed()) == "IC-V3500":
        raise errors.RadioError(
            "This is an IC-V3500. Please choose Icom IC-V3500 instead.")


if not getattr(ic2300.IC2300Radio, "NEWCHIRP_V3500_GUARD", False):
    ic2300.IC2300Radio.match_model = classmethod(_match_only_ic2300)
    ic2300.IC2300Radio.sync_in = _read_only_ic2300
    ic2300.IC2300Radio.NEWCHIRP_V3500_GUARD = True
