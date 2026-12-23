# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Refuse a Kenwood TK-x80 write when the channel table is not valid.

CHIRP's ``tk280`` driver (TK-280, TK-380, TK-780, TK-880) keeps each
channel's place in a 250-entry table at 0x0300: group, number in group,
group record and memory slot. Writing a channel walks that table to find a
free slot and stops with a bare ``KeyError`` when two entries share a slot.

A TK-880 read on Windows 1.0.99 (mailbox UID 1607) came back with that table
full of other data (short text records, channel number 0, slots used twice)
and no channel frequencies at 0x2000. Every write stopped with "Could not
prepare channel 1 (GMRS/FRS 1): 68", which told the owner nothing.

Before any channel is changed, the table is checked. If it does not hold a
valid layout, the write stops with a message that says so. Nothing is sent
to the radio, because the bridge prepares every channel before uploading.
"""

from chirp import errors
from chirp.drivers import tk280


_SLOTS = 250
_EMPTY = 0xFF


def mapping_table_problem(memobj):
    """Describe the first inconsistency in the channel table, or None."""
    used = {}
    groups = {int(memobj.groups[i].number): i for i in range(_SLOTS)
              if int(memobj.groups[i].number) != _EMPTY}
    for i in range(_SLOTS):
        mapping = memobj.group_mapping[i]
        group = int(mapping.group)
        if group == _EMPTY:
            continue
        number = int(mapping.number)
        index = int(mapping.index)
        group_index = int(mapping.group_index)
        if group not in groups:
            return "entry %i names group %i, which has no group record" % (
                i, group)
        if not 1 <= number <= _SLOTS:
            return "entry %i has channel number %i" % (i, number)
        if group_index != groups[group]:
            return "entry %i points at group record %i, not %i" % (
                i, group_index, groups[group])
        if index >= _SLOTS:
            return "entry %i has memory slot %i" % (i, index)
        if index in used:
            return "entries %i and %i share memory slot %i" % (
                used[index], i, index)
        used[index] = i
    return None


def _message(radio, problem):
    model = getattr(radio, "MODEL", "") or "radio"
    return (
        "This %s's channel table does not match the layout NewChirp knows "
        "(%s), so its channels cannot be written safely. Nothing was "
        "written to the radio. Please send a bug report with the radio "
        "image attached." % (model, problem))


def _patch():
    group_class = tk280.TKx80Group
    if getattr(group_class, "newchirp_mapping_checked", False):
        return
    set_memory = group_class.set_memory

    def checked_set_memory(self, mem):
        problem = mapping_table_problem(self._memobj)
        if problem:
            raise errors.RadioError(_message(self._parent, problem))
        return set_memory(self, mem)

    group_class.set_memory = checked_set_memory
    group_class.newchirp_mapping_checked = True


_patch()
