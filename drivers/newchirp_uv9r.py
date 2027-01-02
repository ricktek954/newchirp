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
9d0786e0...7610, channel window's OnComm handler at 0x4A9500) writes that
owner's radios, and not in memory order:

- It reads nothing first. The reply to the radio's identity is the first
  frame. Every frame is ``06 58 hi lo 10`` plus 16 bytes, answered by one 06.
- It sends channel block 0x0000, then its name block 0x1000, then 0x0010,
  0x1010 and so on for 128 channels (0x4AA133 adds 0x10 to the page; the flag
  at 0x5F121E alternates). Settings belong to other windows, each with a
  session of its own, and are not part of this one.
- A block that starts with FF (an empty channel or name) is sent as one byte:
  ``06 58 hi lo 01 FF`` (0x4AA108 and 0x4AA426).

NewChirp 1.0.113 to 1.0.116 used the prefix but wrote whole blocks in memory
order. The radio took 0x0000 and went silent at 0x0010 (mailbox UIDs 1935,
1996; waiting longer did not help). This driver now sends the channel
window's frames exactly. It has not been tried on a radio yet.

Radios that answer the first stock block are untouched.
"""

import logging
import struct
import time

from chirp import chirp_common, directory, errors
from chirp.drivers import baofeng_common, baofeng_wp970i


LOG = logging.getLogger(__name__)

ACK = b"\x06"
WRITE_ATTEMPTS = 3
SESSION_PAUSE = 1.0
CPS_CHANNELS = 128
CPS_NAMES = 0x1000
SETTINGS = (0x0E20, 0x0E60)


class _CpsUploadDone(errors.RadioError):
    """The channel write is complete; leave CHIRP's own upload loop.

    A RadioError because CHIRP's sync_out replaces any other exception."""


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


def _cps_frames(image):
    """The frames of the CPS channel window, in its order."""
    for channel in range(CPS_CHANNELS):
        for address in (channel * 16, CPS_NAMES + channel * 16):
            data = bytes(image[address:address + 16])
            if data[:1] == b"\xff":
                data = b"\xff"
            yield address, (ACK + struct.pack(
                ">BHB", ord("X"), address, len(data)) + data)


def _write_like_cps(radio):
    """Write channels and names the way Baofeng's software does."""
    image = radio.get_mmap().get_byte_compatible()
    frames = list(_cps_frames(image))
    _start_cps_session(radio)
    status = chirp_common.Status()
    status.msg = "Cloning to radio..."
    status.max = len(frames)
    for count, (address, frame) in enumerate(frames):
        radio.pipe.write(frame)
        ack = radio.pipe.read(1)
        if ack != ACK:
            raise errors.RadioError(
                "Radio did not acknowledge write block 0x%04x (%s).%s"
                % (address, "reply %s" % ack.hex() if ack else "no response",
                   " Some channels may already be written: turn the radio off "
                   "and on and write again." if count else
                   " Nothing was changed on the radio."))
        status.cur = count + 1
        radio.status_fn(status)
    try:
        settings = _read_settings(radio)
    except Exception:
        LOG.exception("Could not read the settings after the write")
        raise errors.RadioError(
            "The channels and names were written. NewChirp cannot write "
            "settings to this newer radio version yet, and could not check "
            "whether they differ. Turn the radio off and on and read it "
            "again.")
    if settings != bytes(image[SETTINGS[0]:SETTINGS[1]]):
        raise errors.RadioError(
            "The channels and names were written. The settings were not: "
            "NewChirp cannot write settings to this newer radio version yet. "
            "Change them on the radio, then read it again.")


def _read_settings(radio):
    """The settings now in the radio, read in the blocks CHIRP reads."""
    _start_cps_session(radio, attempts=1)
    radio.pipe.write(ACK)
    if radio.pipe.read(1) != ACK:
        raise errors.RadioError("Radio refused clone")
    first = SETTINGS[0] & ~0x3F
    data = b""
    for address in range(first, SETTINGS[1], 0x40):
        data += baofeng_common._read_block(
            radio, address, 0x40, address == first)
    return data[SETTINGS[0] - first:SETTINGS[1] - first]


class _UploadSession:
    """Watches CHIRP's upload and takes over a session the radio ended."""

    def __init__(self, radio, send, receive, retry):
        self._radio = radio
        self._send = send
        self._receive = receive
        self._retry = retry
        self._frame = b""
        self._acknowledged = False

    def send(self, radio, data):
        self._frame = bytes(data)
        return self._send(radio, data)

    def receive(self, radio, amount):
        address = _write_block_address(self._frame)
        if amount != 1 or address is None:
            return self._receive(radio, amount)
        if not self._acknowledged:
            try:
                ack = self._receive(radio, 1)
            except (errors.RadioNoContactLikelyK1, errors.RadioNoResponse):
                LOG.info("First write block unanswered; writing as "
                         "Baofeng's software does")
                _write_like_cps(radio)
                raise _CpsUploadDone()
            self._acknowledged = ack == ACK
            if self._acknowledged or not self._retry:
                return ack
            time.sleep(0.15)
            self._send(radio, self._frame)
        if self._retry:
            return _read_write_ack(
                radio, self._frame, self._send, self._receive)
        return self._receive(radio, 1)


def _sync_out(radio, upload, retry):
    original_send = baofeng_common._rawsend
    original_receive = baofeng_common._rawrecv
    session = _UploadSession(radio, original_send, original_receive, retry)
    baofeng_common._rawsend = session.send
    baofeng_common._rawrecv = session.receive
    try:
        return upload()
    except _CpsUploadDone:
        return None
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
