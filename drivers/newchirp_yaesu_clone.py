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
from chirp.drivers import ft1d, ft2d, ft4, vx8, yaesu_clone


IDLE_TIMEOUT = 5.0
# A radio still sending (or waiting for an ACK) answers within this time.
RELEASE_IDLE = 1.0
# Extra time to press the radio's key after the first silent window.
LISTEN_AGAIN = 45.0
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


class _PrefixedPipe:
    """A serial port with the first bytes of a clone already read."""

    def __init__(self, pipe, prefix):
        self._pipe = pipe
        self._prefix = prefix

    def __getattr__(self, name):
        return getattr(self._pipe, name)

    def read(self, size=1):
        data, self._prefix = self._prefix[:size], self._prefix[size:]
        if len(data) < size:
            data += self._pipe.read(size - len(data))
        return data

    def write(self, data):
        return self._pipe.write(data)


def _show_cue(radio, message):
    if radio.status_fn:
        status = chirp_common.Status()
        status.msg = message
        status.cur = 0
        status.max = radio.get_memsize()
        radio.status_fn(status)


def _wait_for_first_byte(pipe, seconds):
    """Listen without sending, so a key pressed at any moment is heard."""
    start = _now()
    while _now() - start < seconds:
        data = pipe.read(1)
        if data:
            return data
    return b""


_ORIGINAL_CLONE_IN = yaesu_clone._clone_in


def _clone_in(radio):
    try:
        return _ORIGINAL_CLONE_IN(radio)
    except errors.RadioNoResponse as exc:
        no_response = exc
    released = (
        len(getattr(radio, "_block_lengths", ())) >= 2
        and _release_waiting_radio(radio)
    )
    reset = getattr(radio.pipe, "reset_input_buffer", None)
    if callable(reset):
        try:
            reset()
        except Exception:
            pass
    if released:
        _show_cue(radio, _ready_cue(radio))
        return _ORIGINAL_CLONE_IN(radio)
    # Nothing at all arrived. The first window is only 15 s, and a VX-8R
    # that got no answer to an early press shows ERROR and must be put back
    # in CLONE mode first (2026-12-27 VX-8R report, mailbox UID 1770), so
    # keep the port open and listen on instead of failing at once.
    _show_cue(radio, _ready_cue(radio) + " Nothing received yet; if the "
              "display shows ERROR, put the radio back in CLONE mode first.")
    pipe = radio.pipe
    first = _wait_for_first_byte(pipe, LISTEN_AGAIN)
    if not first:
        raise no_response
    radio.pipe = _PrefixedPipe(pipe, first)
    try:
        return _ORIGINAL_CLONE_IN(radio)
    finally:
        radio.pipe = pipe


_clone_in.newchirp_release_waiting = True
if not getattr(yaesu_clone._clone_in, "newchirp_release_waiting", False):
    yaesu_clone._clone_in = _clone_in


# CHIRP tells every VX-8 owner to use the DATA jack. Only the VX-8GR/GE has
# one; the VX-8R and VX-8DR clone through MIC/SP (VX-8R Operating Manual,
# page 135, CT-134 cable; VX-8GE manual, CT-144 cable between DATA jacks).
# They need separate TX and RX lines (G4HFQ FTBVX8 help file, 2014).
_original_vx8_prompts = vx8.VX8Radio.get_prompts.__func__


def _vx8_prompts(cls):
    prompts = _original_vx8_prompts(cls)
    if cls.MODEL != "VX-8GE":
        for field in ("pre_download", "pre_upload"):
            text = getattr(prompts, field) or ""
            setattr(prompts, field, text.replace(
                "to DATA jack.",
                "to MIC/SP jack. Use a cable made for the VX-8;\n"
                "     a 2-wire cable (such as a VX-7 cable) does not work."))
    return prompts


_vx8_prompts.newchirp_mic_sp_jack = True
if not getattr(_original_vx8_prompts, "newchirp_mic_sp_jack", False):
    vx8.VX8Radio.get_prompts = classmethod(_vx8_prompts)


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

