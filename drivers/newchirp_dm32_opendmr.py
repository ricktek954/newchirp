# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental channel programmer for Baofeng DM-32 radios on OpenDMR.

OpenDMR (github.com/va3bpf/OpenDMR) replaces the DM-32's firmware. It keeps a
GD-77 / OpenGD77 style codeplug and has its own cable protocol; Baofeng's
programming protocol is gone. This is an independent implementation: the
addresses, field meanings and message formats were learned from OpenDMR
0.13.1 and its CPS 0.15.1, no code was taken from either. See
docs/DM32_OPENDMR_PROTOCOL.md.

This is a memory programmer only. It reads and writes channels and zones, and
reads contact and TG list names so channels can refer to them. It never sends
the firmware update, calibration, language, debug or settings commands.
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
    RadioSettingValueBoolean,
    RadioSettingValueInteger,
    RadioSettingValueList,
    RadioSettingValueString,
    RadioSettings,
)

LOG = logging.getLogger(__name__)
_sleep = time.sleep

BAUD = 115200
RADIO_TYPE = 11
INFO_VERSION = 3
SECTOR = 4096
READ_PART = 1024
WRITE_PART = 512
TRIES = 3

# Codeplug addresses, as the cable protocol sees them.
BANK0 = 0x3780                 # in-use bits, then channels 1-128
BANKS = 0x9B1B0                # banks 2-8, each with its bits first
BANK_CHANNELS = 128
BANK_BITS = 16
CHANNEL = 56
BANK_SIZE = BANK_BITS + BANK_CHANNELS * CHANNEL
CHANNELS = 1024
ZONE_BITS = 0x8010
ZONE_BITS_LEN = 32
ZONE_LIST = 0x8030
ZONES = 68
ZONE_FORMAT = 0x806F           # 0-4: 80 channels a zone, else 16
CONTACTS_AT = 0xA7620
CONTACT = 24
CONTACTS = 1024
LIST_LENGTHS = 0xAD620
LISTS_AT = 0xAD6A0
LIST = 80
LISTS = 76

# What is read. Writes stay inside the channel and zone ranges below.
REGIONS = ((0x3000, 0x6000), (0x8000, 0xB000), (0x9B000, 0xAF000))
CHANNEL_RANGES = ((BANK0, BANK0 + BANK_SIZE), (BANKS, BANKS + 7 * BANK_SIZE))

IMG_MAGIC = b"OPENDMRDM32\x00"
HDR = 64
IMAGE_SIZE = HDR + sum(end - start for start, end in REGIONS)

NAME_LENGTH = 16
NAME_CHARS = "".join(chr(c) for c in range(0x20, 0x7F))
BANDS = [(16000000, 628000000)]

# OpenDMR's own DCS list is CHIRP's.
DCS_CODES = tuple(chirp_common.DTCS_CODES)
POWER_NAMES = ["Radio setting", "50 mW", "500 mW", "1 W", "2 W", "3 W",
               "4 W", "5 W", "7 W", "10 W", "User power"]
# Nominal labels from the radio's menu; each needs its own watts to compare.
POWER_LEVELS = [chirp_common.PowerLevel(name, watts=watts) for name, watts
                in zip(POWER_NAMES,
                       (0, 0.05, 0.5, 1, 2, 3, 4, 5, 7, 10, 12))]

# CHIRP mode -> (digital byte, OpenDMR mode byte)
MODE_BYTES = {
    "FM": (0, 0), "NFM": (0, 0), "AM": (0, 0xA1), "USB": (0, 0xA2),
    "LSB": (0, 0xA3), "DMR": (1, 0), "P25": (1, 0xA4), "NXDN": (1, 0xA5),
    "M17": (1, 0xA6), "DN": (1, 0xA7), "DV": (1, 0xA8), "TETRA": (1, 0xA9),
}
DIG_NAMES = ["M17", "TETRA"]   # CHIRP has no mode for these: DIG + extra
MODES = ["FM", "NFM", "AM", "USB", "LSB", "DMR", "P25", "NXDN", "DN", "DV",
         "DIG"]
WITH_CONTACT = ("DMR", "P25", "NXDN")
NAC_DEFAULT = 0x293

SQUELCHES = ["Radio setting"] + ["%d%%" % (5 * n) for n in range(21)]
NXDN_RATES = ["4800", "9600"]
YSF_VOICE = ["DN", "VW"]
DSTAR_VIA = ["Simplex", "Repeater / hotspot"]


class NoAnswer(errors.RadioNoResponse):
    pass


class Refused(errors.RadioError):
    pass


# ---- link ------------------------------------------------------------------

class Link(object):
    """OpenDMR's cable protocol. Each request gets one answer; "-" refuses."""

    def __init__(self, pipe):
        self.pipe = pipe
        self.revision = self.build = ""

    def _receive(self, length, deadline):
        data = bytearray()
        while len(data) < length:
            if time.monotonic() >= deadline:
                raise NoAnswer("The radio stopped answering.")
            data += self.pipe.read(length - len(data))
        return bytes(data)

    def _once(self, request, expect, header, size, timeout):
        self.pipe.reset_input_buffer()
        self.pipe.write(request)
        deadline = time.monotonic() + timeout
        first = self._receive(1, deadline)
        if first == b"-":
            raise Refused("The radio refused a request.")
        head = first + self._receive(header - 1, deadline)
        if not head.startswith(expect):
            raise NoAnswer("The radio's answer was not readable.")
        return head + self._receive(size(head), deadline)

    def ask(self, request, expect, header=None, size=lambda head: 0,
            timeout=2.0, tries=TRIES):
        """Send until answered. Everything sent through here may be repeated.
        """
        for attempt in range(tries):
            try:
                return self._once(request, expect, header or len(expect),
                                  size, timeout)
            except (NoAnswer, Refused) as exc:
                if attempt == tries - 1:
                    raise
                LOG.debug("Request %r: %s", request[:8], exc)
                # The radio drops a request cut short after 200 ms.
                _sleep(0.3)

    def read(self, area, address, length):
        answer = self.ask(
            struct.pack(">BBIH", 0x52, area, address, length), b"R", 3,
            lambda head: struct.unpack(">H", head[1:3])[0])
        return answer[3:]

    def crc(self, address):
        answer = self.ask(b"DK" + struct.pack(">I", address), b"DK", 6)
        return struct.unpack(">I", answer[2:6])[0]

    def open(self):
        self.pipe.timeout = 0.05
        try:
            info = self.read(9, 0, 0)
        except (NoAnswer, Refused):
            raise errors.RadioNoResponse(
                "No answer from an OpenDMR radio. Switch the radio on "
                "normally, unlock it if it asks for a PIN, set Hotspot to "
                "Off and GPS to anything but NMEA, push the plug all the way "
                "in and close other programs that use the cable. This "
                "profile is only for DM-32 radios running OpenDMR; for "
                "Baofeng's own firmware choose Baofeng DM-32UV. Nothing was "
                "changed.")
        text = ""
        try:
            line = b"version"
            answer = self.ask(
                b"Dt" + struct.pack(">H", len(line)) + line, b"Dt", 4,
                lambda head: struct.unpack(">H", head[2:4])[0])
            text = answer[4:].decode("ascii", "replace")
            self.crc(BANK0 // SECTOR * SECTOR)
        except (NoAnswer, Refused):
            pass
        else:
            if (len(info) >= 40 and struct.unpack_from("<II", info)
                    == (INFO_VERSION, RADIO_TYPE)
                    and re.search(r"\bproto=\d", text)):
                self.revision = _ascii(info[8:24])
                self.build = _ascii(info[24:40])
                return self
        raise errors.RadioError(
            "A radio answered, but not as a DM-32 running a current OpenDMR. "
            "Older OpenDMR versions, OpenGD77 and OpenDM32 are not covered "
            "by this profile; update OpenDMR and try again. Nothing was "
            "changed.")

    def read_sector(self, address):
        """A sector whose checksum matches the radio's."""
        for _ in range(TRIES):
            data = b"".join(self.read(1, address + at, READ_PART)
                            for at in range(0, SECTOR, READ_PART))
            if len(data) == SECTOR and zlib.crc32(data) == self.crc(address):
                return data
        raise errors.RadioError(
            "Memory block 0x%05X did not read back the way the radio has it. "
            "Do not use the radio during the transfer, then try again."
            % address)

    def update_sector(self, address, change):
        """Make the radio's sector what change(sector) returns.

        The radio loads the sector itself and takes only the bytes sent, so
        everything else in it stays. Reads again before each try: a save
        whose answer got lost is then found to be done."""
        for attempt in range(TRIES):
            now = self.read_sector(address)
            want = change(now)
            if want == now:
                return attempt > 0
            try:
                self.ask(b"X\x01" + struct.pack(">I", address // SECTOR)[1:],
                         b"X\x01")
                for at, data in _runs(now, want):
                    self.ask(b"X\x02" + struct.pack(
                        ">IH", address + at, len(data)) + data, b"X\x02")
                self.ask(b"X\x03", b"X\x03", timeout=4.0, tries=1)
                if self.crc(address) == zlib.crc32(want):
                    return True
            except (NoAnswer, Refused) as exc:
                LOG.debug("Block %05x, try %d: %s", address, attempt, exc)
                _sleep(0.3)
        now = self.read_sector(address)
        if change(now) == now:
            return True
        raise errors.RadioError(
            "Memory block 0x%05X does not hold what was sent. Leave the "
            "radio on and upload again." % address)

    def finish(self, restart):
        """Close the radio's transfer screen, or restart it so it reads the
        new channels. The answer to both is "-"."""
        self.pipe.reset_input_buffer()
        self.pipe.write(b"C\x06\x01" if restart else b"C\x05")
        try:
            self._receive(1, time.monotonic() + 1.0)
        except NoAnswer:
            pass


def _runs(old, new):
    """The changed bytes of a sector as (offset, data), near ones joined."""
    runs = []
    for at in range(len(new)):
        if old[at] == new[at]:
            continue
        if runs and at - runs[-1][1] < 16 and at - runs[-1][0] < WRITE_PART:
            runs[-1][1] = at + 1
        else:
            runs.append([at, at + 1])
    return [(start, new[start:end]) for start, end in runs]


# ---- values ----------------------------------------------------------------

def _ascii(raw):
    out = ""
    for byte in raw:
        if byte in (0, 0xFF):
            break
        out += chr(byte) if 0x20 <= byte < 0x7F else "?"
    return out


def _put_name(value):
    value = value.rstrip()
    if any(char not in NAME_CHARS for char in value):
        raise errors.RadioError("Names use plain ASCII characters")
    return value[:NAME_LENGTH].encode("ascii").ljust(NAME_LENGTH, b"\xff")


def _from_bcd(value):
    """None when a digit is not a decimal one."""
    try:
        return int("%x" % value)
    except ValueError:
        return None


def _to_bcd(value):
    return int(str(value), 16)


def _frequency(raw, at):
    value = _from_bcd(struct.unpack_from("<I", raw, at)[0])
    return value * 10 if value else 0


def _tone(value):
    if value in (0, 0xFFFF):
        return ("", None, None)
    if value & 0x8000:
        code = _from_bcd(value & 0xFFF)
        code = 346 if code == 345 else code        # as OpenDMR reads it
        if code in DCS_CODES:
            return ("DTCS", code, "R" if value & 0x4000 else "N")
    elif not value & 0x4000:
        tenths = _from_bcd(value)
        if tenths and tenths / 10.0 in chirp_common.TONES:
            return ("Tone", tenths / 10.0, None)
    return ("", None, None)


def _tone_value(spec):
    mode, value, polarity = spec
    if mode == "Tone":
        return _to_bcd(int(round(value * 10)))
    if mode == "DTCS":
        return 0x8000 | _to_bcd(value) | (0x4000 if polarity == "R" else 0)
    return 0xFFFF


def _mode(raw):
    if raw[24]:
        for name, (digital, tag) in MODE_BYTES.items():
            if digital and tag and tag == raw[37]:
                return name
        return "DMR"
    return {0xA1: "AM", 0xA2: "USB", 0xA3: "LSB"}.get(
        raw[37], "FM" if raw[51] & 0x02 else "NFM")


def decode_record(raw):
    """A 56-byte channel as plain values, read the way OpenDMR does."""
    mode = _mode(raw)
    code, tag = raw[44], raw[42]
    return {
        "name": _ascii(raw[:16]),
        "rx": _frequency(raw, 16),
        "tx": _frequency(raw, 20),
        "mode": mode,
        "power": raw[25] if raw[25] < len(POWER_LEVELS) else 0,
        "timeout": raw[27],
        "rx_tone": _tone(struct.unpack_from("<H", raw, 32)[0]),
        "tx_tone": _tone(struct.unpack_from("<H", raw, 34)[0]),
        "my_id": int.from_bytes(raw[39:42], "big") if raw[38] & 0x80 else 0,
        "rx_list": raw[43] if raw[43] <= LISTS else 0,
        "contact": struct.unpack_from("<H", raw, 46)[0],
        "timeslot": 2 if raw[49] & 0x40 else 1,
        "rx_only": bool(raw[51] & 0x04),
        "skip": bool(raw[51] & 0x20),
        "all_skip": bool(raw[51] & 0x10),
        "vox": bool(raw[51] & 0x40),
        "squelch": raw[55] if raw[55] < len(SQUELCHES) else 10,
        "color_code": code & 15 if mode == "DMR" else 1,
        "nac": (tag & 15) << 8 | code
               if mode == "P25" and tag & 0xF0 == 0xA0 else NAC_DEFAULT,
        "ran": code if mode == "NXDN" and code < 64 else 1,
        "can": code if mode == "M17" and code < 16 else 0,
        "dgid": code if mode == "DN" and tag == 0xB0 and code < 100 else 0,
        "dstar_via": code & 1 if mode == "DV" and tag == 0xB1 else 0,
        "dstar_rpt": code >> 1 & 63 if mode == "DV" and tag == 0xB1 else 0,
        "trunk": mode == "P25" and bool(raw[50] & 1),
        "nxdn96": mode == "NXDN" and bool(raw[50] & 2),
        "ysf_vw": mode == "DN" and bool(raw[50] & 4),
    }


# Fields that mean something in one mode only.
MODE_FIELDS = {
    "DMR": ("color_code",), "P25": ("nac", "trunk"),
    "NXDN": ("ran", "nxdn96"), "M17": ("can",), "DN": ("dgid", "ysf_vw"),
    "DV": ("dstar_via", "dstar_rpt"),
}


def patch_record(old, have, want):
    """`old` with only the values that differ between have and want changed.

    Location, APRS, talker alias, roaming flags and anything newer than this
    profile stay as they are."""
    raw = bytearray(old)
    changed = {key for key in want if want[key] != have.get(key)}
    mode = want["mode"]

    def bit(at, mask, on):
        raw[at] = raw[at] | mask if on else raw[at] & ~mask & 0xFF

    if "mode" in changed:
        raw[24], raw[37] = MODE_BYTES[mode]
        bit(51, 0x02, mode == "FM")
        bit(50, 0x07, False)
        raw[42] = 0
        changed.update(MODE_FIELDS.get(mode, ()))
    if "name" in changed:
        raw[0:16] = _put_name(want["name"])
    for key, at in (("rx", 16), ("tx", 20)):
        if key in changed:
            struct.pack_into("<I", raw, at, _to_bcd(want[key] // 10))
    for key, at in (("rx_tone", 32), ("tx_tone", 34)):
        if key in changed:
            struct.pack_into("<H", raw, at, _tone_value(want[key]))
    for key, at in (("power", 25), ("timeout", 27), ("rx_list", 43),
                    ("squelch", 55)):
        if key in changed:
            raw[at] = want[key]
    if "contact" in changed:
        struct.pack_into("<H", raw, 46, want["contact"])
    if "my_id" in changed:
        bit(38, 0x80, want["my_id"])
        if want["my_id"]:
            raw[39:42] = want["my_id"].to_bytes(3, "big")
    if "timeslot" in changed:
        bit(49, 0x40, want["timeslot"] == 2)
    for key, mask in (("rx_only", 0x04), ("skip", 0x20), ("all_skip", 0x10),
                      ("vox", 0x40)):
        if key in changed:
            bit(51, mask, want[key])

    if not changed.intersection(MODE_FIELDS.get(mode, ())):
        return bytes(raw)
    if mode == "DMR":
        raw[44] = want["color_code"]
    elif mode == "P25":
        raw[44] = want["nac"] & 0xFF
        raw[42] = 0xA0 | want["nac"] >> 8
        bit(50, 0x01, want["trunk"])
    elif mode == "NXDN":
        raw[44] = want["ran"]
        bit(50, 0x02, want["nxdn96"])
    elif mode == "M17":
        raw[44] = want["can"]
    elif mode == "DN":
        raw[44], raw[42] = want["dgid"], 0xB0
        bit(50, 0x04, want["ysf_vw"])
    elif mode == "DV":
        raw[44] = want["dstar_rpt"] << 1 | want["dstar_via"]
        raw[42] = 0xB1
    return bytes(raw)


def _blank():
    raw = bytearray(CHANNEL)
    raw[0:16] = b"\xff" * 16
    raw[32:36] = b"\xff" * 4
    raw[40] = 0x16
    raw[44] = 1
    raw[51] = 0x02
    raw[54] = 0x40                                 # 12.5 kHz step
    return bytes(raw)


BLANK = _blank()


def _bits_address(number):
    bank = (number - 1) // BANK_CHANNELS
    return BANK0 if not bank else BANKS + (bank - 1) * BANK_SIZE


def _channel_address(number):
    return (_bits_address(number) + BANK_BITS
            + (number - 1) % BANK_CHANNELS * CHANNEL)


def _image_offset(address):
    at = HDR
    for start, end in REGIONS:
        if start <= address < end:
            return at + address - start
        at += end - start
    raise IndexError(hex(address))


# ---- zones -----------------------------------------------------------------

class OpenDMRZone(chirp_common.NamedBank):
    def get_name(self):
        zones = self._model._radio.zones
        if self.index >= len(zones):
            return "New zone"
        return _ascii(zones[self.index]["name"]) or "Zone"

    def set_name(self, name):
        zones = self._model._radio.zones
        if self.index < len(zones) and str(name) != self.get_name():
            zones[self.index]["name"] = _put_name(str(name))
            self._model._radio.store_zones()


class OpenDMRZoneModel(chirp_common.MTOBankModel):
    """The radio's zones: a channel can be in several, in a kept order.

    One spare after the last zone creates a new zone when a channel is added
    to it; emptying the last zone removes it (as the DM-32UV profile does).
    """

    def __init__(self, radio):
        super().__init__(radio, "Zones")

    def _mapping(self, index):
        zone = OpenDMRZone(self, str(index + 1), "Zone %d" % (index + 1))
        zone.index = index
        return zone

    def get_num_mappings(self):
        zones = self._radio.zones
        spare = self._radio.free_slot() is not None
        return len(zones) + (1 if spare else 0)

    def get_mappings(self):
        return [self._mapping(i) for i in range(self.get_num_mappings())]

    def add_memory_to_mapping(self, memory, mapping):
        zones = self._radio.zones
        members = (zones[mapping.index]["members"]
                   if mapping.index < len(zones) else [])
        if memory.number in members:
            return
        if len(members) >= self._radio.zone_size:
            raise errors.RadioError("Zone %s is full (%d channels)" % (
                mapping.get_name(), self._radio.zone_size))
        while len(zones) <= mapping.index:
            slot = self._radio.free_slot()
            if slot is None:
                raise errors.RadioError("OpenDMR has room for %d zones"
                                        % ZONES)
            zones.append({"slot": slot, "members": [],
                          "name": _put_name("Zone %d" % (len(zones) + 1))})
        zones[mapping.index]["members"].append(memory.number)
        self._radio.store_zones()

    def remove_memory_from_mapping(self, memory, mapping):
        zones = self._radio.zones
        members = (zones[mapping.index]["members"]
                   if mapping.index < len(zones) else [])
        if memory.number not in members:
            raise errors.RadioError("Channel %d is not in zone %s" % (
                memory.number, mapping.get_name()))
        members[:] = [item for item in members if item != memory.number]
        if not members and mapping.index == len(zones) - 1:
            zones.pop()
        self._radio.store_zones()

    def get_mapping_memories(self, mapping):
        zones = self._radio.zones
        if mapping.index >= len(zones):
            return []
        return [self._radio.get_memory(number)
                for number in zones[mapping.index]["members"]]

    def get_memory_mappings(self, memory):
        return [self._mapping(i) for i, zone in enumerate(self._radio.zones)
                if memory.number in zone["members"]]


# ---- the radio -------------------------------------------------------------

@directory.register
class BaofengDM32OpenDMR(chirp_common.CloneModeRadio,
                         chirp_common.ExperimentalRadio):
    """Baofeng DM-32 running OpenDMR firmware."""

    VENDOR = "Baofeng"
    MODEL = "DM-32UV"
    VARIANT = "OpenDMR"
    BAUD_RATE = BAUD
    NEEDS_COMPAT_SERIAL = False
    _memsize = IMAGE_SIZE

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "Experimental profile for DM-32 radios running OpenDMR firmware "
            "(github.com/va3bpf/OpenDMR). It was built from OpenDMR 0.13.1 "
            "and has not yet been checked on a real radio. Read first and "
            "keep the saved image. Radios on Baofeng's own firmware need the "
            "Baofeng DM-32UV profile.")
        prompts.info = (
            "Reads and writes channels (up to 1024) and zones (up to 68). "
            "Contacts and TG lists are shown so channels can use them, but "
            "not changed. Settings, IDs, calibration and firmware are left "
            "alone; use the OpenDMR CPS for those.")
        prompts.pre_download = (
            "Switch the radio on normally and unlock it. Hotspot must be Off "
            "and GPS must not be set to NMEA. Plug in the programming cable "
            "and do not use the radio during the read.")
        prompts.pre_upload = (
            "Leave the radio on and keep the cable still. NewChirp writes "
            "only the channels and zones that differ and checks every block. "
            "The radio restarts by itself when the write is done.")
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
        rf.valid_bands = list(BANDS)
        rf.memory_bounds = (1, CHANNELS)
        return rf

    @classmethod
    def match_model(cls, filedata, filename):
        return (len(filedata) == IMAGE_SIZE
                and bytes(filedata[:len(IMG_MAGIC)]) == IMG_MAGIC)

    def get_mapping_models(self):
        return [OpenDMRZoneModel(self)]

    # ---- image ---------------------------------------------------------

    def _get(self, address, length):
        return bytes(self._mmap.get(_image_offset(address), length))

    def _put(self, address, data):
        self._mmap.set(_image_offset(address), bytes(data))

    def process_mmap(self):
        if (len(self._mmap) != IMAGE_SIZE
                or bytes(self._mmap.get(0, len(IMG_MAGIC))) != IMG_MAGIC):
            raise errors.RadioError(
                "This is not a Baofeng DM-32UV (OpenDMR) image.")
        self._load_contacts()
        self._load_zones()

    def _load_contacts(self):
        self.contacts = {}
        raw = self._get(CONTACTS_AT, CONTACT * CONTACTS)
        for index in range(CONTACTS):
            entry = raw[index * CONTACT:(index + 1) * CONTACT]
            if entry[0] == 0xFF or entry[20] > 2:
                continue
            number = _from_bcd(int.from_bytes(entry[16:20], "big")) or 0
            self.contacts[index + 1] = "%s (%s %d)" % (
                _ascii(entry[:16]), ("TG", "Private", "All call")[entry[20]],
                number)
        used = self._get(LIST_LENGTHS, LISTS)
        self.rx_lists = {0: "None"}
        for index in range(LISTS):
            if used[index]:
                self.rx_lists[index + 1] = "%d: %s" % (
                    index + 1, _ascii(self._get(LISTS_AT + index * LIST, 16)))

    def _load_zones(self):
        bits = self._get(ZONE_BITS, ZONE_BITS_LEN)
        slots = [] if bits == b"\xff" * ZONE_BITS_LEN else [
            i for i in range(ZONES) if bits[i // 8] >> i % 8 & 1]
        # A codeplug with no zones yet gets the current, larger format.
        self.zone_size = (80 if not slots or self._get(ZONE_FORMAT, 1)[0] <= 4
                          else 16)
        self.zones = []
        for slot in slots:
            raw = self._get(ZONE_LIST + slot * self._zone_bytes(),
                            self._zone_bytes())
            members = []
            for number in struct.unpack("<%dH" % self.zone_size, raw[16:]):
                if not number:
                    break
                members.append(number)
            self.zones.append({"slot": slot, "name": raw[:16],
                               "members": [n for n in members
                                           if n <= CHANNELS
                                           and self._in_use(n)]})

    def _zone_bytes(self):
        return NAME_LENGTH + 2 * self.zone_size

    def free_slot(self):
        """The slot for a zone added at the end of the list."""
        last = max([zone["slot"] for zone in self.zones], default=-1)
        return last + 1 if last + 1 < ZONES else None

    def store_zones(self):
        """Zones keep their slots: the radio remembers a channel for each."""
        bits = bytearray(ZONE_BITS_LEN)
        size = self._zone_bytes()
        for zone in self.zones:
            slot = zone["slot"]
            bits[slot // 8] |= 1 << slot % 8
            raw = zone["name"] + struct.pack(
                "<%dH" % len(zone["members"]), *zone["members"])
            self._put(ZONE_LIST + slot * size, raw.ljust(size, b"\x00"))
        self._put(ZONE_BITS, bits)
        # The radio tells the zone size from one byte, which lies in slot 0
        # (80 channels) or slot 1 (16). An unused slot must not mislead it.
        large = self._get(ZONE_FORMAT, 1)[0] <= 4
        if large != (self.zone_size == 80):
            self._put(ZONE_FORMAT, b"\x00" if self.zone_size == 80
                      else b"\xff")

    def _record(self, number):
        return self._get(_channel_address(number), CHANNEL)

    def _in_use(self, number):
        index = (number - 1) % BANK_CHANNELS
        bits = self._get(_bits_address(number), BANK_BITS)
        if not bits[index // 8] >> index % 8 & 1:
            return False
        # Memory that was never written reads as all in use.
        return (bits != b"\xff" * BANK_BITS
                or self._record(number) != b"\xff" * CHANNEL)

    def _set_in_use(self, number, used):
        first = (number - 1) // BANK_CHANNELS * BANK_CHANNELS + 1
        bits = bytearray(BANK_BITS)
        for index in range(BANK_CHANNELS):
            if (used if first + index == number
                    else self._in_use(first + index)):
                bits[index // 8] |= 1 << index % 8
        self._put(_bits_address(number), bits)

    # ---- channels ------------------------------------------------------

    def get_raw_memory(self, number):
        return repr(self._record(number))

    def get_memory(self, number):
        mem = chirp_common.Memory()
        mem.number = number
        if not self._in_use(number):
            mem.empty = True
            mem.extra = self._extras(decode_record(BLANK))
            return mem
        have = decode_record(self._record(number))
        mem.name = have["name"]
        mem.mode = "DIG" if have["mode"] in DIG_NAMES else have["mode"]
        if have["rx_only"]:
            mem.freq = have["rx"]
            mem.duplex = "off"
        else:
            chirp_common.split_to_offset(
                mem, have["rx"], have["tx"] or have["rx"])
        if have["mode"] in ("FM", "NFM"):
            chirp_common.split_tone_decode(
                mem, have["tx_tone"], have["rx_tone"])
        mem.power = POWER_LEVELS[have["power"]]
        mem.skip = "S" if have["skip"] else ""
        mem.extra = self._extras(have)
        return mem

    def _extras(self, have):
        group = RadioSettingGroup("extra", "Extra")

        def add(key, label, value, doc=None):
            setting = RadioSetting(key, label, value)
            if doc:
                setting.set_doc(doc)
            group.append(setting)

        def choice(key, label, choices, index, doc=None):
            add(key, label,
                RadioSettingValueList(choices, current_index=index), doc)

        def number(key, label, low, high, value, doc=None):
            add(key, label, RadioSettingValueInteger(
                low, high, min(max(value, low), high)), doc)

        choice("dig_mode", "DIG mode", DIG_NAMES,
               DIG_NAMES.index(have["mode"]) if have["mode"] in DIG_NAMES
               else 0, "Which digital mode a channel with mode DIG uses. "
               "TETRA only receives")
        number("contact", "Contact number (0 = none)", 0, CONTACTS,
               have["contact"], "DMR, P25 and NXDN channels: %s. All "
               "contacts are listed in the radio settings" % (
                   self.contacts.get(have["contact"], "no contact")))
        lists = dict(self.rx_lists)
        lists.setdefault(have["rx_list"],
                         "%d: (not in use)" % have["rx_list"])
        choice("rx_list", "TG list", list(lists.values()),
               list(lists).index(have["rx_list"]),
               "DMR, P25 and NXDN channels")
        number("color_code", "DMR color code", 0, 15, have["color_code"])
        choice("timeslot", "DMR timeslot", ["1", "2"], have["timeslot"] - 1)
        number("my_id", "DMR ID (0 = radio setting)", 0, 0xFFFFFF,
               have["my_id"])
        nac = RadioSettingValueString(0, 3, "%03X" % have["nac"],
                                      autopad=False,
                                      charset="0123456789ABCDEFabcdef ")
        add("nac", "P25 NAC", nac, "Hex; F7E receives any NAC")
        add("trunk", "P25 trunking control channel",
            RadioSettingValueBoolean(have["trunk"]), "Never transmits")
        number("ran", "NXDN RAN", 0, 63, have["ran"], "0 receives any RAN")
        choice("nxdn_rate", "NXDN rate", NXDN_RATES, int(have["nxdn96"]))
        number("dgid", "YSF DG-ID", 0, 99, have["dgid"])
        choice("ysf_voice", "YSF transmit voice", YSF_VOICE,
               int(have["ysf_vw"]))
        choice("dstar_via", "D-STAR path", DSTAR_VIA, have["dstar_via"])
        number("dstar_rpt", "D-STAR repeater number", 0, 63,
               have["dstar_rpt"], "0 = the repeater in the D-STAR settings")
        number("can", "M17 CAN", 0, 15, have["can"])
        choice("squelch", "Squelch", SQUELCHES, have["squelch"])
        number("timeout", "Transmit timeout (x 15 s, 0 = none)", 0, 255,
               have["timeout"])
        add("vox", "VOX", RadioSettingValueBoolean(have["vox"]))
        add("all_skip", "Skip when scanning All channels",
            RadioSettingValueBoolean(have["all_skip"]),
            "The Skip column is for scans of a zone")
        return group

    def _wanted(self, mem, have):
        """What the record should say for `mem`."""
        want = dict(have)
        low, high = BANDS[0]
        if mem.duplex == "split":
            tx = mem.offset
        else:
            tx = mem.freq + {"+": 1, "-": -1}.get(mem.duplex, 0) * mem.offset
        for value, label in ((mem.freq, "receive"), (tx, "transmit")):
            if not low <= value <= high:
                raise errors.RadioError(
                    "The %s frequency must be between 16 and 628 MHz" % label)
            if value % 10:
                raise errors.RadioError("Frequencies are in steps of 10 Hz")
        want["rx_only"] = mem.duplex == "off"
        # Keep a receive-only channel's stored transmit frequency.
        if not (want["rx_only"] and have["rx_only"]
                and mem.freq == have["rx"]):
            want["tx"] = tx
        if want["tx"] == mem.freq and not have["tx"] and have["rx"] == (
                mem.freq):
            want["tx"] = have["tx"]
        want["rx"] = mem.freq
        _put_name(mem.name)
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
        mode = mem.mode
        if mode == "DIG":
            mode = str(extra.get("dig_mode", DIG_NAMES[0]))
        if mode not in MODE_BYTES:
            raise errors.RadioError("OpenDMR has no mode %s" % mem.mode)
        want["mode"] = mode
        if mode in ("FM", "NFM"):
            tones = []
            for kind, value, polarity in chirp_common.split_tone_encode(mem):
                if not kind:
                    tones.append(("", None, None))
                else:
                    tones.append((kind, value,
                                  polarity if kind == "DTCS" else None))
            want["tx_tone"], want["rx_tone"] = tones
        elif mem.tmode:
            raise errors.RadioError(
                "Tones are for FM channels; %s channels have none" % mode)

        for key in ("timeout", "color_code", "ran", "dgid", "can",
                    "dstar_rpt", "my_id"):
            if key in extra:
                want[key] = int(extra[key])
        for key in ("vox", "all_skip", "trunk"):
            if key in extra:
                want[key] = bool(extra[key])
        if "squelch" in extra:
            want["squelch"] = SQUELCHES.index(str(extra["squelch"]))
        if "timeslot" in extra:
            want["timeslot"] = int(str(extra["timeslot"]))
        if "nxdn_rate" in extra:
            want["nxdn96"] = str(extra["nxdn_rate"]) == "9600"
        if "ysf_voice" in extra:
            want["ysf_vw"] = str(extra["ysf_voice"]) == "VW"
        if "dstar_via" in extra:
            want["dstar_via"] = DSTAR_VIA.index(str(extra["dstar_via"]))
        if "nac" in extra:
            text = str(extra["nac"]).strip()
            if text and not re.fullmatch("[0-9A-Fa-f]{1,3}", text):
                raise errors.RadioError("A P25 NAC is up to three hex digits")
            want["nac"] = int(text, 16) if text else NAC_DEFAULT
        if "rx_list" in extra:
            want["rx_list"] = int(
                str(extra["rx_list"]).replace("None", "0").split(":")[0])
        if "contact" in extra:
            contact = int(extra["contact"])
            # Out-of-range numbers are shown as 1024 and kept.
            if contact != min(have["contact"], CONTACTS):
                if (contact and mode in WITH_CONTACT
                        and contact not in self.contacts):
                    raise errors.RadioError(
                        "There is no contact number %d in this radio"
                        % contact)
                want["contact"] = contact
        # A mode's own fields do not exist in the others.
        for owner, keys in MODE_FIELDS.items():
            if owner != mode:
                for key in keys:
                    want[key] = have[key]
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
        number = mem.number
        used = self._in_use(number)
        if mem.empty:
            if used:
                self._set_in_use(number, False)
                for zone in self.zones:
                    if number in zone["members"]:
                        zone["members"] = [
                            item for item in zone["members"]
                            if item != number]
                        self.store_zones()
            return
        old = self._record(number) if used else BLANK
        have = decode_record(old)
        new = patch_record(old, have, self._wanted(mem, have))
        if new != self._record(number):
            self._put(_channel_address(number), new)
        if not used:
            self._set_in_use(number, True)

    # ---- information ---------------------------------------------------

    def get_settings(self):
        info = RadioSettingGroup("info", "Radio")
        contacts = RadioSettingGroup("contacts", "Contacts (read only)")

        def show(group, key, label, value):
            entry = RadioSettingValueString(0, 64, value, autopad=False)
            entry.set_mutable(False)
            group.append(RadioSetting(key, label, entry))

        used = sum(self._in_use(n) for n in range(1, CHANNELS + 1))
        show(info, "fw", "Firmware", "OpenDMR build %s (%s)" % (
            _ascii(self._mmap.get(16, 16)) or "unknown",
            _ascii(self._mmap.get(32, 16))))
        show(info, "zones", "Zones", "%d of %d" % (len(self.zones), ZONES))
        show(info, "channels", "Channels", "%d of %d" % (used, CHANNELS))
        for index, text in self.contacts.items():
            show(contacts, "contact%d" % index, "Contact %d" % index, text)
        return RadioSettings(info, contacts)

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
        link = Link(self.pipe).open()
        header = (IMG_MAGIC.ljust(16, b"\x00")
                  + link.revision.encode("ascii")[:16].ljust(16, b"\x00")
                  + link.build.encode("ascii")[:16].ljust(16, b"\x00")
                  ).ljust(HDR, b"\x00")
        addresses = [at for start, end in REGIONS
                     for at in range(start, end, SECTOR)]
        body = b""
        for done, address in enumerate(addresses):
            body += link.read_sector(address)
            self._status("Reading channels and zones", done + 1,
                         len(addresses))
        link.finish(restart=False)
        self._mmap = memmap.MemoryMapBytes(header + body)
        self.process_mmap()
        self._check_layout()

    def _check_layout(self):
        """Refuse a codeplug whose channels do not decode: another layout."""
        for number in range(1, CHANNELS + 1):
            if self._in_use(number):
                rx = decode_record(self._record(number))["rx"]
                if not BANDS[0][0] <= rx <= BANDS[0][1]:
                    raise errors.RadioError(
                        "Channel %d has no usable receive frequency, so "
                        "this codeplug may have a layout this profile does "
                        "not know. Check that channel with the OpenDMR CPS. "
                        "Nothing was changed." % number)

    def sync_out(self):
        self.process_mmap()
        self._check_layout()
        ranges = CHANNEL_RANGES + (
            (ZONE_BITS, ZONE_BITS + ZONE_BITS_LEN),
            (ZONE_LIST, ZONE_LIST + ZONES * self._zone_bytes()))
        link = Link(self.pipe).open()

        def change(address):
            def apply(now):
                want = bytearray(now)
                for start, end in ranges:
                    low, high = max(start, address), min(end, address + SECTOR)
                    if low < high:
                        want[low - address:high - address] = self._get(
                            low, high - low)
                return bytes(want)
            return apply

        # Channel records before the bits that show them, zones last. The
        # radio goes on with what it had until it restarts at the end.
        sectors = (list(range(0xA7000, 0x9A000, -SECTOR))
                   + [0x5000, 0x4000, 0x3000, 0xA000, 0x9000, 0x8000])
        wrote = False
        for done, address in enumerate(sectors):
            if link.update_sector(address, change(address)):
                wrote = True
            self._status("Writing and checking", done + 1, len(sectors))
        link.finish(restart=wrote)
