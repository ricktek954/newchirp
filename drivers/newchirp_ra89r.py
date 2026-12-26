# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""NewChirp-maintained Retevis RA89R driver.

Everything in this module was recovered from the official Retevis
"RA89R Programming Software" (RA89R+V1.0_20251224, a TYT CPS that also
programs the RA89G). See docs/RA89R_PROTOCOL.md for the evidence trail.

The RA89R is not a variant of the RA89 on the wire. It shares the 21-byte
channel record size with the RA89, but every frame body is byte-encoded and
LRC-checked, the identity is "RA89" instead of "UV99", read and write
sessions carry an address range, transfers use 512-byte blocks over a
0x2F80-byte image, and the channel flags and tone words are laid out
differently.
"""

import logging
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettingValueList,
)


LOG = logging.getLogger(__name__)

BAUD_RATE = 57600
MEM_SIZE = 0x2F80
BLOCK_SIZE = 0x200
CHANNEL_COUNT = 200
CHANNEL_RECORD_SIZE = 21
NAME_BASE = 0x1140
NAME_EXTRA_SIZE = 10
ACTIVE_BASE = 0x1F00
SKIP_BASE = 0x1F20
BAND_BASE = 0x1F40
RADIO_NAME_BASE = 0x1FA0

RADIO_TYPE = b"RA89"
HOST_HEADER = b"\xFE\xFE\xEE\xEF"
RADIO_HEADER = b"\xFE\xFE\xEF\xEE"
CMD_HANDSHAKE = 0xE0
CMD_HANDSHAKE_REPLY = 0xE1
CMD_ENTER_READ = 0xE2
CMD_ENTER_WRITE = 0xE3
CMD_WRITE = 0xE4
CMD_DATA_REPLY = 0xE4
CMD_END = 0xE5
CMD_ACK = 0xE6
CMD_CODE = 0xE7
CMD_READ = 0xEB
END = 0xFD

# Two-byte fields the radio returns near the end of the handshake reply. When
# any of them is set the OEM CPS opens a programming-password dialog and sends
# E7 with the entered code. FFFFFFFF is the CPS's "no password" code.
CODE_REQUIRED = b"\x34\x35"
KILL_CODE_REQUIRED = (b"\x35\x33", b"\x34\x42")
OPEN_CODE = b"\xFF\xFF\xFF\xFF"

# The CPS waits 1 s after opening the port, and restarts a 3-5 s receive
# timer for every reply.
OPEN_DELAY = 1.0
RESPONSE_TIMEOUT = 5.0

POWER_LEVELS = [
    chirp_common.PowerLevel("High", watts=5.0),
    chirp_common.PowerLevel("Mid", watts=2.5),
    chirp_common.PowerLevel("Low", watts=0.5),
]
MODES = ["FM", "NFM"]
BANDWIDTH_LIST = ["Wide", "Mid", "Narrow"]
BUSY_LOCK_LIST = ["OFF", "Sub", "Carrier"]
OPTSIG_LIST = ["OFF", "DTMF", "2TONE", "5TONE"]
SCRAMBLE_LIST = ["OFF", "1", "2", "3", "4", "5", "6", "7", "8"]
TONES = [62.5] + [tone for tone in chirp_common.TONES if tone != 62.5]
# The CPS's 105-code DCS list.
DTCS_CODES = sorted({
    23, 25, 26, 31, 32, 36, 43, 47, 51, 53, 54, 65, 71, 72, 73, 74,
    114, 115, 116, 122, 125, 131, 132, 134, 143, 145, 152, 155, 156, 162,
    165, 172, 174, 205, 212, 223, 225, 226, 243, 244, 245, 246, 251, 252,
    255, 261, 263, 265, 266, 271, 274, 306, 311, 315, 325, 331, 332, 343,
    346, 351, 356, 364, 365, 371, 411, 412, 413, 423, 431, 432, 445, 446,
    452, 454, 455, 462, 464, 465, 466, 503, 506, 516, 523, 526, 532, 546,
    565, 606, 612, 624, 627, 631, 632, 645, 654, 662, 664, 703, 712, 723,
    731, 732, 734, 743, 754,
})
VALID_CHARS = (
    chirp_common.CHARSET_ALPHANUMERIC
    + "`!\"#$%&'()*+,-./:;<=>?@[]^_"
)


# ----------------------------------------------------------------- framing


def lrc(data):
    return sum(data) & 0xFF


def encode_frame(command, body):
    """Return one host frame exactly as the CPS's DataEncodPro builds it."""
    frame = bytearray(HOST_HEADER)
    frame.append(command)
    payload = bytes(body) + bytes((lrc(body),))
    for byte in payload:
        value = (byte + 0x80) & 0xFF
        if value > 0xF9:
            frame.extend((0xFF, value & 0x0F))
        else:
            frame.append(value)
    frame.append(END)
    return bytes(frame)


def decode_body(encoded):
    """Undo the body encoding. Returns the body without its LRC byte."""
    decoded = bytearray()
    index = 0
    while index < len(encoded):
        value = encoded[index]
        if value == 0xFF:
            if index + 1 >= len(encoded):
                raise errors.RadioError(
                    "RA89R reply ended inside an escaped byte"
                )
            value = 0xF0 | (encoded[index + 1] & 0x0F)
            index += 2
        else:
            index += 1
        decoded.append((value + 0x80) & 0xFF)
    if not decoded:
        raise errors.RadioError("RA89R reply had no checksum byte")
    body, check = bytes(decoded[:-1]), decoded[-1]
    if lrc(body) != check:
        raise errors.RadioError(
            "RA89R reply checksum is %02X, expected %02X"
            % (check, lrc(body))
        )
    return body


def encode_reply(command, body):
    """Build a radio-side frame. Used by tests and the protocol notes."""
    frame = encode_frame(command, body)
    return RADIO_HEADER + frame[len(HOST_HEADER):]


def decode_host_frame(frame):
    """Decode a host frame into (command, body). Used by tests."""
    if not frame.startswith(HOST_HEADER) or frame[-1] != END:
        raise ValueError("not a host frame: %s" % frame.hex())
    return frame[4], decode_body(frame[5:-1])


# --------------------------------------------------------------- transport


def _read_frame(pipe, context, timeout=None):
    """Read one radio frame and return (command, body).

    Encoded bodies never contain FD, so a frame ends at the first FD after
    its header. Host-direction frames (a one-wire cable's echo of what we
    sent) are skipped, as the CPS skips them.
    """
    deadline = time.monotonic() + (timeout or RESPONSE_TIMEOUT)
    buffer = bytearray()
    while True:
        start = buffer.find(b"\xFE\xFE")
        if start > 0:
            del buffer[:start]
        elif start < 0 and buffer[-1:] != b"\xFE":
            buffer.clear()
        end = buffer.find(bytes((END,)), 4)
        if len(buffer) >= 5 and end >= 5:
            frame = bytes(buffer[:end + 1])
            del buffer[:end + 1]
            if frame.startswith(HOST_HEADER):
                continue
            if not frame.startswith(RADIO_HEADER):
                raise errors.RadioError(
                    "Unexpected RA89R frame while %s: %s"
                    % (context, frame[:16].hex())
                )
            return frame[4], decode_body(frame[5:-1])
        if time.monotonic() >= deadline:
            raise errors.RadioNoResponse(
                "The RA89R did not answer while %s" % context
            )
        waiting = getattr(pipe, "in_waiting", 0) or 0
        chunk = pipe.read(max(1, min(int(waiting), 1024)))
        if chunk:
            buffer.extend(chunk)
        else:
            time.sleep(0.005)


def _expect_ack(pipe, context):
    command, body = _read_frame(pipe, context)
    if command != CMD_ACK or body != b"\x00":
        raise errors.RadioError(
            "The RA89R refused %s (reply %02X %s)"
            % (context, command, body.hex())
        )


def _send_ack(pipe, command, body, context):
    pipe.write(encode_frame(command, body))
    _expect_ack(pipe, context)


def _range_body():
    return (0).to_bytes(4, "big") + MEM_SIZE.to_bytes(4, "big")


def _start_session(radio, enter_command):
    pipe = radio.pipe
    pipe.baudrate = BAUD_RATE
    for attribute in ("dtr", "rts"):
        if hasattr(pipe, attribute):
            setattr(pipe, attribute, True)
    time.sleep(OPEN_DELAY)
    reset = getattr(pipe, "reset_input_buffer", None)
    if reset is not None:
        reset()

    pipe.write(encode_frame(CMD_HANDSHAKE, RADIO_TYPE))
    command, body = _read_frame(pipe, "identifying the radio")
    if command != CMD_HANDSHAKE_REPLY or not body.startswith(RADIO_TYPE):
        raise errors.RadioError(
            "This radio did not identify as an RA89R (reply %02X %s). Check "
            "that RA89R is the selected model."
            % (command, body[:8].hex())
        )

    # The CPS reads these from fixed positions counted from the end of the
    # decoded reply (hex offsets -14 and -10 including the trailing FD).
    code = body[-6:-4]
    kill = body[-4:-2]
    if code == CODE_REQUIRED or kill in KILL_CODE_REQUIRED:
        pipe.write(encode_frame(CMD_CODE, OPEN_CODE))
        command, reply = _read_frame(pipe, "sending the programming code")
        if command != CMD_ACK or reply != b"\x00":
            raise errors.RadioError(
                "This RA89R has a programming password, and NewChirp cannot "
                "enter one yet. Remove the password with the Retevis software "
                "and try again."
            )

    _send_ack(
        pipe,
        enter_command,
        _range_body(),
        "starting the %s"
        % ("read" if enter_command == CMD_ENTER_READ else "write"),
    )


def _end_session(radio):
    try:
        _send_ack(radio.pipe, CMD_END, RADIO_TYPE, "ending the session")
    except errors.RadioError as exc:
        LOG.debug("RA89R end-of-session reply: %s", exc)


def _blocks():
    for address in range(0, MEM_SIZE, BLOCK_SIZE):
        yield address, min(BLOCK_SIZE, MEM_SIZE - address)


def _read_block(pipe, address, length):
    request = address.to_bytes(4, "big") + length.to_bytes(2, "big")
    pipe.write(encode_frame(CMD_READ, request))
    context = "reading 0x%04X" % address
    command, body = _read_frame(pipe, context)
    if command != CMD_DATA_REPLY or body[:6] != request:
        raise errors.RadioError(
            "The RA89R answered %s with %02X %s"
            % (context, command, body[:6].hex())
        )
    data = body[6:]
    if len(data) != length:
        raise errors.RadioError(
            "The RA89R returned %i of %i bytes while %s"
            % (len(data), length, context)
        )
    return data


def _download(radio):
    _start_session(radio, CMD_ENTER_READ)
    image = bytearray()
    status = chirp_common.Status()
    status.msg = "Reading RA89R memory"
    status.max = MEM_SIZE
    try:
        for address, length in _blocks():
            image.extend(_read_block(radio.pipe, address, length))
            if radio.status_fn:
                status.cur = len(image)
                radio.status_fn(status)
    finally:
        _end_session(radio)
    return memmap.MemoryMapBytes(bytes(image))


def _upload(radio):
    image = radio._packed()
    if len(image) != MEM_SIZE:
        raise errors.RadioError(
            "This image is %i bytes; an RA89R image is %i bytes. Read the "
            "radio first and edit that image." % (len(image), MEM_SIZE)
        )
    _start_session(radio, CMD_ENTER_WRITE)
    status = chirp_common.Status()
    status.msg = "Writing RA89R memory"
    status.max = MEM_SIZE
    completed = False
    try:
        for address, length in _blocks():
            body = (
                address.to_bytes(4, "big")
                + length.to_bytes(2, "big")
                + image[address:address + length]
            )
            radio.pipe.write(encode_frame(CMD_WRITE, body))
            try:
                _expect_ack(radio.pipe, "writing 0x%04X" % address)
            except errors.RadioError as exc:
                raise errors.RadioError(
                    "The write stopped at 0x%04X: %s. Switch the radio off "
                    "and on, read it, and check the channels before writing "
                    "again." % (address, exc)
                ) from exc
            if radio.status_fn:
                status.cur = address + length
                radio.status_fn(status)
        completed = True
    finally:
        if completed:
            _end_session(radio)


# ---------------------------------------------------------- memory helpers


def _bit(image, base, index):
    return bool(image[base + index // 8] & (1 << (index % 8)))


def _set_bit(image, base, index, enabled):
    mask = 1 << (index % 8)
    if enabled:
        image[base + index // 8] |= mask
    else:
        image[base + index // 8] &= ~mask & 0xFF


def _channel_offset(number):
    return (number - 1) * CHANNEL_RECORD_SIZE


def _name_offset(number):
    return NAME_BASE + (number - 1) * NAME_EXTRA_SIZE


def _decode_tone(word, inverted):
    value = word & 0x0FFF
    if value > 2600:
        return ("", None, None)
    if value > 511:
        return ("Tone", value / 10.0, None)
    return ("DTCS", int(format(value & 0x1FF, "o")), "R" if inverted else "N")


def _encode_tone(mode, value):
    if mode == "Tone":
        return int(round(float(value) * 10))
    if mode == "DTCS":
        return int(str(value), 8)
    return 0x0FFF


def _decode_name(raw):
    text = raw.rstrip(b"\x00\xFF ")
    try:
        return text.decode("gbk")
    except UnicodeDecodeError:
        return text.decode("ascii", "replace")


def _default_record():
    return bytearray(
        b"\xFF" * 8 + bytes.fromhex("FF0FFF0F000001") + b" " * 6
    )


@directory.register
class NewChirpRA89RRadio(
    chirp_common.CloneModeRadio,
    chirp_common.ExperimentalRadio,
):
    """Retevis RA89R dual-band handheld."""

    VENDOR = "Retevis"
    MODEL = "RA89R"
    BAUD_RATE = BAUD_RATE
    WANTS_DTR = True
    WANTS_RTS = True
    HARDWARE_FLOW = False
    NAME_LENGTH = 8
    VALID_BANDS = [
        (136_000_000, 174_000_000),
        (400_000_000, 520_000_000),
    ]

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "Retevis RA89R support is experimental and has not yet been "
            "tested on a radio. The transport, frame encoding, and channel "
            "layout were recovered from the official Retevis RA89R "
            "Programming Software. Save the image you read before editing, "
            "and after a write switch the radio off and on and read it back."
        )
        prompts.pre_download = (
            "1. Turn the RA89R off.\n"
            "2. Connect the USB-C programming cable to the computer and "
            "radio.\n"
            "3. Turn the radio on.\n"
            "4. Close the Retevis software and anything else using the "
            "port, then click OK.\n"
        )
        prompts.pre_upload = (
            "NewChirp writes the whole 12,160-byte image in 512-byte blocks, "
            "the same way the Retevis software does. Keep the cable "
            "connected and the radio on until the write finishes. Then "
            "switch the radio off and on and read it back."
        )
        return prompts

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_settings = False
        rf.has_bank = False
        rf.has_comment = False
        rf.has_tuning_step = False
        # Frequencies are stored in 10 Hz units; CHIRP's default step list
        # (5 kHz and up) refused 6.25/12.5 kHz channels such as
        # PMR446 446.00625 (mailbox UID 1721).
        rf.valid_tuning_steps = [2.5, 5.0, 6.25, 10.0, 12.5, 20.0, 25.0, 30.0, 50.0, 100.0]
        rf.has_ctone = True
        rf.has_cross = True
        rf.has_rx_dtcs = True
        rf.has_dtcs_polarity = True
        rf.can_odd_split = True
        rf.valid_name_length = self.NAME_LENGTH
        rf.valid_characters = VALID_CHARS
        rf.valid_modes = list(MODES)
        rf.valid_duplexes = ["", "-", "+", "split", "off"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = [
            "Tone->Tone",
            "DTCS->",
            "->DTCS",
            "Tone->DTCS",
            "DTCS->Tone",
            "->Tone",
            "DTCS->DTCS",
        ]
        rf.valid_skips = ["", "S"]
        rf.valid_power_levels = POWER_LEVELS
        rf.valid_tones = TONES
        rf.valid_dtcs_codes = DTCS_CODES
        rf.valid_bands = self.VALID_BANDS
        rf.memory_bounds = (1, CHANNEL_COUNT)
        return rf

    def sync_in(self):
        try:
            self._mmap = _download(self)
        except errors.RadioError:
            raise
        except Exception as exc:
            raise errors.RadioError(
                "Failed to communicate with the RA89R: %s" % exc
            ) from exc
        self.process_mmap()

    def sync_out(self):
        try:
            _upload(self)
        except errors.RadioError:
            raise
        except Exception as exc:
            raise errors.RadioError(
                "Failed to communicate with the RA89R: %s" % exc
            ) from exc

    def process_mmap(self):
        if len(self._packed()) != MEM_SIZE:
            raise errors.InvalidDataError(
                "RA89R image is %i bytes; expected %i"
                % (len(self._packed()), MEM_SIZE)
            )

    @classmethod
    def match_model(cls, filedata, filename):
        return (
            len(filedata) == MEM_SIZE
            and filedata[RADIO_NAME_BASE:RADIO_NAME_BASE + 4] == RADIO_TYPE
        )

    def _packed(self):
        return bytes(self._mmap.get_packed())

    def get_raw_memory(self, number):
        image = self._packed()
        offset = _channel_offset(number)
        name = _name_offset(number)
        return repr(
            image[offset:offset + CHANNEL_RECORD_SIZE]
            + image[name:name + NAME_EXTRA_SIZE]
        )

    def get_memory(self, number):
        if not 1 <= number <= CHANNEL_COUNT:
            raise errors.InvalidMemoryLocation(
                "Channel number must be between 1 and %i" % CHANNEL_COUNT
            )
        image = self._packed()
        index = number - 1
        mem = chirp_common.Memory()
        mem.number = number
        if not _bit(image, ACTIVE_BASE, index):
            mem.empty = True
            return mem

        offset = _channel_offset(number)
        raw = image[offset:offset + CHANNEL_RECORD_SIZE]
        if raw[0:4] == b"\xFF\xFF\xFF\xFF":
            mem.empty = True
            return mem
        rx_freq = int.from_bytes(raw[0:4], "little") * 10
        mem.freq = rx_freq
        if raw[4:8] == b"\xFF\xFF\xFF\xFF":
            mem.duplex = "off"
            mem.offset = 0
        else:
            tx_freq = int.from_bytes(raw[4:8], "little") * 10
            chirp_common.split_to_offset(mem, rx_freq, tx_freq)

        rx_word = int.from_bytes(raw[8:10], "little")
        tx_word = int.from_bytes(raw[10:12], "little")
        rx_tone = _decode_tone(rx_word, tx_word & 0x4000)
        tx_tone = _decode_tone(tx_word, tx_word & 0x8000)
        chirp_common.split_tone_decode(mem, tx_tone, rx_tone)

        flags = raw[12]
        bandwidth = min((flags >> 4) & 0x03, len(BANDWIDTH_LIST) - 1)
        mem.mode = "NFM" if bandwidth == 2 else "FM"
        mem.power = POWER_LEVELS[min(flags >> 6, len(POWER_LEVELS) - 1)]
        mem.skip = "" if _bit(image, SKIP_BASE, index) else "S"

        name = _name_offset(number)
        mem.name = _decode_name(
            raw[15:21] + image[name:name + NAME_EXTRA_SIZE]
        )

        mem.extra = RadioSettingGroup("extra", "Extra")
        mem.extra.append(RadioSetting(
            "bandwidth", "Bandwidth",
            RadioSettingValueList(BANDWIDTH_LIST, current_index=bandwidth),
        ))
        mem.extra.append(RadioSetting(
            "busy_lock", "Busy lock",
            RadioSettingValueList(
                BUSY_LOCK_LIST,
                current_index=min((flags >> 2) & 0x03,
                                  len(BUSY_LOCK_LIST) - 1),
            ),
        ))
        mem.extra.append(RadioSetting(
            "signal", "Optional signaling",
            RadioSettingValueList(
                OPTSIG_LIST, current_index=(raw[13] >> 3) & 0x03,
            ),
        ))
        mem.extra.append(RadioSetting(
            "scramble", "Scramble",
            RadioSettingValueList(
                SCRAMBLE_LIST,
                current_index=min(rx_word >> 12, len(SCRAMBLE_LIST) - 1),
            ),
        ))
        return mem

    def set_memory(self, memory):
        if not 1 <= memory.number <= CHANNEL_COUNT:
            raise errors.InvalidMemoryLocation(
                "Channel number must be between 1 and %i" % CHANNEL_COUNT
            )
        image = bytearray(self._packed())
        index = memory.number - 1
        offset = _channel_offset(memory.number)
        name_offset = _name_offset(memory.number)

        if memory.empty:
            _set_bit(image, ACTIVE_BASE, index, False)
            self._mmap.set(0, bytes(image))
            return

        if _bit(image, ACTIVE_BASE, index):
            raw = bytearray(image[offset:offset + CHANNEL_RECORD_SIZE])
        else:
            raw = _default_record()

        raw[0:4] = (memory.freq // 10).to_bytes(4, "little")
        if memory.duplex == "off":
            raw[4:8] = b"\xFF\xFF\xFF\xFF"
        elif memory.duplex == "split":
            raw[4:8] = (memory.offset // 10).to_bytes(4, "little")
        elif memory.duplex == "+":
            raw[4:8] = ((memory.freq + memory.offset) // 10).to_bytes(
                4, "little")
        elif memory.duplex == "-":
            raw[4:8] = ((memory.freq - memory.offset) // 10).to_bytes(
                4, "little")
        else:
            raw[4:8] = raw[0:4]

        (tx_mode, tx_value, tx_pol), (rx_mode, rx_value, rx_pol) = (
            chirp_common.split_tone_encode(memory)
        )
        rx_word = int.from_bytes(raw[8:10], "little")
        tx_word = int.from_bytes(raw[10:12], "little")
        rx_word = (rx_word & 0xF000) | _encode_tone(rx_mode, rx_value)
        tx_word = (tx_word & 0x3000) | _encode_tone(tx_mode, tx_value)
        if rx_mode == "DTCS" and rx_pol == "R":
            tx_word |= 0x4000
        if tx_mode == "DTCS" and tx_pol == "R":
            tx_word |= 0x8000

        extra = {
            setting.get_name(): int(setting.value)
            for setting in (memory.extra or [])
            if hasattr(setting, "get_name")
        }
        if "scramble" in extra:
            rx_word = (rx_word & 0x0FFF) | (extra["scramble"] << 12)
        raw[8:10] = rx_word.to_bytes(2, "little")
        raw[10:12] = tx_word.to_bytes(2, "little")

        flags = raw[12]
        bandwidth = (flags >> 4) & 0x03
        if memory.mode == "NFM":
            bandwidth = 2
        else:
            wanted = extra.get("bandwidth", bandwidth)
            bandwidth = wanted if wanted in (0, 1) else 0
        power = 0
        if memory.power in POWER_LEVELS:
            power = POWER_LEVELS.index(memory.power)
        busy = extra.get("busy_lock", (flags >> 2) & 0x03)
        raw[12] = (flags & 0x03) | (busy << 2) | (bandwidth << 4) | (
            power << 6)

        name = memory.name.rstrip()[:self.NAME_LENGTH]
        encoded = name.encode("ascii", "replace").ljust(16, b" ")
        signal = extra.get("signal", (raw[13] >> 3) & 0x03)
        raw[13] = (raw[13] & 0xE3) | (0x04 if name else 0) | (signal << 3)
        raw[15:21] = encoded[:6]

        image[offset:offset + CHANNEL_RECORD_SIZE] = raw
        image[name_offset:name_offset + NAME_EXTRA_SIZE] = encoded[6:]
        _set_bit(image, ACTIVE_BASE, index, True)
        _set_bit(image, SKIP_BASE, index, memory.skip != "S")
        self._mmap.set(0, bytes(image))
