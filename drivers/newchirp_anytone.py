# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Compatibility fixes for CHIRP's AnyTone 5888UV driver."""

import warnings

from chirp import chirp_common
from chirp.drivers import anytone


class _SafeSqlModes(list):
    """Keep unknown three-bit SQL values readable as Off."""

    def __getitem__(self, index):
        try:
            return super().__getitem__(index)
        except (IndexError, TypeError):
            return "Off"


anytone.SQL_MODES = _SafeSqlModes(anytone.SQL_MODES)

_original_get_memory = anytone.AnyTone5888UVRadio.get_memory


def _blank_location(radio, number):
    _mem, _flg = radio._get_memobjs(number)
    raw = _mem.get_raw()
    return raw == b"\xFF" * len(raw)


def _get_memory_without_setting_warning(self, number):
    # A 588UVN (mailbox UID 1429, Linux 1.0.94) keeps the flag nibble at 4
    # for every slot and stores an empty slot as 32 FF bytes; stock CHIRP
    # only treats flag 0x0F as empty and failed on 658 blank slots.
    if _blank_location(self, number):
        mem = chirp_common.Memory()
        mem.number = number
        mem.empty = True
        return mem
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="RadioSettingValueList should be provided with current_index",
            category=FutureWarning,
            module=r"chirp\.drivers\.anytone$",
        )
        return _original_get_memory(self, number)


anytone.AnyTone5888UVRadio.get_memory = _get_memory_without_setting_warning


_original_set_memory = anytone.AnyTone5888UVRadio.set_memory


def _set_memory_blanking_empty_slots(self, mem):
    _original_set_memory(self, mem)
    if mem.empty:
        # Store a deleted channel the way the radio stores its own blanks,
        # so radios that ignore the 0x0F flag (588UVN) also see it empty.
        _mem, _flg = self._get_memobjs(mem.number)
        _mem.set_raw(b"\xFF" * anytone.MEMORY_LOCATION_SIZE)


anytone.AnyTone5888UVRadio.set_memory = _set_memory_blanking_empty_slots
