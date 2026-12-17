# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 2 of the License, or
# (at your option) any later version.

"""Experimental driver for the KSUN UV-K60 Plus (KSUN MH-580 software).

Every layout and transport rule below was traced statically from MH-580
version 0.2 (``MH-580.exe`` SHA-256 b241af59...); see
docs/KSUN_UVK60PLUS_PROTOCOL.md for the functions and offsets.
"""

from __future__ import annotations

import struct
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettingValueBoolean,
    RadioSettingValueList,
)


ACK = b"\x06"
ENTRY = b"P{OJI}E"
IDENTITY_REQUEST = b"\x02"
IDENTITY_PREFIX = b"P311"
READ = b"R"
WRITE = b"W"
END = b"E"
BLOCK_SIZE = 0x20
IMAGE_SIZE = 0x2A00
# MH-580 reads and writes 0x0000-0x1F3F and 0x2000-0x29FF in 32-byte
# blocks (it jumps from 0x1F40, written as 8000, to 0x2000).
TRANSFER_RANGES = ((0x0000, 0x1F40), (0x2000, IMAGE_SIZE))
READ_RANGES = TRANSFER_RANGES
# MH-580's channel grid has 199 rows (FUN_00413f40 loops 0..0xC6).
CHANNEL_COUNT = 199
CHANNEL_START = 0x10
CHANNEL_SIZE = 0x10
# Channel names: eight bytes per channel, NUL padded (grid column 13).
NAME_START = 0x0D40
NAME_LENGTH = 8
# 199-bit maps, bit n-1 = channel n, LSB first; channels 129-199 continue
# in the next 16-byte row (FUN_00411f50).
IN_USE_MAP = 0x1A00
SCAN_MAP = 0x1A20
# MH-580 reads this block before every transfer and treats its first six
# bytes as the programming password (FUN_00410430).
PASSWORD_BLOCK = 0x1B40
PASSWORD_LENGTH = 6

# Byte 14 of a channel record (MH-580 grid columns 5, 6, 9 and 10).
POWER_MASK = 0x30
POWER_HIGH = 0x20
POWER_MID = 0x10
NARROW = 0x08
# Byte 13 (columns 7 and 11).
BUSY_LOCK = 0x04
PTT_ID_MASK = 0xC0
PTT_ID_SHIFT = 6

POWER_LEVELS = [
    chirp_common.PowerLevel("High"),
    chirp_common.PowerLevel("Mid"),
    chirp_common.PowerLevel("Low"),
]
PTT_ID_OPTIONS = ["OFF", "BOT", "EOT", "BOTH"]
# The frequency ranges MH-580 accepts in channel mode (FUN_00414c00).
VALID_BANDS = [(50_000_000, 76_000_001), (108_000_000, 530_000_001)]
# MH-580's DCS list: CHIRP's 104 codes plus 645.
DTCS_CODES = tuple(sorted(set(chirp_common.DTCS_CODES) | {645}))
# A new MH-580 channel: TX = RX, no tones, high power, wide, all options
# off, name bytes 0xFF, in use and in the scan list (FUN_00411210).
NEW_CHANNEL_OPTIONS = b"\x00\x00\x20\x00"


def _read_exact(pipe, count, context, timeout=2.0):
    data = bytearray()
    old_timeout = getattr(pipe, "timeout", None)
    if old_timeout is not None:
        pipe.timeout = min(float(old_timeout or timeout), timeout)
    deadline = time.monotonic() + timeout
    try:
        while len(data) < count and time.monotonic() < deadline:
            chunk = pipe.read(count - len(data))
            if chunk:
                data.extend(chunk)
            else:
                time.sleep(0.01)
    finally:
        if old_timeout is not None:
            pipe.timeout = old_timeout
    if len(data) != count:
        raise errors.RadioNoResponse(
            "Radio returned %i of %i bytes while %s"
            % (len(data), count, context)
        )
    return bytes(data)


def _reset_input(pipe):
    reset = getattr(pipe, "reset_input_buffer", None)
    if reset is not None:
        reset()


def _enter(pipe):
    pipe.baudrate = 38400
    pipe.bytesize = 8
    pipe.parity = "N"
    pipe.stopbits = 1

    for _attempt in range(5):
        _reset_input(pipe)
        pipe.write(ENTRY)
        try:
            if _read_exact(pipe, 1, "entering programming mode", 1.0) == ACK:
                break
        except errors.RadioNoResponse:
            continue
        time.sleep(0.05)
    else:
        raise errors.RadioNoResponse(
            "UV-K60 Plus did not acknowledge the programming entry"
        )

    pipe.write(IDENTITY_REQUEST)
    identity = _read_exact(pipe, 8, "reading the radio identity")
    if identity[:4] != IDENTITY_PREFIX or identity[-1] != 0xFF:
        raise errors.RadioError(
            "Connected radio is not a compatible KSUN UV-K60 Plus: %s"
            % identity.hex()
        )

    pipe.write(ACK)
    if _read_exact(pipe, 1, "acknowledging the radio identity", 1.0) != ACK:
        raise errors.RadioError("UV-K60 Plus did not confirm the identity")


def _leave(pipe):
    try:
        pipe.write(END)
    except Exception:
        return
    time.sleep(1.0)


def _transfer_addresses():
    return [
        address
        for start, stop in TRANSFER_RANGES
        for address in range(start, stop, BLOCK_SIZE)
    ]


def _decode_bcd_frequency(raw):
    if len(raw) != 4 or raw == b"\xff" * 4:
        return None
    digits = raw[::-1].hex()
    if not digits.isdigit():
        return None
    frequency = int(digits) * 10
    if not 0 < frequency <= 999_999_990:
        return None
    return frequency


def _encode_bcd_frequency(frequency):
    return bytes.fromhex("%08d" % (frequency // 10))[::-1]


def _decode_tone(raw):
    """Decode a (low, high) tone pair as MH-580's FUN_004107a0 does."""
    low, high = raw[0], raw[1]
    if high == 0xFF or raw == b"\x00\x00":
        return "", None, None
    if high & 0x80:
        # DCS: high bits 0-5 hold the first octal digit, the low byte the
        # last two as BCD; bit 6 marks an inverted code.
        digits = "%d%02x" % (high & 0x3F, low)
        if not digits.isdigit():
            return "", None, None
        code = int(digits)
        if code not in DTCS_CODES:
            return "", None, None
        return "DTCS", code, "R" if high & 0x40 else "N"
    digits = raw[::-1].hex()
    if not digits.isdigit():
        return "", None, None
    tone = int(digits) / 10.0
    if tone in chirp_common.TONES:
        return "Tone", tone, None
    return "", None, None


def _encode_tone(mode, value, polarity):
    if mode == "Tone":
        return bytes.fromhex("%04d" % round(value * 10))[::-1]
    if mode == "DTCS":
        digits = "%03d" % value
        high = 0x80 | int(digits[0])
        if polarity == "R":
            high |= 0x40
        return bytes((int(digits[1:], 16), high))
    return b"\xff\xff"


def _map_position(base, number):
    index = number - 1
    if index >= 128:
        base += 0x10
        index -= 128
    return base + index // 8, 1 << (index % 8)


@directory.register
class KSUNUVK60Plus(chirp_common.CloneModeRadio):
    """KSUN UV-K60 Plus from the MH-580 OEM programmer."""

    VENDOR = "KSUN"
    MODEL = "UV-K60-Plus"
    BAUD_RATE = 38400
    HARDWARE_FLOW = False
    WANTS_RTS = False
    WANTS_DTR = False
    ident_mode = b"P31183\xff\xff"
    _memsize = IMAGE_SIZE

    @classmethod
    def match_model(cls, filedata, filename):
        return False

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "KSUN UV-K60 Plus support is derived from KSUN's MH-580 "
            "programmer. Channel writing is experimental and has not yet "
            "been confirmed on a radio: save the image you read before "
            "writing, and keep MH-580 available to restore the radio."
        )
        prompts.pre_download = (
            "Connect the programming cable, power the radio on normally, "
            "and keep it connected while NewChirp reads the full 0x2A00 "
            "image."
        )
        prompts.pre_upload = (
            "Write only an image read from this same radio. Keep the "
            "radio powered on and the cable connected until NewChirp "
            "reports that the write finished."
        )
        return prompts

    def get_features(self):
        features = chirp_common.RadioFeatures()
        features.has_settings = False
        features.has_bank = False
        features.has_name = True
        features.has_cross = True
        features.has_ctone = True
        features.has_dtcs = True
        features.has_dtcs_polarity = True
        features.has_rx_dtcs = True
        features.has_tuning_step = False
        # Records hold frequencies in 10 Hz units with no step field, and
        # MH-580 accepts any 10 Hz value, so allow every step that reaches
        # one (the owner's radio holds 135.458 MHz, a 1 kHz step).
        features.valid_tuning_steps = [
            5.0, 6.25, 2.5, 8.33, 10.0, 12.5, 25.0,
            1.0, 0.5, 0.25, 0.1, 0.05, 0.01,
        ]
        features.can_odd_split = True
        features.memory_bounds = (1, CHANNEL_COUNT)
        features.valid_bands = list(VALID_BANDS)
        features.valid_cross_modes = [
            "Tone->Tone",
            "Tone->",
            "->Tone",
            "DTCS->",
            "->DTCS",
            "Tone->DTCS",
            "DTCS->Tone",
            "DTCS->DTCS",
        ]
        features.valid_dtcs_codes = list(DTCS_CODES)
        features.valid_duplexes = ["", "+", "-", "split", "off"]
        features.valid_modes = ["FM", "NFM"]
        features.valid_name_length = NAME_LENGTH
        features.valid_characters = "".join(
            chr(code) for code in range(0x20, 0x7F)
        )
        features.valid_power_levels = POWER_LEVELS
        features.valid_skips = ["", "S"]
        features.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        features.valid_tones = list(chirp_common.TONES)
        return features

    def process_mmap(self):
        if len(self._mmap) < IMAGE_SIZE:
            raise errors.RadioError("UV-K60 Plus image is incomplete")

    # -- transport --------------------------------------------------------

    def _read_page(self, address):
        last_error = None
        header = READ + struct.pack(">H", address) + bytes((BLOCK_SIZE,))
        for _attempt in range(3):
            _reset_input(self.pipe)
            self.pipe.write(header)
            try:
                response = _read_exact(
                    self.pipe,
                    BLOCK_SIZE + 5,
                    "reading block 0x%04X" % address,
                    2.0,
                )
            except errors.RadioError as exc:
                last_error = exc
                continue
            if (
                response[:4] != b"W" + header[1:]
                or sum(response[4:-1]) & 0xFF != response[-1]
            ):
                last_error = errors.RadioError(
                    "Invalid UV-K60 Plus response at 0x%04X" % address
                )
                continue
            return response[4:-1]
        raise errors.RadioNoResponse(
            "UV-K60 Plus did not return block 0x%04X" % address
        ) from last_error

    def sync_in(self):
        _enter(self.pipe)
        image = bytearray(b"\xff" * IMAGE_SIZE)
        addresses = _transfer_addresses()
        status = chirp_common.Status()
        status.max = len(addresses)
        status.msg = "Reading KSUN UV-K60 Plus"
        try:
            for index, address in enumerate(addresses, 1):
                image[address:address + BLOCK_SIZE] = self._read_page(
                    address
                )
                status.cur = index
                self.status_fn(status)
        finally:
            _leave(self.pipe)
        self._mmap = memmap.MemoryMapBytes(bytes(image))
        self.process_mmap()

    def _check_password_block(self, image):
        """Read 0x1B40 first, as MH-580 does before every write.

        MH-580 refuses to write when the radio's six password bytes are
        set and differ from the password the user typed. NewChirp has no
        password prompt, so it requires the radio's bytes to match the
        image (which a read of this radio guarantees).
        """
        radio_block = self._read_page(PASSWORD_BLOCK)
        expected = image[PASSWORD_BLOCK:PASSWORD_BLOCK + PASSWORD_LENGTH]
        if radio_block[:PASSWORD_LENGTH] != expected:
            raise errors.RadioError(
                "This image was not read from the connected UV-K60 Plus "
                "(its password block differs). Read the radio first, "
                "then make your changes and write again."
            )

    def _write_block(self, address, payload):
        frame = (
            WRITE
            + struct.pack(">H", address)
            + bytes((BLOCK_SIZE,))
            + payload
            + bytes((sum(payload) & 0xFF,))
        )
        _reset_input(self.pipe)
        self.pipe.write(frame)
        reply = _read_exact(
            self.pipe, 1, "writing block 0x%04X" % address, 2.0
        )
        if reply != ACK:
            raise errors.RadioError(
                "UV-K60 Plus rejected block 0x%04X (reply %s)"
                % (address, reply.hex())
            )

    def sync_out(self):
        image = self.get_mmap().get_packed()
        if len(image) < IMAGE_SIZE:
            raise errors.RadioError("UV-K60 Plus image is incomplete")
        _enter(self.pipe)
        self._check_password_block(image)
        addresses = _transfer_addresses()
        status = chirp_common.Status()
        status.max = len(addresses)
        status.msg = "Writing KSUN UV-K60 Plus"
        # MH-580 never retries a write block: a missing acknowledgement
        # ends the session without the closing "E". NewChirp does the same.
        for index, address in enumerate(addresses, 1):
            self._write_block(address, image[address:address + BLOCK_SIZE])
            status.cur = index
            self.status_fn(status)
        _leave(self.pipe)

    # -- channels ---------------------------------------------------------

    def _record_offset(self, number):
        return CHANNEL_START + (number - 1) * CHANNEL_SIZE

    def _get_bit(self, base, number):
        address, mask = _map_position(base, number)
        return bool(self._mmap[address][0] & mask)

    def _set_bit(self, base, number, value):
        address, mask = _map_position(base, number)
        byte = self._mmap[address][0]
        self._mmap[address] = bytes(((byte | mask) if value else
                                     (byte & ~mask & 0xFF),))

    def get_raw_memory(self, number):
        start = self._record_offset(number)
        return self._mmap[start:start + CHANNEL_SIZE].hex()

    def _read_name(self, number):
        name_start = NAME_START + (number - 1) * NAME_LENGTH
        raw_name = bytes(self._mmap[name_start:name_start + NAME_LENGTH])
        name = raw_name.split(b"\x00", 1)[0].split(b"\xff", 1)[0]
        return "".join(
            chr(byte) if 0x20 <= byte < 0x7F else " " for byte in name
        ).rstrip()

    def _channel_mapped(self, number):
        return self._get_bit(IN_USE_MAP, number)

    def get_memory(self, number):
        memory = chirp_common.Memory(number)
        start = self._record_offset(number)
        record = bytes(self._mmap[start:start + CHANNEL_SIZE])
        frequency = _decode_bcd_frequency(record[0:4])
        if frequency is None or not self._channel_mapped(number):
            memory.empty = True
            return memory

        memory.freq = frequency
        tx_frequency = _decode_bcd_frequency(record[4:8])
        if tx_frequency is None:
            memory.duplex = "off"
            memory.offset = 0
        elif tx_frequency == frequency:
            memory.duplex = ""
            memory.offset = 0
        elif abs(tx_frequency - frequency) > 70_000_000:
            memory.duplex = "split"
            memory.offset = tx_frequency
        else:
            offset = tx_frequency - frequency
            memory.duplex = "+" if offset > 0 else "-"
            memory.offset = abs(offset)

        rx_tone = _decode_tone(record[8:10])
        tx_tone = _decode_tone(record[10:12])
        chirp_common.split_tone_decode(memory, tx_tone, rx_tone)

        options = record[14]
        memory.mode = "NFM" if options & NARROW else "FM"
        if options & POWER_HIGH:
            memory.power = POWER_LEVELS[0]
        elif options & POWER_MID:
            memory.power = POWER_LEVELS[1]
        else:
            memory.power = POWER_LEVELS[2]
        memory.skip = "" if self._get_bit(SCAN_MAP, number) else "S"

        memory.name = self._read_name(number)
        memory.extra = self._extra_settings(record)
        return memory

    @staticmethod
    def _extra_settings(record):
        group = RadioSettingGroup("extra", "Extra")
        group.append(RadioSetting(
            "busy_lock",
            "Busy Lock",
            RadioSettingValueBoolean(bool(record[13] & BUSY_LOCK)),
        ))
        group.append(RadioSetting(
            "ptt_id",
            "PTT ID",
            RadioSettingValueList(
                PTT_ID_OPTIONS,
                current_index=(record[13] & PTT_ID_MASK) >> PTT_ID_SHIFT,
            ),
        ))
        return group

    def validate_memory(self, memory):
        messages = super().validate_memory(memory)
        if memory.empty:
            return messages
        if memory.freq % 10:
            messages.append(chirp_common.ValidationError(
                "UV-K60 Plus frequencies are stored in 10 Hz steps"
            ))
        if memory.duplex == "off":
            start = self._record_offset(memory.number)
            current_tx = bytes(self._mmap[start + 4:start + 8])
            if current_tx != b"\xff" * 4 or not self._channel_mapped(
                memory.number
            ):
                messages.append(chirp_common.ValidationError(
                    "MH-580 cannot create receive-only channels; set a "
                    "transmit frequency instead"
                ))
        elif memory.duplex in ("+", "-", "split"):
            if memory.duplex == "split":
                tx_frequency = memory.offset
            elif memory.duplex == "+":
                tx_frequency = memory.freq + memory.offset
            else:
                tx_frequency = memory.freq - memory.offset
            if not any(low <= tx_frequency < high
                       for low, high in VALID_BANDS):
                messages.append(chirp_common.ValidationError(
                    "Transmit frequency %s is outside the UV-K60 Plus "
                    "ranges (50-76 and 108-530 MHz)"
                    % chirp_common.format_freq(tx_frequency)
                ))
            elif tx_frequency % 10:
                messages.append(chirp_common.ValidationError(
                    "UV-K60 Plus frequencies are stored in 10 Hz steps"
                ))
        return messages

    def set_memory(self, memory):
        number = memory.number
        start = self._record_offset(number)
        name_start = NAME_START + (number - 1) * NAME_LENGTH

        if memory.empty:
            # MH-580 deletes a channel by filling its record with 0xFF and
            # clearing its in-use and scan bits (FUN_00415710).
            self._mmap[start] = b"\xff" * CHANNEL_SIZE
            self._set_bit(IN_USE_MAP, number, False)
            self._set_bit(SCAN_MAP, number, False)
            return

        record = bytearray(self._mmap[start:start + CHANNEL_SIZE])
        if (
            not self._channel_mapped(number)
            or _decode_bcd_frequency(bytes(record[0:4])) is None
        ):
            record = bytearray(b"\xff" * 12 + NEW_CHANNEL_OPTIONS)
            self._mmap[name_start] = b"\xff" * NAME_LENGTH

        record[0:4] = _encode_bcd_frequency(memory.freq)
        if memory.duplex == "off":
            # Only reachable when the radio already held a receive-only
            # record (see validate_memory); keep it as the radio stored it.
            record[4:8] = b"\xff" * 4
        else:
            if memory.duplex == "split":
                tx_frequency = memory.offset
            elif memory.duplex == "+":
                tx_frequency = memory.freq + memory.offset
            elif memory.duplex == "-":
                tx_frequency = memory.freq - memory.offset
            else:
                tx_frequency = memory.freq
            record[4:8] = _encode_bcd_frequency(tx_frequency)

        tx_tone, rx_tone = chirp_common.split_tone_encode(memory)
        record[8:10] = _encode_tone(*rx_tone)
        record[10:12] = _encode_tone(*tx_tone)

        options = record[14] & ~(POWER_MASK | NARROW) & 0xFF
        if memory.mode == "NFM":
            options |= NARROW
        # These levels carry only MH-580's labels (0 dBm), so PowerLevel
        # equality and truth tests are meaningless: match by name. No power
        # chosen keeps High, MH-580's default.
        power_name = (
            str(memory.power) if memory.power is not None else "High"
        )
        options |= {"High": POWER_HIGH, "Mid": POWER_MID}.get(power_name, 0)
        record[14] = options

        for setting in memory.extra or []:
            name = setting.get_name()
            if name == "busy_lock":
                if bool(setting.value):
                    record[13] |= BUSY_LOCK
                else:
                    record[13] &= ~BUSY_LOCK & 0xFF
            elif name == "ptt_id":
                index = PTT_ID_OPTIONS.index(str(setting.value))
                record[13] = (
                    (record[13] & ~PTT_ID_MASK & 0xFF)
                    | (index << PTT_ID_SHIFT)
                )

        self._mmap[start] = bytes(record)

        # Keep the stored bytes when the name is unchanged: MH-580 leaves
        # 0xFF in a new channel's name, which reads back as blank.
        name = memory.name.rstrip()[:NAME_LENGTH]
        if name != self._read_name(number):
            self._mmap[name_start] = name.encode("ascii", "replace").ljust(
                NAME_LENGTH, b"\x00"
            )

        self._set_bit(IN_USE_MAP, number, True)
        self._set_bit(SCAN_MAP, number, memory.skip != "S")
