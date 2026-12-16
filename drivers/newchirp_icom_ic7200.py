# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Icom IC-7200 CI-V support with a corrected memory field grammar."""

from chirp import directory
from chirp.drivers import icomciv


directory.enable_reregistrations()

IC7200_MEM_FORMAT = """
bbcd number[2];
u8   unknown:3,
     split:1,
     unknown_0:4;
lbcd freq[5];
u8   unknown2:5,
     mode:3;
u8   filter;
u8   unknown_1:3,
     dig:1,
     unknown_2:4;
"""


# IC-7200 1A 00 record (Icom IC-7200 Advanced Instructions p. 11-6): channel
# number (2 BCD bytes), split (00/10), then the receive block of frequency
# (5 bytes), mode, filter and data mode, then the same 8-byte block again,
# used for transmit when split is on. 19 bytes in all.
RX_BLOCK = slice(3, 11)
TX_BLOCK = slice(11, 19)
RECORD_LENGTH = 19
SPLIT_ON = 0x10


class IC7200MemFrame(icomciv.MemFrame):
    """Use valid bitwise continuation punctuation for IC-7200 records."""

    FORMAT = IC7200_MEM_FORMAT

    def send(self, src, dst, serial, willecho=True):
        """Send a memory with its transmit block matching when split is off.

        CHIRP edits the template memory (P2) into the channel being written,
        so every channel kept P2's frequency and mode in its transmit block
        (2026-12-13 report, mailbox UID 1463). The manual asks for the same
        data in both blocks when split is off.
        """
        data = self._data
        if hasattr(data, "get_packed"):
            data = data.get_packed()
        data = bytes(data)
        if len(data) == RECORD_LENGTH and not data[2] & SPLIT_ON:
            data = data[:TX_BLOCK.start] + data[RX_BLOCK]
            self._data = data
        return super().send(src, dst, serial, willecho)


@directory.register
class NewChirpIcom7200Radio(icomciv.Icom7200Radio):
    """Icom IC-7200 using the corrected shared CI-V memory frame."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._classes["mem"] = IC7200MemFrame
