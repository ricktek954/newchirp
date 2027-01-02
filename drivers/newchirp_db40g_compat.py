# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Read Radioddity DB40-G channels that store a tone of 0.

Stock CHIRP ``radioddity_db40g`` (pinned f28d9202) treats only 0xFFFF as "no
tone". A 2026-12-31 report (mailbox UID 1974) has channel 36 with rxtone
0xFFFF and txtone 0x0000: it decoded as a 0.0 Hz tone, which CHIRP refuses,
so the channel was left out. No CTCSS tone is 0 Hz, so 0 is read as no tone.

Reading changes nothing in the image. A channel that is edited is stored with
0xFFFF, the value stock CHIRP writes for no tone.
"""

from chirp.drivers import radioddity_db40g

_stock_decode_tone = getattr(
    radioddity_db40g._decode_tone, "newchirp_original",
    radioddity_db40g._decode_tone)


def _decode_tone(value):
    if value == 0:
        return "", None, None
    return _stock_decode_tone(value)


_decode_tone.newchirp_original = _stock_decode_tone
radioddity_db40g._decode_tone = _decode_tone
