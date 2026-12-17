# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental read-only Kenwood TK-863G driver.

The transport and memory map were recovered from Kenwood KPG-76D 1.00.
KPG-76D uses 9,600-baud 8N2 serial framing (``"9600,N,8,2"`` passed to
``BuildCommDCB``; the baud probe only rewrites the speed), a ``PROGRAM``
session, an ``M0863`` model identity, the ``NRK`` tuning record, 256-byte
blocks requested by block number (``52 00 nn``; ``54 00 nn`` for 0x50-0x53),
and additive byte checksums. It reads only the blocks listed in
``_cps_read_blocks``.

Uploads remain disabled until the complete write map has been validated
on a physical radio.
"""

from __future__ import annotations

import logging
import struct
import time

from chirp import chirp_common, directory, errors, memmap


LOG = logging.getLogger(__name__)

ACK = b"\x06"
PROGRAM = b"PROGRAM"
MODEL_ID = b"M0863"
RADIO_ID = b"TK-863G"
MEM_SIZE = 0x8000
# KPG-76D 0x406d10 loads a DAT as a 0x40-byte header, the 0x8000-byte radio
# image (0x4a984c) and a 0x30-byte trailer (0x4a17ec).
DAT_HEADER_SIZE = 0x40
DAT_TRAILER_SIZE = 0x30
DAT_SIZE = DAT_HEADER_SIZE + MEM_SIZE + DAT_TRAILER_SIZE
DAT_MAGIC = b"KPG76D"
BLOCK_SIZE = 0x100
BLOCK_COUNT = MEM_SIZE // BLOCK_SIZE
CHANNEL_OFFSET = 0x0320
CHANNEL_COUNT = 128
CHANNEL_SIZE = 0x20
IDENTITY_OFFSET = 0x5900
IDENTITY_SIZE = 7
# Builds before 2026-12-14 took the DAT image from offset 0x70, so their
# saved images start 0x30 bytes into the radio image.
LEGACY_SHIFT = 0x30
# KPG-76D 0x403a10 block selection, from the block 0 it reads first.
CHANNEL_RANGE_FLAG = 0x40
CHANNEL_RANGE_FIRST = 0x5C
CHANNEL_RANGE_LAST = 0x5E
READ_CMD = 0x52  # "R"
TUNE_READ_CMD = 0x54  # "T", used by KPG-76D for blocks 0x50-0x53
VALID_BANDS = [(450_000_000, 490_000_000)]
NAME_LENGTH = 8

# KPG-76D tries these speeds in this exact order. The host waits 500 ms for
# the first acknowledgement and uses the 0x16 speed-change response for the
# fallback probes.
AUTODETECT_BAUDS = (9600, 19200, 4800, 2400, 1200)
# KPG-76D sets a 3,000 ms read timeout for the 0x7C memory-session reply.
MEMORY_SESSION_TIMEOUT = 3.0
# KPG-76D 0x4037b0: when 0x403110 (the 0x7C step) fails it shows a
# Retry/Cancel box (0x402ff0, MessageBoxA flags 0x15) and Retry runs the same
# step again in the same session. NewChirp retries automatically.
MEMORY_SESSION_ATTEMPTS = 3

VALID_MODES = ["NFM", "FM"]
VALID_TMODES = ["", "Tone", "TSQL", "DTCS", "Cross"]
VALID_CROSS_MODES = [
    "Tone->Tone",
    "DTCS->",
    "->DTCS",
    "Tone->DTCS",
    "DTCS->Tone",
    "->Tone",
    "DTCS->DTCS",
]
VALID_CHARS = chirp_common.CHARSET_UPPER_NUMERIC + r"_-*()/\-+=)"


def _sum8(data):
    return sum(data) & 0xFF


def _read_exact(radio, count, context, timeout=None):
    data = bytearray()
    previous = radio.pipe.timeout
    if timeout is not None:
        # KPG-76D changes the port's total read timeout (SetCommTimeouts)
        # before steps that need longer than the default.
        radio.pipe.timeout = timeout
    try:
        deadline = time.monotonic() + (timeout or previous or 1)
        while len(data) < count and time.monotonic() < deadline:
            chunk = radio.pipe.read(count - len(data))
            if chunk:
                data.extend(chunk)
            else:
                break
    finally:
        if timeout is not None:
            radio.pipe.timeout = previous
    if len(data) != count:
        received = (" (%s)" % data.hex(" ")) if data else ""
        raise errors.RadioNoResponse(
            "Radio returned %i of %i bytes%s while %s"
            % (len(data), count, received, context)
        )
    return bytes(data)


def _read_or_none(radio, count, timeout):
    try:
        return _read_exact(radio, count, "probing programming speed", timeout)
    except errors.RadioNoResponse:
        return b""


def _reset_input(radio):
    reset = getattr(radio.pipe, "reset_input_buffer", None)
    if reset is not None:
        reset()
        return
    flush = getattr(radio.pipe, "flush", None)
    if flush is not None:
        flush()


def _set_port(radio, baud):
    radio.pipe.baudrate = baud
    radio.pipe.bytesize = 8
    radio.pipe.parity = "N"
    radio.pipe.stopbits = 2
    radio.pipe.timeout = 1
    for name, value in (("rtscts", False), ("xonxoff", False)):
        try:
            setattr(radio.pipe, name, value)
        except (AttributeError, ValueError):
            pass


def _exchange_ack(radio, context):
    radio.pipe.write(ACK)
    response = _read_exact(radio, 1, context)
    if response != ACK:
        raise errors.RadioError(
            "Radio rejected %s; response was %s"
            % (context, response.hex() or "empty")
        )


def _enter_program_mode(radio):
    for index, baud in enumerate(AUTODETECT_BAUDS):
        _set_port(radio, baud)
        _reset_input(radio)
        radio.pipe.write(PROGRAM)
        time.sleep(0.5 if index == 0 else 0.1)
        response = _read_or_none(radio, 1, 1)
        if response == ACK:
            radio._session_baud = baud
            return
        if index > 0 and response == b"\x16":
            time.sleep(0.5)
            if _read_or_none(radio, 1, 1) == ACK:
                radio._session_baud = baud
                return
    raise errors.RadioNoResponse(
        "TK-863G did not accept the KPG-76D PROGRAM command at any "
        "supported baud rate."
    )


def _read_identity(radio):
    time.sleep(0.05)
    radio.pipe.write(b"\x02")
    identity = _read_exact(radio, 8, "reading radio identity")
    if MODEL_ID not in identity:
        raise errors.RadioError(
            "This is not a TK-863G/KPG-76D radio; identity was %s"
            % identity.hex()
        )
    _exchange_ack(radio, "acknowledging the radio identity")
    return identity


def _read_tuning_record(radio):
    radio.pipe.write(b"NRK")
    response = _read_exact(radio, 34, "reading the KPG-76D tuning record")
    if response[:1] != b"N":
        raise errors.RadioError(
            "Unexpected KPG-76D tuning response header %s"
            % response[:1].hex()
        )
    if _sum8(response[1:33]) != response[33]:
        raise errors.RadioError(
            "KPG-76D tuning record checksum failed "
            "(received %02x, calculated %02x)"
            % (response[33], _sum8(response[1:33]))
        )
    return response


def _open_clone_session(radio):
    _enter_program_mode(radio)
    radio._clone_session_open = True
    identity = _read_identity(radio)
    tuning = _read_tuning_record(radio)

    # KPG-76D 0x403110: SetCommTimeouts(3000 ms), PurgeComm(RX), write 0x7C,
    # read two bytes; then SetCommTimeouts(500 ms), write ACK, read ACK.
    # The 3,000 is a read timeout, not a pause: there is no Sleep here, so
    # 0x7C goes out right after the tuning record and the radio gets up to
    # three seconds to answer. (Earlier builds slept 3 s and then allowed
    # only 1 s; a 2026-11-23 TK-863G read got no reply to 0x7C. INBOX:943)
    # A 2026-11-25 Linux read on 1.0.75 (INBOX:1000) got 1 of the 2 bytes;
    # the owner reports KPG-76D works, where a failure here offers Retry.
    for attempt in range(1, MEMORY_SESSION_ATTEMPTS + 1):
        _reset_input(radio)
        radio.pipe.write(b"\x7c")
        try:
            readiness = _read_exact(
                radio, 2, "starting the memory session",
                timeout=MEMORY_SESSION_TIMEOUT,
            )
            break
        except errors.RadioError as exc:
            if attempt == MEMORY_SESSION_ATTEMPTS:
                raise
            LOG.warning(
                "TK-863G memory session attempt %i/%i failed: %s",
                attempt, MEMORY_SESSION_ATTEMPTS, exc,
            )
    _exchange_ack(radio, "starting the memory session")
    return identity, tuning, readiness


def _cps_read_blocks(block0):
    """Blocks KPG-76D 0x403a10 reads after block 0, with their command.

    The loop counter (not a byte address) goes on the wire. KPG-76D reads
    blocks 1-2, the channel blocks named by the u16 range at 0x5C/0x5E when
    byte 0x40 is not FF, 0x50-0x53 with "T", and 0x58-0x7F. Every other
    block keeps what the CPS already holds; NewChirp leaves it FF.
    """
    first = int.from_bytes(
        block0[CHANNEL_RANGE_FIRST:CHANNEL_RANGE_FIRST + 2], "little"
    )
    last = int.from_bytes(
        block0[CHANNEL_RANGE_LAST:CHANNEL_RANGE_LAST + 2], "little"
    )
    use_range = block0[CHANNEL_RANGE_FLAG] != 0xFF
    blocks = []
    for block in range(BLOCK_COUNT):
        if (
            1 <= block <= 2
            or (use_range and first <= block <= last)
            or 0x50 <= block <= 0x53
            or 0x58 <= block <= 0x7F
        ):
            command = TUNE_READ_CMD if 0x50 <= block <= 0x53 else READ_CMD
            blocks.append((block, command))
    return blocks


def _read_block(radio, block, command=READ_CMD):
    address = block * BLOCK_SIZE
    last_error = None
    bad_blocks = []
    for attempt in range(1, 4):
        try:
            _reset_input(radio)
            # KPG-76D 0x402580 sends the command, then the block number as
            # a big-endian u16: 52 00 0D for block 0x0D. Earlier builds sent
            # 52 0D 00, which the radio answers from other memory (the
            # changing 0x0D00 checksums in mailbox UIDs 1190, 1339, 1467).
            radio.pipe.write(bytes((command,)) + struct.pack(">H", block))
            status = _read_exact(
                radio, 1, "reading memory at 0x%04X" % address
            )
            if status == b"W":
                response = _read_exact(
                    radio,
                    BLOCK_SIZE + 1,
                    "reading memory data at 0x%04X" % address,
                )
                payload = response[:-1]
                received_checksum = response[-1]
                calculated_checksum = _sum8(payload)
                if received_checksum != calculated_checksum:
                    LOG.warning(
                        "TK-863G block 0x%04X checksum mismatch on attempt "
                        "%i (received %02x, calculated %02x)",
                        address,
                        attempt,
                        received_checksum,
                        calculated_checksum,
                    )
                    bad_blocks.append(
                        (received_checksum, calculated_checksum, payload)
                    )
                    radio.pipe.write(b"\x15")
                    ack = _read_or_none(radio, 1, 1)
                    # KPG-76D asks for the block again after ACK or no
                    # reply. Two TK-863G radios answered this NAK with
                    # 0x15 at 0x0D00 (mailbox UIDs 1190, 1339); a read
                    # changes nothing in the radio, so ask again then too.
                    if ack not in (ACK, None, b"", b"\x15"):
                        raise errors.RadioError(
                            "Radio did not acknowledge block checksum "
                            "recovery at 0x%04X (reply %s)"
                            % (address, ack.hex())
                        )
                    continue
            else:
                # KPG-76D treats any non-W response as a uniform/fill block
                # and repeats one byte across the 256-byte transfer.
                fill = _read_exact(
                    radio,
                    1,
                    "reading the fill byte at 0x%04X" % address,
                )
                payload = fill * BLOCK_SIZE

            _exchange_ack(radio, "acknowledging block 0x%04X" % address)
            return payload
        except errors.RadioNoResponse as exc:
            last_error = exc
            LOG.warning(
                "TK-863G block 0x%04X read failed on attempt %i: %s",
                address,
                attempt,
                exc,
            )

    if bad_blocks:
        # The data the radio sent, so a report shows what differs from
        # the CPS read of the same block.
        raise errors.RadioError(
            "TK-863G block 0x%04X failed its checksum on every attempt (%s). "
            "Block data from the last attempt: %s"
            % (
                address,
                ", ".join(
                    "received %02x, calculated %02x" % (got, want)
                    for got, want, _ in bad_blocks
                ),
                bad_blocks[-1][2].hex(),
            )
        )
    raise errors.RadioNoResponse(
        "TK-863G block 0x%04X failed after three read attempts"
        % address
    ) from last_error


def _download(radio):
    memory = bytearray(b"\xFF" * MEM_SIZE)
    try:
        identity, tuning, readiness = _open_clone_session(radio)
        LOG.info(
            "Kenwood TK-863G identity=%s tuning=%s readiness=%s",
            identity.hex(),
            tuning.hex(),
            readiness.hex(),
        )

        status = chirp_common.Status()
        status.msg = "Cloning from TK-863G"
        block0 = _read_block(radio, 0)
        memory[:BLOCK_SIZE] = block0
        blocks = _cps_read_blocks(block0)
        status.max = len(blocks) + 1
        status.cur = 1
        radio.status_fn(status)
        for block, command in blocks:
            address = block * BLOCK_SIZE
            memory[address:address + BLOCK_SIZE] = _read_block(
                radio, block, command
            )
            status.cur += 1
            radio.status_fn(status)
    finally:
        if getattr(radio, "_clone_session_open", False):
            try:
                radio.pipe.write(b"E")
                _read_exact(radio, 1, "leaving program mode")
            except (errors.RadioError, OSError):
                LOG.debug("TK-863G did not acknowledge program-mode exit")
            finally:
                radio._clone_session_open = False

    return memmap.MemoryMapBytes(bytes(memory))


def _decode_lbcd(raw):
    digits = []
    for value in reversed(raw):
        high = value >> 4
        low = value & 0x0F
        if high > 9 or low > 9:
            return None
        digits.extend((high, low))
    result = 0
    for digit in digits:
        result = result * 10 + digit
    return result


def _decode_tone(raw):
    value = int.from_bytes(raw, "little")
    if value == 0xFFFF:
        return "", None, None
    if value >= 0x2800:
        code = int("%03o" % (value & 0x07FF))
        if code not in chirp_common.DTCS_CODES:
            LOG.warning("Unsupported TK-863G DTCS code %s", code)
            return "", None, None
        return "DTCS", code, "R" if value & 0x8000 else "N"
    tone = value / 10.0
    if tone not in chirp_common.TONES:
        LOG.warning("Unsupported TK-863G CTCSS tone %.1f", tone)
        return "", None, None
    return "Tone", tone, None


def _decode_name(raw):
    value = raw.split(b"\xff", 1)[0].split(b"\x00", 1)[0]
    return value.rstrip(b" ").decode("ascii", "replace")


def _channel_record(image, number):
    start = CHANNEL_OFFSET + (number - 1) * CHANNEL_SIZE
    return bytes(image[start:start + CHANNEL_SIZE])


def _has_identity(raw, offset=IDENTITY_OFFSET):
    return raw[offset:offset + IDENTITY_SIZE] == RADIO_ID


def _unwrap_image(raw):
    if len(raw) == DAT_SIZE and raw[:6] == DAT_MAGIC:
        return raw[DAT_HEADER_SIZE:DAT_HEADER_SIZE + MEM_SIZE]
    if (
        len(raw) == MEM_SIZE
        and not _has_identity(raw)
        and _has_identity(raw, IDENTITY_OFFSET - LEGACY_SHIFT)
    ):
        # An image saved from a DAT by an earlier build: move it back to
        # radio addresses. Its first 0x30 bytes were never kept.
        return b"\xFF" * LEGACY_SHIFT + raw[:MEM_SIZE - LEGACY_SHIFT]
    return raw


@directory.register
class KenwoodTK863GRadio(
    chirp_common.CloneModeRadio,
    chirp_common.ExperimentalRadio,
):
    """Kenwood TK-863G programmed by KPG-76D."""

    VENDOR = "Kenwood"
    MODEL = "TK-863G"
    # Read-only until a physical write/read-back is validated; the app
    # explains this before a write starts (see chirp_bridge model-info).
    NEWCHIRP_WRITE_DISABLED = True
    BAUD_RATE = 9600
    _memsize = MEM_SIZE
    _session_baud = 9600

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "TK-863G support is experimental and read-only. The KPG-76D "
            "transport, 32 KiB memory image, and 128-channel record layout "
            "were recovered from the OEM CPS and checked against a CPS-read "
            "DAT. Uploads remain disabled until a physical read and "
            "controlled write/read-back are validated."
        )
        prompts.info = (
            "Use a Kenwood KPG-76-compatible programming cable. KPG-76D "
            "uses 9,600 baud, 8 data bits, no parity, and 2 stop bits. "
            "Close the OEM CPS before starting the NewChirp read."
        )
        prompts.pre_download = (
            "1. Connect the programming cable and power the radio on.\n"
            "2. Close KPG-76D and any other program using the port.\n"
            "3. Click OK and leave the radio powered on during the read.\n\n"
            "This driver does not upload to the radio."
        )
        return prompts

    @classmethod
    def match_model(cls, filedata, filename):
        raw = _unwrap_image(bytes(filedata))
        return len(raw) == MEM_SIZE and _has_identity(raw)

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.memory_bounds = (1, CHANNEL_COUNT)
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
        rf.valid_characters = VALID_CHARS
        rf.valid_cross_modes = list(VALID_CROSS_MODES)
        rf.valid_dtcs_codes = list(chirp_common.DTCS_CODES)
        rf.valid_duplexes = ["", "+", "-", "off"]
        rf.valid_modes = list(VALID_MODES)
        rf.valid_name_length = NAME_LENGTH
        rf.valid_tmodes = list(VALID_TMODES)
        rf.valid_tuning_steps = []
        return rf

    def process_mmap(self):
        raw = self._mmap.get_packed()
        raw = _unwrap_image(raw)
        if len(raw) != MEM_SIZE:
            raise errors.RadioError(
                "TK-863G image is %i bytes; expected %i"
                % (len(raw), MEM_SIZE)
            )
        if not _has_identity(raw):
            raise errors.RadioError(
                "Image does not contain the TK-863G radio identity"
            )
        self._mmap = memmap.MemoryMapBytes(raw)
        self._memobj = None

    def sync_in(self):
        try:
            self._mmap = _download(self)
            self.process_mmap()
        except errors.RadioError:
            raise
        except Exception as exc:
            LOG.exception("TK-863G read failed")
            raise errors.RadioError(
                "Failed to read the TK-863G: %s" % exc
            ) from exc

    def sync_out(self):
        raise errors.RadioError(
            "TK-863G support is read-only until the KPG-76D upload map and "
            "write/read-back behavior are validated on physical hardware."
        )

    def get_raw_memory(self, number):
        return _channel_record(
            self._mmap.get_packed(), number
        ).hex(" ")

    def get_memory(self, number):
        if not 1 <= number <= CHANNEL_COUNT:
            raise errors.InvalidMemoryLocation(
                "TK-863G channel must be between 1 and %i"
                % CHANNEL_COUNT
            )

        record = _channel_record(self._mmap.get_packed(), number)
        mem = chirp_common.Memory()
        mem.number = number
        if record == b"\xFF" * CHANNEL_SIZE or record[0] == 0xFF:
            mem.empty = True
            return mem

        rx_units = _decode_lbcd(record[1:5])
        if rx_units is None:
            LOG.warning("TK-863G channel %i has an invalid RX frequency", number)
            mem.empty = True
            return mem
        mem.freq = rx_units * 10
        if not any(
            low <= mem.freq < high for low, high in VALID_BANDS
        ):
            LOG.warning(
                "TK-863G channel %i has an out-of-range RX frequency %i",
                number,
                mem.freq,
            )
            mem.empty = True
            return mem

        if record[5:9] == b"\xFF" * 4:
            mem.duplex = "off"
            mem.offset = 0
        else:
            tx_units = _decode_lbcd(record[5:9])
            if tx_units is None:
                LOG.warning(
                    "TK-863G channel %i has an invalid TX frequency", number
                )
                mem.duplex = "off"
                mem.offset = 0
            else:
                tx_frequency = tx_units * 10
                offset = tx_frequency - mem.freq
                if offset > 0:
                    mem.duplex = "+"
                    mem.offset = offset
                elif offset < 0:
                    mem.duplex = "-"
                    mem.offset = abs(offset)
                else:
                    mem.duplex = ""
                    mem.offset = 0

        mem.name = _decode_name(record[15:23])
        mem.mode = "FM" if record[26] & 0x08 else "NFM"
        chirp_common.split_tone_decode(
            mem,
            _decode_tone(record[13:15]),
            _decode_tone(record[11:13]),
        )
        return mem

    def set_memory(self, memory):
        raise errors.RadioError(
            "TK-863G channel writes are disabled in the read-only driver."
        )
