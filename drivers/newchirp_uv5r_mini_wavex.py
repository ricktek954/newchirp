# Copyright 2027 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Profile for UV-5R Mini radios running WaveX Mini firmware.

WaveX Mini (github.com/uv32-wavex/wavex-uv5r-mini, 1.0.7 at c7329e57) is
built on Open UV-5R Mini. Its cable session (firmware/src/wavex/prog.c)
keeps the stock UV-5R Mini commands and layout for channels, VFO,
settings and DTMF. The zone table (the same MMZ1 version 1 sector) is not
reachable with them: 0xC000 reads as FF and a write is refused. It goes
through WaveX's own ``X`` commands (firmware/docs/CPS-LINK.md,
proglink.c), area 2: staged in 512-byte blocks with a CRC each, checked
as a whole and journaled by the radio at the commit.

The image is the Open UV-5R Mini image (stock blocks, then the zone
sector), so its channel format and zone model are reused. Codeplug
Studio's scan sets in the sector ("Scan in this zone", MMZS version 1)
are stamped with the zone table's CRC; they are rebuilt after a zone edit
as WaveX's own zone editor does, or the radio would ignore them.

See docs/BAOFENG_UV5R_MINI_WAVEX_PROTOCOL.md. Offline evidence only.
"""

import importlib
import logging
import struct
import sys

from chirp import chirp_common, directory, errors
from chirp.drivers import baofeng_common as bfc

try:
    openfw = sys.modules["newchirp.drivers.newchirp_uv5r_mini_open"]
except KeyError:
    try:
        openfw = importlib.import_module(
            "newchirp.drivers.newchirp_uv5r_mini_open")
    except ModuleNotFoundError:
        openfw = importlib.import_module(
            ".newchirp_uv5r_mini_open", __package__)

LOG = logging.getLogger(__name__)

OP_READ, OP_WRITE, OP_COMMIT = 1, 2, 3
AREA_ZONES = 2
AREA_STATUS = 11
LINK_BLOCK = 512            # proglink.h PL_MAX
CAP_LINK_TABLE = 0x01       # info caps bit 0: the area table
ATTEMPTS = 3
ACK, NAK = b"\x06", b"\x15"

SECTOR = openfw.ZONE_SECTOR_SIZE
DTMF_START, DTMF_SIZE = openfw.STOCK_STARTS[2], openfw.STOCK_SIZES[2]
DTMF_OFFSET = sum(openfw.STOCK_SIZES[:2])

# zone.h: the scan-set stream is split around the zone names
STREAM_LEN = 576
STREAM_CUT = 448
STREAM_A, STREAM_B = 0x040, 0x380
SET_BITS = (STREAM_LEN - 22) * 8

_crc = openfw.crc16_xmodem


# Scan sets (MMZS version 1) ---------------------------------------------

def _generation(sector):
    crc = sector[62] | sector[63] << 8
    return {0: 1, 0xFFFF: 0xFFFE}.get(crc, crc)


def parse_scan_sets(sector, zones):
    """{zone index: set of scanned channels} for zones with their own set.

    None when the sector has no scan sets WaveX would use
    (zone.c sets_parse). A zone that is missing scans every member.
    """
    sector = bytes(sector)
    st = (sector[STREAM_A:STREAM_A + STREAM_CUT]
          + sector[STREAM_B:STREAM_B + STREAM_LEN - STREAM_CUT])
    if (st[:4] != b"MMZS" or st[4] != 1 or st[5] != len(zones)
            or any(st[6:8]) or any(st[12:14])
            or struct.unpack_from("<H", st, 8)[0] != _generation(sector)):
        return None
    length = struct.unpack_from("<H", st, 10)[0]
    if length > STREAM_LEN - 22:
        return None
    if _crc(st[16:22 + length], _crc(st[:14])) != struct.unpack_from(
            "<H", st, 14)[0]:
        return None
    sets = {}
    pos = 0
    for z in range(openfw.ZONES_MAX):
        kind = st[16 + (z >> 2)] >> (2 * (z & 3)) & 3
        if kind > 1 or (kind and z >= len(zones)):
            return None
        if not kind:
            continue
        members = sorted(zones[z][1])
        if pos + len(members) > length * 8:
            return None
        sets[z] = {ch for i, ch in enumerate(members)
                   if st[22 + (pos + i >> 3)] >> (pos + i & 7) & 1}
        pos += len(members)
    if (pos + 7) // 8 != length:
        return None
    if pos % 8 and st[21 + length] >> (pos % 8):
        return None
    return sets


def build_scan_sets(sector, zones, sets):
    """Put ``sets`` into a copy of ``sector`` (zone.c sets_build)."""
    st = bytearray(STREAM_LEN)
    pos = 0
    for z, (_name, members) in enumerate(zones):
        scanned = sets.get(z)
        if scanned is None or members <= scanned:
            continue                        # every member scans
        if pos + len(members) > SET_BITS:
            continue                        # no room: every member scans
        st[16 + (z >> 2)] |= 1 << (2 * (z & 3))
        for ch in sorted(members):
            if ch in scanned:
                st[22 + (pos >> 3)] |= 1 << (pos & 7)
            pos += 1
    length = (pos + 7) // 8
    st[0:6] = b"MMZS" + bytes([1, len(zones)])
    struct.pack_into("<HH", st, 8, _generation(sector), length)
    struct.pack_into("<H", st, 14, _crc(st[16:22 + length], _crc(st[:14])))
    used = 22 + length
    out = bytearray(sector)
    first = min(used, STREAM_CUT)
    out[STREAM_A:STREAM_A + first] = st[:first]
    if used > STREAM_CUT:
        out[STREAM_B:STREAM_B + used - STREAM_CUT] = st[STREAM_CUT:used]
    return bytes(out)


def _is_blank(sector):
    return not bytes(sector).strip(b"\xFF")


# The X commands ----------------------------------------------------------

def _exchange(radio, request, size, timeout):
    """Send ``request``; return ``size`` bytes, or the 1-byte refusal."""
    pipe = radio.pipe
    bfc._rawsend(radio, request)
    old_timeout = pipe.timeout
    pipe.timeout = timeout
    try:
        reply = pipe.read(1)
        if reply != NAK and len(reply) == 1 and size > 1:
            reply += pipe.read(size - 1)
    finally:
        pipe.timeout = old_timeout
    return reply


def _request(op, area, offset, length, data=b""):
    head = b"X" + struct.pack("<BBIH", op, area, offset, length) + data
    return head + struct.pack("<H", _crc(head))


def _link_read(radio, area, size):
    """Read ``size`` bytes of a WaveX area, every block CRC-checked."""
    out = b""
    while len(out) < size:
        count = min(LINK_BLOCK, size - len(out))
        request = _request(OP_READ, area, len(out), count)
        for attempt in range(1, ATTEMPTS + 1):
            reply = _exchange(radio, request, 9 + count + 2, 2.0)
            if (len(reply) == 11 + count and reply[:9] == request[:9]
                    and _crc(reply[:-2]) == struct.unpack(
                        "<H", reply[-2:])[0]):
                break
            LOG.warning("WaveX area %i at 0x%04x: bad reply, attempt %i",
                        area, len(out), attempt)
            bfc._clean_buffer(radio)
        else:
            raise errors.RadioError(
                "The radio stopped answering while its zones or status "
                "were read. Keep the cable fully inserted and try again.")
        out += reply[9:-2]
    return out


def _link_write(radio, area, data):
    """Write a whole staged area. Nothing changes before the commit."""
    for attempt in range(1, ATTEMPTS + 1):
        for offset in range(0, len(data), LINK_BLOCK):
            block = data[offset:offset + LINK_BLOCK]
            reply = _exchange(radio, _request(
                OP_WRITE, area, offset, len(block), block), 1, 2.0)
            if reply != ACK:
                break
        else:
            reply = _exchange(radio, _request(
                OP_COMMIT, area, len(data), 0), 1, 8.0)
            if reply == ACK:
                return
        LOG.warning("WaveX area %i write attempt %i: reply %r", area,
                    attempt, reply)
        bfc._clean_buffer(radio)            # then again from offset 0
    raise errors.RadioError(
        "The radio did not accept the zones. The channels and settings were "
        "written. Read the radio again to see which zones it has.")


# Read and write ----------------------------------------------------------

STOCK_RANGES = list(zip(openfw.STOCK_STARTS, openfw.STOCK_SIZES))
STOCK_BYTES = sum(openfw.STOCK_SIZES)


def _progress(radio, message):
    status = chirp_common.Status()
    status.msg = message
    status.cur = 0
    status.max = radio.MEM_TOTAL // radio.BLOCK_SIZE

    def step(count):
        status.cur = count // radio.BLOCK_SIZE
        radio.status_fn(status)
    step(0)
    return step


def _read_stock(radio, start, size):
    """Yield the decoded blocks of one stock range."""
    for addr in range(start, start + size, radio.BLOCK_SIZE):
        block = openfw._read_block(radio, addr)
        if block[:4] != radio._make_read_frame(addr, radio.BLOCK_SIZE):
            raise errors.RadioError(
                "The radio answered block 0x%04X with a different header. "
                "Read the radio again." % addr)
        yield openfw.uv17._crypt(radio._encrsym, block[4:])


def _download(radio):
    openfw._do_ident_open(radio)
    try:
        step = _progress(radio, "Cloning from radio...")
        data = b""
        for start, size in STOCK_RANGES:
            for block in _read_stock(radio, start, size):
                data += block
                step(len(data))
        data += _link_read(radio, AREA_ZONES, SECTOR)
        step(len(data))
        return data
    finally:
        openfw._end_session(radio)


def _check_zone_write(wanted, current):
    """Return the sector to write, or None to leave the radio's zones."""
    if wanted == current:
        return None
    if _is_blank(wanted):
        # Only an image that never had zone data (a stock UV-5R Mini file)
        # is blank; removing zones here leaves a table with a count.
        LOG.info("Image has no zone data; the radio's zones are kept")
        return None
    if openfw.parse_zone_table(wanted) is None:
        raise errors.RadioError(
            "This file's zone data is not valid, so nothing was written. "
            "Read the radio again and copy your channels into that file.")
    if not _is_blank(current) and openfw.parse_zone_table(current) is None:
        # WaveX itself only replaces such data after the owner confirms.
        raise errors.RadioError(
            "The radio's zone memory holds data from other firmware, so "
            "nothing was written. On the radio open Zones, choose to erase "
            "it, then read the radio and try again.")
    return wanted


def _check_status(radio):
    """Memory chip and battery, before anything is written."""
    status = _link_read(radio, AREA_STATUS, 8)
    if status[7] != 1:
        raise errors.RadioError(
            "The radio reports a problem with its memory, so nothing was "
            "written.")
    if status[0] < radio.MIN_BATTERY:
        raise errors.RadioError(
            "The radio's battery is at %i%%, so nothing was written. Charge "
            "it and try again." % status[0])


def _upload(radio):
    openfw._do_ident_open(radio)
    try:
        _check_status(radio)
        image = radio.get_mmap().get_packed()
        zones = _check_zone_write(image[STOCK_BYTES:STOCK_BYTES + SECTOR],
                                  _link_read(radio, AREA_ZONES, SECTOR))
        step = _progress(radio, "Cloning to radio...")
        offset = 0
        for start, size in STOCK_RANGES:
            for addr in range(start, start + size, radio.BLOCK_SIZE):
                data = openfw.uv17._crypt(
                    radio._encrsym, image[offset:offset + radio.BLOCK_SIZE])
                bfc._rawsend(radio, radio._make_frame(
                    b"W", addr, radio.BLOCK_SIZE, data))
                if bfc._rawrecv(radio, 1) != ACK:
                    raise errors.RadioError(
                        "The radio refused the write at 0x%04X, so the "
                        "upload stopped there. Check its battery, then "
                        "write again." % addr)
                offset += radio.BLOCK_SIZE
                step(offset)
        if zones is not None:
            _link_write(radio, AREA_ZONES, zones)
        # Any X command but info makes the radio save its last sector, and
        # the area comes from the flash: both writes are checked here.
        written = _link_read(radio, AREA_ZONES, SECTOR)
        if zones is not None and written != zones:
            raise errors.RadioError(
                "The zones read back from the radio are not the ones that "
                "were sent. Read the radio again.")
        dtmf = b"".join(_read_stock(radio, DTMF_START, DTMF_SIZE))
        if dtmf != image[DTMF_OFFSET:DTMF_OFFSET + DTMF_SIZE]:
            raise errors.RadioError(
                "The radio did not save everything that was sent. Check its "
                "battery, then write again.")
        step(radio.MEM_TOTAL)
    finally:
        openfw._end_session(radio)


@directory.register
class UV5RMiniWaveX(openfw.UV5RMiniOpenFirmware):
    """Baofeng UV-5R Mini running WaveX Mini firmware."""

    VENDOR = "Baofeng"
    MODEL = "UV-5R Mini"
    VARIANT = "WaveX"

    FIRMWARE_NAME = "WaveX"
    MIN_BATTERY = 10

    download_function = _download
    upload_function = _upload

    def _check_firmware(self, wavex):
        if wavex is None:
            openfw._end_session(self)
            raise openfw.WrongFirmware(
                "This UV-5R Mini is not running WaveX firmware, so nothing "
                "was written. Choose the Baofeng UV-5R Mini (Open FW) "
                "profile for Open UV-5R Mini firmware.")
        version = wavex[4:20].split(b"\x00", 1)[0].decode("ascii", "replace")
        LOG.info("WaveX Mini %s, caps 0x%02x", version, wavex[20])
        if not wavex[20] & CAP_LINK_TABLE:
            openfw._end_session(self)
            raise openfw.WrongFirmware(
                "WaveX %s is too old for this profile, so nothing was "
                "written. Update the radio at wavexradio.com." % version)

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "Experimental profile for UV-5R Mini radios running WaveX "
            "firmware (wavexradio.com). It was built from the WaveX 1.0.7 "
            "source and has not yet been checked on a real radio. Read "
            "first and keep the saved image. Radios on Baofeng's own "
            "firmware need the Baofeng UV-5R Mini profile.")
        prompts.info = (
            "Reads and writes the 999 channels, VFO, settings and DTMF, "
            "plus the 24 named zones (Zones tab). One channel can be in "
            "several zones. WaveX's own settings, pictures, texts and APRS "
            "are left alone; use the WaveX CPS for those.")
        prompts.pre_download = (
            "Plug in the programming cable, switch the radio on and leave "
            "it on its home screen. Close the WaveX CPS and disconnect any "
            "Bluetooth link. Do not transmit.")
        prompts.pre_upload = (
            "Keep the radio on its home screen and the cable still. "
            "NewChirp writes the channels, settings and DTMF, then the "
            "zones if they changed, and checks them.")
        return prompts

    def set_zones(self, zones):
        before = self._zone_sector()
        old = openfw.parse_zone_table(before) or []
        sets = parse_scan_sets(before, old) if old else None
        super().set_zones(zones)
        if sets is None:
            return
        # As zone.c: members keep their mark, a channel new to a zone scans.
        merged = {z: scanned | (set(zones[z][1]) - set(old[z][1]))
                  for z, scanned in sets.items() if z < len(zones)}
        self._mmap[openfw.ZONE_IMAGE_OFFSET] = build_scan_sets(
            self._zone_sector(), [(n, set(m)) for n, m in zones], merged)
