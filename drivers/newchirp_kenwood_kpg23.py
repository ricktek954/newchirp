# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental drivers for Kenwood KPG-23D/KPG-32D radios (TK-350/TK-359).

Both sessions were traced from the OEM DOS programmers in QEMU (see
docs/KPG23_PROTOCOL.md).  Channel layouts were checked against files saved by
the same programmers with known values typed in (2026-11-26, 2026-12-17):

- TK-350 (KPG-23D): 16-byte records from offset 0, RX/TX words in 6.25 or
  5 kHz steps (record byte 13), QT/DQT words at +4/+6, four-character name
  at +8, model record ``P350<band><type>`` at 0x0D00 (Basic 32ch / Full
  160ch), Scan bitmap at 0x0D40, group bitmap at 0x0D60.
- TK-359 (KPG-32D): 32-byte records from 0x3400; each frequency is a flag
  byte (bit 0 = step bit 16) and a big-endian 16-bit count of 6.25 kHz
  steps; QT/DQT words at +0/+6 with their types at +5; name at +0x11 stored
  last character first; channels in use at 0x050C/0x050D.

Writes follow the traced OEM sessions and stay experimental until an owner
confirms a write/read-back on a radio.
"""

from __future__ import annotations

import base64
import logging
import struct
import time

from chirp import chirp_common, directory, errors, memmap


LOG = logging.getLogger(__name__)

ACK = b"\x06"
NAK = b"\x15"
READ_REQUEST = b"R"
READ_DATA = b"W"
FILL_DATA = b"Z"
BLOCK_SIZE = 0x80
FIRST_ADDRESS = 0xF000
CHANNEL_SIZE = 16
MAX_CHANNELS = 160
IMAGE_SIZE = 0x0E00
READ_LIMIT = 2
IDENTITY_ATTEMPTS = 3

RX_BASE_450 = 0x4D18
TX_BASE_450 = 0x6940
FREQUENCY_BASE = 450_000_000
FREQUENCY_STEP = 6_250
# TK-350 record byte 13: bit 5 set = RX word counts 6.25 kHz steps, clear =
# 5 kHz; bit 6 is the same for TX (KPG-23D 1.01 shows RX 535A as 460.0125
# with the bit set and 377.020 with it clear; TX 6940 as 450.000 / 360.000).
# The 5 kHz words use their own 450 MHz anchors.
STEP_OPTION_OFFSET = 13
RX_STEP_BIT = 0x20
TX_STEP_BIT = 0x40
RX_BASE_450_5K = 0x8C5E
TX_BASE_450_5K = 0xAF90
STEP_5K = 5_000

# KPG-23D UHF band choices for the TK-350, keyed by the digit after "P350"
# at image offset 0x0D00 (sample.u1f = "P3501", sample.u4f = "P3504").
TK350_BANDS = {
    b"1": (450_000_000, 470_000_000),
    b"2": (470_000_000, 490_000_000),
    b"3": (490_000_000, 520_000_000),
    b"4": (400_000_000, 430_000_000),
}
TK350_MODEL_OFFSET = 0x0D00
VALID_BANDS = [(400_000_000, 520_000_000)]
# Anything decoding outside this is not a channel (erased or unknown data).
PLAUSIBLE_UHF = (300_000_000, 600_000_000)
VALID_MODES = ["NFM", "FM"]
VALID_CHARS = chirp_common.CHARSET_UPPER_NUMERIC + " -_/\\*()"


def _identity_matches(identity, model):
    text = identity.replace(b"\x00", b"").replace(b"\xff", b"").strip()
    if b"350" in text:
        return model == "TK-350"
    if b"359" in text:
        return model == "TK-359"
    # The 1996 CPS accepts a small family of P/M identifiers.  The exact
    # TK-359 identifier is not exposed by the supplied sample, so retain the
    # read-only fallback and make the reported identity visible in logs.
    LOG.info("Kenwood %s reported identity %r", model, text)
    return bool(text)


def _set_line(pipe, name, value):
    try:
        setattr(pipe, name, value)
    except (AttributeError, ValueError, OSError):
        pass


def _configure_port(radio):
    pipe = radio.pipe
    pipe.baudrate = radio.BAUD_RATE
    pipe.bytesize = 8
    pipe.parity = "N"
    pipe.stopbits = radio._stop_bits
    pipe.timeout = 1
    _set_line(pipe, "rtscts", False)
    _set_line(pipe, "xonxoff", False)
    if radio._bios_lines:
        # Both OEM programmers send with PC BIOS INT 14h AH=01 and receive
        # with AH=02. An IBM-compatible BIOS raises DTR and RTS to send a
        # byte and leaves only DTR raised to receive.
        _set_line(pipe, "dtr", True)
        _set_line(pipe, "rts", False)


def _send(radio, data):
    """Write like the OEM's INT 14h loop: RTS only while transmitting."""
    pipe = radio.pipe
    if not radio._bios_lines:
        pipe.write(data)
        return
    _set_line(pipe, "rts", True)
    try:
        pipe.write(data)
        flush = getattr(pipe, "flush", None)
        if flush is not None:
            flush()
    finally:
        _set_line(pipe, "rts", False)


def _open_session(radio):
    pipe = radio.pipe
    _configure_port(radio)

    reset = getattr(pipe, "reset_input_buffer", None)
    if reset is not None:
        reset()

    last_error = None
    identity = None
    for attempt in range(1, IDENTITY_ATTEMPTS + 1):
        _send(radio, b"\x02")
        try:
            identity = _read_exact(
                radio,
                radio._identity_length,
                "reading the radio identity",
            )
            break
        except errors.RadioError as exc:
            last_error = exc
            LOG.warning(
                "Kenwood %s identity attempt %i/%i failed: %s",
                radio.MODEL,
                attempt,
                IDENTITY_ATTEMPTS,
                exc,
            )
            if attempt < IDENTITY_ATTEMPTS:
                if reset is not None:
                    reset()
                time.sleep(0.15)
    if identity is None:
        raise errors.RadioNoResponse(
            "Kenwood %s returned no identity after %i attempts; last result: %s"
            % (radio.MODEL, IDENTITY_ATTEMPTS, last_error)
        )
    if radio._identity_checked and not _identity_matches(
            identity, radio.MODEL
    ):
        raise errors.RadioError(
            "Connected Kenwood is not recognized as a %s: %s"
            % (radio.MODEL, identity.hex())
        )

    # KPG-23D acknowledges the identity and immediately begins addressed
    # reads.  It does not send the later NX-series checksum setup command.
    _send(radio, ACK)
    radio._session_open = True
    try:
        response = _read_exact(radio, 1, "acknowledging the radio identity",
                               timeout=0.2)
    except errors.RadioNoResponse:
        response = b""
    radio._identity_ack = response
    if response not in (b"", ACK):
        LOG.warning(
            "Kenwood %s returned %s after the identity ACK; continuing "
            "because KPG-23D does not require a second ACK on every cable.",
            radio.MODEL,
            response.hex(),
        )
    return identity


def _read_exact(radio, count, context, timeout=READ_LIMIT):
    data = bytearray()
    deadline = time.monotonic() + timeout
    while len(data) < count and time.monotonic() < deadline:
        chunk = radio.pipe.read(count - len(data))
        if chunk:
            data.extend(chunk)
        else:
            time.sleep(0.01)
    if len(data) != count:
        raise errors.RadioNoResponse(
            "Radio returned %i of %i bytes while %s"
            % (len(data), count, context)
        )
    return bytes(data)


def _exchange_ack(radio, context):
    _send(radio, ACK)
    response = _read_exact(radio, 1, context)
    if response != ACK:
        raise errors.RadioError(
            "Radio rejected %s; response was %s"
            % (context, (response or NAK).hex())
        )


def _read_block(radio, address, length):
    last_error = None
    for _attempt in range(1, 4):
        try:
            _send(
                radio,
                READ_REQUEST
                + struct.pack(">H", address)
                + bytes((length,)),
            )
            status = _read_exact(
                radio, 1, "reading memory status at 0x%04X" % address
            )
            if status == FILL_DATA and radio._fill_reply:
                payload = b"\xff" * length
            elif status == READ_DATA:
                # The KPG-family reply is a three-byte record header followed
                # by the requested bytes.  The header is retained by the OEM
                # but does not alter the memory data.
                response = _read_exact(
                    radio,
                    3 + length,
                    "reading memory data at 0x%04X" % address,
                    timeout=3,
                )
                payload = response[3:]
            else:
                raise errors.RadioError(
                    "Radio returned read status %s at 0x%04X"
                    % (status.hex(), address)
                )
            _exchange_ack(radio, "memory block 0x%04X" % address)
            return payload
        except errors.RadioError as exc:
            last_error = exc
            LOG.warning(
                "KPG block 0x%04X failed: %s", address, exc
            )
            reset = getattr(radio.pipe, "reset_input_buffer", None)
            if reset is not None:
                reset()
            time.sleep(0.15)
    raise errors.RadioNoResponse(
        "Radio did not return memory at 0x%04X" % address
    ) from last_error


def _download(radio):
    if radio._protocol == "kpg32":
        return _kpg32_download(radio)
    image = bytearray()
    try:
        identity = _open_session(radio)
        LOG.info(
            "Kenwood %s identity: %s", radio.MODEL, identity.hex()
        )
        status = chirp_common.Status()
        status.msg = "Cloning from %s" % radio.MODEL
        status.max = (radio._memsize + BLOCK_SIZE - 1) // BLOCK_SIZE
        address = FIRST_ADDRESS
        while len(image) < radio._memsize:
            length = min(BLOCK_SIZE, radio._memsize - len(image))
            block = _read_block(radio, address, length)
            if len(block) != length:
                raise errors.RadioError(
                    "Radio returned a short block at 0x%04X" % address
                )
            image.extend(block)
            address += BLOCK_SIZE
            status.cur = len(image) // BLOCK_SIZE
            if radio.status_fn:
                radio.status_fn(status)
    finally:
        if getattr(radio, "_session_open", False) and not radio._exit_command:
            radio._session_open = False
        if getattr(radio, "_session_open", False):
            try:
                _send(radio, radio._exit_command)
                _read_exact(radio, 1, "leaving program mode")
            except (errors.RadioError, OSError):
                LOG.debug("Radio did not acknowledge mode exit")
            finally:
                radio._session_open = False
    return memmap.MemoryMapBytes(bytes(image))


# ---------------------------------------------------------------------------
# KPG-32D (TK-259/TK-359) session, from KPG32D.EXE 1.00 (SHA-256
# 5c1014f201b0dbb8887a4789cd6380878482c7bca109db9695f4fe570283e7fa), traced
# in QEMU and run to "Done Reading" against a simulated radio, 2026-11-26.
# Constants at DS:0x32CA: "PROGRAM", 02, 'S', 'X', 15, 06, 80, 'E', the
# INT 14h init byte E7 (9600 baud, no parity, 2 stop bits, 8 bits), and at
# DS:0x32DF 'Z', the fill reply real TK-359s send for blank blocks.
KPG32_SYNC = b"PROGRAM"
KPG32_READ = b"S"
KPG32_REPLY = b"X"
KPG32_FILL = b"Z"       # DS:0x32DF, the radio's "whole block is one value" reply
KPG32_EXIT = b"E"
KPG32_ADDRESS_BASE = 0x03AC00
KPG32_SKIP = range(0x0400, 0x0500)   # never requested by KPG-32D


def _kpg32_address(offset):
    # 03, (high + 0xAC) without carry, low  (0x162A0: ed51 = hi + 0xAC)
    return bytes((0x03, ((offset >> 8) + 0xAC) & 0xFF, offset & 0xFF))


def _kpg32_identity_ok(identity):
    """0x15F1F: the 8 bytes are compared back to front."""
    return (
        len(identity) == 8
        and identity[7:8] == b"P"
        and identity[6:7] == b"0"
        and identity[5:6] in (b"2", b"3")
        and identity[4:5] == b"5"
        and identity[3:4] == b"9"
        and identity[2:3] in (b"1", b"2")
        and identity[1] == 0x81
    )


def _kpg32_open(radio):
    _configure_port(radio)
    reset = getattr(radio.pipe, "reset_input_buffer", None)
    last_error = None
    for attempt in range(1, IDENTITY_ATTEMPTS + 1):
        if reset is not None:
            reset()
        try:
            _send(radio, KPG32_SYNC)
            if _read_exact(radio, 1, "entering program mode") != ACK:
                raise errors.RadioError("Radio refused program mode")
            _send(radio, b"\x02")
            identity = _read_exact(radio, 8, "reading the radio identity")
            break
        except errors.RadioError as exc:
            last_error = exc
            LOG.warning("Kenwood %s handshake attempt %i/%i failed: %s",
                        radio.MODEL, attempt, IDENTITY_ATTEMPTS, exc)
            time.sleep(0.15)
    else:
        raise errors.RadioNoResponse(
            "Kenwood %s returned no identity after %i attempts; last result: %s"
            % (radio.MODEL, IDENTITY_ATTEMPTS, last_error))
    radio._session_open = True
    if not _kpg32_identity_ok(identity):
        _send(radio, NAK)
        raise errors.RadioError(
            "Connected radio is not a TK-259/TK-359 (KPG-32D) radio; "
            "identity %s" % identity.hex(" "))
    model = "TK-%s59" % identity[5:6].decode("ascii")
    if model != radio.MODEL:
        _send(radio, NAK)
        raise errors.RadioError(
            "Connected radio identifies as a %s, not a %s" % (model, radio.MODEL))
    _exchange_ack(radio, "the radio identity")
    return identity


def _kpg32_read_block(radio, offset, length):
    address = _kpg32_address(offset)
    expected = KPG32_REPLY + address + bytes((length,))
    last_error = None
    for _attempt in range(3):
        try:
            _send(radio, KPG32_READ + address + bytes((length,)))
            header = _read_exact(radio, 5, "reading the block header at 0x%04X" % offset)
            if header == KPG32_FILL + expected[1:]:
                # 0x16468: Z <same address and length> + one fill byte, no
                # checksum; KPG-32D answers 06/06 and fills the whole block.
                fill = _read_exact(radio, 1, "reading the fill byte at 0x%04X" % offset)
                _exchange_ack(radio, "memory block 0x%04X" % offset)
                return fill * length
            if header != expected:
                raise errors.RadioError(
                    "Unexpected block header %s at 0x%04X" % (header.hex(" "), offset))
            data = _read_exact(radio, length + 1,
                               "reading memory at 0x%04X" % offset, timeout=3)
            payload, checksum = data[:-1], data[-1]
            if sum(payload) & 0xFF != checksum:
                # 0x16384: NAK, the radio answers ACK, then the CPS retries.
                _send(radio, NAK)
                _read_exact(radio, 1, "acknowledging a checksum retry")
                raise errors.RadioError("Checksum mismatch at 0x%04X" % offset)
            _exchange_ack(radio, "memory block 0x%04X" % offset)
            return payload
        except errors.RadioError as exc:
            last_error = exc
            LOG.warning("KPG-32D block 0x%04X failed: %s", offset, exc)
            reset = getattr(radio.pipe, "reset_input_buffer", None)
            if reset is not None:
                reset()
            time.sleep(0.15)
    raise errors.RadioNoResponse(
        "Radio did not return memory at 0x%04X" % offset) from last_error


def _kpg32_download(radio):
    image = bytearray(b"\xff" * radio._memsize)
    offsets = [offset for offset in range(0, radio._memsize, BLOCK_SIZE)
               if offset not in KPG32_SKIP]
    try:
        _kpg32_open(radio)
        status = chirp_common.Status()
        status.msg = "Cloning from %s" % radio.MODEL
        status.max = len(offsets)
        for index, offset in enumerate(offsets, 1):
            block = _kpg32_read_block(radio, offset, BLOCK_SIZE)
            end = min(offset + BLOCK_SIZE, radio._memsize)
            image[offset:end] = block[:end - offset]
            if end - offset < len(block):
                # The image is 0x53FF bytes but the radio's last block is
                # 128; keep the byte the image cannot hold for writes.
                radio._metadata["newchirp_kpg32_tail"] = block[end - offset:].hex()
            status.cur = index
            if radio.status_fn:
                radio.status_fn(status)
    finally:
        if getattr(radio, "_session_open", False):
            try:
                _send(radio, KPG32_EXIT)
                _read_exact(radio, 1, "leaving program mode")
            except (errors.RadioError, OSError):
                LOG.debug("Radio did not acknowledge mode exit")
            finally:
                radio._session_open = False
    # What the radio held when it was read: writes send only blocks that
    # differ from it (see _kpg32_upload).
    radio._metadata["newchirp_kpg32_baseline"] = base64.b64encode(
        bytes(image)).decode("ascii")
    return memmap.MemoryMapBytes(bytes(image))


# ---------------------------------------------------------------------------
# Writes, traced from both OEM programmers in QEMU on 2026-11-26 (see
# docs/KPG23_PROTOCOL.md, "Write sessions").

TK350_WRITE_SKIP = range(0xFC00, 0xFD00)   # KPG-23D never writes this
KPG32_COMMIT = b"\x03"                     # DS:0x32DE, after each X frame
WRITE_REPLY_TIMEOUT = 3


def _expect_ack(radio, context):
    reply = _read_exact(radio, 1, context, timeout=WRITE_REPLY_TIMEOUT)
    if reply != ACK:
        raise errors.RadioError(
            "Radio answered %s instead of 06 while %s; the write stopped "
            "there, as KPG-23D/KPG-32D do" % (reply.hex(), context))


def _kpg23_upload(radio):
    """KPG-23D 1.01 write: 02/identity/06/06, then W frames, no exit."""
    image = radio._mmap.get_packed()
    expected = bytes(image[TK350_MODEL_OFFSET:TK350_MODEL_OFFSET + 5])
    status = chirp_common.Status()
    status.msg = "Cloning to %s" % radio.MODEL
    blocks = [FIRST_ADDRESS + offset
              for offset in range(0, radio._memsize, BLOCK_SIZE)
              if FIRST_ADDRESS + offset not in TK350_WRITE_SKIP]
    status.max = len(blocks)
    try:
        identity = _open_session(radio)
        if radio._identity_ack != ACK:
            # KPG-23D waits for this 06 before the first W frame; a late one
            # must not be mistaken for block 0xF000's acknowledgement.
            _expect_ack(radio, "acknowledging the radio identity")
        # KPG-23D compares the identity with the file's model/band record
        # and asks before overwriting a different one; NewChirp refuses.
        if identity[:5] != expected:
            raise errors.RadioError(
                "The connected radio reports %r, but this image is for %r "
                "(model and band). Read this radio first and write that "
                "image back." % (identity[:5].decode("ascii", "replace"),
                                 expected.decode("ascii", "replace")))
        for index, address in enumerate(blocks, 1):
            offset = address - FIRST_ADDRESS
            _send(radio, READ_DATA + struct.pack(">H", address)
                  + bytes((BLOCK_SIZE,))
                  + bytes(image[offset:offset + BLOCK_SIZE]))
            _expect_ack(radio, "writing block 0x%04X" % address)
            status.cur = index
            if radio.status_fn:
                radio.status_fn(status)
    finally:
        radio._session_open = False


def _kpg32_write_block(radio, offset, block):
    address = _kpg32_address(offset)
    header = address + bytes((len(block),))
    if block == block[:1] * len(block):
        # 0x168a9: a uniform block goes as Z + header + the fill byte.
        _send(radio, KPG32_FILL + header + block[:1])
        _expect_ack(radio, "writing fill block 0x%04X" % offset)
        return
    _send(radio, KPG32_REPLY + header + block + bytes((sum(block) & 0xFF,)))
    _expect_ack(radio, "writing block 0x%04X" % offset)
    _send(radio, KPG32_COMMIT)
    _expect_ack(radio, "committing block 0x%04X" % offset)


def _kpg32_changed_blocks(radio, image):
    encoded = radio._metadata.get("newchirp_kpg32_baseline")
    if not encoded:
        raise errors.RadioError(
            "This %s image has no record of what the radio held when it was "
            "read. Read the radio with this version of NewChirp, make the "
            "changes, then write." % radio.MODEL)
    baseline = base64.b64decode(encoded)
    if len(baseline) != len(image):
        raise errors.RadioError("The saved %s read does not match this "
                                "image's size." % radio.MODEL)
    tail = bytes.fromhex(radio._metadata.get("newchirp_kpg32_tail", ""))
    changed = []
    for offset in range(0, len(image), BLOCK_SIZE):
        if offset in KPG32_SKIP:
            continue
        new = bytes(image[offset:offset + BLOCK_SIZE])
        if new == baseline[offset:offset + BLOCK_SIZE]:
            continue
        if len(new) < BLOCK_SIZE:
            if len(new) + len(tail) != BLOCK_SIZE:
                raise errors.RadioError(
                    "Block 0x%04X changed but its last byte was not kept "
                    "from the read; read the radio again." % offset)
            new += tail
        changed.append((offset, new))
    return changed


def _kpg32_upload(radio):
    """KPG-32D 1.00 write, limited to blocks changed since the read."""
    image = radio._mmap.get_packed()
    changed = _kpg32_changed_blocks(radio, image)
    # The bridge reports a write that never contacted the radio as
    # "nothing written" instead of a finished write (mailbox UIDs 1196/1197).
    radio._newchirp_blocks_written = 0
    if not changed:
        LOG.info("No %s blocks changed since the read; nothing to write",
                 radio.MODEL)
        return
    status = chirp_common.Status()
    status.msg = "Cloning to %s" % radio.MODEL
    status.max = len(changed)
    try:
        identity = _kpg32_open(radio)
        if identity != bytes(image[0x0500:0x0508]):
            raise errors.RadioError(
                "The connected radio's identity %s differs from the one in "
                "this image (%s). Read this radio first and write that image "
                "back." % (identity.hex(" "), image[0x0500:0x0508].hex(" ")))
        for index, (offset, block) in enumerate(changed, 1):
            _kpg32_write_block(radio, offset, block)
            radio._newchirp_blocks_written = index
            status.cur = index
            if radio.status_fn:
                radio.status_fn(status)
    finally:
        if getattr(radio, "_session_open", False):
            try:
                _send(radio, KPG32_EXIT)
                _read_exact(radio, 1, "leaving program mode")
            except (errors.RadioError, OSError):
                LOG.debug("Radio did not acknowledge mode exit")
            finally:
                radio._session_open = False
    radio._metadata["newchirp_kpg32_baseline"] = base64.b64encode(
        bytes(image)).decode("ascii")


def _frequency(word, anchor, step=FREQUENCY_STEP):
    steps = (word - anchor) & 0xFFFF
    if steps & 0x8000:
        steps -= 0x10000
    return FREQUENCY_BASE + steps * step


def _tk350_step(options, bit, base_625, base_5k):
    """(step, anchor) for a TK-350 RX or TX word from record byte 13."""
    if options & bit:
        return FREQUENCY_STEP, base_625
    return STEP_5K, base_5k


def _tk350_word(frequency, prefer_625, base_625, base_5k):
    """Encode a frequency, keeping the channel's step when it fits.

    Returns (word, uses_625). A frequency that is a multiple of both steps
    keeps the step the channel already had, so untouched bytes stay the
    same; otherwise the step that can hold it is chosen.
    """
    fits_625 = frequency % FREQUENCY_STEP == 0
    fits_5k = frequency % STEP_5K == 0
    if not (fits_625 or fits_5k):
        return None, None
    use_625 = fits_625 and (prefer_625 or not fits_5k)
    step, anchor = ((FREQUENCY_STEP, base_625) if use_625
                    else (STEP_5K, base_5k))
    word = (anchor + (frequency - FREQUENCY_BASE) // step) & 0xFFFF
    if _frequency(word, anchor, step) != frequency:
        return None, None
    return word, use_625


def _channel_record(image, number):
    offset = (number - 1) * CHANNEL_SIZE
    return bytes(image[offset:offset + CHANNEL_SIZE])


# ---------------------------------------------------------------------------
# QT/DQT tones.  Both encodings come from files saved by the OEM programmers
# in QEMU with known values typed in (2026-12-17, docs/KPG23_PROTOCOL.md,
# "Tones"); tone specs are CHIRP's (mode, value, polarity) tuples as used by
# chirp_common.split_tone_encode/decode.

NO_TONE = ("", None, None)
# KPG-23D: bit 15 of the Decode word is the channel's Signal option
# (cleared for DTMF or 2-tone), not part of the tone.
TK350_SIGNAL_BIT = 0x8000


def _dtcs_value(code):
    """CHIRP DTCS code (754) -> its 9-bit octal value (0o754)."""
    return int(str(int(code)), 8)


def _dtcs_code(value):
    return int("%o" % value)


def _reverse12(value):
    result = 0
    for bit in range(12):
        if value & (1 << bit):
            result |= 1 << (11 - bit)
    return result


def _kpg23_tone(raw, decode=False):
    """QT/DQT word (little-endian) at record +4 (Decode) / +6 (Encode).

    QT: bits 15-13 = 110, bits 12-0 = Hz x 10 (e8 c3 = 100.0 Hz in
    SAMPLE.V1B). DQT: bits 15-13 = 111, bit 12 clear, bits 11-0 = the 12
    bits 1 0 0 c8..c0 (code in octal digits) stored in reverse order,
    complemented for Inverse. KPG-23D saved D023N 81 ec, D023I 7e e3,
    D754N 79 e3, D754I 86 ec, D411N 09 e9, D411I f6 e6. FFFF = none.
    Returns a tone spec, or None for a value NewChirp does not decode.
    """
    word = raw[0] | (raw[1] << 8)
    if decode:
        word |= TK350_SIGNAL_BIT
    if word == 0xFFFF:
        return NO_TONE
    if word & 0xF000 == 0xE000:
        low = word & 0x0FFF
        polarity = "N" if low & 0x001 else "R"
        bits = _reverse12(low if polarity == "N" else low ^ 0x0FFF)
        if bits & 0xE00 != 0x800:
            return None
        code = _dtcs_code(bits & 0x1FF)
        if code not in chirp_common.ALL_DTCS_CODES:
            return None
        return ("DTCS", code, polarity)
    if word & 0xE000 == 0xC000:
        tone = (word & 0x1FFF) / 10.0
        if tone in chirp_common.TONES:
            return ("Tone", tone, None)
    return None


def _kpg23_tone_word(spec):
    """QT/DQT word for a tone spec (inverse of _kpg23_tone); FFFF = none."""
    mode, value, polarity = spec
    if not mode:
        return 0xFFFF
    if mode == "Tone":
        if value not in chirp_common.TONES:
            raise errors.RadioError(
                "%.1f Hz is not a standard CTCSS tone" % value)
        return 0xC000 | int(round(value * 10))
    if mode == "DTCS":
        if value not in chirp_common.DTCS_CODES:
            raise errors.RadioError("DQT code %03i is not supported" % value)
        low = _reverse12(0x800 | _dtcs_value(value))
        if polarity == "R":
            low ^= 0x0FFF
        return 0xE000 | low
    raise errors.RadioError("Unsupported tone mode %s" % mode)


def _kpg32_tone(word, kind):
    """KPG-32D tone word with its 2-bit type from record +5.

    Types (bits 1-0 Decode, 3-2 Encode): 00 none, 01 QT, 10 DQT. QT words
    are Hz x 10 (04 a4 = 118.8); DQT words are 0x0800 | the octal code,
    bit 15 set for Inverse (08 13 = D023N, 88 13 = D023I, 09 ec = D754N),
    from files KPG-32D 1.00 saved in QEMU and an owner's TK-359 that
    KPG-32D displays with the same tones.
    """
    if kind == 0:
        return NO_TONE
    if kind == 1:
        tone = word / 10.0
        if word < 0x1000 and tone in chirp_common.TONES:
            return ("Tone", tone, None)
        return None
    if kind == 2 and word & 0x7E00 == 0x0800:
        code = _dtcs_code(word & 0x1FF)
        if code in chirp_common.ALL_DTCS_CODES:
            return ("DTCS", code, "R" if word & 0x8000 else "N")
    return None


def _kpg32_tone_word(spec, old_word):
    """(word, type) for a KPG-32D tone spec.

    KPG-32D clears a tone to (old & 0x7000) | 0x8FFF (04 a4 -> 8f ff); a
    word that was never set stays FF FF.
    """
    mode, value, polarity = spec
    if not mode:
        return (old_word & 0x7000) | 0x8FFF, 0
    if mode == "Tone":
        if value not in chirp_common.TONES:
            raise errors.RadioError(
                "%.1f Hz is not a standard CTCSS tone" % value)
        return int(round(value * 10)), 1
    if mode == "DTCS":
        if value not in chirp_common.DTCS_CODES:
            raise errors.RadioError("DQT code %03i is not supported" % value)
        return (0x0800 | _dtcs_value(value)
                | (0x8000 if polarity == "R" else 0)), 2
    raise errors.RadioError("Unsupported tone mode %s" % mode)


def _decode_name(raw):
    value = raw.split(b"\xff", 1)[0].split(b"\x00", 1)[0]
    value = value.strip(b" ")
    return value.decode("ascii", "replace")


def _apply_tones(memory, tx_spec, rx_spec, context):
    """Set CHIRP tone fields; an undecoded value is shown as no tone."""
    if tx_spec is None or rx_spec is None:
        LOG.info("%s has a QT/DQT value NewChirp does not decode yet; it is "
                 "kept unless the channel's tones are changed", context)
    chirp_common.split_tone_decode(
        memory, tx_spec or NO_TONE, rx_spec or NO_TONE)


def _wanted_tones(memory, tx_off):
    """(encode, decode) specs for a channel; no encode when TX is off."""
    tx_spec, rx_spec = chirp_common.split_tone_encode(memory)
    tx_spec = tuple(tx_spec) if tx_spec[0] else NO_TONE
    rx_spec = tuple(rx_spec) if rx_spec[0] else NO_TONE
    if tx_off:
        tx_spec = NO_TONE
    return tx_spec, rx_spec


VALID_TMODES = ["", "Tone", "TSQL", "DTCS", "Cross"]
VALID_CROSS_MODES = ["Tone->Tone", "->Tone", "Tone->", "DTCS->", "->DTCS",
                     "Tone->DTCS", "DTCS->Tone", "DTCS->DTCS"]

# KPG-23D channel tables (files saved in QEMU 2026-12-17):
#   Model record 0x0D00 "P350" + band + type: band "S" = Sp tune
#   (327-550 MHz); type 00 = Basic 32ch, 01 = Full 160ch (10 groups of 16).
#   0x0D40: Scan bitmap, channel n = bit (n-1)%8 of 0x0D40+(n-1)//8,
#   set = Scn Del; KPG-23D clears it for a new channel and leaves it on
#   delete. 0x0D60: Full 160ch group bitmap, group g = bit (g-1)%8 of
#   0x0D60+(g-1)//8, set = Del; KPG-23D clears it when a channel is added to
#   an empty group and sets it when a group's last channel is deleted.
TK350_TYPE_OFFSET = 0x0D05
TK350_TYPES = {0x00: 32, 0x01: 160}
TK350_SCAN_BITMAP = 0x0D40
TK350_GROUP_BITMAP = 0x0D60
TK350_GROUP_SIZE = 16
# A slot KPG-23D erased: FF words with option byte 13 = E0.
TK350_BLANK = b"\xff" * 13 + b"\xe0" + b"\xff\xff"
TK350_SP_TUNE = (327_000_000, 550_000_001)


def _bit(image, base, index):
    return bool(image[base + index // 8] & (1 << (index % 8)))


class _KenwoodKPG23Base(
    chirp_common.CloneModeRadio,
    chirp_common.ExperimentalRadio,
):
    VENDOR = "Kenwood"
    BAUD_RATE = 9600
    WANTS_DTR = True
    WANTS_RTS = False
    _protocol = "kpg23"
    _stop_bits = 1
    _bios_lines = True
    _identity_length = 8
    _identity_checked = True
    _fill_reply = True
    _exit_command = b"E"
    _memsize = IMAGE_SIZE
    _channel_count = MAX_CHANNELS
    _image_name = "KPG-23D"
    _session_open = False
    _edit_note = (
        "Channels can be added, edited and deleted as KPG-23D does it, "
        "including DQT (DCS) tones.")

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        if getattr(cls, "NEWCHIRP_WRITE_DISABLED", False):
            prompts.experimental = (
                "%s support is experimental and read-only. NewChirp "
                "recovered the serial session and channel records from the "
                "OEM programmer; writing stays off until a write has been "
                "confirmed on a radio." % cls.MODEL)
        else:
            prompts.experimental = (
                "%s support is experimental. Reads are confirmed on an "
                "owner's radio; writing follows Kenwood's own programmer "
                "exactly but has not yet been confirmed on a radio. %s Save "
                "a backup image before writing." % (cls.MODEL, cls._edit_note))
            prompts.pre_upload = (
                "1. Read this radio first and save the image as a backup.\n"
                "2. Switch the radio off and on (it stays in programming "
                "mode after a read), with the cable connected.\n"
                "3. Close the OEM CPS and any other program using the port.\n"
                "4. Click OK and leave the radio powered on until the write "
                "finishes.")
        prompts.info = (
            "Use a Kenwood KPG-8 or KPG-22 compatible programming cable. "
            "Close the OEM CPS before starting the NewChirp read."
        )
        prompts.pre_download = (
            "1. Connect the programming cable and power the radio on.\n"
            "2. Close the OEM CPS and any other program using the port.\n"
            "3. Click OK and leave the radio powered on.\n\n"
            "Save the complete image as a backup. Switch the radio off and "
            "on before reading it again."
        )
        return prompts

    def _image(self):
        mmap = getattr(self, "_mmap", None)
        return mmap.get_packed() if mmap is not None else None

    def _tk350_type(self):
        image = self._image()
        if image is None or len(image) <= TK350_TYPE_OFFSET:
            return None
        return image[TK350_TYPE_OFFSET]

    def _slot_count(self):
        """Channels the radio's model holds (KPG-23D: Basic 32 / Full 160)."""
        return TK350_TYPES.get(self._tk350_type(), self._channel_count)

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.memory_bounds = (1, self._slot_count())
        rf.has_bank = False
        rf.has_cross = True
        rf.has_ctone = True
        rf.has_dtcs = True
        rf.has_dtcs_polarity = True
        rf.has_name = True
        rf.has_offset = True
        rf.has_rx_dtcs = True
        rf.has_settings = False
        rf.has_tuning_step = False
        rf.valid_bands = list(VALID_BANDS)
        image = self._image()
        if image is not None and image[TK350_MODEL_OFFSET + 4:
                                       TK350_MODEL_OFFSET + 5] == b"S":
            # KPG-23D "Sp tune" band: UHF 327-550 MHz (2026-12-17).
            rf.valid_bands = [TK350_SP_TUNE]
        rf.valid_characters = VALID_CHARS
        rf.valid_duplexes = ["", "+", "-", "off"]
        rf.valid_modes = list(VALID_MODES)
        rf.valid_name_length = 4
        rf.valid_tmodes = list(VALID_TMODES)
        rf.valid_cross_modes = list(VALID_CROSS_MODES)
        rf.valid_dtcs_codes = list(chirp_common.DTCS_CODES)
        rf.valid_skips = ["", "S"]
        rf.valid_tuning_steps = []
        return rf

    def process_mmap(self):
        raw = self._mmap.get_packed()
        if len(raw) != self._memsize:
            raise errors.RadioError(
                "%s image is %i bytes; expected %i"
                % (self.MODEL, len(raw), self._memsize)
            )
        self._memobj = None

    def sync_in(self):
        try:
            self._mmap = _download(self)
            self.process_mmap()
        except errors.RadioError:
            raise
        except Exception as exc:
            LOG.exception("%s read failed", self.MODEL)
            raise errors.RadioError(
                "Failed to read the %s: %s" % (self.MODEL, exc)
            ) from exc

    def sync_out(self):
        if getattr(self, "NEWCHIRP_WRITE_DISABLED", False):
            raise errors.RadioError(
                "%s support is read-only until a write has been tested and "
                "read back on a real radio." % self.MODEL)
        try:
            if self._protocol == "kpg32":
                _kpg32_upload(self)
            else:
                _kpg23_upload(self)
        except errors.RadioError:
            raise
        except Exception as exc:
            LOG.exception("%s write failed", self.MODEL)
            raise errors.RadioError(
                "Failed to write the %s: %s" % (self.MODEL, exc)) from exc

    def get_raw_memory(self, number):
        return _channel_record(
            self._mmap.get_packed(), number
        ).hex(" ")

    def _check_number(self, number):
        if not 1 <= number <= self.get_features().memory_bounds[1]:
            raise errors.InvalidMemoryLocation(
                "%s channel must be between 1 and %i"
                % (self.MODEL, self.get_features().memory_bounds[1]))

    def get_memory(self, number):
        self._check_number(number)
        image = self._mmap.get_packed()
        record = _channel_record(image, number)
        memory = chirp_common.Memory()
        memory.number = number
        if record == b"\xff" * CHANNEL_SIZE:
            memory.empty = True
            return memory

        rx_word = record[0] | (record[1] << 8)
        tx_word = record[2] | (record[3] << 8)
        if rx_word == 0xFFFF:
            memory.empty = True
            return memory
        # The encoding is the same for every UHF band (checked against
        # KPG-23D files for 450-470 and 400-430 MHz), so channels are shown
        # whatever band the radio is.
        options = record[STEP_OPTION_OFFSET]
        rx_step, rx_anchor = self._rx_step(options)
        memory.freq = _frequency(rx_word, rx_anchor, rx_step)
        low, high = PLAUSIBLE_UHF
        if not low <= memory.freq < high:
            memory.empty = True
            LOG.info(
                "%s channel %i decodes to %i Hz; treating it as blank",
                self.MODEL,
                number,
                memory.freq,
            )
            return memory

        _apply_tones(memory, _kpg23_tone(record[6:8]),
                     _kpg23_tone(record[4:6], decode=True),
                     "%s channel %i (%s)" % (self.MODEL, number,
                                             record[4:8].hex()))
        if _bit(image, TK350_SCAN_BITMAP, number - 1):
            memory.skip = "S"
        memory.name = _decode_name(record[8:12])
        memory.mode = "NFM"
        if tx_word == 0xFFFF:
            # KPG-23D shows these channels with an empty Transmit column.
            memory.duplex = "off"
            memory.offset = 0
            return memory
        tx_step, tx_anchor = self._tx_step(options)
        tx_frequency = _frequency(tx_word, tx_anchor, tx_step)
        offset = tx_frequency - memory.freq
        if offset > 0:
            memory.duplex = "+"
            memory.offset = offset
        elif offset < 0:
            memory.duplex = "-"
            memory.offset = abs(offset)
        else:
            memory.duplex = ""
            memory.offset = 0
        return memory

    @staticmethod
    def _rx_step(options):
        return _tk350_step(options, RX_STEP_BIT, RX_BASE_450, RX_BASE_450_5K)

    @staticmethod
    def _tx_step(options):
        return _tk350_step(options, TX_STEP_BIT, TX_BASE_450, TX_BASE_450_5K)

    @staticmethod
    def _tx_frequency(memory):
        if memory.duplex == "+":
            return memory.freq + memory.offset
        if memory.duplex == "-":
            return memory.freq - memory.offset
        if memory.duplex == "off":
            return None
        return memory.freq

    def _check_band(self, memory, tx, current):
        """New or changed frequencies must be in the radio's band.

        Values already in the radio (an owner's out-of-band test channel)
        stay editable, as before.
        """
        kept = set()
        if not current.empty:
            kept = {current.freq, self._tx_frequency(current)}
        for frequency in (memory.freq, tx):
            if frequency is None or frequency in kept:
                continue
            if not any(low <= frequency < high
                       for low, high in self.get_features().valid_bands):
                raise errors.RadioError(
                    "%.4f MHz is outside the %s's band"
                    % (frequency / 1e6, self.MODEL))

    def _used_channels(self):
        image = self._mmap.get_packed()
        return [number for number in range(1, self._slot_count() + 1)
                if _channel_record(image, number)[0:2] != b"\xff\xff"]

    def _set_bit(self, base, index, value):
        offset = base + index // 8
        byte = self._mmap.get_packed()[offset]
        mask = 1 << (index % 8)
        new = (byte | mask) if value else (byte & ~mask & 0xFF)
        if new != byte:
            self._mmap[offset] = bytes((new,))

    def _group_is_empty(self, group):
        first = group * TK350_GROUP_SIZE + 1
        image = self._mmap.get_packed()
        return all(_channel_record(image, number)[0:2] == b"\xff\xff"
                   for number in range(first, first + TK350_GROUP_SIZE))

    def _delete(self, number):
        if self._used_channels() == [number]:
            raise errors.RadioError(
                "The %s must keep at least one channel." % self.MODEL)
        offset = (number - 1) * CHANNEL_SIZE
        # KPG-23D: the record goes back to its erased form; the Scan bit is
        # left alone; an emptied group is set to Del (Full 160ch only).
        self._mmap[offset] = TK350_BLANK
        if self._tk350_type() == 0x01:
            group = (number - 1) // TK350_GROUP_SIZE
            if self._group_is_empty(group):
                self._set_bit(TK350_GROUP_BITMAP, group, True)

    def set_memory(self, memory):
        if memory is None:
            raise errors.RadioError("%s channel edit is missing" % self.MODEL)
        self._check_number(memory.number)
        number = memory.number
        current = self.get_memory(number)
        if memory.empty:
            if not current.empty:
                self._delete(number)
            return
        tx = self._tx_frequency(memory)
        self._check_band(memory, tx, current)
        offset = (number - 1) * CHANNEL_SIZE
        model_type = self._tk350_type()
        new = current.empty
        if new:
            if model_type not in TK350_TYPES:
                raise errors.RadioError(
                    "This %s image has an unknown model type (%s at 0x0D05); "
                    "edit existing channels only." % (
                        self.MODEL, "none" if model_type is None
                        else "%02X" % model_type))
            group = (number - 1) // TK350_GROUP_SIZE
            group_was_empty = (model_type == 0x01
                               and self._group_is_empty(group))
            self._mmap[offset] = TK350_BLANK

        wanted = _wanted_tones(memory, tx is None)
        if new or wanted != _wanted_tones(current, current.duplex == "off"):
            # Only rewrite the QT words when the tones really changed, so an
            # undecoded value survives a frequency-only edit. The Decode
            # word keeps its Signal bit (bit 15).
            encode, decode = wanted
            old_decode = struct.unpack(
                "<H", self._mmap.get_packed()[offset + 4:offset + 6])[0]
            decode_word = ((_kpg23_tone_word(decode) & ~TK350_SIGNAL_BIT)
                           | (old_decode & TK350_SIGNAL_BIT))
            self._mmap[offset + 4] = struct.pack(
                "<HH", decode_word, _kpg23_tone_word(encode))
        options = self._mmap.get_packed()[offset + STEP_OPTION_OFFSET]
        rx_word, rx_625 = _tk350_word(
            memory.freq, bool(options & RX_STEP_BIT),
            RX_BASE_450, RX_BASE_450_5K)
        tx_word, tx_625 = 0xFFFF, bool(options & TX_STEP_BIT)
        if tx is not None:
            tx_word, tx_625 = _tk350_word(
                tx, tx_625, TX_BASE_450, TX_BASE_450_5K)
        for frequency, word in ((memory.freq, rx_word), (tx, tx_word)):
            if frequency is not None and word is None:
                raise errors.RadioError(
                    "%s cannot store %.4f MHz: frequencies must be "
                    "multiples of 5 or 6.25 kHz"
                    % (self.MODEL, frequency / 1e6))
        options &= ~(RX_STEP_BIT | TX_STEP_BIT) & 0xFF
        options |= (RX_STEP_BIT if rx_625 else 0) | (
            TX_STEP_BIT if tx_625 else 0)
        self._mmap[offset] = struct.pack("<HH", rx_word, tx_word)
        self._mmap[offset + STEP_OPTION_OFFSET] = bytes([options])
        # Names: four characters, space padded ("CH1 "). A new channel with
        # no name gets KPG-23D's default, the channel number in its group
        # right-aligned in three places ("  4 ", " 12 ").
        name = (memory.name or "").strip().upper()[:4]
        if new and not name:
            shown = (number - 1) % TK350_GROUP_SIZE + 1 if (
                model_type == 0x01) else number
            self._mmap[offset + 8] = ("%3d " % shown).encode("ascii")
        elif new or name != current.name.upper():
            self._mmap[offset + 8] = name.ljust(4).encode("ascii", "replace")
        if new or (memory.skip == "S") != (current.skip == "S"):
            self._set_bit(TK350_SCAN_BITMAP, number - 1, memory.skip == "S")
        if new and group_was_empty:
            self._set_bit(TK350_GROUP_BITMAP, group, False)


@directory.register
class KenwoodTK350Radio(_KenwoodKPG23Base):
    """Kenwood TK-350 stored by the Kenwood KPG-23D programmer."""

    MODEL = "TK-350"
    # Writing enabled 2026-11-26 for a controlled owner test: reads are
    # confirmed on hardware (116/120 channels match the owner's UK plan) and
    # the write follows the traced KPG-23D session; graduate after a
    # physical write/read-back passes.
    NEWCHIRP_WRITE_DISABLED = False

    # KPG-23D 1.01 (KPG23D.EXE SHA-256 32973eac...8248) traced in QEMU with
    # serial_write/serial_read events against a simulated radio, TK-350
    # 160ch UHF selected (2026-11-26): divisor 0x18 = 4800 baud, LCR 0x07 =
    # 8N2, 0x02 answered by a 6-byte identity that is not checked, ACK
    # 06/06, 28 reads of R <hi> <lo> 80 from 0xF000 answered W <hi> <lo> 80
    # + 128 bytes with ACK 06/06 after each, and no exit command. A Z reply
    # fails the read. Bytes go through BIOS INT 14h (AH=0/1/2), so on a PC
    # DTR stays raised and RTS is raised only while sending.
    BAUD_RATE = 4800
    _stop_bits = 2
    _identity_length = 6
    _identity_checked = False
    _fill_reply = False
    _exit_command = b""


# KPG-32D channel bookkeeping (files saved in QEMU 2026-12-17):
#   0x050C / 0x050D: lowest / highest channel in use. The radio uses
#   channels up to 0x050D only (an owner's TK-359 with 0x050D = 3 showed
#   three channels although 20 records were filled). KPG-32D recomputes both
#   whenever a channel is edited, added or deleted; gaps are allowed.
#   Deleted record: FF*5 F3 7F FF*25. New record: see TK359_NEW.
TK359_RANGE_OFFSET = 0x050C
TK359_DELETED = b"\xff" * 5 + b"\xf3\x7f" + b"\xff" * 25
TK359_NEW = (b"\xff\xff\xe6\xff\xff\xf0\xff\xff\xff\xff\x80\x1f"
             + b"\xff" * 5 + b"\xff" * 4 + b"\x01" + b"\xff" * 10)
TK359_TX_ON = 0x08       # RX flag bit 3: cleared by KPG-32D for TX off


@directory.register
class KenwoodTK359Radio(_KenwoodKPG23Base):
    """Kenwood TK-359 stored by the Kenwood KPG-32D programmer."""

    MODEL = "TK-359"
    # Writing enabled 2026-12-01 for the controlled owner test: the owner
    # confirmed TX flag 0x00 and 0x80 channels both transmit (mailbox UIDs
    # 1162/1163), and writing every unchanged channel back leaves both owner
    # images byte-identical. Only blocks changed since the read are sent.
    NEWCHIRP_WRITE_DISABLED = False
    _edit_note = (
        "Channels can be added, renamed, edited (including TX off and "
        "QT/DQT tones) and deleted as KPG-32D does it.")
    # KPG-32D 1.00: 9600 8N2 (INT 14h init E7), PROGRAM/06, 02 -> 8-byte
    # identity checked back to front ("P0359" + band + 81), 06/06, then
    # S 03 <hi+AC> <lo> 80 -> X <same> + 128 bytes + sum8, 06/06, E/06.
    BAUD_RATE = 9600
    _protocol = "kpg32"
    _stop_bits = 2
    _memsize = 0x53FF
    _channel_count = 250
    _image_name = "KPG-32D"

    # KPG-32D channel records (checked 2026-11-26 against SAMPLE.FDT, a
    # TK-259 file showing 150/151/152 MHz, and a TK-359 450-470 MHz file
    # saved by KPG-32D with 460.0125/465.000 and 455.500/455.500 typed in;
    # tones, TX off and names checked 2026-12-17):
    #   +0x00 Decode word, +0x05 tone types (bits 1-0 Decode, 3-2 Encode),
    #   +0x06 Encode word (see _kpg32_tone)
    #   +0x02 RX flag (bit 0 = step bit 16, bit 3 = TX on), +0x03 RX step
    #   count (big-endian)
    #   +0x08 TX step count (big-endian, FFFF = TX off), +0x0A TX flag
    #   +0x11 name, 4 bytes stored last character first, FF after a short
    #   name (a real TK-359 holds "OPEN" as "NEPO"; KPG-32D "XY" as FF FF
    #   "YX")
    # Steps are 6.25 kHz. Flag bit 7 is not a step-size bit: two owners'
    # TK-359s (mailbox UIDs 1054, 1093) store RX/TX words with it clear
    # that only decode in band at 6.25 kHz. Its meaning is unknown, so
    # writes leave the flag bytes as read.
    CHANNEL_BASE = 0x3400
    RECORD_SIZE = 0x20
    NAME_OFFSET = 0x11
    NAME_LENGTH = 4

    def _slot_count(self):
        return self._channel_count

    def get_features(self):
        rf = super().get_features()
        # CHIRP treats the upper edge as exclusive for TX, so it refused the
        # 469.900/470.000 MHz test pair a TK-359 holds (mailbox UID 1196).
        rf.valid_bands = [(406_000_000, 470_000_001)]
        # KPG-32D's scan list is not traced yet.
        rf.valid_skips = [""]
        return rf

    def _record(self, number):
        offset = self.CHANNEL_BASE + (number - 1) * self.RECORD_SIZE
        return bytes(self._mmap.get_packed()[offset:offset + self.RECORD_SIZE])

    def get_raw_memory(self, number):
        return self._record(number).hex(" ")

    @staticmethod
    def _kpg32_frequency(flag, word, high_bit):
        steps = word | (0x10000 if high_bit else 0)
        if not high_bit and steps * 6_250 < 300_000_000:
            # UHF counts all exceed 16 bits except 406-409.6 MHz.
            steps |= 0x10000
        return steps * 6_250

    @staticmethod
    def _tx_is_off(record):
        return record[8:10] == b"\xff\xff" or not record[2] & TK359_TX_ON

    def get_memory(self, number):
        self._check_number(number)
        record = self._record(number)
        memory = chirp_common.Memory()
        memory.number = number
        if record[2:5] == b"\xff\xff\xff":
            memory.empty = True
            return memory
        rx_flag = record[2]
        memory.freq = self._kpg32_frequency(
            rx_flag, (record[3] << 8) | record[4], rx_flag & 0x01)
        low, high = PLAUSIBLE_UHF
        if not low <= memory.freq < high:
            LOG.info("%s channel %i decodes to %i Hz; treating it as blank",
                     self.MODEL, number, memory.freq)
            memory.empty = True
            return memory
        band_low, band_high = self.get_features().valid_bands[0]
        if self._tx_is_off(record):
            memory.duplex = "off"
            memory.offset = 0
        else:
            tx_frequency = self._kpg32_frequency(
                record[10], (record[8] << 8) | record[9], False)
            if not band_low <= tx_frequency <= band_high:
                memory.duplex = "off"
                memory.offset = 0
            else:
                offset = tx_frequency - memory.freq
                memory.duplex = ("+" if offset > 0
                                 else "-" if offset < 0 else "")
                memory.offset = abs(offset)
        types = record[5]
        _apply_tones(
            memory,
            _kpg32_tone((record[6] << 8) | record[7], (types >> 2) & 0x03),
            _kpg32_tone((record[0] << 8) | record[1], types & 0x03),
            "%s channel %i (%s)" % (self.MODEL, number, record[0:8].hex()))
        raw_name = record[self.NAME_OFFSET:self.NAME_OFFSET + self.NAME_LENGTH]
        name = bytearray()
        for byte in reversed(raw_name):
            if not 0x20 <= byte < 0x7F:
                break
            name.append(byte)
        memory.name = name.decode("ascii").strip()
        memory.mode = "NFM"
        return memory

    @staticmethod
    def _kpg32_encode(frequency, flag):
        """Flag byte (unchanged) and 6.25 kHz step count for a frequency."""
        if frequency % 6_250:
            raise errors.RadioError(
                "TK-359 frequencies must be multiples of 6.25 kHz; the "
                "KPG-32D encoding for 5 kHz channels is not traced yet")
        return flag, frequency // 6_250

    def _used_channels(self):
        return [number for number in range(1, self._channel_count + 1)
                if self._record(number)[2:5] != b"\xff\xff\xff"]

    def _store(self, number, record):
        """Write a changed record and KPG-32D's in-use range (0x050C/D)."""
        if bytes(record) == self._record(number):
            return
        offset = self.CHANNEL_BASE + (number - 1) * self.RECORD_SIZE
        self._mmap[offset] = bytes(record)
        used = self._used_channels()
        self._mmap[TK359_RANGE_OFFSET] = bytes((min(used), max(used)))

    def set_memory(self, memory):
        if memory is None:
            raise errors.RadioError("%s channel edit is missing" % self.MODEL)
        self._check_number(memory.number)
        number = memory.number
        current = self.get_memory(number)
        if memory.empty:
            if current.empty:
                return
            if self._used_channels() == [number]:
                raise errors.RadioError(
                    "The %s must keep at least one channel." % self.MODEL)
            self._store(number, TK359_DELETED)
            return
        tx = self._tx_frequency(memory)
        self._check_band(memory, tx, current)
        new = current.empty
        record = bytearray(TK359_NEW if new else self._record(number))

        rx_flag, rx_steps = self._kpg32_encode(memory.freq, record[2])
        rx_flag = (rx_flag & 0xFE) | ((rx_steps >> 16) & 0x01)
        record[3:5] = bytes(((rx_steps >> 8) & 0xFF, rx_steps & 0xFF))
        if tx is None:
            if not self._tx_is_off(record) or new:
                # KPG-32D: TX count FFFF, RX flag bit 3 cleared, no Encode
                # type, Encode word (old & 0x7000) | 0x0FFF; TX flag kept.
                old_encode = (record[6] << 8) | record[7]
                record[8:10] = b"\xff\xff"
                encode = (old_encode & 0x7000) | 0x0FFF
                record[6:8] = bytes((encode >> 8, encode & 0xFF))
                record[5] &= 0xF3
            rx_flag &= ~TK359_TX_ON & 0xFF
        else:
            tx_flag, tx_steps = self._kpg32_encode(tx, record[10])
            record[8:10] = bytes(((tx_steps >> 8) & 0xFF, tx_steps & 0xFF))
            record[10] = 0x80 if tx_flag == 0xFF else tx_flag
            rx_flag |= TK359_TX_ON
        record[2] = rx_flag
        if (self._kpg32_frequency(record[2], (record[3] << 8) | record[4],
                                  record[2] & 0x01) != memory.freq or
                (tx is not None and self._kpg32_frequency(
                    record[10], (record[8] << 8) | record[9], False) != tx)):
            raise errors.RadioError(
                "TK-359 cannot store RX %i / TX %s Hz" % (memory.freq, tx))

        wanted = _wanted_tones(memory, tx is None)
        if new or wanted != _wanted_tones(current, current.duplex == "off"):
            encode, decode = wanted
            word, kind = _kpg32_tone_word(
                decode, (record[0] << 8) | record[1])
            record[0:2] = bytes((word >> 8, word & 0xFF))
            types = (record[5] & 0xFC) | kind
            if tx is not None:
                word, kind = _kpg32_tone_word(
                    encode, (record[6] << 8) | record[7])
                record[6:8] = bytes((word >> 8, word & 0xFF))
                types = (types & 0xF3) | (kind << 2)
            record[5] = types

        # KPG-32D's default name for a new channel is the number followed by
        # a space, right-aligned in three places (" 3 ", "12 ", "108 ").
        name = (memory.name or "").strip().upper()[:self.NAME_LENGTH]
        if new and not name:
            name = ("%2d " % number)[:self.NAME_LENGTH]
        if new or name != current.name.upper():
            raw = bytearray(b"\xff" * self.NAME_LENGTH)
            for index, char in enumerate(name):
                raw[self.NAME_LENGTH - 1 - index] = ord(char)
            record[self.NAME_OFFSET:self.NAME_OFFSET + self.NAME_LENGTH] = raw
        self._store(number, record)
