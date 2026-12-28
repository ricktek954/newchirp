# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Make CHIRP's IC-91/92AD driver decode and encode memories again.

``ic9x_ll.MEMORY_FRAME_FORMAT`` declares its record as ``mem[1]``. CHIRP's
bitwise parser returns that as a one-element array, but the driver uses it
as the record itself. Every read stopped at the first stored channel with
"Unknown attribute mode in <class 'chirp.bitwise.arrayDataElement'>"
(IC-92AD, macOS 1.0.113, mailbox UID 1872). Writing was worse: assigning a
field to the array sets nothing, so ``set_memory`` would have sent the
driver's built-in example channel instead of the user's. Nobody could reach
that, because a channel has to be read first.

Declaring a single ``mem`` record fixes both. The record's layout does not
change, and a CHIRP version without the ``mem[1]`` line is left alone.

The driver also marks an unused slot empty only below the band's last
channel, so an unused channel 849 (band A) or 399 (band B) came back as a
0 MHz channel and would have been written to the radio.
"""

from chirp.drivers import ic9x, ic9x_ll


ic9x_ll.MEMORY_FRAME_FORMAT = ic9x_ll.MEMORY_FRAME_FORMAT.replace(
    "} mem[1];", "} mem;")


def _patch():
    base = ic9x.IC9xRadio
    if getattr(base, "newchirp_last_slot_safe", False):
        return
    get_memory = base.get_memory

    def last_slot_safe_get_memory(self, number):
        mem = get_memory(self, number)
        if not mem.empty and not mem.freq:
            mem.empty = True
        return mem

    base.get_memory = last_slot_safe_get_memory
    base.newchirp_last_slot_safe = True


_patch()
