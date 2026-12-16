# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Keep TH-9800 reads usable when an unused tone field is malformed.

Some TH-9800-family images contain active channel records whose CTCSS field
or DTCS field holds a reserved value even though the channel does not use that
tone mode. Upstream CHIRP assigns both fields unconditionally, and the Memory
validator aborts the whole read. Preserve the channel and use a safe default
when the stored value cannot be represented.

It also reads the radio the way TYT's own programming software does (see
"Clone transport" below).
"""

import logging
import struct
import time as _time

from chirp import chirp_common
from chirp import errors as _errors
from chirp import memmap as _memmap
from chirp import util as _util
from chirp.drivers import th9800


_ORIGINAL_GET_MEMORY = th9800.TYTTH9800Base.get_memory
_DEFAULT_TONE = 88.5
_DEFAULT_DTCS = 23
_TONE_FIELDS = ("rtone", "ctone", "dtcs")
_TONE_VALIDATION_ERRORS = (
    "is not a valid value for `ctone'",
    "is not a valid value for `dtcs'",
)


def _is_malformed_tone_error(self, number, exc):
    message = str(exc)
    if any(fragment in message for fragment in _TONE_VALIDATION_ERRORS):
        return True
    if not message.startswith("`") or "' is not in valid list:" not in message:
        return False

    value = message[1:message.index("'")]
    mem = self._memobj.memory[number - 1]
    expected = {
        str(int(mem.ctcss) / 10.0),
        str(int(mem.dtcs)),
    }
    return value in expected


def _get_memory(self, number):
    try:
        return _ORIGINAL_GET_MEMORY(self, number)
    except ValueError as exc:
        if not _is_malformed_tone_error(self, number, exc):
            raise

    # Temporarily bypass the tone validators so the upstream decoder can finish
    # constructing the rest of the memory. Unsupported values are replaced with
    # safe defaults immediately afterwards while the original image bytes stay
    # untouched.
    old_validators = {
        field: chirp_common.Memory._valid_map[field] for field in _TONE_FIELDS
    }
    for field in _TONE_FIELDS:
        chirp_common.Memory._valid_map[field] = lambda _value: True
    try:
        memory = _ORIGINAL_GET_MEMORY(self, number)
    finally:
        for field, validator in old_validators.items():
            chirp_common.Memory._valid_map[field] = validator

    if not chirp_common.VALIDTONE(memory.ctone):
        memory.rtone = _DEFAULT_TONE
        memory.ctone = _DEFAULT_TONE
    if memory.dtcs not in chirp_common.ALL_DTCS_CODES:
        memory.dtcs = _DEFAULT_DTCS
    return memory


_get_memory.newchirp_tolerant_tone = True
if not getattr(
    th9800.TYTTH9800Base.get_memory,
    "newchirp_tolerant_tone",
    False,
):
    th9800.TYTTH9800Base.get_memory = _get_memory


# --- Clone transport, following TYT's own programming software -----------
#
# TYT TH-9800 programming software v2.0.8 (Radioddity
# TYT_TH-9800_Software_20220829.zip, SHA-256 c2612848...; Program.exe
# SHA-256 89a82e33..., Ghidra 12.1.4, FUN_0043c0d2), compared with CHIRP:
#
# - Handshake: the CPS sends "\x02PROGRAM"'s first seven bytes one at a
#   time, 2 ms apart, then waits up to 500 ms for "A"; it starts over up to
#   eight times. CHIRP sends them in one write and gives up after one try.
# - After each 128-byte block the CPS waits 10 ms, clears the input buffer
#   and sends "A"; if the radio answers anything else it sends "A" again,
#   up to four times in all. CHIRP sends "A" once and stops with "Radio
#   NAKed block" (2026-12-06 report, mailbox UID 1302: firmware V14x, the
#   first blocks were acknowledged, then one was not).
# - The CPS reads 0x0100-0xFFFF in 128-byte blocks and ends with "ENDR",
#   as CHIRP does; the block requests and the write path are unchanged.

_LOG = logging.getLogger(__name__)

HANDSHAKE = b"\x02PROGRA"
HANDSHAKE_BYTE_GAP = 0.002
HANDSHAKE_WAIT = 0.5
HANDSHAKE_ATTEMPTS = 8
BLOCK_ACK_PAUSE = 0.01
BLOCK_ACK_ATTEMPTS = 4


def _discard_input(pipe):
    reset = getattr(pipe, "reset_input_buffer", None)
    if reset is not None:
        try:
            reset()
        except Exception as error:  # noqa: BLE001 - best effort only
            _LOG.debug("Could not clear the input buffer: %s", error)


def _wait_for(pipe, expected, seconds):
    """Read single bytes until @expected arrives or @seconds pass."""
    deadline = _time.monotonic() + seconds
    seen = bytearray()
    while True:
        byte = pipe.read(1)
        if byte == expected:
            return True, bytes(seen)
        if byte:
            seen += byte
        if _time.monotonic() >= deadline:
            return False, bytes(seen)


def _identify(radio):
    """TYT handshake, paced and retried as the CPS does."""
    pipe = radio.pipe
    seen = b""
    for attempt in range(1, HANDSHAKE_ATTEMPTS + 1):
        for value in HANDSHAKE:
            _time.sleep(HANDSHAKE_BYTE_GAP)
            _discard_input(pipe)
            pipe.write(bytes((value,)))
        acked, seen = _wait_for(pipe, b"A", HANDSHAKE_WAIT)
        if acked:
            break
        _LOG.debug("TH-9800 handshake attempt %i: %s", attempt,
                   _util.hexprint(seen) if seen else "no reply")
    else:
        if not seen:
            raise _errors.RadioNoResponse()
        raise _errors.RadioError(
            "Radio did not ACK first command: %s" % seen[:8].hex(" "))

    _discard_input(pipe)
    pipe.write(b"M\x02")
    ident = pipe.read(16)
    if len(ident) == 15:
        # Some firmware omits the model string's final 0x00 (as CHIRP).
        ident += b"\x00"
    if len(ident) != 16:
        raise _errors.RadioError(
            "Radio sent a short model string (%i bytes)" % len(ident))
    if not _send_ack(pipe):
        raise _errors.RadioError("Ack failed")
    return ident


def _send_ack(pipe):
    """Send "A" until the radio answers "A" (CPS: up to four times)."""
    reply = b""
    for attempt in range(1, BLOCK_ACK_ATTEMPTS + 1):
        _time.sleep(BLOCK_ACK_PAUSE)
        _discard_input(pipe)
        pipe.write(b"A")
        reply = pipe.read(1)
        if reply == b"A":
            if attempt > 1:
                _LOG.warning("TH-9800 acknowledged on attempt %i", attempt)
            return True
        _LOG.debug("TH-9800 ack attempt %i got %s", attempt,
                   reply.hex() if reply else "nothing")
    return False


def _download(radio, memsize=0x10000, blocksize=0x80):
    """Download from the TH-9800 the way TYT's CPS does."""
    data = _identify(radio)
    _LOG.info("ident:\n%s", _util.hexprint(data))
    for addr in range(0x100, memsize, blocksize):
        radio.pipe.write(struct.pack(">cHB", b"R", addr, blocksize))
        block = radio.pipe.read(blocksize + 4)
        if len(block) != blocksize + 4:
            _LOG.debug(_util.hexprint(block))
            raise _errors.RadioError(
                "Radio sent a short block at 0x%04X (%i of %i bytes)" % (
                    addr, len(block), blocksize + 4))
        if not _send_ack(radio.pipe):
            raise _errors.RadioError(
                "Radio did not acknowledge block 0x%04X after %i tries" % (
                    addr, BLOCK_ACK_ATTEMPTS))
        data += block[4:]
        if radio.status_fn:
            status = chirp_common.Status()
            status.cur = addr
            status.max = memsize
            status.msg = "Cloning from radio"
            radio.status_fn(status)

    radio.pipe.write(b"ENDR")
    return _memmap.MemoryMapBytes(data)


# Write path, from the same CPS routine (FUN_0043c0d2, "Write" dialog
# FUN_00430f9d): before each "W" block the CPS clears the input buffer, and
# when the radio answers anything but "A" it sends "ENDW" so the radio leaves
# programming mode, then stops. CHIRP did neither. The CPS writes
# 0x0060-0xF3FF and 0xFF00-0xFFFF; CHIRP's 0x0100-0xF3FF range is kept.
#
# One deliberate difference: a reply of 0xC1 is "A" with its top bit set,
# a corrupted acknowledgement rather than a refusal (2026-12-14 report,
# mailbox UID 1474: 72 blocks acknowledged, then "C1" at 0x2500, in the
# middle of the channel area). Write blocks carry no checksum, so a clean
# "A" proves no more about the data than "C1" does. Accept a few, then
# stop and blame the cable.
CORRUPT_ACK = b"\xC1"
CORRUPT_ACK_LIMIT = 3


def _set_program_date(radio):
    from datetime import date
    today = date.today()
    info = radio._memobj.info
    info.prog_yr = today.year
    info.prog_mon = today.month
    info.prog_day = today.day


def _upload(radio, memsize=0xF400, blocksize=0x80):
    """Upload to the TH-9800 the way TYT's CPS does."""
    data = _identify(radio)
    radio.pipe.timeout = 1
    if data != radio._mmap[0:radio._mmap_offset]:
        raise _errors.RadioError(
            "Model mismatch: \n%s\n%s" % (
                _util.hexprint(data),
                _util.hexprint(radio._mmap[0:radio._mmap_offset])))
    # The CPS (and CHIRP) record today's date as the last program date.
    _set_program_date(radio)

    corrupt_acks = 0
    offset = 0x0100
    for addr in range(offset, memsize, blocksize):
        mapaddr = addr + radio._mmap_offset - offset
        msg = struct.pack(">cHB", b"W", addr, blocksize)
        msg += radio._mmap[mapaddr:(mapaddr + blocksize)]
        _discard_input(radio.pipe)
        radio.pipe.write(msg)
        ack = radio.pipe.read(1)
        if ack == CORRUPT_ACK and corrupt_acks < CORRUPT_ACK_LIMIT:
            corrupt_acks += 1
            _LOG.warning("TH-9800 block 0x%04X acknowledged as C1 (A with "
                         "bit 7 set); cable noise", addr)
            ack = b"A"
        if ack != b"A":
            radio.pipe.write(b"ENDW")
            if ack == CORRUPT_ACK:
                raise _errors.RadioError(
                    "The radio's acknowledgements keep arriving garbled "
                    "(C1 instead of A, %i times by block 0x%04X). That is "
                    "noise on the programming cable. Blocks before 0x%04X "
                    "were written. Check the cable's plug, try another USB "
                    "port or cable, then read the radio and write again." % (
                        corrupt_acks + 1, addr, addr))
            raise _errors.RadioError(
                "Radio did not ack block 0x%04X (%s). Blocks before it "
                "were written; read the radio and write again." % (
                    addr, ack.hex() if ack else "no reply"))
        if radio.status_fn:
            status = chirp_common.Status()
            status.cur = addr
            status.max = memsize
            status.msg = "Cloning to radio"
            radio.status_fn(status)

    radio.pipe.write(b"ENDW")


th9800._identify = _identify
th9800._download = _download
th9800._upload = _upload
