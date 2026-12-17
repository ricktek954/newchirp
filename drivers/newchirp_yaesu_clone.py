# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Accept a completed Yaesu clone read after a slow final data chunk, and
recover a radio that started sending before the port was open."""

import re
import time

from chirp import chirp_common, errors
from chirp.drivers import ft1d, ft2d, ft4, yaesu_clone


IDLE_TIMEOUT = 5.0
# A radio still sending (or waiting for an ACK) answers within this time.
RELEASE_IDLE = 1.0
_now = time.monotonic


def _chunk_read(
    pipe,
    count,
    status_fn,
    cmd_ack=yaesu_clone.CMD_ACK,
    clock=time.monotonic,
):
    """Read a clone block without rejecting a late, complete final chunk."""
    timer = clock()
    block = 32
    data = b""
    had_data = False
    while len(data) < count:
        chunk_size = min(block, count - len(data))
        chunk = pipe.read(chunk_size)
        if chunk:
            timer = clock()
            had_data = True
            data += chunk
            if data[0] == cmd_ack:
                data = data[1:]  # Chew an echo'd ACK from a 2-pin cable.

        # Completion must win over the idle timeout. The radio can take more
        # than the old two-second limit to deliver the final chunk.
        if len(data) == count:
            break
        if clock() - timer > IDLE_TIMEOUT:
            if not had_data:
                raise errors.RadioNoResponse()
            raise errors.RadioError("Timed out reading from radio")
        status = chirp_common.Status()
        status.msg = "Cloning from radio"
        status.max = count
        status.cur = len(data)
        status_fn(status)
    return data


_chunk_read.newchirp_completion_first = True
if not getattr(
    yaesu_clone._chunk_read,
    "newchirp_completion_first",
    False,
):
    yaesu_clone._chunk_read = _chunk_read


# A Yaesu clone read starts when the user presses a key on the radio. CHIRP
# opens the port the moment OK is clicked; NewChirp starts its bridge first,
# which took about 5 s on a Windows 10 PC before COM1 was open (2026-12-15
# VX-5 report, mailbox UID 1477: transfer started 04:07:06, port open about
# 04:07:11, silent 15 s window, error 04:07:26). A key pressed in that gap
# sends the ID block to a closed port, and the radio then waits for its ACK.
# Upstream sends that ACK after the silent window but stops reading at once,
# so the radio sends its next block to a closed port and waits again, and
# the next read fails the same way. Here the radio is heard out (ACKing each
# block) until it goes quiet, then the read is armed once more.
_SEND_KEY = re.compile(
    r"after\s+clicking\s+OK[^,]*,[^\n]*?\bpress(?:es)?\s+(?:the\s+)?"
    r"(\[[^\]]+\](?:\([^)]*\))?)",
    re.IGNORECASE,
)


def _ready_cue(radio):
    """The bridge's "Radio is ready - press ..." cue for this radio."""
    try:
        prompt = radio.get_prompts().pre_download or ""
    except Exception:
        prompt = ""
    match = _SEND_KEY.search(re.sub(r"<[^>]+>", "", prompt))
    key = match.group(1) if match else "the send key"
    return "Radio is ready - press %s on the radio now." % key


def _read_until_quiet(pipe, limit, idle=RELEASE_IDLE):
    """Read until ``idle`` seconds pass without a byte or ``limit`` bytes."""
    data = b""
    last = _now()
    while len(data) < limit and _now() - last < idle:
        chunk = pipe.read(min(256, limit - len(data)))
        if chunk:
            data += chunk
            last = _now()
    return data


def _release_waiting_radio(radio):
    """ACK a radio left mid-clone until it stops; return bytes it sent."""
    pipe = radio.pipe
    ack = bytes([radio._cmd_ack])
    limit = radio.get_memsize() + 64
    total = 0
    # __clone_in has just sent the ACK for the block that was missed.
    while total < limit:
        data = _read_until_quiet(pipe, limit - total + 1)
        if data[:1] == ack:
            data = data[1:]  # Our own ACK, echoed by a one-wire cable.
        if not data:
            break
        total += len(data)
        pipe.write(ack)
    return total


_ORIGINAL_CLONE_IN = yaesu_clone._clone_in


def _clone_in(radio):
    try:
        return _ORIGINAL_CLONE_IN(radio)
    except errors.RadioNoResponse:
        if len(getattr(radio, "_block_lengths", ())) < 2:
            raise
        if not _release_waiting_radio(radio):
            raise
    reset = getattr(radio.pipe, "reset_input_buffer", None)
    if callable(reset):
        try:
            reset()
        except Exception:
            pass
    if radio.status_fn:
        status = chirp_common.Status()
        status.msg = _ready_cue(radio)
        status.cur = 0
        status.max = radio.get_memsize()
        radio.status_fn(status)
    return _ORIGINAL_CLONE_IN(radio)


_clone_in.newchirp_release_waiting = True
if not getattr(yaesu_clone._clone_in, "newchirp_release_waiting", False):
    yaesu_clone._clone_in = _clone_in


class _MTOYaesuSC35BankModel(
    ft4.YaesuSC35GenericBankModel,
    chirp_common.MTOBankModel,
):
    """Describe the FT-1/2/3/5 bitmask banks as multi-bank mappings."""


_OriginalFT1BankModel = ft1d.FT1BankModel
_OriginalFT2BankModel = ft2d.FT2BankModel


class _MTOFT1BankModel(
    _OriginalFT1BankModel,
    chirp_common.MTOBankModel,
):
    """Describe the FT-1/2/3/5 ordered bank lists as multi-bank mappings."""

    def __init__(self, radio, name="Banks"):
        chirp_common.BankModel.__init__(self, radio, name)
        self._bank_mappings = []
        for index, _bank in enumerate(self._radio._memobj.bank_info):
            bank = ft1d.FT1Bank(self, "%i" % index, "BANK-%i" % index)
            bank.index = index
            self._bank_mappings.append(bank)


class _MTOFT2BankModel(
    _OriginalFT2BankModel,
    chirp_common.MTOBankModel,
):
    """Describe the FT-2/5 ordered bank lists as multi-bank mappings."""

    def __init__(self, radio, name="Banks"):
        chirp_common.BankModel.__init__(self, radio, name)
        self._bank_mappings = []
        for index, _bank in enumerate(self._radio._memobj.bank_info):
            bank = ft2d.FT2Bank(self, "%i" % index, "BANK-%i" % index)
            bank.index = index
            self._bank_mappings.append(bank)


ft4.YaesuSC35GenericBankModel = _MTOYaesuSC35BankModel
ft1d.FT1BankModel = _MTOFT1BankModel
ft2d.FT2BankModel = _MTOFT2BankModel

