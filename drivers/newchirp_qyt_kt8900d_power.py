# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Read the third (Low) power level of newer QYT KT-8900D radios.

Stock CHIRP ``btech.KT8900D`` (pinned f28d9202 and kk7ds/chirp master as
of 2026-12-17) offers two power levels, High (0) and Low (1), and decodes a
channel with ``POWER_LEVELS[int(_mem.power)]``. Newer KT-8900D units have
three levels, High/Mid/Low, and store Low as 2 in the same 2-bit field, so
every Low channel fails with "list index out of range" and is left out of
the read. A 2026-12-16 KT-8900D report (NewChirp 1.0.94, mailbox UID 1524,
MCU fingerprint VC8192) hit this on GMRS channels 2 and 4-7 (record byte 15
= 0x02, power bits ......10b); channels 1 and 3 hold 1 and 15-22 hold 0.

Evidence for the encoding:

- CHIRP issue #9960 (newer KT-8900D with Low/Mid/High): a channel CHIRP
  wrote as "Low" (1) came out as Medium on the radio, and a channel set to
  Low on the radio failed to load in CHIRP. A reply there says the
  Radioddity DB25-G model reads and writes those radios with all three
  levels. CHIRP issue #11694 (2024-11, blocked) asks for the same levels.
- ``btech.DB25G`` (QYT-built, same ``MSTRING_KT8900D`` handshake and
  memory layout) uses High=0, Mid=1, Low=2.
- The QYT KT-8900D manual (revised 2020-03-08, qytradio.com) describes the
  older two-level radio (TXP: HIGH to LOW; 25 W / 20 W VHF/UHF).

Neither the fingerprint nor any setting is known to tell the two hardware
versions apart, and on a two-level radio 1 means Low. So the three-level
list (High/Mid/Low) is used only when a stored channel holds the value 2,
which only a three-level radio writes. Otherwise stock CHIRP's two levels
are kept. A raw 3 (never seen) is shown as High and written back unchanged
unless the channel's power is edited.

``POWER_LEVELS`` is a module global that stock CHIRP sets in
``get_features``; it is set again before each channel read and write here,
so a second btech radio open in another tab cannot change which list a
KT-8900D channel is decoded with.
"""

import logging

from chirp import chirp_common
from chirp.drivers import btech


LOG = logging.getLogger(__name__)

THREE_LEVEL_LOW = 2

THREE_POWER_LEVELS = [
    chirp_common.PowerLevel("High", watts=25),
    chirp_common.PowerLevel("Mid", watts=15),
    chirp_common.PowerLevel("Low", watts=5),
]

_Radio = btech.KT8900D
_TWO_POWER_LEVELS = list(_Radio._power_levels)


def _original(name):
    current = _Radio.__dict__.get(name) or getattr(_Radio, name)
    return getattr(current, "newchirp_original", current)


_original_get_features = _original("get_features")
_original_get_memory = _original("get_memory")
_original_set_memory = _original("set_memory")
_original_process_mmap = _original("process_mmap")


def _used(record):
    return record.get_raw()[:1] != b"\xFF"


def _detect_three_levels(radio):
    memory = radio._memobj.memory
    for number in range(0, radio._upper + 1):
        record = memory[number]
        if _used(record) and int(record.power) == THREE_LEVEL_LOW:
            return True
    return False


def _power_levels(radio):
    mmap = getattr(radio, "_mmap", None)
    cached = getattr(radio, "_newchirp_power_levels", None)
    if cached is not None and cached[0] is mmap:
        return cached[1]
    levels = _TWO_POWER_LEVELS
    if mmap is not None and getattr(radio, "_memobj", None) is not None:
        if _detect_three_levels(radio):
            levels = THREE_POWER_LEVELS
            LOG.info("KT-8900D image stores power 2: using High/Mid/Low")
    radio._newchirp_power_levels = (mmap, levels)
    return levels


def _use_levels(radio):
    levels = _power_levels(radio)
    radio._power_levels = levels
    btech.POWER_LEVELS = levels
    return levels


def _unknown_powers(radio):
    store = getattr(radio, "_newchirp_unknown_power", None)
    if store is None:
        store = {}
        radio._newchirp_unknown_power = store
    return store


def process_mmap(self):
    self._newchirp_power_levels = None
    self._newchirp_unknown_power = {}
    return _original_process_mmap(self)


def get_features(self):
    _use_levels(self)
    rf = _original_get_features(self)
    _use_levels(self)
    rf.valid_power_levels = list(self._power_levels)
    return rf


def get_memory(self, number):
    levels = _use_levels(self)
    unknown = _unknown_powers(self)
    unknown.pop(number, None)
    record = self._memobj.memory[number]
    raw = None
    if _used(record):
        raw = int(record.power)
    if raw is None or raw < len(levels):
        return _original_get_memory(self, number)

    # Decode with a known value, then put the record back as it was.
    record.power = 0
    try:
        mem = _original_get_memory(self, number)
    finally:
        record.power = raw
    LOG.warning("KT-8900D channel %s has unknown power value %i; showing "
                "%s", number, raw, levels[0])
    mem.power = levels[0]
    unknown[number] = (raw, levels[0])
    return mem


def set_memory(self, mem):
    _use_levels(self)
    result = _original_set_memory(self, mem)
    kept = _unknown_powers(self).get(mem.number)
    if kept is not None and not mem.empty:
        raw, shown = kept
        if mem.power == shown:
            self._memobj.memory[mem.number].power = raw
    return result


for _name, _func, _orig in (
        ("process_mmap", process_mmap, _original_process_mmap),
        ("get_features", get_features, _original_get_features),
        ("get_memory", get_memory, _original_get_memory),
        ("set_memory", set_memory, _original_set_memory)):
    _func.newchirp_original = _orig
    setattr(_Radio, _name, _func)
