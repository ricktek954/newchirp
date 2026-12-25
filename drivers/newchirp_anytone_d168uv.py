# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental AnyTone AT-D168UV driver.

Transport: the AnyTone serial session shared with the D578UV and D878UV
(PROGRAM -> QX06, 02 -> "I" model[7] bands version 06, 16-byte R/W frames,
END) at 115200 8N1 over the radio's STM32 USB virtual COM port (2E3C:5740).

The codeplug layout and the write method come from the D168UV Linux CPS
(anytone-atd168uv-cps, master), in newchirp_anytone_d168uv_codeplug.py and,
for APRS, newchirp_anytone_d168uv_aprs.py. See
docs/ANYTONE_D168UV_PROTOCOL.md for the evidence.

The image holds every 16-byte block the vendor CPS 1.07 reads, both as last
read from the radio and as edited. A write

- reads the whole codeplug from the radio again,
- refuses if channels or zones were added or deleted there since the image
  was read, or if a byte changed here was also changed on the radio,
- applies only the bytes changed here to what the radio holds now,
- writes the set of blocks the vendor CPS writes (the CPS repository's
  editor does the same on a real radio), and
- reconnects and reads the written blocks back.
"""

import importlib
import importlib.util
import os
import struct
import sys
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettings,
    RadioSettingValueInteger,
    RadioSettingValueList,
    RadioSettingValueString,
)


def _sibling(name):
    """Load a NewChirp driver this one builds on.

    The bridge imports driver files in name order, so this file runs before
    the D578 and D878 drivers it subclasses. Load them under the bridge's
    own module names; the bridge then sees them loaded and skips them.
    """
    full_name = "newchirp.drivers.%s" % name
    if full_name in sys.modules:
        return sys.modules[full_name]
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        name + ".py")
    if os.path.exists(path):
        spec = importlib.util.spec_from_file_location(full_name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[full_name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(full_name, None)
            raise
        return module
    return importlib.import_module("." + name, __package__)


_D578 = _sibling("newchirp_anytone_d578uviii")
_BASE = _sibling("newchirp_anytone_d878uvii")
_CP = _sibling("newchirp_anytone_d168uv_codeplug")
_APRS = _sibling("newchirp_anytone_d168uv_aprs")


# The user manual names four levels ("super high, high, middle and low");
# the official CPS v1.07 labels the top one "Turbo", as the owner's channel
# export shows (2026-12-16, mailbox UID 1491), and so does NewChirp's
# D578/D878 family. Neither gives wattages, so none are claimed here.
D168_POWER_LEVELS = [
    chirp_common.PowerLevel("Low"),
    chirp_common.PowerLevel("Mid"),
    chirp_common.PowerLevel("High"),
    chirp_common.PowerLevel("Turbo"),
]
POWER_LABELS = [str(level) for level in D168_POWER_LEVELS]

# Channel type (record byte 8 bits 0-1) as the CPS names it.
CHANNEL_TYPES = ["A-Analog", "D-Digital", "A+D TX A", "D+A TX D"]

# CTCSS index 51 selects the custom tone stored at record bytes 0x10-0x11
# (little-endian, 0.1 Hz units; CPS default 131.8 Hz).
CUSTOM_CTCSS_INDEX = _D578.CTCSS_CUSTOM_INDEX

TONE_MODES = ["", "Tone", "TSQL", "DTCS", "Cross"]
CROSS_MODES = [
    "Tone->Tone", "DTCS->", "->DTCS", "Tone->DTCS", "DTCS->Tone",
    "->Tone", "DTCS->DTCS",
]

WRITE_SCOPE = (
    "NewChirp writes channels, zones and radio settings. Contacts, scan "
    "lists, receive group lists and messages are left as they are."
)

# Image file: magic, then the blocks as edited and as read from the radio,
# each a count followed by (address, 16 bytes) entries.
IMAGE_MAGIC = b"NCD168\x00\x01"
# Marks a backup saved before a write, after the two sets of blocks.
RESTORE_MARK = b"UNDO"
# Images saved by NewChirp 1.0.86-1.0.99 hold only channels and zones.
LEGACY_IMAGE_SIZE = sum(size for _name, size in _D578._SparseImage.BLOCKS)
# Above this many talk groups a channel names its contact by number: the app
# receives every channel's choices, and the radio holds up to 10000 contacts.
CONTACT_CHOICE_LIMIT = 250
# How long to wait for the radio to restart after a write.
RECONNECT_SECONDS = 60

# CPS options whose "off" value is not 0, for a new channel.
EXTRA_DEFAULTS = {"scan_list": 255, "group_list": 255}


def _pack_blocks(blocks):
    return struct.pack(">I", len(blocks)) + b"".join(
        struct.pack(">I", address) + data
        for address, data in sorted(blocks.items()))


def _unpack_blocks(data, position):
    (count,) = struct.unpack_from(">I", data, position)
    position += 4
    if position + count * 20 > len(data):
        raise errors.RadioError("The AT-D168UV image file is truncated")
    blocks = {}
    for _entry in range(count):
        (address,) = struct.unpack_from(">I", data, position)
        blocks[address] = bytes(data[position + 4:position + 20])
        position += 20
    return blocks, position


class _Reader:
    """The read_block() the codeplug module's Image expects."""

    def __init__(self, driver, progress=None):
        self.driver = driver
        self.progress = progress
        self.count = 0

    def read_block(self, address):
        data = self.driver._read(address, 16)
        self.count += 1
        if self.progress and self.count % 32 == 0:
            self.progress(self.count)
        return data


def _bit(value, offset, width=1):
    return (value >> offset) & ((1 << width) - 1)


def _set_bits(original, offset, width, value):
    mask = ((1 << width) - 1) << offset
    return (original & ~mask) | ((int(value) << offset) & mask)


def _ctcss(record, index):
    """Return the CTCSS frequency stored at CTCSS index byte ``index``."""
    code = record[index]
    if code == CUSTOM_CTCSS_INDEX:
        tenths = int.from_bytes(record[0x10:0x12], "little")
        tone = round(tenths / 10.0, 1)
        return tone if tone in _D578.CTCSS_CODES else None
    return _D578._ctcss_decode(code)


def _dcs(raw):
    value = int.from_bytes(raw, "little")
    inverted = value >= 512
    binary = value - 512 if inverted else value
    if not 0 < binary < 512:
        return None
    code = int(format(binary, "o"))
    if code not in chirp_common.ALL_DTCS_CODES:
        return None
    return code, "R" if inverted else "N"


def _signals(record):
    """Decode (tx, rx) signalling as (kind, value, polarity) tuples.

    Returns None when the record holds something CHIRP cannot show (an
    unknown signalling mode, an off-table custom tone, an odd DCS word).
    """
    result = []
    for mode, ctcss_at, dcs_at in (
        (_bit(record[9], 2, 2), 0x0A, 0x0C),   # TX
        (_bit(record[9], 0, 2), 0x0B, 0x0E),   # RX
    ):
        if mode == 0:
            result.append(("", None, None))
        elif mode == 1:
            tone = _ctcss(record, ctcss_at)
            if tone is None:
                return None
            result.append(("Tone", tone, None))
        elif mode == 2:
            decoded = _dcs(record[dcs_at:dcs_at + 2])
            if decoded is None:
                return None
            result.append(("DTCS", decoded[0], decoded[1]))
        else:
            return None
    return tuple(result)


def _memory_signals(memory):
    """Return the (tx, rx) signalling a CHIRP memory asks for."""
    polarity = str(memory.dtcs_polarity or "NN")
    tx_pol, rx_pol = polarity[0], polarity[1]
    tmode = memory.tmode
    if tmode == "":
        return (("", None, None), ("", None, None))
    if tmode == "Tone":
        return (("Tone", float(memory.rtone), None), ("", None, None))
    if tmode == "TSQL":
        tone = float(memory.ctone)
        return (("Tone", tone, None), ("Tone", tone, None))
    if tmode == "DTCS":
        code = int(memory.dtcs)
        return (("DTCS", code, tx_pol), ("DTCS", code, rx_pol))
    if tmode != "Cross":
        raise errors.RadioError("Unsupported tone mode %r" % tmode)
    tx_kind, rx_kind = str(memory.cross_mode).split("->")
    tx = ("", None, None)
    rx = ("", None, None)
    if tx_kind == "Tone":
        tx = ("Tone", float(memory.rtone), None)
    elif tx_kind == "DTCS":
        tx = ("DTCS", int(memory.dtcs), tx_pol)
    if rx_kind == "Tone":
        rx = ("Tone", float(memory.ctone), None)
    elif rx_kind == "DTCS":
        rx = ("DTCS", int(memory.rx_dtcs), rx_pol)
    return (tx, rx)


def _apply_signals(memory, signals):
    """Show decoded (tx, rx) signalling in CHIRP's tone fields."""
    tx, rx = signals
    memory.tmode = ""
    if tx[0] == "" and rx[0] == "":
        return
    if tx[0] == "Tone" and rx[0] == "":
        memory.tmode = "Tone"
        memory.rtone = tx[1]
        return
    if tx[0] == "Tone" and rx[0] == "Tone" and tx[1] == rx[1]:
        memory.tmode = "TSQL"
        memory.rtone = memory.ctone = tx[1]
        return
    if tx[0] == "DTCS" and rx[0] == "DTCS" and tx[1] == rx[1]:
        memory.tmode = "DTCS"
        memory.dtcs = memory.rx_dtcs = tx[1]
        memory.dtcs_polarity = tx[2] + rx[2]
        return
    memory.tmode = "Cross"
    memory.cross_mode = "%s->%s" % (tx[0], rx[0])
    if tx[0] == "Tone":
        memory.rtone = tx[1]
    if rx[0] == "Tone":
        memory.ctone = rx[1]
    if tx[0] == "DTCS":
        memory.dtcs = tx[1]
    if rx[0] == "DTCS":
        memory.rx_dtcs = rx[1]
    memory.dtcs_polarity = (tx[2] or "N") + (rx[2] or "N")


def _encode_signals(record, signals):
    """Write (tx, rx) signalling, touching only the bytes each side uses."""
    for side, (kind, value, polarity) in zip(("tx", "rx"), signals):
        mode_at = 2 if side == "tx" else 0
        ctcss_at = 0x0A if side == "tx" else 0x0B
        dcs_at = 0x0C if side == "tx" else 0x0E
        if kind == "":
            record[9] = _set_bits(record[9], mode_at, 2, 0)
        elif kind == "Tone":
            if value not in _D578.CTCSS_CODES:
                raise errors.RadioError(
                    "%.1f Hz is not an AT-D168UV CTCSS tone" % value)
            record[9] = _set_bits(record[9], mode_at, 2, 1)
            record[ctcss_at] = _D578.CTCSS_CODES.index(value)
        else:
            if value not in chirp_common.ALL_DTCS_CODES:
                raise errors.RadioError("DCS %03i is not valid" % value)
            record[9] = _set_bits(record[9], mode_at, 2, 2)
            word = int(str(int(value)), 8) + (512 if polarity == "R" else 0)
            record[dcs_at:dcs_at + 2] = word.to_bytes(2, "little")


@directory.register
class AnyToneD168UVRadio(_BASE.AnyToneD878UVIIPlusRadio):
    """AnyTone AT-D168UV dual-band DMR handheld."""

    MODEL = "AT-D168UV"
    _model = "D168UV"
    _model_ids = ("D168UV",)
    _family = "D168UV"
    NEWCHIRP_WRITE_DISABLED = False
    # Ask the bridge to create a new channel before applying its options.
    NEWCHIRP_NEW_CHANNEL_EXTRAS = True

    @classmethod
    def get_prompts(cls):
        prompts = super().get_prompts()
        prompts.experimental = (
            "The AnyTone AT-D168UV driver is experimental. Reading has been "
            "checked against the official D168UV CPS 1.07. Writing uses the "
            "method of the D168UV Linux CPS and has been checked on one "
            "radio only. Save a backup with the AnyTone CPS first. "
            + WRITE_SCOPE
        )
        prompts.pre_download = (
            "1. Connect the radio's USB-C programming cable and turn the "
            "radio on.\n"
            "2. Close the AnyTone CPS if it is open.\n"
            "3. Start the read and leave the radio on until it finishes."
        )
        prompts.pre_upload = (
            "1. Make sure you have a backup read with the AnyTone CPS.\n"
            "2. Read the radio with NewChirp first and edit that image.\n"
            "3. Close the AnyTone CPS, keep the radio on and connected, "
            "and do not touch it until the write finishes. The radio "
            "restarts and is then read back.\n" + WRITE_SCOPE
        )
        return prompts

    # Where to save the radio's own contents before a write; set by the caller.
    newchirp_backup_path = None

    def __init__(self, pipe):
        self._baseline = None
        self._legacy = False
        self._restore = False
        self._option_cache = (None, {})
        super().__init__(pipe)

    def get_features(self):
        rf = super().get_features()
        rf.valid_power_levels = list(D168_POWER_LEVELS)
        rf.has_settings = True
        rf.has_cross = True
        rf.has_rx_dtcs = True
        rf.valid_tmodes = list(TONE_MODES)
        rf.valid_cross_modes = list(CROSS_MODES)
        rf.valid_tones = tuple(_D578.CTCSS_CODES)
        rf.valid_dtcs_codes = list(chirp_common.ALL_DTCS_CODES)
        # Frequencies are stored in 10 Hz units with no step field, and the
        # CPS keeps mixed-case names ("Channel 1"): without these CHIRP
        # refused 147.9875 MHz and upper-cased every name, so an upload
        # rewrote every name (found with the bridge upload test).
        rf.has_nostep_tuning = True
        rf.valid_characters = chirp_common.CHARSET_ASCII
        return rf

    # The image

    def _packed(self):
        return (IMAGE_MAGIC + _pack_blocks(self._sparse.blocks)
                + _pack_blocks(self._baseline or {})
                + (RESTORE_MARK if self._restore else b""))

    def process_mmap(self):
        data = self._mmap.get_packed()
        if len(data) == LEGACY_IMAGE_SIZE:
            self._load_legacy(data)
            return
        if data[:len(IMAGE_MAGIC)] != IMAGE_MAGIC:
            raise errors.RadioError("This is not an AT-D168UV image")
        blocks, position = _unpack_blocks(data, len(IMAGE_MAGIC))
        baseline, position = _unpack_blocks(data, position)
        self._restore = data[position:].startswith(RESTORE_MARK)
        self._sparse = _CP.Image(blocks=blocks)
        self._baseline = baseline
        self._legacy = False

    def _load_legacy(self, data):
        """Open a channels-and-zones image from an earlier NewChirp."""
        old = _D578._SparseImage()
        old.data = bytearray(data)
        image = _CP.Image()

        def store(address, content):
            for n in range(0, len(content), 16):
                image.blocks[address + n] = bytes(content[n:n + 16])

        channels = old.get("channel_bitmap", 0)
        zones = old.get("zone_bitmap", 0)
        store(_CP.CHANNEL_BITMAP, channels)
        store(_CP.ZONE_BITMAP, zones)
        for i in _CP.indices(channels)[:_D578.CHANNEL_COUNT]:
            store(_CP.channel_address(i), old.get("channels", i * 64, 64))
        for z in _CP.indices(zones)[:_D578.ZONE_COUNT]:
            store(_CP.zone_members_address(z),
                  old.get("zone_channels", z * 0x200, 0x200))
            store(_CP.zone_name_address(z), old.get("zone_names", z * 32, 32))
        self._sparse = image
        self._baseline = None
        self._legacy = True
        self._restore = False

    def save_mmap(self, filename):
        if self._sparse is not None and not self._legacy:
            self._mmap = memmap.MemoryMapBytes(self._packed())
        super().save_mmap(filename)

    # What the inherited D578UV code asks of an image

    def _bitmap(self, name, index):
        address = (_CP.CHANNEL_BITMAP if name == "channel_bitmap"
                   else _CP.ZONE_BITMAP)
        return bool(self._sparse.get(address + index // 8, 1)[0]
                    >> (index % 8) & 1)

    def _set_bitmap(self, name, index, enabled):
        address = (_CP.CHANNEL_BITMAP if name == "channel_bitmap"
                   else _CP.ZONE_BITMAP)
        _CP.set_bit(self._sparse, address, index, enabled)

    def _channel_record(self, number):
        return self._sparse.get(_CP.channel_address(number - 1), 0x40)

    def _set_channel_record(self, number, record):
        _CP.put(self._sparse, _CP.channel_address(number - 1), record)

    def _extension(self, number):
        return self._sparse.get(
            _CP.channel_address(number - 1) + 0x2000, 0x40)

    def _zone_name(self, index):
        if not self._bitmap("zone_bitmap", index):
            return ""
        return _CP.text(self._sparse.get(_CP.zone_name_address(index), 16))

    def _ensure_zone_blocks(self, index):
        """Hold the blocks of an unused zone, so it can be named or filled."""
        blocks = self._sparse.blocks
        for offset in (0, 16):
            blocks.setdefault(
                _CP.zone_name_address(index) + offset, bytes(16))
        for offset in range(0, 0x200, 16):
            blocks.setdefault(
                _CP.zone_members_address(index) + offset, b"\xff" * 16)

    def _set_zone_name(self, index, name):
        raw = str(name).encode("ascii", errors="replace")[:16]
        if raw == b"New zone" and not self._bitmap("zone_bitmap", index):
            return  # the placeholder shown for an unused zone
        self._ensure_zone_blocks(index)
        _CP.put(self._sparse, _CP.zone_name_address(index),
                raw.ljust(16, b"\x00"))

    def _zone_members(self, index):
        if not self._bitmap("zone_bitmap", index):
            return []
        return [i + 1 for i in _CP.member_list(
            self._sparse, _CP.zone_members_address(index), 250)]

    def _set_zone_members(self, index, members):
        members = [number - 1 for number in members[:_D578.ZONE_CHANNELS]]
        if members:
            self._ensure_zone_blocks(index)
            _CP.put_members(
                self._sparse, _CP.zone_members_address(index), 250, members)
        _CP.set_bit(self._sparse, _CP.ZONE_BITMAP, index, bool(members))

    # Radio I/O

    def _report(self, message, current, total):
        if not self.status_fn:
            return
        status = chirp_common.Status()
        status.msg = message
        status.cur = min(current, total)
        status.max = total
        self.status_fn(status)

    def _read_codeplug(self, message):
        """Read what the vendor CPS reads, in an open session."""
        estimate = sum(length for _at, length in _CP.FIXED) // 16 + 256
        image = _CP.Image(_Reader(
            self, lambda count: self._report(message, count, estimate)))
        _CP.read_everything(image)
        self._report(message, estimate, estimate)
        return image

    def sync_in(self):
        self._begin()
        try:
            image = self._read_codeplug("Reading AT-D168UV")
        finally:
            self._end()
        image.radio = None
        self._sparse = image
        self._baseline = dict(image.blocks)
        self._legacy = False
        self._restore = False
        self._mmap = memmap.MemoryMapBytes(self._packed())

    def _changed_blocks(self):
        return {
            address: data for address, data in self._sparse.blocks.items()
            if data != self._baseline.get(address)
        }

    def _merge(self, current):
        """What the radio should hold: ``current`` plus the changes here."""
        if self._restore:
            # A backup is written back whole. The radio erases records that
            # a write does not send again, so after a write (above all one
            # that stopped part way) it cannot be patched from what it holds.
            target = _CP.Image(blocks=dict(current.blocks))
            target.blocks.update(self._sparse.blocks)
            return target
        baseline = _CP.Image(blocks=self._baseline)
        for address, length, what in (
                (_CP.CHANNEL_BITMAP, 500, "Channels"),
                (_CP.ZONE_BITMAP, 32, "Zones")):
            stored = current.get(address, length)
            if stored not in (baseline.get(address, length),
                              self._sparse.get(address, length)):
                raise errors.RadioError(
                    "%s were added or deleted in the radio since this image "
                    "was read. Nothing was written. Read the radio again, "
                    "make the change, and write." % what)
        target = _CP.Image(blocks=dict(current.blocks))
        for address, data in self._changed_blocks().items():
            before = self._baseline.get(address)
            if before is None:
                target.blocks[address] = data
                continue
            if address not in target.blocks:
                target.blocks[address] = current.radio.read_block(address)
            block = bytearray(target.blocks[address])
            for n in range(16):
                if data[n] == before[n]:
                    continue
                if block[n] not in (before[n], data[n]):
                    raise errors.RadioError(
                        "The radio's data at %08X changed since this image "
                        "was read. Nothing was written. Read the radio "
                        "again, make the change, and write."
                        % (address + n))
                block[n] = data[n]
            target.blocks[address] = bytes(block)
        return target

    def _finalize(self, current, target):
        """Keep what points at zones pointing at the right place."""
        before = _CP.zone_numbers(current)
        zones = _CP.zone_numbers(target)
        if before and not zones:
            raise errors.RadioError(
                "The AT-D168UV needs at least one zone. Nothing was written.")
        for z in zones:
            address = _CP.zone_name_address(z)
            if not _CP.text(target.get(address, 16)):
                _CP.put(target, address,
                        ("Zone %i" % (z + 1)).encode().ljust(16, b"\x00"))
        for setting in _CP.SETTINGS:
            if setting.choices not in ("zone", "zone_or_off"):
                continue
            value = target.get(setting.address, 1)[0]
            if value in before and value not in zones:
                other = 255 if setting.choices == "zone_or_off" else zones[0]
                _CP.put(target, setting.address, bytes([other]))
        # The startup channel is a position in the startup zone.
        for zone_at, channel_at in ((_CP.BASE + 0xD8, _CP.BASE + 0xDA),
                                    (_CP.BASE + 0xD9, _CP.BASE + 0xDB)):
            z = current.get(zone_at, 1)[0]
            position = current.get(channel_at, 1)[0]
            if (z not in before or z not in zones
                    or target.get(zone_at, 1)[0] != z
                    or target.get(channel_at, 1)[0] != position):
                continue
            old = _CP.zone(current, z)[1]
            new = _CP.zone(target, z)[1]
            if old != new and position < len(old):
                kept = old[position]
                _CP.put(target, channel_at, bytes(
                    [new.index(kept) if kept in new else 255]))
        if not self._restore:
            _CP.keep_selection(current, target)
            return
        # A backup says which channel was selected in each zone. Working it
        # out from a half-written radio would get it wrong.
        for table in _CP.ZONE_SELECTED:
            _CP.put(target, table, self._sparse.get(table, 500))

    def _reconnect(self):
        """Open a new session once the radio has restarted."""
        deadline = time.monotonic() + RECONNECT_SECONDS
        while True:
            try:
                # The USB port goes away while the radio restarts.
                if hasattr(self.pipe, "open"):
                    self.pipe.close()
                    self.pipe.open()
                self._begin()
                return
            except (OSError, errors.RadioError) as error:
                if time.monotonic() > deadline:
                    raise errors.RadioError(
                        "The data was written, but the radio did not answer "
                        "for the read-back (%s). Switch it off and on, read "
                        "it, and check the changes." % error)
                time.sleep(1)

    def sync_out(self):
        if self._sparse is None:
            raise errors.RadioError("No AnyTone codeplug data loaded")
        if self._legacy or self._baseline is None:
            raise errors.RadioError(
                "This image was saved by an earlier NewChirp and does not "
                "hold the whole codeplug. Read the radio again, then make "
                "the change. Nothing was sent to the radio.")
        self._newchirp_blocks_written = 0
        if not self._restore and not self._changed_blocks():
            return

        self._begin()
        try:
            current = self._read_codeplug("Reading AT-D168UV before writing")
            try:
                _CP.check_shape(self._sparse if self._restore else current)
            except ValueError as error:
                raise errors.RadioError("%s Nothing was written." % error)
            target = self._merge(current)
            # A half-written radio says nothing useful about where things were.
            self._finalize(self._sparse if self._restore else current, target)
            wanted = _CP.read_set(target)
            addresses = _CP.write_set(wanted)
            for address in addresses:  # not all of it is part of a read
                current.get(address, 16)
                target.blocks.setdefault(address, current.blocks[address])
            if all(current.blocks.get(a) == target.blocks[a]
                   for a in addresses):
                addresses = []
            if addresses and self.newchirp_backup_path:
                self._save_backup(current, target)
            for position, address in enumerate(addresses, 1):
                try:
                    self._write(address, target.blocks[address])
                except (OSError, errors.RadioError) as error:
                    raise errors.RadioError(
                        "Writing stopped part way (%s). Keep the radio on, "
                        "read it again and check it. %s"
                        % (error, self._restore_advice()))
                if position % 32 == 0 or position == len(addresses):
                    self._report("Writing AT-D168UV", position, len(addresses))
        finally:
            self._end()

        current.radio = None
        target.radio = None
        if addresses:
            self._verify(target, addresses)
        self._newchirp_blocks_written = len(addresses)
        # The image now matches the radio.
        image = _CP.read_set(target)
        self._sparse = image
        self._baseline = dict(image.blocks)
        self._restore = False

    def _save_backup(self, current, target):
        """Save what the radio holds now, before anything is sent.

        The file records ``target`` as its baseline, so opening it and writing
        it back reverses exactly this write, also one that stopped part way.
        """
        path = self.newchirp_backup_path
        kept = self._sparse, self._baseline, self._mmap, self._restore
        # CHIRP adds the radio's identity only to a name ending in .img.
        partial = path + ".partial.img"
        try:
            self._sparse = _CP.Image(blocks=dict(current.blocks))
            self._baseline = dict(target.blocks)
            self._restore = True
            self.save_mmap(partial)
            os.chmod(partial, 0o600)
            os.replace(partial, path)
        except Exception as error:  # CHIRP raises a plain Exception
            raise errors.RadioError(
                "Could not save a backup of the radio (%s). Nothing was "
                "written." % error)
        finally:
            self._sparse, self._baseline, self._mmap, self._restore = kept

    def _restore_advice(self):
        if not self.newchirp_backup_path:
            return "Restore your AnyTone CPS backup if needed."
        return ("To put the old contents back, open NewChirp's backup %s and "
                "write it, or restore your AnyTone CPS backup."
                % self.newchirp_backup_path)

    def _verify(self, target, addresses):
        self._reconnect()
        try:
            wrong = []
            for position, address in enumerate(addresses, 1):
                if self._read(address, 16) != target.blocks[address]:
                    wrong.append(address)
                if position % 32 == 0 or position == len(addresses):
                    self._report("Checking AT-D168UV", position,
                                 len(addresses))
        finally:
            self._end()
        if wrong:
            raise errors.RadioError(
                "Written, but %i blocks read back differently (first at "
                "%08X). Read the radio again and check it. %s"
                % (len(wrong), wrong[0], self._restore_advice()))

    # Channels

    def get_memory(self, number):
        memory = super().get_memory(number)
        if memory.empty:
            return memory
        record = self._channel_record(number)
        memory.power = D168_POWER_LEVELS[_bit(record[8], 2, 2)]
        signals = _signals(record)
        if signals is None:
            # Shown as no tone; the bytes are kept unless the user sets a
            # tone on this channel.
            memory.tmode = ""
        else:
            _apply_signals(memory, signals)
        if not self._legacy:
            memory.extra = self._channel_extras(number, record)
        return memory

    def _cached(self, key, build):
        """Choices built from lists NewChirp does not edit, per image."""
        image, cache = self._option_cache
        if image is not self._sparse:
            cache = {}
            self._option_cache = (self._sparse, cache)
        if key not in cache:
            cache[key] = build()
        return cache[key]

    def _contacts(self):
        return self._cached(
            "contacts", lambda: _CP.contact_numbers(self._sparse))

    def _contact_options(self, index):
        def build():
            options = {0xFFFFFFFF: "None"}
            for i in self._contacts():
                options[i] = "%i: %s" % (
                    i + 1, _CP.contact(self._sparse, i)[0])
            return options
        options = dict(self._cached("contact_options", build))
        options.setdefault(index, "(%i)" % index)
        return options

    def _extra_options(self, record):
        """{key: (label, byte, mask, {stored: text}, stored)}."""
        found = {}
        for key, label, at, mask, choices in _CP.EXTRA:
            stored = (record[at] & mask) >> ((mask & -mask).bit_length() - 1)
            options = dict(self._cached(
                key, lambda: _CP.extra_choices(self._sparse, choices)))
            options.setdefault(stored, "(%i)" % stored)
            found[key] = (label, at, mask, options, stored)
        return found

    def _channel_extras(self, number, record):
        extra = RadioSettingGroup("extra", "Extra")

        def add(key, label, value):
            setting = RadioSetting(key, label, value)
            # The codec calls the channel's contact and color codes by
            # shorter names than the fields here.
            name = {"color_code": "rx_cc", "tx_color_code": "tx_cc",
                    "time_slot": "slot", "tx_contact": "contact"}.get(key, key)
            if name in _CP.DIGITAL_ONLY:
                setting.set_doc("Used on digital and mixed channels only.")
            elif name in _CP.ANALOG_ONLY:
                setting.set_doc("Used on analog and mixed channels only.")
            extra.append(setting)

        def choice(key, label, options, stored):
            names = list(options.values())
            add(key, label, RadioSettingValueList(
                names, current_index=list(options).index(stored)))

        choice("channel_type", "Channel type (CPS)",
               dict(enumerate(CHANNEL_TYPES)), _bit(record[8], 0, 2))
        for key, label, value in (
                ("color_code", "RX color code (DMR)", record[0x20]),
                ("tx_color_code", "TX color code (DMR)",
                 self._extension(number)[3])):
            add(key, label, RadioSettingValueInteger(
                0, max(15, value), value))
        choice("time_slot", "Time slot (DMR)", {0: "1", 1: "2"},
               _bit(record[0x21], 0))
        contact = int.from_bytes(record[0x14:0x18], "little")
        if len(self._contacts()) <= CONTACT_CHOICE_LIMIT:
            choice("tx_contact", "TX contact (DMR)",
                   self._contact_options(contact), contact)
        else:
            number = contact + 1 if contact in self._contacts() else 0
            add("tx_contact_number", "TX contact number (DMR)",
                RadioSettingValueInteger(0, 10000, number))
        for key, (label, _at, _mask, options, stored) in (
                self._extra_options(record).items()):
            choice(key, label, options, stored)
        return extra

    def set_memory(self, memory):
        if self._sparse is None:
            raise errors.RadioError("No AnyTone codeplug data loaded")
        number = memory.number
        if not 1 <= number <= _D578.CHANNEL_COUNT:
            raise errors.InvalidMemoryLocation(
                "Channel number must be between 1 and %i"
                % _D578.CHANNEL_COUNT)
        used = self._bitmap("channel_bitmap", number - 1)
        if memory.empty:
            if used:
                self._delete_channel(number)
            return
        if used:
            self._edit_channel(memory)
            return
        if self._legacy:
            raise chirp_common.ImmutableValueError(
                "Adding channels needs a new read of the radio; channel %i "
                "was not added." % number)
        before = dict(self._sparse.blocks)
        try:
            self._create_channel(number)
            self._edit_channel(memory)
        except BaseException:
            self._sparse.blocks = before
            raise

    def _create_channel(self, number):
        """A new channel: a copy of the first one, with its options reset."""
        numbers = _CP.channel_numbers(self._sparse)
        if not numbers:
            raise errors.RadioError(
                "Create at least one channel with the AnyTone CPS first")
        source = _CP.channel_address(numbers[0])
        record = bytearray(self._sparse.get(source, 0x40))
        extension = bytearray(self._sparse.get(source + 0x2000, 0x40))
        for key, _label, at, mask, _choices in _CP.EXTRA:
            value = EXTRA_DEFAULTS.get(key, 0)
            if key == "radio_id":
                value = (_CP.radio_id_numbers(self._sparse) or [0])[0]
            shift = (mask & -mask).bit_length() - 1
            record[at] = record[at] & ~mask | value << shift
        record[8] &= 0x10           # simplex, analog, low power
        record[9] &= 0xF0           # no tone signalling
        record[0x14:0x18] = bytes(4)
        record[0x20] = 1            # color code 1
        record[0x21] &= ~1          # time slot 1
        record[0x23:0x33] = bytes(16)
        extension[3] = 1
        address = _CP.channel_address(number - 1)
        _CP.new_block(self._sparse, address, record)
        _CP.new_block(self._sparse, address + 0x2000, extension)
        self._set_bitmap("channel_bitmap", number - 1, True)

    def _delete_channel(self, number):
        """Remove a channel, also from zones and scan lists."""
        index = number - 1
        image = self._sparse
        if _CP.channel_numbers(image) == [index]:
            raise errors.RadioError("The last channel cannot be deleted")
        scans = []
        for n in _CP.scanlist_numbers(image):
            base = _CP.scanlist_address(n)
            members = _CP.member_list(image, base + 0x20, 50)
            if index in members:
                members = [m for m in members if m != index]
                if not members:
                    raise errors.RadioError(
                        "Scan list %i would be empty; give it another "
                        "channel with the AnyTone CPS first" % (n + 1))
                scans.append((base + 0x20, members))
        for address, members in scans:
            _CP.put_members(image, address, 50, members)
        for n in _CP.scanlist_numbers(image):
            for _key, _label, at in _CP.PRIORITY:
                address = _CP.scanlist_address(n) + at
                if int.from_bytes(image.get(address, 2),
                                  "little") == index + 1:
                    _CP.put(image, address, b"\xff\xff")
        for z in _CP.zone_numbers(image):
            members = self._zone_members(z)
            if number in members:
                self._set_zone_members(
                    z, [item for item in members if item != number])
        self._set_bitmap("channel_bitmap", index, False)

    def _edit_channel(self, memory):
        number = memory.number
        old_record = bytes(self._channel_record(number))
        old = self.get_memory(number)
        record = bytearray(old_record)

        # Frequency, duplex and offset (bytes 0-7, byte 8 bits 6-7).
        if (memory.freq, memory.duplex, memory.offset if memory.duplex
                else 0) != (old.freq, old.duplex,
                            old.offset if old.duplex else 0):
            if memory.duplex not in ("", "+", "-"):
                raise errors.RadioError(
                    "Duplex %r is not supported" % memory.duplex)
            if memory.freq % 10:
                raise errors.RadioError(
                    "Frequency must be a multiple of 10 Hz")
            record[0:4] = _D578._bcd_encode(memory.freq // 10)
            repeater = 0
            if memory.duplex in ("+", "-") and memory.offset:
                if memory.offset % 10:
                    raise errors.RadioError(
                        "Offset must be a multiple of 10 Hz")
                record[4:8] = _D578._bcd_encode(abs(memory.offset) // 10)
                repeater = 1 if memory.duplex == "+" else 2
            # Simplex keeps the stored offset bytes: the radio ignores
            # them when the repeater bits are 0 (the CPS leaves 0.1 MHz).
            record[8] = _set_bits(record[8], 6, 2, repeater)

        # Mode family and bandwidth (byte 8 bits 0-1 and 4). A changed CPS
        # channel type wins over the mode it was shown with.
        channel_type = self._chosen(
            memory, "channel_type", dict(enumerate(CHANNEL_TYPES)))
        if channel_type not in (None, _bit(record[8], 0, 2)):
            record[8] = _set_bits(record[8], 0, 2, channel_type)
        if memory.mode != old.mode:
            if memory.mode not in ("FM", "NFM", "DMR"):
                raise errors.RadioError("Mode %r is not supported"
                                        % memory.mode)
            kind = _bit(record[8], 0, 2)
            if memory.mode == "DMR":
                if kind not in (1, 3):
                    record[8] = _set_bits(record[8], 0, 2, 1)
            else:
                if kind not in (0, 2):
                    record[8] = _set_bits(record[8], 0, 2, 0)
                record[8] = _set_bits(record[8], 4, 1,
                                      int(memory.mode == "FM"))
        # A channel that becomes digital only is 12.5 kHz: DMR has no other
        # width (the Linux CPS does the same).
        if _bit(record[8], 0, 2) == 1 and _bit(old_record[8], 0, 2) != 1:
            record[8] = _set_bits(record[8], 4, 1, 0)

        # Power (byte 8 bits 2-3), matched by label: the levels carry no
        # wattage, so CHIRP's numeric PowerLevel equality cannot tell
        # them apart.
        power = str(memory.power) if memory.power is not None else ""
        if power and power != str(old.power):
            if power not in POWER_LABELS:
                raise errors.RadioError("Power %r is not supported" % power)
            record[8] = _set_bits(record[8], 2, 2, POWER_LABELS.index(power))

        # Tones (byte 9 bits 0-3, bytes 0x0A-0x0F). Unchanged signalling
        # keeps every byte, including tones stored but not in use.
        wanted = _memory_signals(memory)
        current = _signals(old_record)
        if current is None:
            current = (("", None, None), ("", None, None))
        if wanted != current:
            _encode_signals(record, wanted)

        # Name (0x23-0x32).
        name = str(memory.name).rstrip()
        if name != old.name:
            raw = name.encode("ascii", errors="replace")[:16]
            record[0x23:0x33] = raw.ljust(16, b"\x00")

        if self._legacy:
            self._set_channel_record(number, bytes(record))
            return

        # CPS options. Each is written only when its value differs.
        options = self._extra_options(old_record)
        for key, (_label, at, mask, choices, stored) in options.items():
            value = self._chosen(memory, key, choices)
            if value in (None, stored):
                continue
            shift = (mask & -mask).bit_length() - 1
            record[at] = record[at] & ~mask | value << shift
        # The vendor CPS drops these combinations, so do not create them.
        if record != old_record and record[9] & 0x10:
            reverse_changed = (record[9] & 0x90 != old_record[9] & 0x90
                               or record[0x19] != old_record[0x19])
            if reverse_changed and record[9] & 0x80:
                raise errors.RadioError(
                    "Reverse and talk around cannot both be on")
            if reverse_changed and record[0x19] & 0x70:
                raise errors.RadioError(
                    "Reverse needs the carrier squelch mode")
        slot = self._chosen(memory, "time_slot", {0: "1", 1: "2"})
        if slot is not None:
            record[0x21] = _set_bits(record[0x21], 0, 1, slot)
        stored = int.from_bytes(record[0x14:0x18], "little")
        contact = self._chosen(
            memory, "tx_contact", self._contact_options(stored))
        typed = self._number(memory, "tx_contact_number")
        if typed is not None and typed != (
                stored + 1 if stored in self._contacts() else 0):
            if typed - 1 not in self._contacts():
                raise errors.RadioError("There is no contact %i" % typed)
            contact = typed - 1
        if contact is not None:
            record[0x14:0x18] = contact.to_bytes(4, "little")
        color = self._number(memory, "color_code")
        if color is not None:
            record[0x20] = color
        self._set_channel_record(number, bytes(record))
        color = self._number(memory, "tx_color_code")
        if color is not None:
            _CP.put(self._sparse,
                    _CP.channel_address(number - 1) + 0x2003, bytes([color]))

    @staticmethod
    def _value(memory, name):
        try:
            return memory.extra[name].value
        except (AttributeError, KeyError, TypeError):
            return None

    def _chosen(self, memory, name, options):
        """The stored value of the option the memory asks for, or None."""
        value = self._value(memory, name)
        if value is None:
            return None
        for stored, label in options.items():
            if label == str(value):
                return stored
        raise errors.RadioError(
            "%r is not a valid %s" % (str(value), name.replace("_", " ")))

    def _number(self, memory, name):
        value = self._value(memory, name)
        return None if value is None else int(value)

    # Radio settings

    def _setting_rows(self):
        """(element name, tab, label, current text, choices, apply)."""
        image = self._sparse
        own = _CP.settings(image)
        for key, label, width in (
                ("call", "Call sign", 16), ("dmr_id", "DMR ID", 8),
                ("line1", "Power-on text line 1", 14),
                ("line2", "Power-on text line 2", 14)):
            yield (key, "Station", label, own[key], width,
                   lambda value, key=key: _CP.set_settings(
                       image, dict(_CP.settings(image), **{key: value})))
        for setting in _CP.SETTINGS:
            if setting.address & ~15 not in image.blocks:
                continue
            current = _CP.setting_value(image, setting)
            choices = list(_CP.setting_choices(image, setting).values())
            if current not in choices:
                choices.append(current)
            yield ("s%08x_%02x" % (setting.address, setting.mask or 0),
                   setting.tab, setting.label, current, choices,
                   lambda value, setting=setting: _CP.set_setting(
                       image, setting, value))
        for key, title, address in _CP.TONE_GROUPS:
            values = _CP.tones(image, address)
            for n, pair in enumerate(values):
                for part, unit in enumerate(("Hz", "ms")):
                    def apply(value, address=address, n=n, part=part):
                        new = [list(p) for p in _CP.tones(image, address)]
                        new[n][part] = value
                        _CP.set_tones(image, address, new)
                    yield ("tone_%s_%i_%s" % (key, n, unit), "Custom tones",
                           "%s %i (%s)" % (title, n + 1, unit),
                           pair[part], 5, apply)

    def _aprs_sections(self):
        image = self._sparse
        numbers = _CP.channel_numbers(image)

        def name(i):
            return _CP.text(image.get(_CP.channel_address(i) + 0x23, 16))

        return _APRS.sections(image, _CP.CTCSS, name, numbers)

    def _aprs_rows(self):
        for part, (title, fields) in enumerate(self._aprs_sections()):
            for n, field in enumerate(fields):
                current = field.get(self._sparse)
                if field.choices:
                    choices = list(field.choices)
                    if current not in choices:
                        choices.append(current)
                else:
                    choices = 64  # the field itself checks what is typed

                def apply(value, part=part, n=n):
                    self._aprs_sections()[part][1][n].set(self._sparse, value)

                yield ("aprs_%i_%i" % (part, n), "APRS: %s" % title,
                       field.label, current, choices, apply)

    def _all_setting_rows(self):
        for name, tab, label, current, choices, apply in (
                list(self._setting_rows()) + list(self._aprs_rows())):
            if not isinstance(choices, list):
                # Show stray bytes in a text field instead of failing.
                current = "".join(
                    c if c in chirp_common.CHARSET_ASCII else "?"
                    for c in current)
            yield name, tab, label, current, choices, apply

    def get_settings(self):
        if self._sparse is None or self._legacy:
            return RadioSettings()
        groups = {}
        for name, tab, label, current, choices, _apply in (
                self._all_setting_rows()):
            group = groups.get(tab)
            if group is None:
                group = groups[tab] = RadioSettingGroup(
                    "tab%i" % len(groups), tab)
            if isinstance(choices, list):
                value = RadioSettingValueList(
                    choices, current_index=choices.index(current))
            else:
                value = RadioSettingValueString(
                    0, max(choices, len(current)), current, autopad=False,
                    charset=chirp_common.CHARSET_ASCII)
            group.append(RadioSetting(name, label, value))
        return RadioSettings(*groups.values())

    def set_settings(self, settings):
        if self._sparse is None or self._legacy:
            raise errors.RadioError("Read the radio again to edit settings")
        wanted = {}

        def walk(element):
            if isinstance(element, RadioSetting):
                wanted[element.get_name()] = str(element.value).rstrip()
                return
            for child in element:
                walk(child)

        walk(settings)
        # Compare with what was shown, before anything changes: the choices
        # of a startup channel depend on the startup zone.
        changes = [
            (label, wanted[name], apply)
            for name, _tab, label, current, _choices, apply in (
                self._all_setting_rows())
            if name in wanted and wanted[name] != current.rstrip()
        ]
        self._option_cache = (None, {})  # radio ID names may change
        before = dict(self._sparse.blocks)
        for label, value, apply in changes:
            try:
                apply(value)
            except (ValueError, UnicodeError) as error:
                self._sparse.blocks.clear()
                self._sparse.blocks.update(before)
                raise errors.RadioError("%s: %s" % (label, error))
