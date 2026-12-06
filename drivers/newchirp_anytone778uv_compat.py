# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Compatibility fix for CHIRP's AnyTone 778UV family driver.

The driver erases a channel by filling its 32-byte record with 0xFF and
clearing its bit in the occupied bitfield. A radio can be left with the
record erased but the bit still set, for example when the supply voltage
drops near the end of a write (2026-12-06 AnyTone 778UV VOX report, mailbox
UID 1289). CHIRP then decodes the 0xFF tone byte, raises "unknown ctcss tone
value: ff", and the channel cannot be read, edited or written.

Such a slot holds no channel, so report it as empty. The next write erases
it like every other unused slot, which clears the stale bit on the radio.
A record that is not entirely 0xFF still goes through CHIRP's decoder, so
other damage is still reported.
"""

import logging

from chirp import chirp_common
from chirp.drivers import anytone778uv


LOG = logging.getLogger(__name__)

_original_get_memory = anytone778uv.AnyTone778UVBase.get_memory


def _get_memory_treating_erased_records_as_empty(self, number):
    record = self._memobj.memory[number - 1]
    raw = record.get_raw(asbytes=True)
    if raw and raw == b"\xff" * len(raw):
        status = self._memobj.memory_status
        if anytone778uv.get_bitfield(status.occupied_bitfield, number - 1):
            LOG.warning(
                "Channel %i is marked in use but its record is erased; "
                "showing it as empty", number)
        memory = chirp_common.Memory()
        memory.number = number
        memory.empty = True
        return memory
    return _original_get_memory(self, number)


anytone778uv.AnyTone778UVBase.get_memory = (
    _get_memory_treating_erased_records_as_empty
)
