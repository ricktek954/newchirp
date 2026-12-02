# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental, read-only Quansheng UV-K5 profile for IJV firmware VN3.x.

IJV is community firmware for the UV-K5. Its hello reply reports
"V-N3.60" (2026-12-01 owner reports, mailbox UIDs 1146 and 1187). The
layout comes from IJV's own CHIRP module shipped in firmware_IJV_V3.60.zip,
"IJV N3_60.py" (SHA-256 36181f9f7de643c1..., GPLv2+, based on the
sq5bpf UV-K5 driver; adapted by LZ1JDL and IK8JHL), variant IJV_VAR = 0:

- Transport: the stock UV-K5 hello and 0x051B reads, 0x80-byte blocks,
  MEM_SIZE 0x2000 (8 KB EEPROM, 24C64).
- Channels: 200 records of 32 bytes at 0x0500 (the stock firmware keeps
  16-byte records at 0x0000 and names at 0x0F50). Each record holds the
  10-character name, ten selective-call code nibbles, group/band, freq and
  offset (10 Hz units), codes and flag bytes. Calibration starts at 0x1E00.
- A record is empty when freq is 0 or 0xFFFFFFFF, or band is 0xF.

IJV's changelog: VN3.xx is for radios with the original 8 KB EEPROM. VS3.xx
(slow 24M02 EEPROM) and VX3.xx (EEPROM > 64 KB, 999 channels at 0x2000)
are other builds and are refused here.

The firmware binary itself is not analysed; its license forbids that, and
the module is the vendor's published description of the layout.

Read-only until a physical read and a controlled write/read-back have been
compared (ledger w-20261128-260c).
"""

import importlib
import struct
import sys

from chirp import bitwise, chirp_common, directory, errors, memmap
from chirp.drivers import uvk5
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettingValueString,
)

try:
    _UVK5 = sys.modules["newchirp.drivers.newchirp_uvk5"]
except KeyError:
    try:
        _UVK5 = importlib.import_module("newchirp.drivers.newchirp_uvk5")
    except ModuleNotFoundError:
        _UVK5 = importlib.import_module(".newchirp_uvk5", __package__)


FIRMWARE_PREFIX = "V-N3."
MEM_SIZE = 0x2000
MEM_BLOCK = 0x80
CHANNEL_START = 0x0500
CHANNEL_SIZE = 0x20
CHANNEL_COUNT = 200
EMPTY_BAND = 0x0F

MEM_FORMAT = """
#seekto 0x0500;
struct {
    char name[10];
    u8 code_sel0:4,
       code_sel1:4;
    u8 code_sel2:4,
       code_sel3:4;
    u8 code_sel4:4,
       code_sel5:4;
    u8 code_sel6:4,
       code_sel7:4;
    u8 code_sel8:4,
       code_sel9:4;
    u8 group:4,
       band:4;
    ul32 freq;
    ul32 offset;
    u8 rxcode;
    u8 txcode;
    u8 tx_codetype:4,
       rx_codetype:4;
    u8 txlock:1,
       writeprot:1,
       enablescan:1,
       modulation:3,
       shift:2;
    u8 busylock:1,
       txpower:2,
       bw:4,
       reverse:1;
    u8 libero:3,
       compander:2,
       agcmode:3;
    u8 squelch:4,
       step:4;
    u8 scrambler:1,
       ptt_id:4,
       digcode:3;
} channel[200];
"""

# IJV N3_60.py tables.
OFFSET_PLUS = 0b01
OFFSET_MINUS = 0b10
POWER_LEVELS = [
    chirp_common.PowerLevel("Low", watts=1.00),
    chirp_common.PowerLevel("Med", watts=2.50),
    chirp_common.PowerLevel("High", watts=5.00),
]
BANDWIDTHS = ["W 26k", "W 23k", "W 20k", "W 17k", "W 14k", "W 12k",
              "N 10k", "N 9k", "U 7k", "U 6k"]
# Bandwidth indexes the firmware labels narrow (N) or ultra-narrow (U).
NARROW_BANDWIDTH_FIRST = 6
MODULATIONS = ["FM", "AM", "USB", "CW", "WFM", "DIG"]
STEPS = [0.01, 0.05, 0.10, 0.50, 1.00, 2.50, 5.00, 6.25, 8.33, 9.00,
         10.00, 12.50, 20.00, 25.00, 50.00, 100.00]
COMPANDERS = ["Off", "TX", "RX", "RX/TX"]
PTT_IDS = ["Off", "Call ID", "Sel call", "Code begin", "Code end",
           "Code begin+end", "Roger single", "Roger 2 tones", "MDC 1200",
           "Apollo Quindar"]
DIGITAL_CODES = ["Off", "DTMF", "ZVEI1", "ZVEI2", "CCIR-1", "CCIR-1F",
                 "User"]
AGC_MODES = ["Auto", "Manual", "Fast", "Normal", "Slow"]
SQUELCHES = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "No RX"]
CTCSS_TONES = [
    67.0, 69.3, 71.9, 74.4, 77.0, 79.7, 82.5, 85.4,
    88.5, 91.5, 94.8, 97.4, 100.0, 103.5, 107.2, 110.9,
    114.8, 118.8, 123.0, 127.3, 131.8, 136.5, 141.3, 146.2,
    151.4, 156.7, 159.8, 162.2, 165.5, 167.9, 171.3, 173.8,
    177.3, 179.9, 183.5, 186.2, 189.9, 192.8, 196.6, 199.5,
    203.5, 206.5, 210.7, 218.1, 225.7, 229.1, 233.6, 241.8,
    250.3, 254.1,
]
DTCS_CODES = [
    23, 25, 26, 31, 32, 36, 43, 47, 51, 53, 54,
    65, 71, 72, 73, 74, 114, 115, 116, 122, 125, 131,
    132, 134, 143, 145, 152, 155, 156, 162, 165, 172, 174,
    205, 212, 223, 225, 226, 243, 244, 245, 246, 251, 252,
    255, 261, 263, 265, 266, 271, 274, 306, 311, 315, 325,
    331, 332, 343, 346, 351, 356, 364, 365, 371, 411, 412,
    413, 423, 431, 432, 445, 446, 452, 454, 455, 462, 464,
    465, 466, 503, 506, 516, 523, 526, 532, 546, 565, 606,
    612, 624, 627, 631, 632, 654, 662, 664, 703, 712, 723,
    731, 732, 734, 743, 754,
]
CODE_OFF, CODE_CTCSS, CODE_DCS, CODE_DCS_REVERSE = range(4)
# IJV BANDS 0-6 (MHz).
BANDS = [
    (13_000_000, 108_000_000),
    (108_000_000, 137_000_000),
    (137_000_000, 174_000_000),
    (174_000_000, 350_000_000),
    (350_000_000, 400_000_000),
    (400_000_000, 470_000_000),
    (470_000_000, 1_300_000_000),
]


def _require_firmware(firmware):
    reported = str(firmware or "")
    if reported.upper().startswith(FIRMWARE_PREFIX):
        return
    if reported.upper().startswith(("V-X3.", "V-S3.")):
        raise errors.RadioError(
            "The radio reports IJV firmware %r. This profile reads only the "
            "IJV VN3.x build for the original 8 KB memory; the VX3 and VS3 "
            "builds use a different memory chip and layout. Nothing was "
            "written to the radio." % reported
        )
    raise errors.RadioError(
        "This profile is only for IJV firmware VN3.x; the radio reports %r. "
        "Select the UV-K5 model that matches the installed firmware."
        % reported
    )


def _read_block(serport, offset, length):
    command = (
        b"\x1b\x05\x08\x00"
        + struct.pack("<HBB", offset, length, 0)
        + b"\x6a\x39\x57\x64"
    )
    uvk5._send_command(serport, command)
    reply = uvk5._receive_reply(serport)
    if len(reply) < 8 + length or reply[:2] != b"\x1c\x05":
        raise errors.RadioError(
            "Bad read reply from the radio at 0x%04x (%i bytes)"
            % (offset, len(reply))
        )
    returned = struct.unpack("<H", reply[4:6])[0]
    if returned != offset:
        raise errors.RadioError(
            "Read address mismatch: asked for 0x%04x, got 0x%04x"
            % (offset, returned)
        )
    return reply[8:8 + length]


def _download(radio):
    serport = radio.pipe
    serport.timeout = 0.5
    status = chirp_common.Status()
    status.cur = 0
    status.max = MEM_SIZE
    status.msg = "Reading IJV radio"
    if radio.status_fn:
        radio.status_fn(status)

    firmware = _UVK5._sayhello_with_retry(serport)
    _require_firmware(firmware)
    radio.FIRMWARE_VERSION = firmware
    metadata = dict(radio.metadata)
    metadata["uvk5_firmware"] = firmware
    radio.metadata = metadata

    image = bytearray()
    for address in range(0, MEM_SIZE, MEM_BLOCK):
        image.extend(_read_block(serport, address, MEM_BLOCK))
        status.cur = address + MEM_BLOCK
        if radio.status_fn:
            radio.status_fn(status)
    return memmap.MemoryMapBytes(bytes(image))


def _tone(code_type, code):
    """(mode, value, polarity) for one direction, as IJV's module reads it."""
    if code_type == CODE_CTCSS and code < len(CTCSS_TONES):
        return "Tone", CTCSS_TONES[code], "N"
    if code_type in (CODE_DCS, CODE_DCS_REVERSE) and code < len(DTCS_CODES):
        polarity = "R" if code_type == CODE_DCS_REVERSE else "N"
        return "DTCS", DTCS_CODES[code], polarity
    return "", None, "N"


class IJVModuleImageAlias(chirp_common.Alias):
    """Images saved by CHIRP with IJV's own module ("IJV N3_60.py").

    That module registers Quansheng UV-K5 with variant IJV_V3 and the same
    8 KB layout, so its images open here (read-only).
    """

    VENDOR = "Quansheng"
    MODEL = "UV-K5"
    VARIANT = "IJV_V3"


@directory.register
@directory.detected_by(uvk5.UVK5Radio)
class QuanshengUVK5IJVN3(uvk5.UVK5RadioBase):
    """Quansheng UV-K5 running IJV firmware VN3.x (read-only)."""

    VENDOR = "Quansheng"
    MODEL = "UV-K5 (IJV N3)"
    ALIASES = [IJVModuleImageAlias]
    BAUD_RATE = 38400
    FIRMWARE_VERSION = ""
    # Read-only until a physical write/read-back is validated; the app
    # explains this before a write starts.
    NEWCHIRP_WRITE_DISABLED = True

    @classmethod
    def k5_approve_firmware(cls, firmware):
        return str(firmware or "").upper().startswith(FIRMWARE_PREFIX)

    @classmethod
    def detect_from_serial(cls, pipe):
        _require_firmware(_UVK5._sayhello_with_retry(pipe))
        return cls

    @classmethod
    def match_model(cls, filedata, filename):
        return False

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "This read-only profile is for UV-K5 radios running IJV "
            "firmware VN3.x (the build for the original 8 KB memory). It "
            "reads 200 channels using the layout in IJV's own CHIRP module. "
            "Writing is disabled until a read and a write/read-back have "
            "been checked on a real radio."
        )
        prompts.pre_download = (
            "1. Turn the radio on normally (not in flash mode).\n"
            "2. Connect the programming cable firmly.\n"
            "3. Click OK to read the radio."
        )
        prompts.pre_upload = (
            "Writing to the UV-K5 IJV N3 profile is not enabled yet."
        )
        return prompts

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_bank = False
        rf.has_settings = False
        rf.has_comment = False
        rf.has_ctone = True
        rf.has_rx_dtcs = True
        rf.has_cross = True
        rf.valid_tones = list(CTCSS_TONES)
        rf.valid_dtcs_codes = list(DTCS_CODES)
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = [
            "Tone->Tone", "Tone->DTCS", "DTCS->Tone",
            "->Tone", "->DTCS", "DTCS->", "DTCS->DTCS",
        ]
        rf.valid_duplexes = ["", "-", "+", "off"]
        rf.valid_modes = ["FM", "NFM", "AM", "USB", "CW", "WFM", "DIG"]
        rf.valid_power_levels = list(POWER_LEVELS)
        rf.valid_tuning_steps = list(STEPS)
        rf.valid_name_length = 10
        rf.valid_characters = chirp_common.CHARSET_ASCII
        rf.valid_skips = ["", "S"]
        rf.memory_bounds = (1, CHANNEL_COUNT)
        rf.valid_bands = list(BANDS)
        return rf

    def sync_in(self):
        self._mmap = _download(self)
        self.process_mmap()

    def sync_out(self):
        raise errors.RadioError(
            "Writing to the UV-K5 IJV N3 profile is not enabled yet; "
            "nothing was sent to the radio."
        )

    def process_mmap(self):
        size = len(self._mmap.get_packed())
        if size != MEM_SIZE:
            raise errors.RadioError(
                "This image is %i bytes; an IJV VN3.x image is %i bytes."
                % (size, MEM_SIZE)
            )
        firmware = (self.metadata or {}).get("uvk5_firmware")
        # CHIRP's IJV module saves no firmware string; accept those images.
        if firmware:
            _require_firmware(firmware)
        self._memobj = bitwise.parse(MEM_FORMAT, self._mmap)

    def get_raw_memory(self, number):
        return repr(self._memobj.channel[number - 1])

    def get_memory(self, number):
        index = number - 1
        _mem = self._memobj.channel[index]
        mem = chirp_common.Memory()
        mem.number = number

        freq = int(_mem.freq)
        if int(_mem.band) == EMPTY_BAND or freq in (0, 0xFFFFFFFF):
            mem.empty = True
            return mem

        mem.freq = freq * 10
        raw_name = bytes(int(ch) for ch in _mem.name)
        mem.name = raw_name.split(b"\x00")[0].split(b"\xff")[0].decode(
            "ascii", "replace").rstrip()

        offset = int(_mem.offset)
        shift = int(_mem.shift)
        mem.offset = offset * 10
        if offset == 0 or shift not in (OFFSET_PLUS, OFFSET_MINUS):
            mem.duplex = ""
            mem.offset = 0
        elif shift == OFFSET_MINUS and offset == freq:
            # IJV's module: TX disabled is stored as an offset to 0 MHz.
            mem.duplex = "off"
            mem.offset = 0
        else:
            mem.duplex = "+" if shift == OFFSET_PLUS else "-"

        rx = _tone(int(_mem.rx_codetype), int(_mem.rxcode))
        tx = _tone(int(_mem.tx_codetype), int(_mem.txcode))
        chirp_common.split_tone_decode(mem, tx, rx)

        modulation = int(_mem.modulation)
        modulation_name = (MODULATIONS[modulation]
                           if modulation < len(MODULATIONS) else "FM")
        bandwidth = int(_mem.bw)
        if bandwidth >= len(BANDWIDTHS):
            bandwidth = 0
        if modulation_name == "FM" and bandwidth >= NARROW_BANDWIDTH_FIRST:
            mem.mode = "NFM"
        else:
            mem.mode = modulation_name

        step = int(_mem.step)
        mem.tuning_step = STEPS[step] if step < len(STEPS) else 12.5
        mem.skip = "S" if int(_mem.enablescan) else ""
        power = int(_mem.txpower)
        mem.power = POWER_LEVELS[power if power < len(POWER_LEVELS) else 0]

        codes = "".join(
            "%X" % int(getattr(_mem, "code_sel%i" % digit))
            for digit in range(10)
        )
        ptt_id = int(_mem.ptt_id)
        digital = int(_mem.digcode)
        agc = int(_mem.agcmode)
        squelch = int(_mem.squelch)
        extra = RadioSettingGroup("extra", "Extra")
        rows = [
            ("modulation", "Modulation", modulation_name),
            ("bandwidth", "Bandwidth", BANDWIDTHS[bandwidth]),
            # IJV's module names groups from 0x0300, but an owner's VN3.60
            # read holds no text there, so show the group number.
            ("group", "Group", str(int(_mem.group) + 1)),
            ("squelch", "Squelch",
             SQUELCHES[squelch] if squelch < len(SQUELCHES) else "1"),
            ("compander", "Compander", COMPANDERS[int(_mem.compander)]),
            ("agcmode", "AGC mode",
             AGC_MODES[agc] if agc < len(AGC_MODES) else AGC_MODES[0]),
            ("pttid", "PTT ID",
             PTT_IDS[ptt_id] if ptt_id < len(PTT_IDS) else PTT_IDS[0]),
            ("codesel", "PTT ID code", codes),
            ("digcode", "Digital code",
             DIGITAL_CODES[digital]
             if digital < len(DIGITAL_CODES) else DIGITAL_CODES[0]),
            ("scrambler", "Scrambler", "On" if _mem.scrambler else "Off"),
            ("busylock", "Busy lock", "On" if _mem.busylock else "Off"),
            ("reverse", "Reverse", "On" if _mem.reverse else "Off"),
            ("txlock", "TX lock", "On" if _mem.txlock else "Off"),
            ("writeprot", "Write protect",
             "On" if _mem.writeprot else "Off"),
        ]
        for key, label, value in rows:
            setting = RadioSetting(key, label, RadioSettingValueString(
                0, 32, value, autopad=False))
            setting.value.set_mutable(False)
            extra.append(setting)
        mem.extra = extra
        return mem

    def set_memory(self, memory):
        raise errors.RadioError(
            "The UV-K5 IJV N3 profile is read-only."
        )

    def get_settings(self):
        return []

    def set_settings(self, settings):
        raise errors.RadioError(
            "The UV-K5 IJV N3 profile is read-only."
        )
