# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# Credit: the protocol description and the channel/zone field map start
# from the contributor's MIT-licensed Massi CPS
# (https://github.com/massieffect/ailunce-hd2-cps, reference commit
# 735391dc2048feffd106f3fc9eb4b3dd5f7a62bd: PROTOCOL.md,
# src/protocol/rdtp.ts, src/codeplug/layout.ts, src/codeplug/hd2.ts).
# This module is an independent Python implementation, checked against the
# official Retevis/Ailunce CPS; no Massi CPS code is copied. The Massi CPS
# copyright and MIT permission notice are in that project's LICENSE file
# (SHA-256 56cb4f35632e550e485600fc49f8169b7773cb47c10e38e0b3af3c8deb04e7e1)
# and apply to the material taken from it.

"""Experimental, read-only Ailunce HD2 (V3 firmware) driver.

The HD2 speaks the Retevis "RDTP" codeplug protocol at 115200 8N1. Every
frame, in both directions, is::

    "RDTP" 01 00 00 00 00 00 00 00  len(u16 LE)  body[len]  crc  FF

with crc = CRC-16/ARC (poly 0xA001 reflected, init 0) over the bytes before
it, sent low byte first. The codeplug is read by data type in 1024-byte
pages; see docs/AILUNCE_HD2_PROTOCOL.md for every exchange.

Sources:

- The contributor's MIT-licensed Massi CPS (commit 735391d, see the notice
  above), whose author reports full read, write and power-cycle read-back
  on a stock V3.1.9 radio. It is the starting point for the frame, CRC,
  block table and channel/zone field map.
- The official Retevis/Ailunce CPS "RetevisCps_Client_V1-4-7_X86"
  (installer SHA-256
  a17bb4bd4ea99a4b3f673d01d5cc0fabf1c0159b17162323352a3779be183703,
  linked from ailunce.com's HD2 software page), analysed statically. It
  settles the points the Massi CPS leaves open or differs on: the
  handshake carries a 9-byte read-password field, replies are checked by
  type and status byte, reads are retried five times, every session ends
  with a type-111 request, list blocks are addressed through their index
  table, analog bandwidth 1 is 12.5 kHz and 3 is 25 kHz, and the CTCSS/DCS
  words (bytes 24-25 and 27-28) and the TX-contact field (bytes 39-41) are
  big-endian. Decoding the contributor's own sample read that way turns
  every tone into a standard CTCSS value and every TX contact into one of
  the radio's contacts; the little-endian reading did not.

Read-only: nothing here writes to the radio until a physical read has been
compared with the official CPS and a single-channel write is traced and
tested. Encryption keys, passwords and settings blocks are never read.
"""

import logging
import struct
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettings,
    RadioSettingValueBoolean,
    RadioSettingValueInteger,
    RadioSettingValueList,
    RadioSettingValueString,
)

LOG = logging.getLogger(__name__)

IMAGE_SIZE = 1065300
PAGE = 1024
RADIO_ID = b"HD2  "

# Data type -> (offset in the assembled image, block length). Offsets are
# the official CPS's NewFileAddrReadEnum and the Massi CPS layout.ts; the
# lengths are the gaps between them and the CPS ByteModel sizes.
T_INFO, T_VERSION, T_ZONES, T_CHANNELS = 3, 4, 7, 8
T_SCANS, T_RADIO_IDS, T_CONTACTS, T_RX_GROUPS = 11, 30, 32, 33
T_END = 111
BLOCKS = {
    T_INFO: (14, 68),
    T_VERSION: (82, 10),
    T_ZONES: (240, 3202),
    T_CHANNELS: (3442, 198002),
    T_SCANS: (201644, 3618),
    T_RADIO_IDS: (205346, 770),
    T_CONTACTS: (206116, 350002),
    T_RX_GROUPS: (556118, 69502),
}
# Read in the official CPS's order (NewCloneTypeEnum); types this driver
# does not show (settings, VFO, DMR basics, encryption keys, quick text,
# one-touch, alarms, DTMF, FM) are not read at all.
READ_ORDER = (T_INFO, T_VERSION, T_ZONES, T_CHANNELS, T_SCANS,
              T_RADIO_IDS, T_CONTACTS, T_RX_GROUPS)

# List blocks: [u16 count][max x u16 slot index][max x record].
CHANNEL_MAX, CHANNEL_SIZE = 3000, 64
CONTACT_MAX, CONTACT_SIZE = 5000, 68
RX_GROUP_MAX, RX_GROUP_SIZE = 250, 276
SCAN_MAX, SCAN_SIZE = 16, 224
RADIO_ID_MAX, RADIO_ID_SIZE = 32, 22
ZONE_INDEX = 64
# Stock firmware: 64 zones of 48 bytes (16 channels). The MassiOS custom
# firmware keeps the 64-entry index and the block size but uses 80-byte
# zones of 32 channels (at most 38 fit). Reading either is harmless.
ZONE_LAYOUTS = (
    ("stock", 48, 16, 64),
    ("MassiOS 32-channel", 80, 32, 38),
)

HANDSHAKE_TRIES = 15        # official CPS Handshake loop
HANDSHAKE_WAIT = 1.0        # HandShakeDone: 10 x 100 ms
HANDSHAKE_GAP = 0.06
READ_TRIES = 5              # GetPacketBytes: 5 sends
READ_WAIT = 2.5             # 50 x 50 ms per send

POWER_LEVELS = [
    chirp_common.PowerLevel("Extra Low"),
    chirp_common.PowerLevel("Low"),
    chirp_common.PowerLevel("Middle"),
    chirp_common.PowerLevel("High"),
]
ADMIT = ["Always", "Color code match", "Channel free", "Receive only"]
TONES = (62.5,) + tuple(chirp_common.TONES)


def crc16(data):
    """CRC-16/ARC: reflected poly 0xA001, init 0 (check 0xBB3D)."""
    crc = 0
    for byte in bytes(data):
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def frame(body):
    body = bytes(body)
    prefix = (b"RDTP\x01" + b"\x00" * 7 + struct.pack("<H", len(body))
              + body)
    crc = crc16(prefix)
    return prefix + bytes([crc & 0xFF, crc >> 8, 0xFF])


def handshake_frame(password=b""):
    """Official CPS GetHandshakeByRadioStr with PasswordUtil.GetPwd(read).

    The password field is 00 (read) + the ASCII read password padded with
    zeros to 8 bytes; with no password it is nine zero bytes.
    """
    return frame(b"\x00\x00\x00\x00\x01\x00" + RADIO_ID.ljust(32, b"\x00")
                 + b"\x00" + bytes(password)[:8].ljust(8, b"\x00"))


def read_frame(data_type, page, code=2):
    """Official CPS GetStepReadStr: type, code, 00 00 01 00, page LE."""
    return frame(bytes([data_type, code, 0, 0, 1, 0])
                 + struct.pack("<H", page))


def end_frame():
    """Sent by the official CPS (SendFinishHandle) after every session."""
    return read_frame(T_END, 0, code=0)


def _text(raw):
    out = []
    for byte in bytes(raw):
        if byte in (0x00, 0xFF):
            break
        out.append(chr(byte) if 0x20 <= byte < 0x7F else "?")
    return "".join(out).rstrip()


def _u16(data, offset):
    return struct.unpack_from("<H", data, offset)[0]


def _u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


class _Link:
    """One RDTP session over CHIRP's serial pipe."""

    def __init__(self, pipe):
        self.pipe = pipe
        self.buffer = b""

    def _flush(self):
        self.buffer = b""
        reset = getattr(self.pipe, "reset_input_buffer", None)
        if reset is not None:
            try:
                reset()
            except Exception:  # pragma: no cover - port specific
                pass

    def send(self, data):
        self.pipe.write(data)

    def receive(self, wait):
        """Return the body of the next CRC-valid frame, or None."""
        deadline = time.monotonic() + wait
        while True:
            body = self._take_frame()
            if body is not None:
                return body
            if time.monotonic() >= deadline:
                return None
            chunk = self.pipe.read(256)
            if chunk:
                self.buffer += bytes(chunk)
            else:
                time.sleep(0.005)

    def _take_frame(self):
        start = self.buffer.find(b"RDTP")
        if start < 0:
            self.buffer = self.buffer[-3:]
            return None
        self.buffer = self.buffer[start:]
        if len(self.buffer) < 14:
            return None
        length = _u16(self.buffer, 12)
        total = 14 + length + 3
        if len(self.buffer) < total:
            return None
        packet, self.buffer = self.buffer[:total], self.buffer[total:]
        crc = crc16(packet[:-3])
        if packet[-3:-1] != bytes([crc & 0xFF, crc >> 8]):
            LOG.warning("HD2: dropping frame with bad CRC: %s",
                        packet[:24].hex())
            return None
        return packet[14:14 + length]

    def handshake(self):
        for attempt in range(HANDSHAKE_TRIES):
            self._flush()
            self.send(handshake_frame())
            body = self.receive(HANDSHAKE_WAIT)
            if body is not None and body[:2] == b"\x00\x01":
                ident = body[6:]
                if ident[:1] == b"\x01":
                    raise errors.RadioError(
                        "The HD2 has a read password. NewChirp cannot read "
                        "a password-protected HD2 yet; remove the password "
                        "with the Ailunce CPS and try again.")
                if ident[:3] == b"HD2":
                    return
                raise errors.RadioError(
                    "The radio answered as %r, not an Ailunce HD2."
                    % _text(ident[:32]))
            time.sleep(HANDSHAKE_GAP)
        raise errors.RadioError(
            "No answer from the HD2. Check that it is switched on, the "
            "programming cable is in firmly, and the right port is chosen.")

    def read_page(self, data_type, page):
        """Return (total pages, payload) for one page of one data type."""
        request = read_frame(data_type, page)
        for attempt in range(READ_TRIES):
            self._flush()
            self.send(request)
            deadline = time.monotonic() + READ_WAIT
            while True:
                body = self.receive(max(0.0, deadline - time.monotonic()))
                if body is None:
                    break
                if len(body) >= 6 and body[0] == data_type and body[1] == 3:
                    if _u16(body, 2) != page:
                        LOG.warning("HD2: type %d page %d answered as page "
                                    "%d", data_type, page, _u16(body, 2))
                    return _u16(body, 4), bytes(body[6:])
            LOG.debug("HD2: no reply to type %d page %d (try %d)",
                      data_type, page, attempt + 1)
        raise errors.RadioError(
            "The HD2 stopped answering while reading data type %d page %d."
            % (data_type, page))

    def end(self):
        try:
            self.send(end_frame())
            time.sleep(0.1)
            self._flush()
        except Exception:  # pragma: no cover - best effort
            LOG.exception("HD2: end-of-session request failed")


def _list_need(data, max_count, size):
    """Bytes of a list block needed to cover every used record."""
    head = 2 + 2 * max_count
    if len(data) < head:
        return head
    count = _u16(data, 0)
    if count == 0xFFFF or count == 0:
        return head
    slots = [_u16(data, 2 + 2 * i) for i in range(min(count, max_count))]
    slots = [s for s in slots if s < max_count]
    if not slots:
        return head
    return head + (max(slots) + 1) * size


NEEDS = {
    T_CHANNELS: (CHANNEL_MAX, CHANNEL_SIZE),
    T_CONTACTS: (CONTACT_MAX, CONTACT_SIZE),
    T_RX_GROUPS: (RX_GROUP_MAX, RX_GROUP_SIZE),
}


def download(radio):
    link = _Link(radio.pipe)
    image = bytearray(b"\xFF" * IMAGE_SIZE)
    status = chirp_common.Status()
    status.msg = "Reading HD2"
    status.max = 100
    link.handshake()
    try:
        for step, data_type in enumerate(READ_ORDER):
            offset, size = BLOCKS[data_type]
            total, data = link.read_page(data_type, 0)
            total = max(total, 1)
            page = 1
            while page < total:
                want = size
                if data_type in NEEDS:
                    # Partial read, as the official CPS does for the address
                    # book: stop once the index and every used record are in.
                    want = min(size, _list_need(data, *NEEDS[data_type]))
                if len(data) >= want:
                    break
                _total, payload = link.read_page(data_type, page)
                data += payload
                page += 1
                if radio.status_fn:
                    status.cur = int(100 * (step + page / total)
                                     / len(READ_ORDER))
                    radio.status_fn(status)
            if data_type in NEEDS:
                want = min(size, _list_need(data, *NEEDS[data_type]))
                if len(data) < want:
                    raise errors.RadioError(
                        "The HD2 sent %d bytes of data type %d; %d needed."
                        % (len(data), data_type, want))
            data = data[:size]
            image[offset:offset + len(data)] = data
            if radio.status_fn:
                status.cur = int(100 * (step + 1) / len(READ_ORDER))
                radio.status_fn(status)
    finally:
        link.end()
    if bytes(image[14:17]) != b"HD2":
        raise errors.RadioError(
            "The radio identifies as %r, not an Ailunce HD2."
            % _text(image[14:46]))
    return memmap.MemoryMapBytes(bytes(image))


def _decode_tone(word):
    """(mode, value, polarity) for split_tone_decode, or None if unusable.

    bits 14-15: 0 off, 1 CTCSS (bits 0-11 = Hz x 10), 2 DCS normal,
    3 DCS inverted (bits 0-11 = the code read as octal), as the official
    CPS shows it (HD2ReadUtil.GetDataByReadBytes).
    """
    kind = word >> 14
    value = word & 0x0FFF
    if kind == 0:
        return ("", None, None)
    if kind == 1:
        hz = value / 10.0
        return ("Tone", hz, None) if hz in TONES else None
    code = int("%o" % value)
    if code not in chirp_common.ALL_DTCS_CODES:
        return None
    return ("DTCS", code, "N" if kind == 2 else "R")


def _tone_label(word):
    kind = word >> 14
    value = word & 0x0FFF
    if kind == 0:
        return "Off"
    if kind == 1:
        return "%.1f Hz" % (value / 10.0)
    return "D%oN" % value if kind == 2 else "D%oI" % value


class HD2Zone(chirp_common.NamedBank):
    def get_name(self):
        return self._model._radio._zones()[self.index][0]

    def set_name(self, name):
        raise errors.RadioError("The Ailunce HD2 driver is read-only.")


class HD2ZoneModel(chirp_common.MTOBankModel):
    """The radio's zones, read-only."""

    def __init__(self, radio):
        super().__init__(radio, "Zones")

    def get_num_mappings(self):
        return len(self._radio._zones())

    def get_mappings(self):
        banks = []
        for index, (name, _members) in enumerate(self._radio._zones()):
            bank = HD2Zone(self, "%i" % (index + 1), name or
                           "Zone %i" % (index + 1))
            bank.index = index
            banks.append(bank)
        return banks

    def add_memory_to_mapping(self, memory, bank):
        raise errors.RadioError("The Ailunce HD2 driver is read-only.")

    def remove_memory_from_mapping(self, memory, bank):
        raise errors.RadioError("The Ailunce HD2 driver is read-only.")

    def get_mapping_memories(self, bank):
        return [self._radio.get_memory(n)
                for n in self._radio._zones()[bank.index][1]]

    def get_memory_mappings(self, memory):
        banks = self.get_mappings()
        return [banks[i] for i, (_name, members)
                in enumerate(self._radio._zones())
                if memory.number in members]


@directory.register
class AilunceHD2Radio(chirp_common.CloneModeRadio,
                      chirp_common.ExperimentalRadio):
    """Ailunce HD2 dual-band DMR handheld, V3 firmware (read-only)."""

    VENDOR = "Ailunce"
    MODEL = "HD2"
    BAUD_RATE = 115200
    NEWCHIRP_WRITE_DISABLED = True
    _memsize = IMAGE_SIZE

    @classmethod
    def get_prompts(cls):
        rp = chirp_common.RadioPrompts()
        rp.experimental = (
            "The Ailunce HD2 driver is experimental and read-only. It reads "
            "channels, zones and the DMR contact, RX group, radio ID and "
            "scan list names over the HD2's RDTP protocol (V3 firmware), "
            "built from the contributor's MIT-licensed Massi CPS and checked "
            "against the official Ailunce/Retevis CPS. Writing is disabled "
            "until a read has been compared with the official CPS on a real "
            "radio; keep using the official CPS to program it.")
        rp.pre_download = (
            "1. Connect the HD2 programming cable and switch the radio on.\n"
            "2. Close the Ailunce/Retevis CPS if it is open.\n"
            "3. Start the read and leave the radio alone until it finishes.\n"
            "A radio with a read password cannot be read yet.")
        rp.pre_upload = "Writing to the Ailunce HD2 is not enabled yet."
        return rp

    def __init__(self, pipe):
        self._cache = {}
        super().__init__(pipe)

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.memory_bounds = (1, CHANNEL_MAX)
        rf.has_bank = True
        rf.has_bank_names = True
        rf.has_settings = True
        rf.has_ctone = True
        rf.has_cross = True
        rf.has_rx_dtcs = True
        rf.has_dtcs_polarity = True
        rf.has_tuning_step = False
        # Frequencies are stored in 1 Hz units; CHIRP's default step list
        # (5 kHz and up) refused 6.25/12.5 kHz channels such as
        # PMR446 446.00625 (mailbox UID 1721).
        rf.valid_tuning_steps = [2.5, 5.0, 6.25, 10.0, 12.5, 20.0, 25.0, 30.0, 50.0, 100.0]
        rf.can_odd_split = True
        rf.valid_modes = ["FM", "NFM", "DMR"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = ["Tone->Tone", "DTCS->", "->DTCS",
                                "Tone->DTCS", "DTCS->Tone", "->Tone",
                                "DTCS->DTCS"]
        rf.valid_tones = TONES
        rf.valid_dtcs_codes = chirp_common.ALL_DTCS_CODES
        rf.valid_duplexes = ["", "-", "+", "split", "off"]
        rf.valid_power_levels = list(POWER_LEVELS)
        rf.valid_bands = [(136000000, 174000000), (400000000, 480000000)]
        rf.valid_skips = []
        rf.valid_name_length = 14
        rf.valid_characters = chirp_common.CHARSET_ASCII
        return rf

    @classmethod
    def match_model(cls, filedata, filename):
        return len(filedata) == IMAGE_SIZE and filedata[14:17] == b"HD2"

    def sync_in(self):
        try:
            self._mmap = download(self)
        except errors.RadioError:
            raise
        except Exception as e:
            LOG.exception("HD2 download failed")
            raise errors.RadioError("Failed to read the HD2: %s" % e)
        self.process_mmap()

    def sync_out(self):
        raise errors.RadioError(
            "Writing to the Ailunce HD2 is not enabled yet; nothing was "
            "sent to the radio.")

    def process_mmap(self):
        self._data = self._mmap.get_packed()
        self._cache = {}

    # ---- image access -----------------------------------------------

    def _block(self, data_type):
        offset, size = BLOCKS[data_type]
        return self._data[offset:offset + size]

    def _list(self, data_type, max_count, size):
        """[(slot, record)] in index-table order, as the official CPS
        (ByteFieldHelper.ToListFromByteArray) builds its lists."""
        key = ("list", data_type)
        if key not in self._cache:
            block = self._block(data_type)
            count = _u16(block, 0)
            entries = []
            if count != 0xFFFF:
                base = 2 + 2 * max_count
                for i in range(min(count, max_count)):
                    slot = _u16(block, 2 + 2 * i)
                    if slot >= max_count:
                        continue
                    start = base + slot * size
                    entries.append((slot, block[start:start + size]))
            self._cache[key] = entries
        return self._cache[key]

    def _channels(self):
        if "channels" not in self._cache:
            self._cache["channels"] = {
                slot + 1: record for slot, record
                in self._list(T_CHANNELS, CHANNEL_MAX, CHANNEL_SIZE)
                if _u32(record, 16) != 0xFFFFFFFF}
        return self._cache["channels"]

    def _zone_layout(self):
        if "zone_layout" not in self._cache:
            self._cache["zone_layout"] = self._detect_zone_layout()
        return self._cache["zone_layout"]

    def _zone_records(self, rec, chans, max_zones):
        block = self._block(T_ZONES)
        count = _u16(block, 0)
        if count == 0xFFFF:
            return []
        records = []
        for i in range(min(count, max_zones)):
            slot = _u16(block, 2 + 2 * i)
            start = 2 + 2 * ZONE_INDEX + slot * rec
            if slot >= max_zones or start + rec > len(block):
                records.append(None)
                continue
            records.append(block[start:start + rec])
        return records

    @staticmethod
    def _zone_valid(record, chans):
        if record is None:
            return False
        ended = False
        for byte in record[:14]:
            if byte in (0x00, 0xFF):
                ended = True
            elif ended or not 0x20 <= byte < 0x7F:
                return False
        return _u16(record, 14) <= chans

    def _detect_zone_layout(self):
        """Stock 48-byte zones unless only the MassiOS layout parses."""
        results = []
        for layout in ZONE_LAYOUTS:
            _name, rec, chans, max_zones = layout
            records = self._zone_records(rec, chans, max_zones)
            ok = all(self._zone_valid(r, chans) for r in records)
            results.append((ok, layout))
        if not results[0][0] and results[1][0]:
            return results[1][1]
        return results[0][1]

    def _zones(self):
        if "zones" not in self._cache:
            _name, rec, chans, max_zones = self._zone_layout()
            zones = []
            for record in self._zone_records(rec, chans, max_zones):
                if record is None:
                    zones.append(("", []))
                    continue
                members = []
                for k in range(min(_u16(record, 14), chans)):
                    value = _u16(record, 16 + 2 * k)
                    if value == 0xFFFF:
                        break
                    if value < CHANNEL_MAX:
                        members.append(value + 1)
                zones.append((_text(record[:14]), members))
            self._cache["zones"] = zones
        return self._cache["zones"]

    def _names(self, data_type, max_count, size, length, by_slot):
        key = ("names", data_type)
        if key not in self._cache:
            names = {}
            for position, (slot, record) in enumerate(
                    self._list(data_type, max_count, size)):
                names[slot if by_slot else position] = _text(record[:length])
            self._cache[key] = names
        return self._cache[key]

    # ---- memories ---------------------------------------------------

    def get_raw_memory(self, number):
        record = self._channels().get(number)
        return record.hex() if record else ""

    def get_bank_model(self):
        return HD2ZoneModel(self)

    def get_memory(self, number):
        if not 1 <= number <= CHANNEL_MAX:
            raise errors.InvalidMemoryLocation(
                "Channel number must be between 1 and %i" % CHANNEL_MAX)
        mem = chirp_common.Memory(number)
        record = self._channels().get(number)
        if record is None:
            mem.empty = True
            return mem
        mem.immutable = []
        mem.name = _text(record[:14])
        rx = _u32(record, 16)
        tx = _u32(record, 20)
        if tx in (0, 0xFFFFFFFF):
            mem.freq = rx
            mem.duplex = "off"
        else:
            chirp_common.split_to_offset(mem, rx, tx)

        mode = record[14] >> 4
        bandwidth = record[15] & 0x03
        digital = mode == 1
        if digital:
            mem.mode = "DMR"
        else:
            mem.mode = "NFM" if bandwidth == 1 else "FM"

        if record[30] & 0x01:
            mem.power = POWER_LEVELS[0]
        else:
            mem.power = POWER_LEVELS[min(((record[15] >> 2) & 0x03) + 1, 3)]

        # Big-endian words: the official CPS declares these fields with
        # IsLittleEndian = false (HD2_Channel, ByteField(24, 2, ..., false)).
        rx_word = struct.unpack_from(">H", record, 24)[0]
        tx_word = struct.unpack_from(">H", record, 27)[0]
        odd_tones = []
        if not digital:
            rx_tone = _decode_tone(rx_word)
            tx_tone = _decode_tone(tx_word)
            if rx_tone is None:
                odd_tones.append("RX " + _tone_label(rx_word))
                rx_tone = ("", None, None)
            if tx_tone is None:
                odd_tones.append("TX " + _tone_label(tx_word))
                tx_tone = ("", None, None)
            chirp_common.split_tone_decode(mem, tx_tone, rx_tone)

        mem.extra = self._extra(record, digital, mode, bandwidth, odd_tones)
        return mem

    def _choice(self, key, label, names, value, is_none, none="None"):
        options = [none] + ["%d: %s" % (n, names[n]) for n in sorted(names)]
        if is_none:
            current = none
        elif value in names:
            current = "%d: %s" % (value, names[value])
        else:
            current = "%d: (not in the radio's list)" % value
            options.append(current)
        setting = RadioSettingValueList(options,
                                        current_index=options.index(current))
        setting.set_mutable(False)
        return RadioSetting(key, label, setting)

    @staticmethod
    def _fixed(value):
        value.set_mutable(False)
        return value

    def _extra(self, record, digital, mode, bandwidth, odd_tones):
        extra = RadioSettingGroup("extra", "Extra")
        if mode not in (0, 1):
            extra.append(RadioSetting(
                "channel_mode", "Channel mode (raw, unknown)",
                self._fixed(RadioSettingValueInteger(0, 15, mode))))
        if not digital and bandwidth not in (1, 3):
            extra.append(RadioSetting(
                "bandwidth", "Bandwidth (raw, unknown)",
                self._fixed(RadioSettingValueInteger(0, 3, bandwidth))))
        if odd_tones:
            extra.append(RadioSetting(
                "odd_tones", "Non-standard tone (not shown)",
                self._fixed(RadioSettingValueString(
                    0, 40, ", ".join(odd_tones), autopad=False))))
        extra.append(RadioSetting(
            "tx_admit", "TX admit",
            self._fixed(RadioSettingValueList(
                ADMIT, current_index=record[29] >> 6))))
        if not digital:
            extra.append(RadioSetting(
                "squelch", "Squelch level",
                self._fixed(RadioSettingValueInteger(
                    0, 255, record[26]))))
        scan_names = {n + 1: name for n, name in self._names(
            T_SCANS, SCAN_MAX, SCAN_SIZE, 14, False).items()}
        scan = record[32] & 0x7F
        extra.append(self._choice(
            "scan_list", "Scan list",
            scan_names, scan + 1, scan == 127, "Off"))
        if digital:
            extra.append(RadioSetting(
                "color_code", "Color code (DMR)",
                self._fixed(RadioSettingValueInteger(
                    0, 15, record[37] & 0x0F))))
            extra.append(RadioSetting(
                "time_slot", "Time slot (DMR)",
                self._fixed(RadioSettingValueList(
                    ["1", "2"], current_index=(record[37] >> 4) & 1))))
            # Big-endian 24 bits (ByteField(39, 3, ..., false)): contact
            # index in bits 0-18, address-book flag bit 19, "none" bit 20.
            contact = record[39] << 16 | record[40] << 8 | record[41]
            index = contact & 0x7FFFF
            if contact & (1 << 20) or index == 0x7FFFF:
                text = "None"
            elif contact & (1 << 19):
                text = "Address book #%d" % (index + 1)
            else:
                names = self._names(T_CONTACTS, CONTACT_MAX, CONTACT_SIZE,
                                    16, True)
                text = names.get(index, "Contact slot %d" % (index + 1))
            extra.append(RadioSetting(
                "tx_contact", "TX contact (DMR)",
                self._fixed(RadioSettingValueString(0, 40, text, autopad=False))))
            group_names = {n + 1: name for n, name in self._names(
                T_RX_GROUPS, RX_GROUP_MAX, RX_GROUP_SIZE, 16, False).items()}
            extra.append(self._choice(
                "rx_group", "RX group list (DMR)", group_names, record[38],
                record[38] == 0, "Off"))
            id_names = {n + 1: name for n, name in self._names(
                T_RADIO_IDS, RADIO_ID_MAX, RADIO_ID_SIZE, 16, True).items()}
            extra.append(self._choice(
                "radio_id", "Radio ID (DMR)", id_names, record[42], False))
            extra.append(RadioSetting(
                "encryption", "Encryption (DMR)",
                self._fixed(RadioSettingValueBoolean(
                    bool(record[43] & 0x10)))))
        return extra

    def set_memory(self, memory):
        raise errors.RadioError("The Ailunce HD2 driver is read-only.")

    # ---- settings (information only) --------------------------------

    def get_settings(self):
        info = RadioSettingGroup("info", "Radio information")
        model = _text(self._block(T_INFO)[:16])
        version = self._block(T_VERSION)
        firmware = ("V%d.%d.%d" % (version[2], version[3], version[4])
                    if version[2:5] != b"\xFF\xFF\xFF" else "unknown")
        layout = self._zone_layout()[0]
        for key, label, value in (
                ("model", "Model", model),
                ("firmware", "Firmware", firmware),
                ("zone_layout", "Zone layout", layout)):
            info.append(RadioSetting(
                key, label,
                self._fixed(RadioSettingValueString(0, 40, value, autopad=False))))
        return RadioSettings(info)

    def set_settings(self, settings):
        raise errors.RadioError("The Ailunce HD2 driver is read-only.")
