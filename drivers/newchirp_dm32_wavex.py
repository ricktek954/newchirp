# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental channel programmer for Baofeng DM-32 radios on WaveX 1.7/1.8.

WaveX (wavexradio.com/dm32, GPL-3.0) replaces the DM-32's firmware. It does
not answer Baofeng's programming protocol; it has its own "PC link" on the
programming cable. Everything here comes from the WaveX 1.8 source
(github.com/uv32-wavex/wavex-dm32 at c245d15: src/port.c, src/chans.c,
src/chans.h, src/chmode.c, src/pcread.c) and its own web CPS. See
docs/DM32_WAVEX_PROTOCOL.md.

This is a memory programmer only. It sends six commands: I and N (identify),
L and h (read channels and their checksums), and H (write a channel sector).
It never touches firmware, settings, keys, IDs, contacts, talk group names,
repeaters, satellites or the zones Baofeng's firmware left behind.
"""

import logging
import re
import struct
import time
import zlib

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettingValueInteger,
    RadioSettingValueList,
    RadioSettingValueString,
    RadioSettings,
)

LOG = logging.getLogger(__name__)
_sleep = time.sleep

BAUD = 115200
# The channel store is the same in 1.7 and 1.8 (src/chans.h compared).
SUPPORTED_VERSIONS = ("1.7", "1.8")

# The channel area (src/chans.h). Sector 0 is the zone table and the receive
# lists, 1-2 the zone members, 3-42 the records. Sectors 43-45 are unused and
# 46-47 hold talk group names; NewChirp neither reads nor writes those.
SECTOR = 4096
PART = 1024
AREA_SECTORS = 48
SECTORS = 43
AREA_SIZE = SECTORS * SECTOR
MAGIC = b"WXC1"
ZONE_TABLE = 16
ZONE_ENTRY = 24
ZONES = 128
SECTOR0_TAIL = ZONE_TABLE + ZONES * ZONE_ENTRY     # 0xC10: receive lists
MEMBERS_AT = SECTOR
MEMBERS = 4096
RECS_AT = 3 * SECTOR
RECORD = 40
CHANNELS = 4000
RECS_END = RECS_AT + CHANNELS * RECORD             # inside sector 42
FREE = b"\xff" * RECORD
FREQ_MIN, FREQ_MAX = 16000000, 1300000000

IMG_MAGIC = b"WAVEXDM32\x00"
HDR = 32
IMAGE_SIZE = HDR + AREA_SIZE

NAME_LENGTH = 14
ZONE_NAME_LENGTH = 16
NAME_CHARS = "".join(chr(c) for c in range(0x20, 0x7F))
ORPHAN_ZONE = "My channels"

DCS_CODES = tuple(chirp_common.DTCS_CODES)
POWER_NAMES = ["Radio setting", "Low", "Mid", "High"]
# Baofeng's nominal watts; PowerLevel compares by watts, so each differs.
POWER_LEVELS = [chirp_common.PowerLevel(name, watts=watts) for name, watts
                in zip(POWER_NAMES, (0, 1, 2.5, 5))]

# Record byte 27
FM, DMR, NXDN, P25, NXDN96, DPMR, YSF, M17, DSTAR = range(9)
MODE_DIGITAL = {"DMR": DMR, "NXDN": NXDN, "P25": P25, "DN": YSF,
                "DV": DSTAR}
DIGITAL_MODE = {value: key for key, value in MODE_DIGITAL.items()}
# CHIRP has no name for these three: mode DIG and an extra field.
DIG_NAMES = ["M17", "dPMR", "NXDN 9600"]
DIG_VALUES = [M17, DPMR, NXDN96]
MODES = ["FM", "NFM", "AM", "USB", "DMR", "P25", "NXDN", "DN", "DV", "DIG"]

HAS_TALKGROUP = (DMR, P25, NXDN, NXDN96, DPMR)
RADIO_SETTING = "Radio setting"
SQUELCHES = [RADIO_SETTING] + [str(n) for n in range(10)]
RX_LISTS = ["None"] + [str(n) for n in range(1, 17)]
CALL_TYPES = ["Group", "Private"]
RANS = [RADIO_SETTING] + [str(n) for n in range(64)]
CANS = [RADIO_SETTING] + [str(n) for n in range(16)]
DGID_TX = [RADIO_SETTING] + ["%02i" % n for n in range(100)]
DGID_RX = ["Any"] + ["%02i" % n for n in range(1, 100)]


class NoAnswer(errors.RadioNoResponse):
    pass


# ---- link ------------------------------------------------------------------

def build_frame(cmd, payload=b""):
    """AB CD, command, length (LE), payload, sum of command..payload."""
    body = (cmd.encode("ascii") + struct.pack("<H", len(payload))
            + bytes(payload))
    return b"\xab\xcd" + body + bytes((sum(body) & 0xFF,))


def find_answer(data, cmd):
    """The first intact answer to cmd in data (our own echo, noise and late
    answers to other commands are passed over), or None."""
    want = ord(cmd) | 0x80
    at = data.find(b"\xab\xcd")
    while at >= 0:
        if len(data) >= at + 6 and data[at + 2] == want:
            length = data[at + 3] | data[at + 4] << 8
            end = at + 6 + length
            if length <= 1100 and len(data) >= end and (
                    sum(data[at + 2:end - 1]) & 0xFF) == data[end - 1]:
                return bytes(data[at + 5:end - 1])
        at = data.find(b"\xab\xcd", at + 1)
    return None


class PCLink(object):
    """WaveX's PC link (src/port.c pc_frame; the web CPS's class Radio)."""

    def __init__(self, pipe):
        self.pipe = pipe
        self.version = ""

    def command(self, cmd, payload=b"", timeout=1.5, tries=3, length=None):
        """Send a command until its answer comes, at most `tries` times.

        Everything sent here may be repeated: the reads change nothing and a
        sector part sent again puts the same bytes in the same place.
        """
        packet = build_frame(cmd, payload)
        for attempt in range(tries):
            self.pipe.reset_input_buffer()
            if len(packet) <= 64:
                self.pipe.write(packet)
            else:
                # In small pieces, as WaveX's own pages do: the radio can
                # lose bytes when 1 KB arrives at full speed.
                for at in range(0, len(packet), 16):
                    self.pipe.write(packet[at:at + 16])
                    _sleep(0.003)
            seen = bytearray()
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                chunk = self.pipe.read(
                    max(1, getattr(self.pipe, "in_waiting", 0) or 1))
                if not chunk:
                    continue
                seen += chunk
                answer = find_answer(seen, cmd)
                if answer is None:
                    continue
                if length is None or len(answer) == length:
                    if attempt:
                        # The first try's answer may still be on its way.
                        _sleep(0.15)
                    return answer
                if answer == b"\x00":
                    raise errors.RadioError(
                        "The radio refused the %s command." % cmd)
        raise NoAnswer("The radio stopped answering (%s)." % cmd)

    def open(self):
        self.pipe.timeout = 0.05
        try:
            who = self.command("I", length=40)
        except NoAnswer:
            raise errors.RadioNoResponse(
                "No answer from a WaveX radio. Switch the radio on normally "
                "(not in update mode), set Settings > Scan & more > Cable "
                "to PC link, push the plug all the way in and close other "
                "programs that use the cable. This profile is only for "
                "DM-32 radios running WaveX 1.7 or 1.8; for Baofeng's own "
                "firmware choose Baofeng DM-32UV instead. Nothing was "
                "changed.")
        name = who[:24].split(b"\x00")[0].decode("ascii", "replace")
        match = re.fullmatch(r"WAVEX DM-32 (\S+)", name)
        if not match:
            raise errors.RadioError(
                "The radio answered as %r, not as WaveX on a DM-32. Nothing "
                "was changed." % name)
        self.version = match.group(1)
        if self.version not in SUPPORTED_VERSIONS:
            raise errors.RadioError(
                "This radio runs WaveX %s. NewChirp's Baofeng DM-32UV "
                "(WaveX) profile supports WaveX %s, the versions whose "
                "channel layout it was built from. Nothing was changed." % (
                    self.version, " and ".join(SUPPORTED_VERSIONS)))
        holds = self.command("N", timeout=3.5)
        # o[12]: channel zones; o[13] bit 2: sector checksums
        if len(holds) < 14 or holds[12] != 1 or not holds[13] & 4:
            raise errors.RadioError(
                "This WaveX build cannot check its channel memory over the "
                "cable. Nothing was changed.")
        return self

    def checksums(self):
        answer = self.command("h", b"\x00", timeout=4,
                              length=2 + 4 * AREA_SECTORS)
        if answer[:2] != bytes((0, AREA_SECTORS)):
            raise errors.RadioError(
                "The radio's channel checksums came back damaged.")
        return struct.unpack("<%dI" % AREA_SECTORS, answer[2:])

    def read_sector(self, sector, crc=None):
        for _ in range(3):
            data = b"".join(
                self.command("L", struct.pack("<HB", sector, part),
                             timeout=3, length=PART) for part in range(4))
            if crc is None or zlib.crc32(data) == crc:
                return data
        raise errors.RadioError(
            "Channel sector %d did not read back the way the radio has it. "
            "Do not change channels on the radio while reading, then try "
            "again." % sector)

    def write_sector(self, sector, data):
        if not 0 <= sector < SECTORS or len(data) != SECTOR:
            raise errors.RadioError("Refusing to write sector %d" % sector)
        for part in range(4):
            answer = self.command(
                "H", struct.pack("<HB", sector, part)
                + data[part * PART:(part + 1) * PART], timeout=4, length=1)
            if answer != b"\x01":
                raise errors.RadioError(
                    "The radio could not save channel sector %d." % sector)


# ---- records ---------------------------------------------------------------

def _text(raw):
    out = ""
    for byte in raw:
        if byte in (0, 0xFF):
            break
        out += chr(byte) if 0x20 <= byte < 0x7F else "?"
    return out


def _put_text(value, length):
    value = value.rstrip()
    if any(char not in NAME_CHARS for char in value):
        raise errors.RadioError("Names use plain ASCII characters")
    return value[:length].encode("ascii").ljust(length, b"\x00")


def _usable(raw):
    """False for a free record or one without a receive frequency."""
    return FREQ_MIN <= struct.unpack_from("<I", raw, 14)[0] <= FREQ_MAX


def _tone_spec(value):
    """0 none; CTCSS in 0.1 Hz; DCS 0x8000 | code, 0x4000 inverted."""
    if value & 0x8000 and value != 0xFFFF:
        code = int("%o" % (value & 0x1FF))
        if code in DCS_CODES:
            return ("DTCS", code, "R" if value & 0x4000 else "N")
    elif 500 < value < 3000:
        return ("Tone", value / 10.0, None)
    return ("", None, None)


def _tone_value(spec):
    mode, value, polarity = spec
    if mode == "Tone":
        return int(round(value * 10))
    if mode == "DTCS":
        return (0x8000 | int(str(value), 8)
                | (0x4000 if polarity == "R" else 0))
    return 0


def _index(value, count):
    """A stored 1 + n with 0 as the radio's setting."""
    return value if value < count else 0


def _nac(value):
    return "%03X" % (value & 0xFFF) if value & 0xF000 == 0x8000 else ""


def decode_record(raw):
    """A 40-byte record as plain values, read the way chans.c does."""
    flags, digital = raw[26], raw[27]
    if flags == 0xFF:
        flags = 0x03
    if digital > DSTAR:
        digital = FM
    rx, tx, rxt, txt = struct.unpack_from("<IIHH", raw, 14)
    if not FREQ_MIN <= tx <= FREQ_MAX:
        tx = 0
    if digital == FM:
        am = flags >> 2 & 3
        mode = "AM" if am == 1 else "USB" if am == 2 else (
            "FM" if flags & 1 else "NFM")
    else:
        mode = DIGITAL_MODE.get(digital, "DIG")
    talkgroup = struct.unpack_from("<I", raw, 30)[0]
    # The mode's own settings count only when byte 28 bit 7 says so.
    own = digital != FM and raw[28] != 0xFF and raw[28] & 0x80
    a = raw[22:26] if own else bytes(4)
    b = raw[35:40] if own else bytes(5)
    my_id = int.from_bytes(b[:3], "little")
    if digital in (NXDN, NXDN96):
        my_id = int.from_bytes(b[:2], "little")
        my_id = my_id if my_id <= 65519 else 0
    return {
        "name": _text(raw[:14]),
        "rx": rx,
        "tx": tx,
        "digital": digital,
        "mode": mode,
        "rx_tone": _tone_spec(rxt) if digital == FM else ("", None, None),
        "tx_tone": _tone_spec(txt) if digital == FM else ("", None, None),
        "group": bool(flags & 2),
        "power": flags >> 4 & 3,
        "skip": bool(flags & 0x40),
        "squelch": _index(raw[29], 11),
        "color_code": raw[28] & 15,
        "timeslot": 2 if raw[28] & 0x10 else 1,
        "talkgroup": 0 if talkgroup == 0xFFFFFFFF else talkgroup,
        "rx_list": _index(raw[34], 17),
        "my_id": my_id if digital in HAS_TALKGROUP else 0,
        "nac_rx": _nac(a[0] | a[1] << 8) if digital == P25 else "",
        "nac_tx": _nac(a[2] | a[3] << 8) if digital == P25 else "",
        "ran_rx": _index(a[0], 65) if digital in (NXDN, NXDN96) else 0,
        "ran_tx": _index(a[1], 65) if digital in (NXDN, NXDN96) else 0,
        "dpmr_cc": _index(a[0], 65) if digital == DPMR else 0,
        "dgid_rx": _index(a[0], 100) if digital == YSF else 0,
        "can": _index(a[0] & 31, 17) if digital == M17 else 0,
    }


def patch_record(old, have, want):
    """_patch_record, never leaving byte 26 or 28 at FF: the radio reads that
    as an erased byte, not as all flags set."""
    raw = bytearray(_patch_record(old, have, want))
    if raw[26] == 0xFF:
        raw[26] = 0x73
    if raw[28] == 0xFF:
        raw[28] = 0x9F
    return bytes(raw)


def _patch_record(old, have, want):
    """`old` with only the values that differ between have and want changed.

    Whatever this profile does not show (reflectors, rooms, D-STAR routing,
    selective receive, spare bytes, values from a newer WaveX) stays."""
    raw = bytearray(old)
    changed = {key for key in want if want[key] != have.get(key)}

    if raw[26] == 0xFF:
        raw[26] = 0x03
    if raw[28] == 0xFF:
        raw[28] = 0
    if "digital" in changed:
        # Another mode: these bytes mean something else there.
        raw[22:26] = bytes(4)
        raw[35:40] = bytes(5)
        raw[28] &= 0x1F
        raw[27] = want["digital"]
        raw[30:34] = bytes(4)
        raw[34] = 0
        changed.update(key for key in want if key not in (
            "name", "rx", "tx", "squelch", "power", "skip"))
    digital = want["digital"]

    if "name" in changed:
        raw[0:14] = _put_text(want["name"], NAME_LENGTH)
    if "rx" in changed:
        struct.pack_into("<I", raw, 14, want["rx"])
    if "tx" in changed:
        struct.pack_into("<I", raw, 18, want["tx"])
    if "mode" in changed:
        raw[26] &= ~0x0C & 0xFF
        if want["mode"] == "AM":
            raw[26] |= 0x04
        elif want["mode"] == "USB":
            raw[26] |= 0x08
        elif want["mode"] == "NFM":
            raw[26] &= 0xFE
        elif want["mode"] == "FM":
            raw[26] |= 0x01
    if "power" in changed:
        raw[26] = raw[26] & 0xCF | want["power"] << 4
    if "skip" in changed:
        raw[26] = raw[26] & 0xBF | (0x40 if want["skip"] else 0)
    if "squelch" in changed:
        raw[29] = want["squelch"]
    if digital == FM:
        if "rx_tone" in changed:
            struct.pack_into("<H", raw, 22, _tone_value(want["rx_tone"]))
        if "tx_tone" in changed:
            struct.pack_into("<H", raw, 24, _tone_value(want["tx_tone"]))
        return bytes(raw)

    if digital in HAS_TALKGROUP:
        if "group" in changed:
            raw[26] = raw[26] & 0xFD | (2 if want["group"] else 0)
        if "rx_list" in changed:
            raw[34] = want["rx_list"]
    if digital in HAS_TALKGROUP + (YSF,) and "talkgroup" in changed:
        struct.pack_into("<I", raw, 30, want["talkgroup"])
    if digital == DMR:
        if "color_code" in changed:
            raw[28] = raw[28] & 0xF0 | want["color_code"]
        if "timeslot" in changed:
            raw[28] = raw[28] & 0xEF | (0x10 if want["timeslot"] == 2 else 0)

    own = {P25: ("nac_rx", "nac_tx", "my_id"), DMR: ("my_id",),
           NXDN: ("ran_rx", "ran_tx", "my_id"),
           NXDN96: ("ran_rx", "ran_tx", "my_id"),
           DPMR: ("dpmr_cc", "my_id"), YSF: ("dgid_rx",),
           M17: ("can",)}.get(digital, ())
    # Setting them only when one is really set keeps a 1.6 channel as it was.
    todo = [key for key in own if want[key] != have.get(key)
            or ("digital" in changed and want[key])]
    if todo:
        if not raw[28] & 0x80:
            raw[22:26] = bytes(4)
            raw[35:40] = bytes(5)
            raw[28] = raw[28] & 0x1F | 0x80
        for key in todo:
            value = want[key]
            if key in ("nac_rx", "nac_tx"):
                struct.pack_into("<H", raw, 22 if key == "nac_rx" else 24,
                                 0x8000 | int(value, 16) if value else 0)
            elif key == "my_id":
                raw[35:38] = value.to_bytes(3, "little")
            elif key == "can":
                raw[22] = raw[22] & 0x80 | value if value else 0
            else:
                raw[23 if key == "ran_tx" else 22] = value
    return bytes(raw)


BLANK = bytes(26) + b"\x03" + bytes(13)


# ---- zones -----------------------------------------------------------------

class WaveXDM32Zone(chirp_common.NamedBank):
    def get_name(self):
        zones = self._model._radio.zones
        if self.index >= len(zones):
            return "New zone"
        return _text(zones[self.index]["name"]) or "Zone"

    def set_name(self, name):
        zones = self._model._radio.zones
        if self.index < len(zones):
            zones[self.index]["name"] = _put_text(
                str(name), ZONE_NAME_LENGTH)
            self._model._radio.store_zones()


class WaveXDM32ZoneModel(chirp_common.MTOBankModel):
    """The radio's zones: a channel can be in several, in a kept order.

    One spare after the last zone creates a new zone when a channel is added
    to it; emptying the last zone removes it (as the DM-32UV profile does).
    """

    def __init__(self, radio):
        super().__init__(radio, "Zones")

    def _mapping(self, index):
        zone = WaveXDM32Zone(self, str(index + 1), "Zone %d" % (index + 1))
        zone.index = index
        return zone

    def get_num_mappings(self):
        return min(len(self._radio.zones) + 1, ZONES)

    def get_mappings(self):
        return [self._mapping(i) for i in range(self.get_num_mappings())]

    def add_memory_to_mapping(self, memory, mapping):
        zones = self._radio.zones
        if memory.number - 1 in (zones[mapping.index]["members"]
                                 if mapping.index < len(zones) else ()):
            return
        self._radio.check_member_space()
        while len(zones) <= mapping.index:
            zones.append(self._radio.new_zone("Zone %d" % (len(zones) + 1)))
        zones[mapping.index]["members"].append(memory.number - 1)
        self._radio.store_zones()

    def remove_memory_from_mapping(self, memory, mapping):
        zones = self._radio.zones
        members = (zones[mapping.index]["members"]
                   if mapping.index < len(zones) else [])
        if memory.number - 1 not in members:
            raise errors.RadioError("Channel %d is not in zone %s" % (
                memory.number, mapping.get_name()))
        members[:] = [rec for rec in members if rec != memory.number - 1]
        if not members and mapping.index == len(zones) - 1:
            zones.pop()
        self._radio.store_zones()

    def get_mapping_memories(self, mapping):
        zones = self._radio.zones
        if mapping.index >= len(zones):
            return []
        return [self._radio.get_memory(rec + 1)
                for rec in zones[mapping.index]["members"]]

    def get_memory_mappings(self, memory):
        return [self._mapping(i) for i, zone in enumerate(self._radio.zones)
                if memory.number - 1 in zone["members"]]


# ---- the radio -------------------------------------------------------------

@directory.register
class BaofengDM32WaveX(chirp_common.CloneModeRadio,
                       chirp_common.ExperimentalRadio):
    """Baofeng DM-32 running WaveX 1.7 or 1.8 firmware."""

    VENDOR = "Baofeng"
    MODEL = "DM-32UV"
    VARIANT = "WaveX"
    BAUD_RATE = BAUD
    NEEDS_COMPAT_SERIAL = False
    _memsize = IMAGE_SIZE

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "Experimental profile for DM-32 radios running WaveX 1.7 or 1.8 "
            "firmware (wavexradio.com/dm32). It was built from the WaveX "
            "source and has not yet been checked on a real radio. Read "
            "first and keep the saved image. Radios on Baofeng's own "
            "firmware need the Baofeng DM-32UV profile.")
        prompts.info = (
            "Reads and writes your own WaveX channels (up to 4000) and "
            "zones (up to 128). Zones left by Baofeng's firmware and "
            "WaveX's built-in zones are not shown. Settings, IDs, contacts, "
            "talk group names, repeaters and the firmware are left alone; "
            "use the WaveX CPS for those.")
        prompts.pre_download = (
            "Switch the radio on normally, set Settings > Scan & more > "
            "Cable to PC link, and plug in the programming cable. Do not "
            "change channels on the radio during the read.")
        prompts.pre_upload = (
            "Leave the radio alone and keep the cable still. NewChirp "
            "writes only the parts that differ, checks them against the "
            "radio, and writes the zone list last. If the upload stops half "
            "way the radio shows no zones of your own until you upload "
            "again. Channels that are in no zone are put in a zone named "
            "\"%s\", because WaveX only shows channels through zones."
            % ORPHAN_ZONE)
        return prompts

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_settings = True
        rf.has_bank = True
        rf.has_bank_names = True
        rf.has_name = True
        rf.has_ctone = True
        rf.has_cross = True
        rf.has_rx_dtcs = True
        rf.has_dtcs_polarity = True
        rf.has_offset = True
        rf.has_mode = True
        rf.has_tuning_step = False
        rf.has_nostep_tuning = True
        rf.has_comment = False
        rf.can_odd_split = True
        rf.valid_modes = list(MODES)
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = ["Tone->Tone", "Tone->DTCS", "DTCS->Tone",
                                "DTCS->DTCS", "->Tone", "->DTCS", "DTCS->"]
        rf.valid_duplexes = ["", "+", "-", "split", "off"]
        rf.valid_dtcs_codes = list(DCS_CODES)
        rf.valid_power_levels = list(POWER_LEVELS)
        rf.valid_skips = ["", "S"]
        rf.valid_characters = NAME_CHARS
        rf.valid_name_length = NAME_LENGTH
        rf.valid_bands = [(FREQ_MIN, FREQ_MAX)]
        rf.memory_bounds = (1, CHANNELS)
        return rf

    @classmethod
    def match_model(cls, filedata, filename):
        return (len(filedata) == IMAGE_SIZE
                and bytes(filedata[:len(IMG_MAGIC)]) == IMG_MAGIC)

    def get_mapping_models(self):
        return [WaveXDM32ZoneModel(self)]

    # ---- image ---------------------------------------------------------

    def _area(self, offset, length):
        return bytes(self._mmap.get(HDR + offset, length))

    def _put(self, offset, data):
        self._mmap.set(HDR + offset, bytes(data))

    def _record(self, rec):
        return self._area(RECS_AT + rec * RECORD, RECORD)

    @property
    def firmware_version(self):
        return _text(self._mmap.get(16, 16))

    def process_mmap(self):
        header = bytes(self._mmap.get(0, HDR))
        if len(self._mmap) != IMAGE_SIZE or not header.startswith(IMG_MAGIC):
            raise errors.RadioError(
                "This is not a Baofeng DM-32UV (WaveX) image.")
        if self.firmware_version not in SUPPORTED_VERSIONS:
            raise errors.RadioError(
                "This image was read from WaveX %s; this profile supports "
                "WaveX %s." % (self.firmware_version,
                               " and ".join(SUPPORTED_VERSIONS)))
        self.zones = self._load_zones()

    def _load_zones(self):
        head = self._area(0, SECTOR)
        zones = []
        if head[:4] != MAGIC:
            return zones
        for z in range(min(struct.unpack_from("<H", head, 4)[0], ZONES)):
            at = ZONE_TABLE + z * ZONE_ENTRY
            first, count = struct.unpack_from("<HH", head, at + 16)
            if first >= MEMBERS or first + count > MEMBERS:
                count = 0
            members = struct.unpack(
                "<%dH" % count, self._area(MEMBERS_AT + first * 2, count * 2))
            zones.append({
                "name": head[at:at + 16],
                "spare": head[at + 20:at + 24],
                "members": [rec for rec in members if rec < CHANNELS
                            and _usable(self._record(rec))],
            })
        return zones

    @staticmethod
    def new_zone(name):
        return {"name": _put_text(name, ZONE_NAME_LENGTH),
                "spare": bytes(4), "members": []}

    def check_member_space(self):
        if sum(len(zone["members"]) for zone in self.zones) >= MEMBERS:
            raise errors.RadioError(
                "WaveX has room for %d zone entries in all" % MEMBERS)

    def store_zones(self):
        """The zone table and member list; the receive lists stay."""
        head = self._area(0, ZONE_TABLE)
        reserved = head[8:16] if head[:4] == MAGIC else bytes(8)
        used = len({rec for zone in self.zones for rec in zone["members"]})
        table = bytearray(MAGIC + struct.pack("<HH", len(self.zones), used)
                          + reserved)
        members = []
        for zone in self.zones:
            table += zone["name"] + struct.pack(
                "<HH", len(members), len(zone["members"])) + zone["spare"]
            members += zone["members"]
        if len(members) > MEMBERS:
            raise errors.RadioError(
                "WaveX has room for %d zone entries in all" % MEMBERS)
        self._put(0, bytes(table).ljust(SECTOR0_TAIL, b"\xff"))
        self._put(MEMBERS_AT, struct.pack("<%dH" % len(members), *members)
                  .ljust(MEMBERS * 2, b"\xff"))

    # ---- channels ------------------------------------------------------

    def get_raw_memory(self, number):
        return repr(self._record(number - 1))

    def get_memory(self, number):
        raw = self._record(number - 1)
        mem = chirp_common.Memory()
        mem.number = number
        if not _usable(raw):
            mem.empty = True
            mem.extra = self._extras(decode_record(BLANK))
            return mem
        have = decode_record(raw)
        mem.name = have["name"]
        mem.mode = have["mode"]
        if have["tx"]:
            chirp_common.split_to_offset(mem, have["rx"], have["tx"])
        else:
            mem.freq = have["rx"]
            mem.duplex = "off"
        chirp_common.split_tone_decode(mem, have["tx_tone"], have["rx_tone"])
        mem.power = POWER_LEVELS[have["power"]]
        mem.skip = "S" if have["skip"] else ""
        mem.extra = self._extras(have)
        return mem

    @staticmethod
    def _extras(have):
        group = RadioSettingGroup("extra", "Extra")

        def choice(key, label, choices, index, doc=None):
            setting = RadioSetting(key, label, RadioSettingValueList(
                choices, current_index=index))
            if doc:
                setting.set_doc(doc)
            group.append(setting)

        def number(key, label, low, high, value, doc=None):
            setting = RadioSetting(key, label, RadioSettingValueInteger(
                low, high, min(max(value, low), high)))
            if doc:
                setting.set_doc(doc)
            group.append(setting)

        def nac(key, label, doc):
            setting = RadioSetting(key, label, RadioSettingValueString(
                0, 3, have[key], autopad=False,
                charset="0123456789ABCDEFabcdef "))
            setting.set_doc(doc)
            group.append(setting)

        digital = have["digital"]
        choice("dig_mode", "DIG mode", DIG_NAMES,
               DIG_VALUES.index(digital) if digital in DIG_VALUES else 0,
               "Which digital mode a channel with mode DIG uses")
        choice("squelch", "Squelch", SQUELCHES, have["squelch"])
        number("color_code", "DMR color code", 0, 15, have["color_code"]
               if digital == DMR else 1)
        choice("timeslot", "DMR timeslot", ["1", "2"], have["timeslot"] - 1)
        choice("call_type", "Call type", CALL_TYPES,
               0 if have["group"] else 1,
               "DMR, P25, NXDN and dPMR channels")
        number("talkgroup", "Talk group / ID", 0, 0xFFFFFF,
               have["talkgroup"] if digital in HAS_TALKGROUP else 0,
               "DMR, P25, NXDN and dPMR channels")
        choice("rx_list", "Receive list", RX_LISTS, have["rx_list"],
               "DMR, P25, NXDN and dPMR channels")
        number("my_id", "My ID (0 = radio setting)", 0, 0xFFFFFF,
               have["my_id"], "DMR, P25, NXDN and dPMR channels")
        nac("nac_rx", "P25 receive NAC", "Hex; empty = radio setting")
        nac("nac_tx", "P25 transmit NAC", "Hex; empty = the receive NAC")
        choice("ran_rx", "NXDN receive RAN", RANS, have["ran_rx"])
        choice("ran_tx", "NXDN transmit RAN", RANS, have["ran_tx"],
               "Radio setting = the receive RAN")
        choice("dpmr_cc", "dPMR color code", RANS, have["dpmr_cc"])
        dgid = have["talkgroup"] if digital == YSF else 0
        choice("dgid_tx", "YSF transmit DG-ID", DGID_TX,
               1 if dgid == 100 else dgid + 1 if 1 <= dgid < 100 else 0)
        choice("dgid_rx", "YSF receive DG-ID", DGID_RX, have["dgid_rx"])
        choice("can", "M17 CAN", CANS, have["can"])
        return group

    def _wanted(self, mem, have):
        """What the record should say for `mem`."""
        want = dict(have)
        if not FREQ_MIN <= mem.freq <= FREQ_MAX:
            raise errors.RadioError(
                "The receive frequency must be between 16 and 1300 MHz")
        want["rx"] = mem.freq
        if mem.duplex == "off":
            want["tx"] = 0
        elif mem.duplex == "split":
            want["tx"] = mem.offset
        else:
            want["tx"] = mem.freq + {"+": 1, "-": -1}.get(
                mem.duplex, 0) * mem.offset
        if want["tx"] and not FREQ_MIN <= want["tx"] <= FREQ_MAX or (
                not want["tx"] and mem.duplex != "off"):
            raise errors.RadioError(
                "The transmit frequency must be between 16 and 1300 MHz")
        _put_text(mem.name, NAME_LENGTH)
        want["name"] = mem.name.rstrip()[:NAME_LENGTH]
        if want["name"] == have["name"].rstrip():
            want["name"] = have["name"]
        want["skip"] = mem.skip == "S"
        if mem.power is not None:
            want["power"] = min(
                range(len(POWER_LEVELS)),
                key=lambda i: abs(float(POWER_LEVELS[i]) - float(mem.power))
                if str(mem.power) not in POWER_NAMES
                else POWER_NAMES[i] != str(mem.power))
        extra = {setting.get_name(): setting.value
                 for setting in (mem.extra or [])}
        want["mode"] = mem.mode
        if mem.mode == "DIG":
            want["digital"] = DIG_VALUES[DIG_NAMES.index(
                str(extra.get("dig_mode", DIG_NAMES[0])))]
        else:
            want["digital"] = MODE_DIGITAL.get(mem.mode, FM)
        digital = want["digital"]
        if digital == FM:
            if mem.mode in ("AM", "USB"):
                # Receive only: WaveX uses no tones there; keep what is kept.
                pass
            else:
                want["tx_tone"], want["rx_tone"] = [
                    (mode or "", value, polarity) if mode else ("", None, None)
                    for mode, value, polarity
                    in chirp_common.split_tone_encode(mem)]
                for key in ("tx_tone", "rx_tone"):
                    mode, value, polarity = want[key]
                    if mode == "Tone":
                        want[key] = (mode, value, None)
        elif mem.tmode:
            raise errors.RadioError(
                "Tones are for FM channels; %s channels have none" % mem.mode)

        def pick(key, choices):
            if key in extra:
                want[key] = choices.index(str(extra[key]))

        pick("squelch", SQUELCHES)
        if digital == DMR:
            if "color_code" in extra:
                want["color_code"] = int(extra["color_code"])
            elif have["digital"] != DMR:
                want["color_code"] = 1
            if "timeslot" in extra:
                want["timeslot"] = int(str(extra["timeslot"]))
        if digital in HAS_TALKGROUP:
            if "call_type" in extra:
                want["group"] = str(extra["call_type"]) == "Group"
            if "talkgroup" in extra and (
                    have["digital"] != digital
                    or have["talkgroup"] <= 0xFFFFFF):
                want["talkgroup"] = int(extra["talkgroup"])
            pick("rx_list", RX_LISTS)
            if "my_id" in extra:
                want["my_id"] = int(extra["my_id"])
            if digital in (NXDN, NXDN96) and want["my_id"] > 65519:
                raise errors.RadioError("An NXDN ID is at most 65519")
        elif digital == YSF:
            if "dgid_tx" in extra:
                index = DGID_TX.index(str(extra["dgid_tx"]))
                value = 100 if index == 1 else max(index - 1, 0)
                # A stored value the radio takes as "not set" stays as it is.
                if (have["digital"] != YSF or value
                        or 1 <= have["talkgroup"] <= 100):
                    want["talkgroup"] = value
            pick("dgid_rx", DGID_RX)
        else:
            want["talkgroup"] = (have["talkgroup"]
                                 if have["digital"] == digital else 0)
        if digital == P25:
            for key in ("nac_rx", "nac_tx"):
                if key in extra:
                    text = str(extra[key]).strip()
                    if text and not re.fullmatch("[0-9A-Fa-f]{1,3}", text):
                        raise errors.RadioError(
                            "A P25 NAC is up to three hex digits")
                    want[key] = text.upper().zfill(3) if text else ""
        if digital in (NXDN, NXDN96):
            pick("ran_rx", RANS)
            pick("ran_tx", RANS)
        if digital == DPMR:
            pick("dpmr_cc", RANS)
        if digital == M17:
            pick("can", CANS)
        return want

    def validate_memory(self, mem):
        messages = super().validate_memory(mem)
        if not mem.empty:
            try:
                self._wanted(mem, decode_record(BLANK))
            except errors.RadioError as exc:
                messages.append(chirp_common.ValidationError(str(exc)))
        return messages

    def set_memory(self, mem):
        rec = mem.number - 1
        old = self._record(rec)
        if mem.empty:
            if old != FREE:
                self._put(RECS_AT + rec * RECORD, FREE)
            if any(rec in zone["members"] for zone in self.zones):
                for zone in self.zones:
                    zone["members"] = [
                        item for item in zone["members"] if item != rec]
                self.store_zones()
            return
        if not _usable(old):
            old = BLANK
        have = decode_record(old)
        new = patch_record(old, have, self._wanted(mem, have))
        if new != self._record(rec):
            self._put(RECS_AT + rec * RECORD, new)

    # ---- information ---------------------------------------------------

    def get_settings(self):
        info = RadioSettingGroup("info", "Radio")
        used = len({rec for zone in self.zones for rec in zone["members"]})
        for key, label, value in (
                ("fw", "Firmware", "WaveX %s" % self.firmware_version),
                ("zones", "Zones", "%d of %d" % (len(self.zones), ZONES)),
                ("channels", "Channels", "%d of %d" % (used, CHANNELS))):
            entry = RadioSettingValueString(0, 64, value, autopad=False)
            entry.set_mutable(False)
            info.append(RadioSetting(key, label, entry))
        return RadioSettings(info)

    def set_settings(self, settings):
        pass

    # ---- transfers -----------------------------------------------------

    def _status(self, message, cur, total):
        if self.status_fn:
            status = chirp_common.Status()
            status.msg = message
            status.cur = cur
            status.max = total
            self.status_fn(status)

    def sync_in(self):
        link = PCLink(self.pipe).open()
        crcs = link.checksums()
        area = bytearray(b"\xff" * AREA_SIZE)
        for sector in range(3):
            area[sector * SECTOR:(sector + 1) * SECTOR] = link.read_sector(
                sector, crcs[sector])
        referenced = set()
        if area[:4] == MAGIC:
            for z in range(min(struct.unpack_from("<H", area, 4)[0], ZONES)):
                first, count = struct.unpack_from(
                    "<HH", area, ZONE_TABLE + z * ZONE_ENTRY + 16)
                if first < MEMBERS and first + count <= MEMBERS:
                    referenced.update(struct.unpack_from(
                        "<%dH" % count, area, MEMBERS_AT + first * 2))
        referenced = {rec for rec in referenced if rec < CHANNELS}
        needed = set()
        for rec in referenced:
            at = RECS_AT + rec * RECORD
            needed.update((at // SECTOR, (at + RECORD - 1) // SECTOR))
        for done, sector in enumerate(sorted(needed)):
            area[sector * SECTOR:(sector + 1) * SECTOR] = link.read_sector(
                sector, crcs[sector])
            self._status("Reading channels", done + 1, len(needed))
        # Records no zone points at are leftovers the radio never shows.
        for rec in range(CHANNELS):
            if rec not in referenced:
                at = RECS_AT + rec * RECORD
                area[at:at + RECORD] = FREE
        area[RECS_END:] = b"\xff" * (AREA_SIZE - RECS_END)
        header = IMG_MAGIC.ljust(16, b"\x00") + link.version.encode(
            "ascii").ljust(16, b"\x00")
        self._mmap = memmap.MemoryMapBytes(header + bytes(area))
        self.process_mmap()

    def _place_loose_channels(self):
        placed = {rec for zone in self.zones for rec in zone["members"]}
        loose = [rec for rec in range(CHANNELS)
                 if rec not in placed and _usable(self._record(rec))]
        if not loose:
            return
        wanted = _put_text(ORPHAN_ZONE, ZONE_NAME_LENGTH)
        for zone in self.zones:
            if zone["name"] == wanted:
                break
        else:
            if len(self.zones) >= ZONES:
                raise errors.RadioError(
                    "Channel %d is in no zone and all %d zones are used. Put "
                    "it in a zone first." % (loose[0] + 1, ZONES))
            zone = self.new_zone(ORPHAN_ZONE)
            self.zones.append(zone)
        zone["members"] += loose
        self.store_zones()

    def sync_out(self):
        self.process_mmap()
        self._place_loose_channels()
        if not any(zone["members"] for zone in self.zones):
            raise errors.RadioError(
                "There are no channels to send. To remove every channel, "
                "delete the zones on the radio.")
        link = PCLink(self.pipe).open()
        crcs = link.checksums()
        area = bytearray(self._area(0, AREA_SIZE))

        # What this profile does not edit comes from the radio as it is now:
        # the receive lists after the zone table, and the end of sector 42.
        now = link.read_sector(0, crcs[0])
        if now[:4] == MAGIC or now[SECTOR0_TAIL:].strip(b"\xff"):
            area[SECTOR0_TAIL:SECTOR] = now[SECTOR0_TAIL:]
        last = link.read_sector(SECTORS - 1, crcs[SECTORS - 1])
        area[RECS_END:] = last[RECS_END - AREA_SIZE:]

        sectors = [bytes(area[i * SECTOR:(i + 1) * SECTOR])
                   for i in range(SECTORS)]
        targets = [zlib.crc32(data) for data in sectors]
        changed = [i for i in range(1, SECTORS) if targets[i] != crcs[i]]
        if not changed and targets[0] == crcs[0]:
            LOG.info("The radio already holds these channels")
            return

        total = len(changed) + 1
        if changed:
            # Zero zones while channels are half written, so an upload cut
            # short never leaves zones pointing at the wrong channels. The
            # receive lists stay in place (the web CPS erases them here).
            link.write_sector(0, (MAGIC + bytes(12)).ljust(
                SECTOR0_TAIL, b"\xff") + sectors[0][SECTOR0_TAIL:])
            for attempt in range(2):
                for done, sector in enumerate(changed):
                    link.write_sector(sector, sectors[sector])
                    self._status("Writing channels", done + 1, total)
                after = link.checksums()
                changed = [i for i in range(1, SECTORS)
                           if after[i] != targets[i]]
                if not changed:
                    break
            else:
                raise errors.RadioError(
                    "Channel sector %d does not hold what was sent. The "
                    "radio shows no zones of its own until an upload "
                    "succeeds; upload again." % changed[0])
        for attempt in range(2):
            link.write_sector(0, sectors[0])
            if link.checksums()[0] == targets[0]:
                break
        else:
            raise errors.RadioError(
                "The zone list does not hold what was sent. Upload again.")
        self._status("Written and checked", total, total)
