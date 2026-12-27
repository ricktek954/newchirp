# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

"""Wouxun KG-905G (original model, not the Plus) experimental clone driver.

Recovered from the official KG-905G Programming Software V3.0.4. This radio
shares nothing with the KG-905G Plus: it uses 9600 baud, a challenge/response
handshake and 16-byte blocks under a rolling XOR key. See
docs/KG905G_ORIGINAL_PROTOCOL.md.
"""

import random
import time

from chirp import chirp_common
from chirp import directory
from chirp import errors
from chirp import memmap


BLOCK_SIZE = 0x10
READ_END = 0x17F0  # the CPS requests 383 blocks, 0x0000-0x17EF
MEM_SIZE = 0x1800

# The radio's memory holds no model name. NewChirp keeps its own marker and
# the band limits the radio reported in the 16 bytes past the last block the
# CPS reads. They are never sent to a radio.
MARKER = b"NCKG905G"
MARKER_BASE = READ_END
LIMITS_BASE = MARKER_BASE + len(MARKER)
LIMITS_LEN = 8

MODEL_BYTE = 0x1E
ACK = 0x06
HELLO_READ = b"\x02RWITF\xff\xff"
HELLO_WRITE = b"\x02WRITF\xff\xff"
HELLO_TRIES = 9

CHANNEL_COUNT = 256
CHANNEL_BASE = 0x0100
RECORD_SIZE = 16
NAME_BASE = 0x1100
NAME_LEN = 6
VALID_BASE = 0x1700
SCAN_BASE = 0x1720
FLAG_BYTES = CHANNEL_COUNT // 8

# Channel records, names, and the present/scan bitmaps. Radio settings at
# 0x0000-0x00FF are never written.
WRITE_RANGES = (
    (CHANNEL_BASE, CHANNEL_BASE + CHANNEL_COUNT * RECORD_SIZE),
    (NAME_BASE, NAME_BASE + CHANNEL_COUNT * NAME_LEN),
    (VALID_BASE, SCAN_BASE + FLAG_BYTES),
)

CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-=+*_ "
BLANK_NAME = b"\xff" * NAME_LEN

POWER_LOW = chirp_common.PowerLevel("Low", watts=0.5)
POWER_HIGH = chirp_common.PowerLevel("High", watts=5.0)
POWER_LEVELS = [POWER_LOW, POWER_HIGH]

# The CPS tables: 50 CTCSS tones, then the same 105 DCS codes twice.
CTCSS = tuple(chirp_common.TONES)
DCS = tuple(sorted(set(chirp_common.DTCS_CODES) | {645}))

RX_BAND = (400_000_000, 480_000_000)
REPEATER_OFFSET = 5_000_000
GMRS_462 = tuple(range(462_550_000, 462_725_001, 12_500))
GMRS_467 = tuple(range(467_550_000, 467_725_001, 12_500))
GMRS_TX = GMRS_462 + GMRS_467
# FCC 95.1767: channels 8-14 are half a watt and narrow.
INTERSTITIAL_467 = GMRS_467[1::2]


def challenge_reply(challenge):
    """The two proof bytes the radio must return for our 16-byte challenge."""
    b = challenge
    first = (b[4] + b[6] + b[8] + b[9] + b[11] + b[14]) & 0xFF
    first = ((first ^ b[15]) + b[3] + b[5]) & 0xFF
    first ^= b[7]
    second = (b[3] + b[5] + b[7] + b[8] + b[10] + b[13]) & 0xFF
    second = ((second ^ b[14]) + b[2] + b[4]) & 0xFF
    second ^= b[6]
    return first, second


class RollingKey:
    """XOR key that advances by every enciphered byte, in both directions."""

    def __init__(self, challenge):
        self.key = challenge[1] ^ challenge[3]

    def encrypt(self, plain):
        out = bytearray()
        for byte in plain:
            cipher = byte ^ self.key
            self.key = (self.key + cipher) & 0xFF
            out.append(cipher)
        return bytes(out)

    def decrypt(self, data):
        out = bytearray()
        for cipher in data:
            out.append(cipher ^ self.key)
            self.key = (self.key + cipher) & 0xFF
        return bytes(out)


def _bcd(value):
    high, low = value >> 4, value & 0x0F
    if high > 9 or low > 9:
        raise ValueError("%02X is not BCD" % value)
    return high * 10 + low


def _unpack_freq(raw):
    """Four little-endian BCD bytes in units of 10 Hz."""
    return sum(_bcd(byte) * 100 ** i for i, byte in enumerate(raw)) * 10


def _pack_freq(freq):
    units = int(freq) // 10
    out = bytearray()
    for _ in range(4):
        units, pair = divmod(units, 100)
        out.append((pair // 10) << 4 | pair % 10)
    return bytes(out)


def decode_limits(raw):
    """RX and TX (low, exclusive high) in Hz, by the CPS's own arithmetic."""
    values = [_bcd(raw[i]) * 100 + _bcd(raw[i + 1]) for i in range(0, 8, 2)]
    ranges = []
    for low, high in (values[:2], values[2:]):
        high += 10
        if not 0 < low < high:
            raise ValueError("band limits are out of order")
        ranges.append((low * 100_000, high * 100_000))
    return tuple(ranges)


def _decode_tone(raw):
    """Return (mode, value, polarity) from a two-byte tone field."""
    kind, value = raw
    if kind == 1 and 1 <= value <= len(CTCSS):
        return "Tone", CTCSS[value - 1], None
    if kind in (2, 3) and 1 <= value <= len(DCS):
        return "DTCS", DCS[value - 1], "N" if kind == 2 else "R"
    if 0x10 <= kind < 0x80:  # tone typed by hand, in tenths of a hertz
        return "Tone", ((kind & 0x0F) << 8 | value) / 10.0, None
    if 0x80 <= kind < 0xFF:  # DCS code typed by hand
        code = (kind & 0x0F) * 100 + (value >> 4) * 10 + (value & 0x0F)
        if code in chirp_common.ALL_DTCS_CODES:
            return "DTCS", code, "N" if kind < 0xC0 else "R"
    return "", None, None


def _encode_tone(spec):
    mode, value, polarity = spec
    if not mode:
        return b"\x00\x00"
    if mode == "Tone":
        if value in CTCSS:
            return bytes((1, CTCSS.index(value) + 1))
        tenths = int(round(float(value) * 10))
        if not 600 <= tenths <= 2600:
            raise errors.InvalidValueError("That CTCSS tone is out of range")
        return bytes((0x10 + (tenths >> 8), tenths & 0xFF))
    if value not in DCS:
        raise errors.InvalidValueError("DCS code %s is not supported" % value)
    return bytes((3 if polarity == "R" else 2, DCS.index(value) + 1))


def _tx_hz(mem):
    """The transmit frequency, or None when transmit is off."""
    freq = int(mem.freq)
    if mem.duplex == "off":
        return None
    if mem.duplex in ("", None):
        tx = freq
    elif mem.duplex in ("+", "-"):
        tx = freq + (1 if mem.duplex == "+" else -1) * int(mem.offset)
    elif mem.duplex == "split":
        tx = int(mem.offset)
    else:
        raise errors.InvalidValueError(
            "Duplex %s is not supported" % mem.duplex
        )
    if tx not in GMRS_TX:
        raise errors.InvalidValueError(
            "The KG-905G can only transmit on GMRS channels. Set duplex to "
            "off to receive on %s MHz" % chirp_common.format_freq(freq)
        )
    return tx


def _bit(raw, base, index):
    return raw[base + index // 8] >> (index % 8) & 1


def _set_bit(raw, base, index, on):
    mask = 1 << (index % 8)
    if on:
        raw[base + index // 8] |= mask
    else:
        raw[base + index // 8] &= ~mask & 0xFF


@directory.register
class KG905GRadio(
    chirp_common.CloneModeRadio,
    chirp_common.ExperimentalRadio,
):
    """Wouxun KG-905G."""

    VENDOR = "Wouxun"
    MODEL = "KG-905G"
    BAUD_RATE = 9600
    NEEDS_COMPAT_SERIAL = False
    WANTS_DTR = True
    WANTS_RTS = True
    _memsize = MEM_SIZE

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "The KG-905G driver is experimental. It was built from the "
            "official Wouxun Programming Software V3.0.4 and has not been "
            "tested on a radio yet. Read the radio and save an unedited "
            "backup before writing."
        )
        prompts.info = (
            "This is for the original KG-905G. If your radio says KG-905G "
            "Plus, choose that model instead. Channels 1-16 are group 1, "
            "17-32 are group 2, and so on up to group 16. Radio-wide "
            "settings are preserved and never written."
        )
        prompts.pre_download = (
            "1. Turn the radio off and plug in the Wouxun programming "
            "cable.\n"
            "2. Turn the radio on, with the volume up about halfway.\n"
            "3. Close the Wouxun program so it releases the port.\n"
            "4. Click OK to read the radio."
        )
        prompts.pre_upload = (
            "NewChirp reads the radio again first, then writes only the "
            "channel data that changed. Keep the cable connected and the "
            "radio on until it finishes."
        )
        return prompts

    @classmethod
    def match_model(cls, filedata, filename):
        return len(filedata) == MEM_SIZE and (
            filedata[MARKER_BASE:LIMITS_BASE] == MARKER
        )

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_bank = False
        rf.has_settings = False
        rf.has_name = True
        rf.has_tuning_step = False
        rf.has_nostep_tuning = True
        rf.has_rx_dtcs = True
        rf.has_ctone = True
        rf.has_cross = True
        rf.can_odd_split = True
        rf.memory_bounds = (1, CHANNEL_COUNT)
        rf.valid_bands = [RX_BAND]
        rf.valid_modes = ["FM", "NFM"]
        rf.valid_power_levels = list(POWER_LEVELS)
        rf.valid_tuning_steps = [2.5, 5.0, 6.25, 10.0, 12.5, 25.0, 50.0, 100.0]
        rf.valid_duplexes = ["", "+", "-", "split", "off"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = [
            "Tone->Tone", "Tone->DTCS", "DTCS->Tone", "DTCS->DTCS",
            "->Tone", "->DTCS", "DTCS->",
        ]
        rf.valid_skips = ["", "S"]
        rf.valid_dtcs_codes = list(DCS)
        rf.valid_dtcs_pols = ["NN", "NR", "RN", "RR"]
        rf.valid_characters = CHARSET
        rf.valid_name_length = NAME_LEN
        return rf

    # -- image -----------------------------------------------------------

    def process_mmap(self):
        self._validated_image()

    def _packed(self):
        if self._mmap is None:
            raise errors.RadioError("Download from the radio before editing")
        return self._mmap.get_packed()

    def _validated_image(self):
        image = self._packed()
        if len(image) != MEM_SIZE:
            raise errors.InvalidDataError(
                "KG-905G image is %i bytes; expected %i"
                % (len(image), MEM_SIZE)
            )
        if image[MARKER_BASE:LIMITS_BASE] != MARKER:
            raise errors.InvalidDataError("This is not a KG-905G image")
        return image

    def _index(self, number):
        if not 1 <= int(number) <= CHANNEL_COUNT:
            raise errors.InvalidValueError(
                "Memory %s is outside 1-%i" % (number, CHANNEL_COUNT)
            )
        return int(number) - 1

    @staticmethod
    def _record(raw, index):
        offset = CHANNEL_BASE + index * RECORD_SIZE
        return bytes(raw[offset:offset + RECORD_SIZE])

    @classmethod
    def _is_present(cls, raw, index):
        # The CPS needs both: the channel's bit, and a BCD byte below 0x9A.
        return bool(_bit(raw, VALID_BASE, index)) and (
            cls._record(raw, index)[3] <= 0x99
        )

    def get_raw_memory(self, number):
        return repr(self._record(self._packed(), self._index(number)))

    def get_memory(self, number):
        index = self._index(number)
        raw = self._packed()
        mem = chirp_common.Memory()
        mem.number = number
        if not self._is_present(raw, index):
            mem.empty = True
            return mem
        record = self._record(raw, index)
        try:
            mem.freq = _unpack_freq(record[0:4])
            tx = _unpack_freq(record[4:8])
        except ValueError as exc:
            raise errors.InvalidDataError(
                "Channel %i holds a damaged frequency" % number
            ) from exc
        if tx == 0:
            mem.duplex = "off"
        elif tx == mem.freq:
            mem.duplex = ""
        elif abs(tx - mem.freq) == REPEATER_OFFSET:
            mem.duplex = "+" if tx > mem.freq else "-"
            mem.offset = REPEATER_OFFSET
        else:
            mem.duplex = "split"
            mem.offset = tx
        chirp_common.split_tone_decode(
            mem, _decode_tone(record[10:12]), _decode_tone(record[8:10])
        )
        mem.power = POWER_HIGH if record[12] & 0x03 else POWER_LOW
        mem.mode = "FM" if record[14] else "NFM"
        mem.skip = "" if _bit(raw, SCAN_BASE, index) else "S"
        mem.name = self._decode_name(raw, index)
        return mem

    @staticmethod
    def _decode_name(raw, index):
        offset = NAME_BASE + index * NAME_LEN
        stored = raw[offset:offset + NAME_LEN]
        if stored[0] >= 0x32:  # the CPS shows these as no name
            return ""
        return "".join(
            CHARSET[byte] if byte < len(CHARSET) else " " for byte in stored
        ).rstrip()

    def _encode_name(self, raw, index, name):
        text = (name or "").rstrip().upper()
        offset = NAME_BASE + index * NAME_LEN
        if self._decode_name(raw, index) == text:
            return bytes(raw[offset:offset + NAME_LEN])
        if len(text) > NAME_LEN:
            raise errors.InvalidValueError(
                "Channel name is limited to %i characters" % NAME_LEN
            )
        if any(char not in CHARSET for char in text):
            raise errors.InvalidValueError(
                "Channel name has a character this radio does not store"
            )
        if not text:
            return BLANK_NAME
        return bytes(CHARSET.index(char) for char in text.ljust(NAME_LEN))

    def set_memory(self, mem):
        index = self._index(mem.number)
        raw = bytearray(self._packed())
        offset = CHANNEL_BASE + index * RECORD_SIZE
        name_offset = NAME_BASE + index * NAME_LEN
        if mem.empty or not mem.freq:
            raw[offset:offset + RECORD_SIZE] = b"\xff" * RECORD_SIZE
            raw[name_offset:name_offset + NAME_LEN] = BLANK_NAME
            _set_bit(raw, VALID_BASE, index, False)
            _set_bit(raw, SCAN_BASE, index, False)
            self._mmap = memmap.MemoryMapBytes(bytes(raw))
            return

        rx = int(mem.freq)
        if not RX_BAND[0] <= rx < RX_BAND[1] or rx % 10:
            raise errors.InvalidValueError(
                "The KG-905G receives 400-480 MHz"
            )
        tx = _tx_hz(mem)
        if mem.mode not in ("FM", "NFM"):
            raise errors.InvalidValueError("Mode must be FM or NFM")
        wide = mem.mode == "FM"
        high = str(mem.power or POWER_HIGH) != str(POWER_LOW)
        if tx in INTERSTITIAL_467:
            wide = high = False
        name = self._encode_name(raw, index, mem.name)
        tones = chirp_common.split_tone_encode(mem)

        present = self._is_present(raw, index)
        # A new channel starts like the CPS's own: QT mute, call ID 1.
        record = bytearray(
            self._record(raw, index) if present
            else bytes(13) + b"\x08" + bytes(2)
        )
        record[0:4] = _pack_freq(rx)
        record[4:8] = _pack_freq(tx or 0)
        for at, spec in ((10, tones[0]), (8, tones[1])):
            # Keep the stored bytes when the tone has not changed, so a tone
            # typed by hand in the CPS is not re-encoded.
            if not present or _decode_tone(record[at:at + 2]) != tuple(spec):
                record[at:at + 2] = _encode_tone(spec)
        if bool(record[12] & 0x03) != high:
            record[12] = record[12] & ~0x03 | (1 if high else 0)
        if bool(record[14]) != wide:
            record[14] = 1 if wide else 0
        scan = mem.skip != "S"
        record[15] = 1 if scan else 0
        raw[offset:offset + RECORD_SIZE] = record
        raw[name_offset:name_offset + NAME_LEN] = name
        _set_bit(raw, VALID_BASE, index, True)
        _set_bit(raw, SCAN_BASE, index, scan)
        self._mmap = memmap.MemoryMapBytes(bytes(raw))

    # -- serial ----------------------------------------------------------

    def sync_in(self):
        try:
            self._mmap = memmap.MemoryMapBytes(
                self._download("Cloning from radio")
            )
        except errors.RadioError:
            raise
        except Exception as exc:
            raise errors.RadioError(
                "Failed to communicate with the KG-905G: %s" % exc
            ) from exc
        self.process_mmap()

    def sync_out(self):
        try:
            self._upload()
        except (errors.RadioError, errors.InvalidDataError):
            raise
        except Exception as exc:
            raise errors.RadioError(
                "Failed to communicate with the KG-905G: %s" % exc
            ) from exc

    def _status(self, message, current, total):
        if not self.status_fn:
            return
        status = chirp_common.Status()
        status.msg = message
        status.cur = current
        status.max = total
        self.status_fn(status)

    def _prepare_port(self):
        self.pipe.baudrate = self.BAUD_RATE
        self.pipe.timeout = 0.05
        try:
            self.pipe.dtr = True
            self.pipe.rts = True
        except Exception:
            pass
        self._flush()
        time.sleep(0.2)

    def _flush(self):
        reset = getattr(self.pipe, "reset_input_buffer", None)
        if reset:
            reset()

    def _receive(self, size, timeout=2.0, settle=False):
        """Read at least size bytes. With settle, also take what follows
        until the line goes quiet, as the CPS does for the handshake."""
        data = bytearray()
        deadline = time.monotonic() + timeout
        while True:
            chunk = self.pipe.read(1 if settle else max(1, size - len(data)))
            if chunk:
                data.extend(chunk)
                if len(data) > 64:
                    raise errors.RadioError("Radio sent an unexpected reply")
            elif len(data) >= size or time.monotonic() > deadline:
                return bytes(data)
            if not settle and len(data) >= size:
                return bytes(data)

    def _open_session(self, hello):
        """Handshake; returns the rolling key and the reported limits."""
        for _attempt in range(HELLO_TRIES):
            self._flush()
            self.pipe.write(hello)
            reply = self._receive(1, timeout=0.5, settle=True)
            if reply and reply[-1] == ACK:
                break
        else:
            raise errors.RadioNoResponse()

        challenge = bytes(
            [0xA5] + [random.randrange(0xFF) for _ in range(15)]
        )
        first, second = challenge_reply(challenge)
        self.pipe.write(challenge)
        reply = self._receive(12, settle=True)
        if len(reply) < 12:
            raise errors.RadioNoResponse()
        if reply[0] != 0x50 or reply[9] != first:
            raise errors.RadioError(
                "The radio did not answer like a KG-905G. Check that you "
                "chose the right model"
            )
        if reply[11] != MODEL_BYTE:
            raise errors.RadioError(
                "This radio reports model %02X, not a KG-905G" % reply[11]
            )
        limits = reply[1:1 + LIMITS_LEN]
        self.pipe.write(bytes((ACK,)))
        reply = self._receive(1, settle=True)
        if not reply:
            raise errors.RadioNoResponse()
        if reply[0] != second:
            raise errors.RadioError("The radio failed the handshake")
        self.pipe.write(bytes((ACK,)))
        self._expect_ack("The radio did not start the session")
        return RollingKey(challenge), limits

    def _expect_ack(self, message):
        reply = self._receive(1)
        if not reply:
            raise errors.RadioNoResponse()
        if reply[0] != ACK:
            raise errors.RadioError(message)

    def _close_session(self):
        try:
            self.pipe.write(b"T")
        except Exception:
            pass

    @staticmethod
    def _header(address):
        return bytes((0, address >> 8, address & 0xFF, BLOCK_SIZE))

    def _read_block(self, key, address):
        # The CPS uses "W" here in both directions.
        self.pipe.write(b"W" + key.encrypt(self._header(address)))
        reply = self._receive(5 + BLOCK_SIZE)
        if not reply:
            raise errors.RadioNoResponse()
        if len(reply) != 5 + BLOCK_SIZE or reply[0] != ord("W"):
            raise errors.RadioError("Bad reply reading %04X" % address)
        plain = key.decrypt(reply[1:])
        if plain[1:4] != self._header(address)[1:]:
            # The key has slipped; every later block would be wrong too.
            raise errors.RadioError("Bad reply reading %04X" % address)
        return plain[4:]

    def _download(self, message):
        self._prepare_port()
        image = bytearray(b"\xff" * MEM_SIZE)
        try:
            key, limits = self._open_session(HELLO_READ)
            for address in range(0, READ_END, BLOCK_SIZE):
                self._status(message, address, READ_END)
                image[address:address + BLOCK_SIZE] = self._read_block(
                    key, address
                )
            self._status(message, READ_END, READ_END)
        finally:
            self._close_session()
        image[MARKER_BASE:LIMITS_BASE] = MARKER
        image[LIMITS_BASE:LIMITS_BASE + LIMITS_LEN] = limits
        return bytes(image)

    @staticmethod
    def _changed_blocks(image, current):
        return [
            address
            for start, end in WRITE_RANGES
            for address in range(start, end, BLOCK_SIZE)
            if image[address:address + BLOCK_SIZE]
            != current[address:address + BLOCK_SIZE]
        ]

    def _check_limits(self, image, blocks, limits):
        """Refuse channels outside the limits this radio reported."""
        try:
            (rx_low, rx_high), (tx_low, tx_high) = decode_limits(limits)
        except ValueError as exc:
            raise errors.RadioError(
                "The radio reported band limits NewChirp does not "
                "understand (%s). Nothing was written" % limits.hex()
            ) from exc
        for address in blocks:
            index = (address - CHANNEL_BASE) // RECORD_SIZE
            if index >= CHANNEL_COUNT or not self._is_present(image, index):
                continue
            record = self._record(image, index)
            rx, tx = _unpack_freq(record[0:4]), _unpack_freq(record[4:8])
            if not rx_low <= rx < rx_high or (
                tx and not tx_low <= tx < tx_high
            ):
                raise errors.RadioError(
                    "Channel %i is outside the range this radio accepts. "
                    "Nothing was written" % (index + 1)
                )

    def _upload(self):
        image = self._validated_image()
        current = self._download("Checking the radio")
        blocks = self._changed_blocks(image, current)
        if not blocks:
            self._status("The radio already matches", 1, 1)
            return
        self._check_limits(
            image, blocks, current[LIMITS_BASE:LIMITS_BASE + LIMITS_LEN]
        )
        time.sleep(1.0)
        self._prepare_port()
        try:
            key, _limits = self._open_session(HELLO_WRITE)
            for done, address in enumerate(blocks):
                self._status("Cloning to radio", done, len(blocks))
                self.pipe.write(b"W" + key.encrypt(
                    self._header(address)
                    + image[address:address + BLOCK_SIZE]
                ))
                # Never resend: the key has already moved on.
                self._expect_ack(
                    "The radio refused the block at %04X" % address
                )
            self._status("Cloning to radio", len(blocks), len(blocks))
        finally:
            self._close_session()
