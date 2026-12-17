# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental drivers for the Retevis RT97L repeater family.

The transport and the channel encoding come from static analysis of the two
official Retevis programmers (see docs/RT97L_PROTOCOL.md):

* RT97L-Programming-Software-GMRS (RT97L.exe 2025-04-21) for the RT97L GMRS
* RT97L-Programming-Software-Custom (RT97L.exe 2025-06-13) for the RT97L

Both programmers use the same serial protocol and the same 16-byte channel
record. They differ in where the per-channel scan-add bits and the global
settings sit inside the 256-byte image.
"""

import struct
import time

from chirp import chirp_common, directory, errors, memmap


MEM_SIZE = 0x100
CHANNEL_COUNT = 16
CHANNEL_SIZE = 0x10
READ_BLOCK_SIZE = 0x20
WRITE_BLOCK_SIZE = 0x10
ACK = b"\x06"
STX = b"\x02"
END = b"E"
# RT97L.exe 0x4557e8 (GMRS) / 0x4558a8 (Custom): sent first to open
# programming mode, before the radio says anything.
PROGRAM_MAGIC = b"PHOGR\x92\x25"
DEVICE_ID_PREFIX = b"P3"
# Channel-record password bytes (ASCII). The OEM programmer checks them on
# the PC side only; NewChirp never changes them.
PASSWORD_OFFSETS = (0x0D, 0x0E, 0x0F, 0x1D, 0x1E, 0x1F)

FLAG_HIGH_POWER = 0x20
FLAG_WIDE = 0x10
NEW_CHANNEL_FLAGS = 0x38  # OEM default for a newly entered channel

POWER_LEVELS = [
    chirp_common.PowerLevel("High", watts=22),
    chirp_common.PowerLevel("Low", watts=5),
]


def _bcd_byte(value):
    high, low = value >> 4, value & 0x0F
    if high > 9 or low > 9:
        return None
    return high * 10 + low


def decode_frequency(raw, low_mhz, high_mhz):
    """Decode a little-endian BCD frequency in 10 Hz units.

    RT97L.exe FUN_0040a550: f = (b0 + (b1 + (b2 + b3*100)*100)*100) * 1e-5 MHz.
    The programmer treats a value outside its band as an empty field.
    """
    if len(raw) != 4 or raw in (b"\x00" * 4, b"\xff" * 4):
        return None
    value = 0
    for byte in reversed(raw):
        digits = _bcd_byte(byte)
        if digits is None:
            return None
        value = value * 100 + digits
    frequency = value * 10
    if not low_mhz * 1_000_000 <= frequency <= high_mhz * 1_000_000:
        return None
    return frequency


def encode_frequency(frequency):
    """Encode Hz as four little-endian BCD bytes in 10 Hz units."""
    value = int(frequency) // 10
    raw = bytearray()
    for _ in range(4):
        pair = value % 100
        raw.append((pair // 10) << 4 | pair % 10)
        value //= 100
    return bytes(raw)


def decode_tone(raw):
    """Decode a two-byte tone word (low byte first).

    RT97L.exe FUN_00408810/FUN_00408690:
    * high byte 0xFF: off
    * high byte below 0x0B: CTCSS, word = tone * 10
    * high byte 0x28 or above: DCS, 9-bit octal code in low byte plus bit 0
      of the high byte; bit 7 of the high byte marks an inverted code
    """
    low, high = raw[0], raw[1]
    if high == 0xFF:
        return "", None, None
    if high < 0x0B:
        tone = ((high << 8) | low) / 10.0
        if tone in chirp_common.TONES:
            return "Tone", tone, None
        return "", None, None
    if high >= 0x28:
        value = ((high & 0x01) << 8) | low
        code = int("%o" % value)
        if code in chirp_common.DTCS_CODES:
            return "DTCS", code, "R" if high & 0x80 else "N"
    return "", None, None


def encode_tone(mode, value, polarity):
    if mode == "Tone":
        word = int(round(value * 10))
        return bytes((word & 0xFF, word >> 8))
    if mode == "DTCS":
        code = int(str(value), 8)
        high = 0x28 | (code >> 8)
        if polarity == "R":
            high |= 0x80
        return bytes((code & 0xFF, high))
    return b"\xff\xff"


class _RT97LBase(chirp_common.CloneModeRadio,
                 chirp_common.ExperimentalRadio):
    """Shared RT97L transport and channel codec (not registered)."""

    VENDOR = "Retevis"
    BAUD_RATE = 9600
    WANTS_DTR = True
    WANTS_RTS = True
    # The OEM programmer resends the magic up to five times, about one
    # second apart, then gives up (RT97L.exe OnTimer 0x409aa0).
    MAGIC_ATTEMPTS = 6
    MAGIC_ACK_TIMEOUT = 1.0
    RESPONSE_TIMEOUT = 2.0
    _memsize = MEM_SIZE

    # Per variant: where the 16 scan-add bits live and the decoded band.
    SCAN_BITS_OFFSET = None
    BAND_MHZ = (400, 520)
    DISPLAY_NAME = "RT97L"

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_settings = False
        rf.has_name = False
        rf.has_bank = False
        rf.has_tuning_step = False
        rf.has_nostep_tuning = True
        rf.has_rx_dtcs = True
        rf.has_ctone = True
        rf.has_cross = True
        rf.can_odd_split = True
        rf.valid_modes = ["FM", "NFM"]
        rf.valid_duplexes = ["", "+", "-", "split", "off"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = [
            "Tone->Tone", "DTCS->", "->DTCS", "Tone->DTCS", "DTCS->Tone",
            "->Tone", "DTCS->DTCS", "Tone->",
        ]
        rf.valid_tones = list(chirp_common.TONES)
        rf.valid_dtcs_codes = list(chirp_common.DTCS_CODES)
        rf.valid_dtcs_pols = ["NN", "NR", "RN", "RR"]
        rf.valid_power_levels = list(POWER_LEVELS)
        rf.valid_skips = ["", "S"]
        low, high = self.BAND_MHZ
        rf.valid_bands = [(low * 1_000_000, high * 1_000_000)]
        rf.memory_bounds = (1, CHANNEL_COUNT)
        return rf

    # ------------------------------------------------------------------
    # Serial helpers

    def _purge(self):
        # The OEM serial wrapper calls PurgeComm before every write.
        reset = getattr(self.pipe, "reset_input_buffer", None)
        if reset is not None:
            try:
                reset()
            except Exception:
                pass

    def _send(self, data):
        self._purge()
        self.pipe.write(data)

    def _read_exact(self, size, timeout=None):
        timeout = self.RESPONSE_TIMEOUT if timeout is None else timeout
        data = bytearray()
        deadline = time.monotonic() + timeout
        self.pipe.timeout = 0.25
        while len(data) < size:
            chunk = self.pipe.read(size - len(data))
            if chunk:
                data.extend(chunk)
            elif time.monotonic() >= deadline:
                break
        if len(data) != size:
            raise errors.RadioNoResponse(
                "Expected %i bytes from the %s, received %i"
                % (size, self.DISPLAY_NAME, len(data))
            )
        return bytes(data)

    def _wait_for_ack(self, timeout):
        """Discard non-ACK bytes until ACK arrives or the timeout expires."""
        deadline = time.monotonic() + timeout
        unexpected = bytearray()
        while time.monotonic() < deadline:
            self.pipe.timeout = min(0.25, max(0.01, deadline - time.monotonic()))
            chunk = self.pipe.read(1)
            if chunk == ACK:
                return True, bytes(unexpected)
            if chunk:
                unexpected.extend(chunk)
                del unexpected[:-16]
        return False, bytes(unexpected)

    def _expect_ack(self, what):
        acknowledged, unexpected = self._wait_for_ack(self.RESPONSE_TIMEOUT)
        if not acknowledged:
            detail = (" (received %s)" % unexpected.hex(" ")) if unexpected else ""
            raise errors.RadioError(
                "The %s did not acknowledge %s%s."
                % (self.DISPLAY_NAME, what, detail)
            )

    def _enter_programming_mode(self):
        unexpected = b""
        for _attempt in range(self.MAGIC_ATTEMPTS):
            self._send(PROGRAM_MAGIC)
            acknowledged, unexpected = self._wait_for_ack(
                self.MAGIC_ACK_TIMEOUT)
            if acknowledged:
                break
        else:
            received = ("no data" if not unexpected
                        else "unexpected bytes %s" % unexpected.hex(" "))
            raise errors.RadioNoResponse(
                "The %s did not answer the programming request (%s). Check "
                "that the repeater is powered on, the programming cable is in "
                "the DB9 data port, the correct port is selected, and no other "
                "radio software is open." % (self.DISPLAY_NAME, received)
            )

        self._send(STX)
        identity = self._read_exact(8)
        if identity[:2] != DEVICE_ID_PREFIX or identity[7:] != b"\xff":
            raise errors.RadioError(
                "%s identification failed: %s"
                % (self.DISPLAY_NAME, identity.hex(" "))
            )
        self._identity = identity
        self._send(ACK)
        self._expect_ack("the identification")

    def _read_block(self, address, acknowledge):
        self._send(struct.pack(">cHB", b"R", address, READ_BLOCK_SIZE))
        reply = self._read_exact(4 + READ_BLOCK_SIZE)
        if reply[:4] != struct.pack(">cHB", b"W", address, READ_BLOCK_SIZE):
            raise errors.RadioError(
                "%s returned an invalid block header at 0x%04x: %s"
                % (self.DISPLAY_NAME, address, reply[:4].hex(" "))
            )
        if acknowledge:
            self._send(ACK)
            self._expect_ack("block 0x%04x" % address)
        return reply[4:]

    def _status(self, current, maximum, message):
        status = chirp_common.Status()
        status.cur = current
        status.max = maximum
        status.msg = message
        self.status_fn(status)

    def _end_session(self):
        try:
            self._send(END)
        except Exception:
            pass

    def sync_in(self):
        session_started = False
        try:
            self._enter_programming_mode()
            session_started = True
            data = bytearray()
            blocks = MEM_SIZE // READ_BLOCK_SIZE
            for index in range(blocks):
                self._status(index + 1, blocks,
                             "Reading %s configuration" % self.DISPLAY_NAME)
                # RT97L.exe FUN_0040bd40: the first block is followed
                # directly by the next request; every later block is ACKed.
                data += self._read_block(index * READ_BLOCK_SIZE,
                                         acknowledge=index > 0)
            self._mmap = memmap.MemoryMapBytes(bytes(data))
            self.process_mmap()
        except errors.RadioError:
            raise
        except Exception as exc:
            raise errors.RadioError(
                "Failed to communicate with the %s: %s"
                % (self.DISPLAY_NAME, exc)
            ) from exc
        finally:
            if session_started:
                self._end_session()

    def process_mmap(self):
        return

    # ------------------------------------------------------------------
    # Channel codec

    def get_raw_memory(self, number):
        offset = (number - 1) * CHANNEL_SIZE
        return repr(self._mmap.get(offset, CHANNEL_SIZE))

    def _record(self, number):
        if not 1 <= number <= CHANNEL_COUNT:
            raise errors.InvalidMemoryLocation(
                "Channel number must be between 1 and %i" % CHANNEL_COUNT
            )
        offset = (number - 1) * CHANNEL_SIZE
        return offset, bytearray(self._mmap.get(offset, CHANNEL_SIZE))

    def _scan_bit(self, number):
        index = number - 1
        return self.SCAN_BITS_OFFSET + index // 8, 1 << (index % 8)

    def get_memory(self, number):
        _offset, raw = self._record(number)
        mem = chirp_common.Memory()
        mem.number = number
        low, high = self.BAND_MHZ

        receive = decode_frequency(bytes(raw[0:4]), low, high)
        if receive is None:
            mem.empty = True
            return mem
        mem.freq = receive
        transmit = decode_frequency(bytes(raw[4:8]), low, high)
        if transmit is None:
            mem.duplex = "off"
            mem.offset = 0
        elif transmit == receive:
            mem.duplex = ""
            mem.offset = 0
        elif abs(transmit - receive) <= 10_000_000:
            mem.duplex = "+" if transmit > receive else "-"
            mem.offset = abs(transmit - receive)
        else:
            mem.duplex = "split"
            mem.offset = transmit

        # Bytes 8-9 are "CT/DCS Dec" (receive), bytes 10-11 "CT/DCS Enc".
        chirp_common.split_tone_decode(
            mem,
            decode_tone(bytes(raw[10:12])),
            decode_tone(bytes(raw[8:10])),
        )
        flags = raw[12]
        mem.power = POWER_LEVELS[0 if flags & FLAG_HIGH_POWER else 1]
        mem.mode = "FM" if flags & FLAG_WIDE else "NFM"
        scan_offset, mask = self._scan_bit(number)
        mem.skip = "" if self._mmap.get(scan_offset, 1)[0] & mask else "S"
        return mem


@directory.register
class RT97LRadio(_RT97LBase):
    """Retevis RT97L (Custom programmer layout), read-only."""

    MODEL = "RT97L"
    # Read-only until a physical read and write/read-back are validated;
    # the app explains this before a write starts (see chirp_bridge).
    NEWCHIRP_WRITE_DISABLED = True
    # RT97L-CUSTOM RT97L.exe: scan-add bits at 0x3E-0x3F, band selector at
    # 0x3D (136-174, 136-520, 400-480, 400-520 or 350-390 MHz).
    SCAN_BITS_OFFSET = 0x3E
    BAND_MHZ = (136, 520)
    DISPLAY_NAME = "RT97L"

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "The Retevis RT97L driver is experimental and read-only. Its "
            "protocol comes from the official Retevis RT97L Custom "
            "programmer and has not been confirmed on a physical repeater. "
            "For the GMRS model, choose RT97L GMRS instead."
        )
        prompts.info = (
            "Connect the RT97L using its stock USB programming cable, power "
            "the repeater, and start the download. The interface uses 9600 "
            "baud, 8 data bits, no parity, and one stop bit."
        )
        prompts.pre_download = (
            "1. Connect the stock programming cable to the DB9 data port and "
            "power on the RT97L.\n"
            "2. Close the Retevis programmer so it releases the serial port.\n"
            "3. Start the download and leave the repeater powered on.\n\n"
            "This driver is read-only. Please save the downloaded image and "
            "report channel, tone, power, or bandwidth differences to help "
            "validate the layout."
        )
        return prompts

    def get_features(self):
        rf = super().get_features()
        rf.valid_bands = [(136_000_000, 174_000_000),
                          (350_000_000, 520_000_000)]
        return rf

    def sync_out(self):
        raise errors.RadioError(
            "The experimental RT97L driver is read-only; uploads are disabled "
            "until a download from a physical repeater has been confirmed."
        )

    def set_memory(self, memory):
        raise errors.RadioError(
            "The experimental RT97L driver is read-only; channel writes are "
            "not enabled."
        )


@directory.register
class RT97LGMRSRadio(_RT97LBase):
    """Retevis RT97L GMRS repeater (GMRS programmer layout)."""

    MODEL = "RT97L GMRS"
    # RT97L-GMRS RT97L.exe: scan-add bits at 0x4E-0x4F, band selector at 0x4D,
    # channel entry limited to 400-520 MHz.
    SCAN_BITS_OFFSET = 0x4E
    BAND_MHZ = (400, 520)
    DISPLAY_NAME = "RT97L GMRS"

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "The Retevis RT97L GMRS driver is experimental. Its protocol "
            "comes from the official Retevis RT97L GMRS programmer and has "
            "not yet been confirmed on a physical repeater. Download first "
            "and keep that image as a backup before writing."
        )
        prompts.info = (
            "Connect the RT97L GMRS using its stock USB programming cable in "
            "the DB9 data port and power the repeater. The interface uses "
            "9600 baud, 8 data bits, no parity, and one stop bit. NewChirp "
            "edits the 16 channels; repeater menu settings and the "
            "programming password are kept as they are."
        )
        prompts.pre_download = (
            "1. Connect the stock programming cable to the DB9 data port and "
            "power on the repeater.\n"
            "2. Close the Retevis programmer so it releases the serial port.\n"
            "3. Start the download and leave the repeater powered on."
        )
        prompts.pre_upload = (
            "1. Upload only an image downloaded from this repeater.\n"
            "2. Close the Retevis programmer so it releases the serial port.\n"
            "3. Leave the repeater powered on until the upload finishes.\n\n"
            "If the upload stops part way, download again before retrying, "
            "or reprogram with the Retevis RT97L GMRS software."
        )
        return prompts

    def set_memory(self, mem):
        offset, raw = self._record(mem.number)
        scan_offset, mask = self._scan_bit(mem.number)
        scan = bytearray(self._mmap.get(scan_offset, 1))

        if mem.empty:
            # RT97L.exe FUN_0040b890 (delete): frequencies and tones become
            # 0xFF and the scan bit is cleared; bytes 12-15 are kept.
            raw[0:12] = b"\xff" * 12
            scan[0] &= ~mask
        else:
            was_empty = decode_frequency(bytes(raw[0:4]),
                                         *self.BAND_MHZ) is None
            raw[0:4] = encode_frequency(mem.freq)
            if mem.duplex == "off":
                # The programmer stores a blank transmit frequency as zero.
                raw[4:8] = b"\x00" * 4
            elif mem.duplex == "split":
                raw[4:8] = encode_frequency(mem.offset)
            elif mem.duplex == "+":
                raw[4:8] = encode_frequency(mem.freq + mem.offset)
            elif mem.duplex == "-":
                raw[4:8] = encode_frequency(mem.freq - mem.offset)
            else:
                raw[4:8] = encode_frequency(mem.freq)

            tx_tone, rx_tone = chirp_common.split_tone_encode(mem)
            raw[8:10] = encode_tone(*rx_tone)
            raw[10:12] = encode_tone(*tx_tone)

            flags = raw[12]
            if was_empty and flags == 0xFF:
                flags = NEW_CHANNEL_FLAGS
            # Only the power and bandwidth bits belong to the channel; the
            # low bits of channel 13's byte hold a repeater setting.
            flags &= ~(FLAG_HIGH_POWER | FLAG_WIDE) & 0xFF
            if mem.power is None or str(mem.power) == "High":
                flags |= FLAG_HIGH_POWER
            if mem.mode == "FM":
                flags |= FLAG_WIDE
            raw[12] = flags
            if mem.skip == "S":
                scan[0] &= ~mask
            else:
                scan[0] |= mask

        self._mmap.set(offset, bytes(raw))
        self._mmap.set(scan_offset, bytes(scan))

    def validate_memory(self, mem):
        messages = super().validate_memory(mem)
        if mem.duplex == "split":
            low, high = self.BAND_MHZ
            if not low * 1_000_000 <= mem.offset <= high * 1_000_000:
                messages.append(chirp_common.ValidationError(
                    "Transmit frequency must be between %i and %i MHz"
                    % (low, high)))
        return messages

    def _upload_image(self, radio_block0):
        data = bytearray(self._mmap.get(0, MEM_SIZE))
        # Never change the repeater's password: keep the bytes the radio
        # reported in its first block, whatever the image holds.
        for offset in PASSWORD_OFFSETS:
            data[offset] = radio_block0[offset]
        return bytes(data)

    def sync_out(self):
        session_started = False
        writing = False
        address = 0
        try:
            self._enter_programming_mode()
            session_started = True
            # RT97L.exe write path (state 0x20): read block 0 for the
            # password check, without an ACK, then write 16-byte records.
            self._status(0, MEM_SIZE // WRITE_BLOCK_SIZE,
                         "Checking %s" % self.DISPLAY_NAME)
            block0 = self._read_block(0, acknowledge=False)
            data = self._upload_image(block0)
            self._mmap.set(0, data)
            records = MEM_SIZE // WRITE_BLOCK_SIZE
            for index in range(records):
                address = index * WRITE_BLOCK_SIZE
                self._status(index + 1, records,
                             "Writing %s configuration" % self.DISPLAY_NAME)
                frame = struct.pack(">cHB", b"W", address, WRITE_BLOCK_SIZE)
                writing = True
                self._send(frame + data[address:address + WRITE_BLOCK_SIZE])
                # One attempt per record, as in the OEM programmer.
                self._expect_ack("the write at 0x%04x" % address)
        except errors.RadioError as exc:
            if writing:
                raise errors.RadioError(
                    "%s The upload stopped at 0x%04x; the repeater may hold a "
                    "partial configuration. Download again before retrying."
                    % (exc, address)
                ) from exc
            raise
        except Exception as exc:
            raise errors.RadioError(
                "Failed to communicate with the %s: %s"
                % (self.DISPLAY_NAME, exc)
            ) from exc
        finally:
            if session_started:
                self._end_session()
