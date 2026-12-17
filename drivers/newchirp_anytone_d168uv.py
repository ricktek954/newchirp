# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental AnyTone AT-D168UV driver with a controlled channel write.

The D168UV uses the AnyTone serial session shared with the D578UV and
D878UV (PROGRAM -> QX06, 02 -> "I" model[7] bands version 06, 16-byte R/W
frames, END) at 115200 8N1, through an STM32 USB virtual COM port
(2E3C:5740), and the D878UV conventional channel and zone map. Evidence:

- Official AnyTone package "D168UV V1.07 official release 250614"
  (BridgeCom; ZIP SHA-256
  a517795a49beead86dea25f16009343e1bf08c6c73ec0a1e59972b7fd9b3f7ef), CPS
  installer D168UV_Setup_1.07.exe (SHA-256
  68c2a58a6e3e738b993d431a8d99c4261b12fa47ec0b349ad9238885626fcef1),
  D168UV.exe (VB6, SHA-256
  184db500c2c77c82914fdafe3d19bc68a201a6a5ca8d4b0d98278376036ea8c5):
  holds the "D168UV" model string and, as code constants, the
  channel-bitmap (0x024C1500), zone-bitmap (0x024C1300) and zone-name
  (0x02540000) addresses, plus the D168-only 0x02504800 and 0x025C2000.
  The CPS write path is described in docs/ANYTONE_D168UV_PROTOCOL.md.
- QDMR commit fb9c96af53f646c0706fa360209b2e0e6cd79a08: anytone_interface.cc
  maps "D168UV" through AnytoneSTM32Interface, whose session is the shared
  AnytoneInterface code; D168UVCodeplug inherits D878UVCodeplug's channel
  banks, channel bitmap and zones, adding only a DMR CRC bit (byte 34 bit 3),
  settings differences, fixed-location names and two unknown blocks.
- Physical read of a factory-reset radio matched the owner's CPS v1.07
  channel export on 8 channels (2026-12-16, mailbox UIDs 1488/1491).

Controlled write (experimental, not yet confirmed on a radio):

- Only the 64-byte records of channels the radio already holds are
  written. The channel bitmap, the per-channel extension records
  (channel + 0x2000: TX color code, 5-tone IDs), zones, zone A/B channel
  lists, scan lists, contacts and settings are never written.
- Before the first write frame the driver re-reads the radio's identity and
  channel bitmap and refuses unless the bitmap equals the image's, so a
  record can only land in a slot the radio already uses.
- Adding a channel to an empty slot and deleting a channel are refused
  (the CPS also writes the extension record and zone/scan references for
  those). Zones are read-only. The DMR color code is read-only because the
  radio keeps a separate TX color code in the extension record.
- Every field group the user did not change keeps its original bytes, so
  mixed A+D channels, CPS defaults and fields NewChirp does not decode are
  preserved byte for byte.
"""

import importlib
import importlib.util
import os
import sys

from chirp import chirp_common, directory, errors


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
    "NewChirp writes only the channel records of channels already in the "
    "radio. Channel slots, zones, scan lists, contacts, color codes and "
    "radio settings are left as they are."
)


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


class D168UVZoneModel(chirp_common.MTOBankModel):
    """Zones shown read-only: the controlled write does not write them."""

    def __init__(self, radio):
        super().__init__(radio, "Zones")

    get_num_mappings = _D578.D578UVZoneModel.get_num_mappings
    get_mappings = _D578.D578UVZoneModel.get_mappings
    get_mapping_memories = _D578.D578UVZoneModel.get_mapping_memories
    get_memory_mappings = _D578.D578UVZoneModel.get_memory_mappings


@directory.register
class AnyToneD168UVRadio(_BASE.AnyToneD878UVIIPlusRadio):
    """AnyTone AT-D168UV dual-band DMR handheld."""

    MODEL = "AT-D168UV"
    _model = "D168UV"
    _model_ids = ("D168UV",)
    _family = "D168UV"
    NEWCHIRP_WRITE_DISABLED = False

    @classmethod
    def get_prompts(cls):
        prompts = super().get_prompts()
        prompts.experimental = (
            "The AnyTone AT-D168UV driver is experimental. It reads "
            "conventional channels and zones over the AnyTone serial "
            "protocol, matched against the official D168UV CPS 1.07 and a "
            "physical read. Writing is a controlled test: it only changes "
            "channels already in the radio and has not yet been confirmed "
            "on a real radio. Save a backup with the AnyTone CPS first. "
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
            "2. Read the radio with NewChirp first and edit that image; "
            "adding or deleting channels and editing zones is not "
            "supported yet.\n"
            "3. Close the AnyTone CPS, keep the radio on and connected, "
            "and do not touch it until the write finishes.\n"
            + WRITE_SCOPE
        )
        return prompts

    def __init__(self, pipe):
        self._baseline = None
        super().__init__(pipe)

    def get_features(self):
        rf = super().get_features()
        rf.valid_power_levels = list(D168_POWER_LEVELS)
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

    def get_bank_model(self):
        return D168UVZoneModel(self)

    def _snapshot(self):
        self._baseline = bytes(self._sparse.data) if self._sparse else None

    def process_mmap(self):
        super().process_mmap()
        self._snapshot()

    def sync_in(self):
        super().sync_in()
        self._snapshot()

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
        for setting in memory.extra:
            if setting.get_name() == "color_code":
                setting.value.set_mutable(False)
                setting.set_doc(
                    "Read-only: the AT-D168UV also stores a separate TX "
                    "color code that NewChirp does not write yet.")
        from chirp.settings import RadioSetting, RadioSettingValueList
        channel_type = RadioSettingValueList(
            CHANNEL_TYPES, current_index=_bit(record[8], 0, 2))
        channel_type.set_mutable(False)
        memory.extra.append(RadioSetting(
            "channel_type", "Channel type (CPS)", channel_type))
        return memory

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
            if not used:
                return
            raise errors.RadioError(
                "Deleting channels is not supported yet on the AT-D168UV; "
                "channel %i was left in the radio. Delete it with the "
                "AnyTone CPS." % number)
        if not used:
            raise chirp_common.ImmutableValueError(
                "Adding channels is not supported yet on the AT-D168UV; "
                "channel %i was not written. Create the channel with the "
                "AnyTone CPS, read the radio again, then edit it here."
                % number)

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

        # Mode family and bandwidth (byte 8 bits 0-1 and 4).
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

        # Editable extras; the color code stays as read.
        extra = self._extra
        record[9] = _set_bits(
            record[9], 5, 1, int(bool(extra(memory, "rx_only",
                                            bool(_bit(record[9], 5))))))
        record[9] = _set_bits(
            record[9], 7, 1, int(bool(extra(memory, "talkaround",
                                            bool(_bit(record[9], 7))))))
        record[0x21] = _set_bits(
            record[0x21], 0, 1,
            int(extra(memory, "time_slot", _bit(record[0x21], 0))))
        contact = int(extra(memory, "tx_contact",
                            int.from_bytes(record[0x14:0x18], "little")))
        record[0x14:0x18] = contact.to_bytes(4, "little")
        record[0x1C] = min(255, int(extra(memory, "rx_group",
                                          record[0x1C])))

        self._set_channel_record(number, bytes(record))

    def _changed_outside_channel_records(self):
        """Name any region the controlled write does not cover that changed."""
        if self._baseline is None:
            return []
        changed = []
        for name, _size in _D578._SparseImage.BLOCKS:
            if name == "channels":
                continue
            offset, size = self._sparse.offsets[name]
            if (bytes(self._sparse.data[offset:offset + size])
                    != self._baseline[offset:offset + size]):
                changed.append(name)
        return changed

    def sync_out(self):
        if self._sparse is None:
            raise errors.RadioError("No AnyTone codeplug data loaded")
        changed = self._changed_outside_channel_records()
        if changed:
            raise errors.RadioError(
                "The AT-D168UV write only changes existing channels, but "
                "this image also changes %s. Nothing was sent to the radio."
                % ", ".join(name.replace("_", " ") for name in changed))
        image_bitmap = self._sparse.get(
            "channel_bitmap", 0, _D578.CHANNEL_BITMAP_SIZE)
        used = [
            number for number in range(1, _D578.CHANNEL_COUNT + 1)
            if self._bitmap("channel_bitmap", number - 1)
        ]
        self._begin()
        try:
            radio_bitmap = self._read(
                _D578.CHANNEL_BITMAP_ADDRESS, _D578.CHANNEL_BITMAP_SIZE)
            if radio_bitmap != image_bitmap:
                raise errors.RadioError(
                    "The channels in the radio differ from this image "
                    "(channels were added or deleted since it was read). "
                    "Nothing was written. Read the radio again, make the "
                    "change, and write.")
            status = chirp_common.Status()
            status.max = max(len(used), 1)
            status.msg = "Writing AT-D168UV channels"
            for position, number in enumerate(used, 1):
                self._write(self._channel_address(number),
                            self._channel_record(number))
                if self.status_fn:
                    status.cur = position
                    self.status_fn(status)
        finally:
            self._end()
        self._snapshot()
