# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Write live Icom CI-V channels when the template memory is empty.

CHIRP's ``icomciv`` ``set_memory`` reads one fixed memory (``_template``)
and edits that frame into the channel being written. The IC-7410 uses
memory 99, an ordinary user memory. When 99 is empty the radio answers
``1A 00 00 99 FF``: three data bytes. CHIRP then lays the 42-byte IC-7410
layout over them and stops at the name with ``ord() expected a character,
but string of length 0 found``, so no channel could be written to a radio
whose memory 99 was empty (2026-12-09, Linux 1.0.92, mailbox UID 1371).

When the template comes back empty, the frame of the channel being written
is used instead (it carries that channel's own unknown fields). If that one
is empty too, a blank frame of the full layout length is used, with the
filter fields set to FIL1 (the radio has no filter 0), and a second (TX)
block, where the layout has one, starting from the channel's mode and the
88.5 Hz default tone instead of LSB and 0 Hz.
"""

import logging

from chirp.drivers import icomciv


LOG = logging.getLogger(__name__)

_FILTER_FIELDS = ("filter", "filter_tx")
_TONE_TX_FIELDS = ("rtone_tx", "ctone_tx")
_DEFAULT_TONE = 885  # tenths of a hertz


def _layout_bytes(frame):
    """Full length in bytes of the frame's memory layout."""
    probe = type(frame)()
    probe.initialize()
    return len(probe.get_data())


def _is_short(frame):
    return len(frame.get_data()) < _layout_bytes(frame)


def _target_frame(radio, number):
    frame = radio._classes["mem"]()
    if radio._is_special(number):
        info = radio._get_special_info(number)
        if radio._rf.has_bank:
            frame.set_location(info.channel, info.bank)
        else:
            frame.set_location(info.channel)
    elif radio._rf.has_bank:
        ch, bnk = radio.mem_to_ch_bnk(number)
        frame.set_location(ch, bnk)
    else:
        frame.set_location(number)
    radio._send_frame(frame)
    frame.read(radio.pipe)
    return frame


def _set_if_present(obj, name, value):
    try:
        getattr(obj, name)
    except (AttributeError, KeyError):
        return
    setattr(obj, name, value)


def _blank_frame(radio, frame_class, mem):
    frame = frame_class()
    frame.initialize()
    obj = frame.get_obj()
    for name in _FILTER_FIELDS:
        _set_if_present(obj, name, 1)
    for name in _TONE_TX_FIELDS:
        _set_if_present(obj, name, _DEFAULT_TONE)
    if mem.mode in radio._MODES:
        _set_if_present(obj, "mode_tx", radio._MODES.index(mem.mode))
    # get_obj() wraps plain bytes only; set_memory calls it again.
    frame.set_data(bytes(frame.get_data().get_packed()))
    return frame


def _patch():
    base = icomciv.IcomCIVRadio
    if getattr(base, "newchirp_template_safe", False):
        return
    get_template = base._get_template_memory
    set_memory = base.set_memory

    def _get_template_memory(self):
        frame = get_template(self)
        mem = getattr(self, "_newchirp_writing", None)
        if mem is None or not _is_short(frame):
            return frame
        number = mem.number
        LOG.info("Template memory %s is empty; using channel %s instead",
                 self._template, number)
        target = _target_frame(self, number)
        if not _is_short(target):
            return target
        LOG.info("Channel %s is empty too; starting from a blank frame",
                 number)
        return _blank_frame(self, type(frame), mem)

    def safe_set_memory(self, mem):
        self._newchirp_writing = None if mem.empty else mem
        try:
            return set_memory(self, mem)
        finally:
            self._newchirp_writing = None

    base._get_template_memory = _get_template_memory
    base.set_memory = safe_set_memory
    base.newchirp_template_safe = True


_patch()
