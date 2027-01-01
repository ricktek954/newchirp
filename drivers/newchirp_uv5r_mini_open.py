# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Profile for UV-5R Mini radios running Open UV-5R Mini firmware.

Core read and write hardware-confirmed 2026-12-24 (ledger
w-20261224-6b61): full read, a channel name and a new zone written, read
back identical, and still there after a power cycle.

Open UV-5R Mini (github.com/MegaTheLEGEND/Open-UV5R-Mini, release
v1.0.26 built at 9637753, MIT with Commons Clause) replaces the UV-5R
Mini's firmware. Its programming mode (src/app/program.c) answers the
stock cable protocol: the ``PROGRAMCOLORPROU`` hello is acknowledged with
0x06, ``R``/``W`` frames carry up to 0x80 bytes scrambled with the
``CO 7`` key, a refused write is answered 0x15, and ``E`` ends the
session. Channels (999 x 32 bytes at 0x0000), VFO A/B (0x8000), settings
(0x9000) and DTMF (0xA000) keep the stock layout, so CHIRP's UV-5R Mini
memory format is used unchanged. See docs/BAOFENG_UV5R_MINI_OPEN_PROTOCOL.md.

Two things differ from the stock profile:

* The radio must run replacement firmware. Its ``M`` reply starts with
  ``5RMINI  +L``, but that alone does not prove it: a stock NRF V0.27
  radio sends the same text (maintainer's radio, 2027-01-01). Stock
  firmware does not answer ``R`` before the ``SEND!`` packet, while
  program.c answers it at once, so one block is requested there. WaveX
  Mini (built on this firmware) also passes both checks but refuses the
  zone sector, so it is asked for its own ``info`` and sent to its own
  profile. Reads and writes stop before any channel data is kept or
  written when a check fails, so this profile never writes the zone
  sector to a radio on Baofeng's firmware.
* The zone table at 0xC000-0xCFFF (src/store/zones.h, MM9PDY's ``MMZ1``
  version 1 layout) is read and written as one 4 KB sector. A write that
  starts at 0xC000 makes the firmware empty the whole sector first, and
  the upload always sends the full sector in order from 0xC000, so every
  byte that was read is written back. The table is only rebuilt when a
  zone name or membership is edited.
"""

import logging
import struct
import time

from chirp import chirp_common, directory, errors
from chirp.drivers import baofeng_common as bfc
from chirp.drivers import baofeng_uv17Pro as uv17

LOG = logging.getLogger(__name__)

OPEN_FW_SIGNATURE = b"5RMINI  +L"   # program.c, reply to "M"

# Stock UV-5R Mini address walk, then the zone sector.
STOCK_STARTS = [0x0000, 0x9000, 0xA000]
STOCK_SIZES = [0x8040, 0x0040, 0x01C0]
ZONE_SECTOR = 0xC000
ZONE_SECTOR_SIZE = 0x1000
ZONE_IMAGE_OFFSET = sum(STOCK_SIZES)            # 0x8240

# src/store/zones.h
ZONES_MAX = 24
ZONE_NAME_LEN = 12
ZONE_NAMES = 0x200          # offset in the sector: 16 bytes a zone
ZONE_BITS = 0x400           # offset in the sector: 128 bytes a zone
ZONE_BITS_LEN = 128
CHANNEL_COUNT = 999
HEADER_LEN = 64

BLOCK_ATTEMPTS = 6          # as the stock UV-5R Mini CPS (5 resends)


def crc16_xmodem(data, crc=0):
    """CRC-16/XMODEM as zones.c computes it (init 0, poly 0x1021)."""
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def _name_good(raw):
    """zones.c name_good(): printable ASCII, then only zero bytes."""
    n = 0
    while n < ZONE_NAME_LEN and 0x20 <= raw[n] <= 0x7E:
        n += 1
    return n > 0 and not any(raw[n:ZONE_NAME_LEN])


def parse_zone_table(sector):
    """Return [(name, set of 0-based channels)] or None when invalid.

    Mirrors ZONES_Check() in src/store/zones.c, so a table the radio
    would ignore is also treated here as no zones.
    """
    sector = bytes(sector)
    head = sector[:HEADER_LEN]
    count = head[5]
    if (head[:4] != b"MMZ1" or head[4] != 1 or count > ZONES_MAX
            or head[6] != 0
            or (head[8] | head[9] << 8) != CHANNEL_COUNT):
        return None
    crc = crc16_xmodem(head[:62])
    names = []
    for z in range(count):
        entry = sector[ZONE_NAMES + 16 * z:ZONE_NAMES + 16 * z + 16]
        if not _name_good(entry):
            return None
        crc = crc16_xmodem(entry, crc)
        names.append(entry[:ZONE_NAME_LEN].split(b"\x00", 1)[0]
                     .decode("ascii"))
    zones = []
    for z in range(count):
        bits = sector[ZONE_BITS + ZONE_BITS_LEN * z:
                      ZONE_BITS + ZONE_BITS_LEN * (z + 1)]
        if bits[124] & 0x80 or any(bits[125:128]):
            return None
        crc = crc16_xmodem(bits, crc)
        members = {n for n in range(CHANNEL_COUNT)
                   if bits[n >> 3] >> (n & 7) & 1}
        zones.append((names[z], members))
    if crc != (head[62] | head[63] << 8):
        return None
    return zones


def build_zone_table(sector, zones):
    """Write ``zones`` [(name, members)] into a copy of ``sector``.

    Bytes outside the header, the counted zones' names and bitmaps are
    kept as they were (a Codeplug Studio scan-set block, for example).
    Unused name and bitmap slots up to ZONES_MAX are cleared to 0xFF.
    """
    out = bytearray(sector)
    count = len(zones)
    if count > ZONES_MAX:
        raise errors.InvalidValueError("At most %i zones" % ZONES_MAX)
    head = bytearray(HEADER_LEN)
    head[0:4] = b"MMZ1"
    head[4] = 1
    head[5] = count
    head[8] = CHANNEL_COUNT & 0xFF
    head[9] = CHANNEL_COUNT >> 8
    crc = crc16_xmodem(head[:62])
    for z in range(ZONES_MAX):
        at = ZONE_NAMES + 16 * z
        bat = ZONE_BITS + ZONE_BITS_LEN * z
        if z >= count:
            out[at:at + 16] = b"\xFF" * 16
            out[bat:bat + ZONE_BITS_LEN] = b"\xFF" * ZONE_BITS_LEN
            continue
        name, members = zones[z]
        entry = bytearray(16)
        text = encode_zone_name(name, z)
        entry[:len(text)] = text
        entry[12] = len(members) & 0xFF
        entry[13] = len(members) >> 8
        out[at:at + 16] = entry
        bits = bytearray(ZONE_BITS_LEN)
        for n in members:
            if 0 <= n < CHANNEL_COUNT:
                bits[n >> 3] |= 1 << (n & 7)
        out[bat:bat + ZONE_BITS_LEN] = bits
    for z in range(count):
        crc = crc16_xmodem(out[ZONE_NAMES + 16 * z:ZONE_NAMES + 16 * z + 16],
                           crc)
    for z in range(count):
        crc = crc16_xmodem(out[ZONE_BITS + ZONE_BITS_LEN * z:
                               ZONE_BITS + ZONE_BITS_LEN * (z + 1)], crc)
    head[62] = crc & 0xFF
    head[63] = crc >> 8
    out[:HEADER_LEN] = head
    return bytes(out)


def default_zone_name(index):
    return "Zone %i" % (index + 1)


def encode_zone_name(name, index):
    """Printable ASCII, at most 12 characters; never empty (zones.c)."""
    text = "".join(c if 0x20 <= ord(c) <= 0x7E else "?"
                   for c in str(name or "")).rstrip()[:ZONE_NAME_LEN]
    text = text.rstrip()
    if not text or text[0] == " ":
        text = text.strip() or default_zone_name(index)
    return text[:ZONE_NAME_LEN].encode("ascii")


IDLE_END_S = 3.5    # program.c IDLE_END_MS 3000: session ends, then flush


def _end_session(radio):
    """Send E: program.c ends the session and flushes its sector buffer.

    Stock CHIRP never sends it, so the radio stayed in the read session
    for 3 s and took the next hello as commands (2026-12-24 hardware
    test: a write started right after a read got no ACK).
    """
    try:
        bfc._rawsend(radio, b"E")
    except Exception as exc:  # the session also ends after 3 s idle
        LOG.debug("End of session not sent: %s", exc)


def _do_ident_open(radio):
    """Hello; if unanswered, wait out a previous session and retry once.

    Inside a session program.c parses the hello as commands (two reads,
    no write: a P frame starting "PRO" is dropped), so waiting for the
    3 s idle end and saying hello again is safe.
    """
    try:
        return _ident_once(radio)
    except errors.RadioError as exc:
        if isinstance(exc, WrongFirmware):
            raise
        LOG.info("No hello ACK (%s); waiting for the radio's session to "
                 "end", exc)
        time.sleep(IDLE_END_S)
        bfc._clean_buffer(radio)
        return _ident_once(radio)


class WrongFirmware(errors.RadioError):
    """The radio answered, but this profile is not for its firmware."""


def _answers_read_before_send(radio):
    """Whether ``R`` is answered before ``SEND!`` (never by stock)."""
    frame = radio._make_read_frame(0x0000, radio.BLOCK_SIZE)
    bfc._rawsend(radio, frame)
    reply = radio.pipe.read(radio.BLOCK_SIZE + 4)
    return len(reply) == radio.BLOCK_SIZE + 4 and reply[:4] == frame


def wavex_info(radio):
    """WaveX Mini's ``info`` data, or None when the radio is not WaveX.

    WaveX docs/CPS-LINK.md: ``X`` op area off(4) len(2) crc(2). Open
    UV-5R Mini drops each of these 11 bytes as unknown (program.c
    needed() returns 0 for all of them). Only sent after the radio has
    shown that it does not run stock firmware.
    """
    request = b"X" + b"\x00" * 8
    bfc._rawsend(radio, request + struct.pack("<H", crc16_xmodem(request)))
    old_timeout = radio.pipe.timeout
    radio.pipe.timeout = 0.5
    try:
        reply = radio.pipe.read(9 + 32 + 2)
    finally:
        radio.pipe.timeout = old_timeout
    if (len(reply) != 43 or reply[:9] != b"X" + b"\x00" * 6 + b"\x20\x00"
            or crc16_xmodem(reply[:-2]) != struct.unpack("<H", reply[-2:])[0]
            or reply[9:13] != b"WXM2"):
        bfc._clean_buffer(radio)
        return None
    return reply[9:-2]


def _ident_once(radio):
    """Stock UV-17Pro hello, then the replacement-firmware checks."""
    saw_data = False
    for ident in radio._idents:
        bfc._clean_buffer(radio)
        try:
            ack = uv17._sendmagic(radio, ident, len(radio._fingerprint))
        except errors.RadioError:
            continue
        if ack:
            saw_data = True
        if not ack.startswith(radio._fingerprint):
            continue
        for magic, resplen in radio._magics:
            reply = uv17._sendmagic(radio, magic, resplen)
            if magic == b"\x4d" and not (
                    reply.startswith(OPEN_FW_SIGNATURE)
                    and _answers_read_before_send(radio)):
                LOG.info("Not replacement firmware; M reply %r", reply)
                raise WrongFirmware(
                    "This UV-5R Mini is not running %s firmware, so "
                    "nothing was written. Choose the Baofeng UV-5R Mini "
                    "profile for Baofeng's own firmware." %
                    radio.FIRMWARE_NAME)
        radio._check_firmware(wavex_info(radio))
        return True
    if saw_data:
        raise errors.RadioError("Unexpected response from radio")
    raise errors.RadioNoResponse()


def _read_block(radio, addr):
    frame = radio._make_read_frame(addr, radio.BLOCK_SIZE)
    for attempt in range(1, BLOCK_ATTEMPTS + 1):
        radio.pipe.log("Sending request for 0x%04x" % addr)
        bfc._rawsend(radio, frame)
        try:
            return bfc._rawrecv(radio, radio.BLOCK_SIZE + 4)
        except errors.RadioError as exc:
            if attempt == BLOCK_ATTEMPTS:
                LOG.warning("Block 0x%04x failed: %s", addr, exc)
                raise errors.RadioError(
                    "The radio stopped answering at memory block 0x%04X "
                    "after %i requests. The radio was not changed. Keep "
                    "the cable fully inserted and read again." % (
                        addr, BLOCK_ATTEMPTS)) from exc
            LOG.warning("No reply for block 0x%04x (attempt %i): %s",
                        addr, attempt, exc)
            bfc._clean_buffer(radio)


def _download(radio):
    _do_ident_open(radio)
    try:
        return _download_blocks(radio)
    finally:
        _end_session(radio)


def _download_blocks(radio):
    data = b""
    status = chirp_common.Status()
    status.cur = 0
    status.max = radio.MEM_TOTAL // radio.BLOCK_SIZE
    status.msg = "Cloning from radio..."
    radio.status_fn(status)
    for start, size in zip(radio.MEM_STARTS, radio.MEM_SIZES):
        for addr in range(start, start + size, radio.BLOCK_SIZE):
            block = _read_block(radio, addr)
            if block[:4] != radio._make_read_frame(addr, radio.BLOCK_SIZE):
                raise errors.RadioError(
                    "The radio answered block 0x%04X with a different "
                    "header. Nothing was written; read again." % addr)
            block = block[4:]
            if radio._uses_encr:
                block = uv17._crypt(radio._encrsym, block)
            data += block
            status.cur = len(data) // radio.BLOCK_SIZE
            radio.status_fn(status)
    return data


def _upload(radio):
    """Stock UV-5R Mini upload walk, after the Open UV-5R Mini check.

    Every range in MEM_STARTS is sent in address order, so the zone
    sector goes last, from 0xC000 upward (the 0xC000 write makes the
    firmware empty the sector). Over Bluetooth the stock driver uses
    0x80-byte blocks; the firmware accepts up to 0x80.
    """
    _do_ident_open(radio)
    try:
        _upload_blocks(radio)
    finally:
        # E also makes the firmware write its last sector now.
        _end_session(radio)


def _upload_blocks(radio):
    blocksize = (radio.BLE_UP_BLOCK_SIZE if radio._is_on_ble
                 else radio.BLOCK_SIZE)
    status = chirp_common.Status()
    status.cur = 0
    status.max = radio.MEM_TOTAL // blocksize
    status.msg = "Cloning to radio..."
    radio.status_fn(status)
    image = radio.get_mmap()
    offset = 0
    for start, size in zip(radio.MEM_STARTS, radio.MEM_SIZES):
        for addr in range(start, start + size, blocksize):
            count = min(blocksize, start + size - addr)
            data = image[offset:offset + count]
            data += b"\xff" * (blocksize - len(data))
            if radio._uses_encr:
                data = uv17._crypt(radio._encrsym, data)
            offset += count
            radio.pipe.log("Sending address %04x" % addr)
            bfc._rawsend(radio, radio._make_frame(b"W", addr, blocksize,
                                                  data))
            ack = bfc._rawrecv(radio, 1)
            if ack != b"\x06":
                raise errors.RadioError(
                    "The radio refused the write at 0x%04X. Open UV-5R "
                    "Mini builds without settings saving refuse every "
                    "write. Read the radio again before retrying." % addr)
            status.cur = offset // blocksize
            radio.status_fn(status)


class OpenZone(chirp_common.NamedBank):
    def set_name(self, name):
        self._model.rename_zone(self.get_index(), name)
        self._name = self._model.zone_name(self.get_index())


class OpenZoneModel(chirp_common.MTOBankModel):
    """The 24 MMZ1 zones; one channel may be in several of them."""

    def __init__(self, radio):
        super().__init__(radio, "Zones")

    def _load(self):
        zones = self._radio.get_zones()
        return [zones[z] if z < len(zones) else (default_zone_name(z), set())
                for z in range(ZONES_MAX)]

    def zone_name(self, index):
        return self._load()[index][0]

    def get_num_mappings(self):
        return ZONES_MAX

    def get_mappings(self):
        return [OpenZone(self, z, name)
                for z, (name, _members) in enumerate(self._load())]

    def _store(self, zones):
        # Keep zones up to the last one that has a member or a name that
        # is not the default; the firmware numbers zones without gaps.
        last = -1
        for z, (name, members) in enumerate(zones):
            if members or name != default_zone_name(z):
                last = z
        self._radio.set_zones(zones[:last + 1])

    def rename_zone(self, index, name):
        zones = self._load()
        text = encode_zone_name(name, index).decode("ascii")
        zones[index] = (text, zones[index][1])
        self._store(zones)

    def add_memory_to_mapping(self, memory, mapping):
        zones = self._load()
        name, members = zones[mapping.get_index()]
        members = set(members) | {memory.number - 1}
        zones[mapping.get_index()] = (name, members)
        self._store(zones)

    def remove_memory_from_mapping(self, memory, mapping):
        zones = self._load()
        name, members = zones[mapping.get_index()]
        if memory.number - 1 not in members:
            raise Exception("Memory %i is not in zone %s" % (
                memory.number, name))
        zones[mapping.get_index()] = (name, set(members) - {memory.number - 1})
        self._store(zones)

    def get_mapping_memories(self, mapping):
        _name, members = self._load()[mapping.get_index()]
        memories = [self._radio.get_memory(n + 1) for n in sorted(members)]
        return [memory for memory in memories if not memory.empty]

    def get_memory_mappings(self, memory):
        n = memory.number - 1
        return [OpenZone(self, z, name)
                for z, (name, members) in enumerate(self._load())
                if n in members]


@directory.register
class UV5RMiniOpenFirmware(uv17.UV5RMini):
    """Baofeng UV-5R Mini running Open UV-5R Mini firmware."""

    VENDOR = "Baofeng"
    MODEL = "UV-5R Mini"
    VARIANT = "Open FW"

    MEM_STARTS = STOCK_STARTS + [ZONE_SECTOR]
    MEM_SIZES = STOCK_SIZES + [ZONE_SECTOR_SIZE]
    MEM_TOTAL = sum(MEM_SIZES)                      # 0x9240
    _mem_size = MEM_TOTAL
    _memsize = MEM_TOTAL

    FIRMWARE_NAME = "Open UV-5R Mini"

    download_function = _download
    upload_function = _upload

    def _check_firmware(self, wavex):
        if wavex is not None:
            _end_session(self)
            raise WrongFirmware(
                "This UV-5R Mini is running WaveX firmware, so nothing was "
                "written. Choose the Baofeng UV-5R Mini (WaveX) profile.")

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.info = (
            "Reads and writes the 999 channels, VFO, settings and DTMF "
            "blocks in the stock UV-5R Mini layout, plus the firmware's 24 "
            "named zones (Zones tab). One channel can be in several zones.")
        prompts.pre_download = (
            "Plug in the programming cable and switch the radio on to its "
            "normal screen. Disconnect any Bluetooth programming link.")
        prompts.pre_upload = (
            "Keep the radio on its normal screen and the cable still. "
            "NewChirp writes the channels, settings and DTMF blocks, then "
            "the whole zone sector.")
        return prompts

    def get_features(self):
        rf = super().get_features()
        rf.has_bank = True
        rf.has_bank_names = True
        return rf

    def get_bank_model(self):
        return OpenZoneModel(self)

    # Zone sector access -------------------------------------------------

    def _zone_sector(self):
        raw = self._mmap.get_packed()
        return raw[ZONE_IMAGE_OFFSET:ZONE_IMAGE_OFFSET + ZONE_SECTOR_SIZE]

    def get_zones(self):
        return parse_zone_table(self._zone_sector()) or []

    def set_zones(self, zones):
        sector = build_zone_table(self._zone_sector(), zones)
        self._mmap[ZONE_IMAGE_OFFSET] = sector

    def process_mmap(self):
        if len(self._mmap) < self.MEM_TOTAL:
            # A stock UV-5R Mini image: add an empty (erased) zone sector.
            data = self._mmap.get_packed()
            self._mmap = type(self._mmap)(
                data + b"\xFF" * (self.MEM_TOTAL - len(data)))
        super().process_mmap()
