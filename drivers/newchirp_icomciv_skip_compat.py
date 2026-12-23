# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Write scan-skip channels to live Icom CI-V radios without a skip field.

CHIRP's ``icomciv`` ``set_memory`` stores a channel's scan skip with
``memobj.skip = 0`` when ``mem.skip == "S"``, without checking that the
radio's memory layout has a skip field. Only the IC-7000 and IC-7410 layouts
do. On every other CI-V radio (IC-7300, IC-7610, IC-9700 bands, IC-7200,
IC-746/746PRO, IC-7400, IC-910, IC-7100) the bitwise struct raises
``KeyError: 'skip'`` and the write stops at the first channel marked Skip
(2026-12-22 IC-7300 report, Linux 1.0.99, mailbox UID 1670). The "" branch
already caught that KeyError; the "S" branch did not.

These radios advertise no scan-skip values (``valid_skips = []``) and have
nowhere to store one, so a channel marked Skip is written as an ordinary
channel. Radios whose layout has the field keep CHIRP's behaviour.
"""

import logging

from chirp.drivers import icomciv


LOG = logging.getLogger(__name__)

_HAS_SKIP = {}


def frame_has_skip(frame_class):
    """True when the CI-V memory layout of frame_class has a skip field."""
    try:
        return _HAS_SKIP[frame_class]
    except KeyError:
        pass
    frame = frame_class()
    frame.initialize()
    try:
        getattr(frame.get_obj(), "skip")
    except (AttributeError, KeyError):
        has_skip = False
    else:
        has_skip = True
    _HAS_SKIP[frame_class] = has_skip
    return has_skip


def _patch():
    base = icomciv.IcomCIVRadio
    if getattr(base, "newchirp_skip_safe", False):
        return
    set_memory = base.set_memory

    def skip_safe_set_memory(self, mem):
        if (not mem.empty and mem.skip
                and not frame_has_skip(self._classes["mem"])):
            LOG.info("%s memories have no scan-skip field; writing channel "
                     "%s without skip %r", self.MODEL, mem.number, mem.skip)
            mem = mem.dupe()
            mem.skip = ""
        return set_memory(self, mem)

    base.set_memory = skip_safe_set_memory
    base.newchirp_skip_safe = True


_patch()
