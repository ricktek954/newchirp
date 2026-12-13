# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Radtel RT-880G with the OEM CPS's patient per-block write ACK.

Stock CHIRP writes each 1 KiB block and waits one second for the ACK. A
Windows owner's write (mailbox UID 1424) sent all 4 settings blocks and all
48 channel blocks, then got no ACK within that second for the first zone
block, and the radio stopped answering until it was restarted. The Radtel
RT-880 CPS V1.10 (shared by the RT-880G) sends the same blocks in the same
order but has no per-block deadline: it waits for each ACK and gives up only
when the whole write passes about 100 seconds (CommWTimer, 1000 ticks). The
first block of a region is where the radio erases flash for that region, so
this driver waits up to ACK_TIMEOUT seconds for each ACK. Blocks are never
resent, and the error names the region that stopped.
"""

import logging
import time

from chirp import chirp_common, directory, errors
from chirp import checksum
from chirp.drivers import radtel_rt880g


LOG = logging.getLogger(__name__)

ACK = b"\x06"
ACK_TIMEOUT = 10.0

REGION_NAMES = {
    radtel_rt880g.MemoryRegions.settingData: "settings",
    radtel_rt880g.MemoryRegions.channelData: "channels",
    radtel_rt880g.MemoryRegions.zoneData: "zones",
    radtel_rt880g.MemoryRegions.fmData: "FM broadcast memories",
}


def _wait_for_ack(pipe, timeout=ACK_TIMEOUT):
    """Return the first byte the radio sends within timeout, or b""."""
    deadline = time.monotonic() + timeout
    while True:
        reply = pipe.read(1)
        if reply:
            return reply[:1]
        if time.monotonic() >= deadline:
            return b""


def _write_block(radio, region, block_number, data):
    block_size = radio.BLOCK_SIZE
    start = block_number * block_size
    payload = bytes(data[start:start + block_size])
    _name, region_id = region
    header = bytes((region_id, (block_number >> 8) & 0xFF,
                    block_number & 0xFF))
    frame = header + payload
    frame += bytes([checksum.checksum_8bit(frame)])
    radio.pipe.write(frame)
    reply = _wait_for_ack(radio.pipe)
    if reply != ACK:
        if reply:
            detail = "answered %s instead of ACK" % reply.hex()
        else:
            detail = "did not acknowledge within %i seconds" % ACK_TIMEOUT
        raise errors.RadioError(
            "The RT-880G %s while writing %s block %i. Switch the radio off "
            "and on before reading or writing again."
            % (detail, region[0], block_number + 1))


def do_upload(radio):
    status = chirp_common.Status()
    status.msg = "Uploading to radio"
    status.cur = 0
    status.max = radtel_rt880g.get_total_upload_blocks()

    # Like the OEM CPS, read the first block before writing.
    radtel_rt880g._read_block(radio, radio.START_ADDR, radio.BLOCK_SIZE)

    data = radio.get_mmap()
    for item in radtel_rt880g.MemoryRegions:
        _start, length, region_id = radtel_rt880g.MEMORY_REGIONS_RANGES[item]
        item_bytes = radtel_rt880g.get_bytes_for_region(
            data, item, radio.BLOCK_SIZE)
        region = (REGION_NAMES.get(item, item.name), region_id)
        for block in range(length):
            status.cur += 1
            radio.status_fn(status)
            _write_block(radio, region, block, item_bytes)


directory.enable_reregistrations()


@directory.register
class NewChirpRT880G(radtel_rt880g.RT880G):
    """Radtel RT-880G (stock layout; OEM write ACK timing)."""

    def sync_out(self):
        """Upload to radio"""
        try:
            radtel_rt880g.enter_programming_mode(self.pipe, self.magic_enter)
            self.pipe.timeout = 1
            do_upload(self)
        except errors.RadioError:
            raise
        except Exception:
            LOG.exception("Unexpected error during upload")
            raise errors.RadioError(
                "Unexpected error communicating with the radio")
        finally:
            self.pipe.timeout = 0.25
            radtel_rt880g.exit_programming_mode(self.pipe, self.magic_exit)
