# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Compatibility fix for CHIRP's AnyTone 778UV family driver.

The driver erases a channel by filling its 32-byte record with 0xFF and
clearing its bit in the occupied bitfield. A radio can be left with the
record erased but the bit still set, for example when the supply voltage
drops near the end of a write (2026-12-06 AnyTone 778UV VOX report, mailbox
UID 1289). CHIRP then decodes the 0xFF tone byte, raises "unknown ctcss tone
value: ff", and the channel cannot be read, edited or written.

Such a slot holds no channel, so report it as empty. The next write erases
it like every other unused slot, which clears the stale bit on the radio.
A record that is not entirely 0xFF still goes through CHIRP's decoder, so
other damage is still reported.

The programming cable echoes everything sent to it, and CHIRP strips that
echo only when the reply starts with it. Bytes left in the port's input
from before the read (a Linux 1.0.91 read right after the radio was
switched on, mailbox UID 1320: 'T^@^@...^ST^' ahead of the echoed PROGRAM
and the radio's QX 06) hid the echo, so a radio that answered was reported
as "No initial response from radio." The port is now emptied before the
handshake, and an answer that ends with the echoed command and QX 06 is
accepted. The version reply that follows is still checked strictly.
"""

import logging
import time

from chirp import chirp_common, errors
from chirp.drivers import anytone778uv


LOG = logging.getLogger(__name__)

_original_get_memory = anytone778uv.AnyTone778UVBase.get_memory


def _get_memory_treating_erased_records_as_empty(self, number):
    record = self._memobj.memory[number - 1]
    raw = record.get_raw(asbytes=True)
    if raw and raw == b"\xff" * len(raw):
        status = self._memobj.memory_status
        if anytone778uv.get_bitfield(status.occupied_bitfield, number - 1):
            LOG.warning(
                "Channel %i is marked in use but its record is erased; "
                "showing it as empty", number)
        memory = chirp_common.Memory()
        memory.number = number
        memory.empty = True
        return memory
    return _original_get_memory(self, number)


anytone778uv.AnyTone778UVBase.get_memory = (
    _get_memory_treating_erased_records_as_empty
)


_PROGRAM = b"PROGRAM"
_PROGRAM_OK = b"QX\x06"
_PROGRAM_ATTEMPTS = 3
_PROGRAM_RETRY_DELAY = 0.3

ECHO_ONLY_MESSAGE = (
    "The cable echoed NewChirp's PROGRAM command, but the radio did not "
    "answer. Switch the radio off and on (if it is stuck on the PC mode "
    "screen and will not switch off, disconnect its power for a few "
    "seconds), close any other program using this port, then read again. "
    "Nothing was written to the radio.")


def _clear_input(serial):
    try:
        serial.reset_input_buffer()
    except Exception:  # pragma: no cover - port without a buffer reset
        LOG.debug("Could not clear the port before PROGRAM", exc_info=True)


def _send_program(serial):
    """Send PROGRAM and return everything heard in 0.5 s, echo included.

    CHIRP's send_serial_command strips a leading echo, which makes an
    echo-only reply look the same as a silent cable.
    """
    serial.write(_PROGRAM)
    serial.flush()
    response = b""
    deadline = time.time() + 0.5
    while time.time() < deadline:
        if serial.inWaiting():
            response += serial.read()
            if response.endswith(_PROGRAM_OK):
                break
    return response


def _accepted(response):
    if response in (_PROGRAM_OK, _PROGRAM + _PROGRAM_OK):
        return True
    if response.endswith(_PROGRAM + _PROGRAM_OK):
        LOG.warning(
            "Ignoring %i stale byte(s) ahead of the PROGRAM echo",
            len(response) - len(_PROGRAM + _PROGRAM_OK))
        return True
    return False


def _echo_only(response):
    # Nothing, or only the cable's echo of PROGRAM (possibly behind line
    # noise such as 'T^@^@...^O^' left by another program that opened the
    # port in terminal mode), with no QX 06 from the radio.
    return not response or response.endswith(_PROGRAM)


def _enter_program_mode_ignoring_stale_input(serial):
    """Enter program mode, retrying when the radio stays silent.

    A Linux 1.0.97 read (mailbox UIDs 1576-1578) got terminal-style noise
    plus the echoed PROGRAM and no QX 06; a radio left hung by an earlier
    read answers with the echo alone. PROGRAM is harmless to repeat, so the
    port is emptied and PROGRAM resent up to three times before giving up
    with a message that says the radio, not the cable, stayed silent.
    """
    response = b""
    for attempt in range(_PROGRAM_ATTEMPTS):
        if attempt:
            time.sleep(_PROGRAM_RETRY_DELAY)
        _clear_input(serial)
        response = _send_program(serial)
        if _accepted(response):
            break
        if not _echo_only(response):
            raise errors.RadioError("No initial response from radio.")
        LOG.warning("PROGRAM attempt %i got no answer from the radio (%r)",
                    attempt + 1, response[-32:])
    else:
        if not response:
            raise errors.RadioNoResponse()
        raise errors.RadioError(ECHO_ONLY_MESSAGE)
    LOG.debug("entered program mode")
    return anytone778uv.send_serial_command(serial, b"\x02")


anytone778uv.enter_program_mode = _enter_program_mode_ignoring_stale_input
