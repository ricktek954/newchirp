# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Baofeng UV-9R, UV-9R Pro and BF-A58 uploads for newer radio revisions.

Stock CHIRP reads the auxiliary blocks up to 0x2000 and then writes in the
same session. A UV-9R Pro "V2" (2026-12-27, mailbox UID 1785) did not even
answer the 06 after that last block, nor the first write frame: it appears
to end the session once the end of memory has been read.

Baofeng's own UV-9R software (WP970I_ENG_CPS.exe, SHA-256 of the download
9d0786e0...7610, OnComm handler at 0x4A9500) writes that owner's radios. It
reads nothing before it writes: the reply to the radio's identity is the
first write frame, and every frame is ``06 58 hi lo 10`` plus 16 bytes.
When the first block gets no answer, this driver opens a new session and
writes the same way. Radios that answer the first block are untouched.

On 1.0.114 such a radio took block 0x0000 and then did not answer 0x0010
(2026-12-30, mailbox UID 1935). Each CPS frame may get two 06 replies, so
this driver now waits for a late second one before sending the next frame.
That is an inference from the owner's traces, not yet tried on a radio.
"""

import logging
import struct
import time

from chirp import directory, errors
from chirp.drivers import baofeng_common, baofeng_wp970i


LOG = logging.getLogger(__name__)

ACK = b"\x06"
WRITE_ATTEMPTS = 3
SESSION_PAUSE = 1.0
# In the CPS framing the 06 ahead of a frame may get its own 06, and the
# radio sends it late: more than 50 ms after a lone 06 in the owner's trace
# (mailbox UID 1785). Taking that one for the frame's reply sends the next
# frame too early, which fits the V2 radio that went silent at block 0x0010
# (mailbox UID 1935). Wait for a second 06 before going on; once a few frames
# in a row had only one, a short pause is enough.
SECOND_ACK_WAIT = 0.3
SINGLE_ACK_PAUSE = 0.05
SINGLE_ACKS_TO_TRUST = 4


def _write_block_address(frame):
    if len(frame) < 4 or frame[:1] != b"X":
        return None
    try:
        command, address, length = struct.unpack(">BHB", frame[:4])
    except struct.error:
        return None
    if command != ord("X"):
        return None
    return address


def _read_write_ack(radio, frame, send, receive):
    """Read an upload ACK, resending the identical block when needed."""
    address = _write_block_address(frame)
    if address is None:
        return receive(radio, 1)

    last_error = None
    for attempt in range(WRITE_ATTEMPTS):
        try:
            ack = receive(radio, 1)
        except errors.RadioNoContactLikelyK1 as exc:
            last_error = exc
            ack = b""
        if ack == ACK:
            return ack
        if attempt + 1 < WRITE_ATTEMPTS:
            time.sleep(0.15)
            send(radio, frame)
            time.sleep(0.10)

    detail = "no response" if not ack else "reply %s" % ack.hex()
    raise errors.RadioError(
        "Radio did not acknowledge write block 0x%04x after %i attempts "
        "(%s).%s"
        % (
            address,
            WRITE_ATTEMPTS,
            detail,
            " %s" % last_error if last_error else "",
        )
    )


def _start_cps_session(radio, attempts=3):
    """Enter programming mode and stop where Baofeng's software starts to
    write: the radio has sent its identity and waits for the 06 that comes
    with the first frame."""
    last_error = None
    for magic in list(radio._magic) * attempts:
        time.sleep(SESSION_PAUSE)
        baofeng_common._clean_buffer(radio)
        radio.pipe.write(magic)
        if radio.pipe.read(1) != ACK:
            last_error = "it did not answer"
            continue
        radio.pipe.write(b"\x02")
        ident = radio.pipe.read(radio._magic_response_length)
        if ident.startswith(b"\xaa") and ident.endswith(b"\xdd"):
            return
        last_error = "unexpected identity %s" % (ident.hex() or "(none)")
    raise errors.RadioError(
        "The radio did not answer the first write block, and a new session "
        "could not be started (%s). Nothing was changed on the radio. Turn "
        "it off and on and try again." % last_error
    )


class _UploadSession:
    """Watches CHIRP's upload and takes over a session the radio ended."""

    def __init__(self, radio, send, receive, retry):
        self._radio = radio
        self._send = send
        self._receive = receive
        self._retry = retry
        self._frame = b""
        self._acknowledged = False
        self._cps_frames = False
        self._single_acks = 0

    def send(self, radio, data):
        self._frame = bytes(data)
        if self._cps_frames and _write_block_address(self._frame) is not None:
            baofeng_common._clean_buffer(radio)
            return self._send(radio, ACK + self._frame)
        return self._send(radio, data)

    def receive(self, radio, amount):
        address = _write_block_address(self._frame)
        if amount != 1 or address is None:
            return self._receive(radio, amount)
        if self._cps_frames:
            return self._cps_ack(radio, address)
        if not self._acknowledged:
            try:
                ack = self._receive(radio, 1)
            except (errors.RadioNoContactLikelyK1, errors.RadioNoResponse):
                LOG.info("First write block unanswered; starting a new "
                         "session as Baofeng's software does")
                _start_cps_session(radio)
                self._cps_frames = True
                self._send(radio, ACK + self._frame)
                return self._cps_ack(radio, address)
            self._acknowledged = ack == ACK
            if self._acknowledged or not self._retry:
                return ack
            time.sleep(0.15)
            self._send(radio, self._frame)
        if self._retry:
            return _read_write_ack(
                radio, self._frame, self._send, self._receive)
        return self._receive(radio, 1)

    def _cps_ack(self, radio, address):
        ack = radio.pipe.read(1)
        if ack == ACK and self._settle(radio):
            self._acknowledged = True
            return ack
        raise errors.RadioError(
            "Radio did not acknowledge write block 0x%04x (%s).%s"
            % (address, "reply %s" % ack.hex() if ack else "no response",
               " Some channels may already be written: turn the radio off and "
               "on and write again." if self._acknowledged else
               " Nothing was changed on the radio.")
        )

    def _settle(self, radio):
        """Let the radio finish; False when a second reply is not an 06."""
        trusted = self._single_acks >= SINGLE_ACKS_TO_TRUST
        timeout = radio.pipe.timeout
        radio.pipe.timeout = SINGLE_ACK_PAUSE if trusted else SECOND_ACK_WAIT
        try:
            second = radio.pipe.read(1)
        finally:
            radio.pipe.timeout = timeout
        self._single_acks = 0 if second else self._single_acks + 1
        return second in (b"", ACK)


def _sync_out(radio, upload, retry):
    original_send = baofeng_common._rawsend
    original_receive = baofeng_common._rawrecv
    session = _UploadSession(radio, original_send, original_receive, retry)
    baofeng_common._rawsend = session.send
    baofeng_common._rawrecv = session.receive
    try:
        return upload()
    finally:
        baofeng_common._rawsend = original_send
        baofeng_common._rawrecv = original_receive


directory.enable_reregistrations()


@directory.register
class UV9R(baofeng_wp970i.UV9R):
    """Baofeng UV-9R with resumable write acknowledgment handling."""

    @classmethod
    def get_prompts(cls):
        prompts = super().get_prompts()
        prompts.experimental = (
            "This UV-9R upload path retries an unacknowledged 16-byte block "
            "for newer radio revisions. The memory layout is unchanged. "
            "Keep an unmodified read image as a backup before writing."
        )
        return prompts

    def sync_out(self):
        return _sync_out(self, super().sync_out, retry=True)


@directory.register
class BFA58(baofeng_wp970i.BFA58):
    """Baofeng BF-A58, also sold as the UV-9R Pro and Rugged RH5X."""

    ALIASES = baofeng_wp970i.BFA58.ALIASES

    @classmethod
    def get_prompts(cls):
        # An owner's UV-9R Pro reads and writes with this layout (2026-10-29);
        # only the newer V2 write path still awaits an owner's test.
        prompts = super().get_prompts()
        prompts.experimental = None
        return prompts

    def sync_out(self):
        return _sync_out(self, super().sync_out, retry=False)
