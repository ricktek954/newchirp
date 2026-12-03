# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Read a TH-350 tone stored as 00 00 as "no tone".

Stock CHIRP ``th350.Th350Radio._decode_tone`` (pinned f28d9202) treats any
first byte below 0x80 as a CTCSS tone, so 00 00 becomes 0.0 Hz and the
channel fails to load with "`0.0' is not a valid value for `ctone'". The
radio marks no tone with FF FF, but a TH-350 US read on 2026-12-03 (mailbox
UID 1225) had channel 1 with a 123.0 Hz transmit tone and 00 00 as its
receive tone. 0.0 Hz is not a tone, so it reads as none; writing the channel
stores FF FF as the driver already does for no tone.
"""

from chirp.drivers import th350

_stock_decode_tone = th350.Th350Radio._decode_tone


def _decode_tone(self, _mem, which):
    tonea = int(getattr(_mem, "%stonea" % which))
    toneb = int(getattr(_mem, "%stoneb" % which))
    if tonea == 0 and toneb == 0:
        return None, None, None
    return _stock_decode_tone(self, _mem, which)


th350.Th350Radio._decode_tone = _decode_tone
