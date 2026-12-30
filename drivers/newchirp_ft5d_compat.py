# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Read every squelch type on the Yaesu FT2D, FT3D and FT5D.

The radios keep the squelch type in a 4-bit field, but the pinned CHIRP
driver decodes it with a list of four (none, Tone, TSQL, DTCS). Any other
type raised "list index out of range", so the channel could not be read: an
FT5D owner's channel 1 holds 8 (2026-12-29, mailbox UID 1927). CHIRP also
offers four more types for these radios that it cannot write.

The other types have no confirmed CHIRP equivalent here. Like the FT-70D
override, they read as no tone and the stored value is kept on write unless
another tone mode is chosen. Everything else stays stock.
"""

import logging

from chirp.drivers import ft2d


LOG = logging.getLogger(__name__)

TMODES = ("", "Tone", "TSQL", "DTCS")


def _get_tmode(self, mem, _mem):
    raw = int(_mem.tone_mode)
    if raw < len(TMODES):
        mem.tmode = TMODES[raw]
        return
    LOG.debug("Memory %s has squelch type %i, shown as none", mem.number, raw)
    mem.tmode = ""


def _set_tmode(self, _mem, mem):
    if mem.tmode == "" and int(_mem.tone_mode) >= len(TMODES):
        # Read as no tone: keep the squelch type CHIRP cannot show.
        return
    _mem.tone_mode = TMODES.index(mem.tmode)


def _wrap_get_features(get_features):
    def wrapped(self):
        rf = get_features(self)
        rf.valid_tmodes = list(TMODES)
        return rf

    return wrapped


def _wrap_set_memory(set_memory):
    def wrapped(self, mem):
        _mem, flag = self.slotloc(mem.number, mem.extd_number)[:2]
        if flag is not None and not (flag.used and flag.valid):
            # An unused slot can hold a deleted channel's squelch type.
            _mem.tone_mode = 0
        return set_memory(self, mem)

    return wrapped


_get_tmode.newchirp_ft5d = True
if not getattr(ft2d.FT2D._get_tmode, "newchirp_ft5d", False):
    # FT2Dv2, FT3D and FT5D inherit all four.
    ft2d.FT2D._get_tmode = _get_tmode
    ft2d.FT2D._set_tmode = _set_tmode
    ft2d.FT2D.get_features = _wrap_get_features(ft2d.FT2D.get_features)
    ft2d.FT2D.set_memory = _wrap_set_memory(ft2d.FT2D.set_memory)
