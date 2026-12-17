# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental driver for the Radtel RT-950 (stock Radtel firmware).

Source: Radtel ``RT-950_EnCPS_Setup_v1.3.0`` (``BT-9000_CPS.exe``,
``KDH.RWDataOperation``), analysed statically. See docs/RT950_PROTOCOL.md.

Reads and writes follow ``ReadRadioData`` / ``WriteRadioData``: the same
blocks in the same order, ``0x52``/``0x57`` for 0x0000-0xC0FF and
``0x54``/``0x58`` for the APRS block, one ``0x06`` ACK per written block,
then ``E``. Blocks NewChirp does not edit are written back byte-for-byte as
they were read. Writes are refused unless the radio reports the CPS model
code ``BT-9000``. After a write, a second session reads the channel area
back and compares it with what was sent.
"""

import logging
import random
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettingValueBoolean,
    RadioSettingValueList,
    RadioSettingValueString,
)


LOG = logging.getLogger(__name__)

CHANNEL_COUNT = 960
CHANNEL_RECORD_SIZE = 0x20
BLOCK_SIZE = 0x80
READ_TIMEOUT = 3.5

ACK = b"\x06"
HANDSHAKE = b"PROGRAMBT9000U"
MODEL_CODE = b"BT-9000"          # RWDataOperation.strModelCode (CPS 1.3.0)
# "RT-950" is the RT-950 Pro's model code (INBOX:309 was a Pro). Reads
# still accept it; writes require MODEL_CODE exactly, as the CPS does.
PRO_MODEL_CODE = b"RT-950"
MODEL_ALIASES = (MODEL_CODE, PRO_MODEL_CODE)
SEND_SYMBOLS = (
    "BHT ", "CO 7", "A ES", " EIY", "M PQ", "XN Y", "RVB ", " HQP",
    "W RC", "MS N", " SAT", "K DH", "ZO R", "C SL", "6RB ", " JCG",
    "PN V", "J PK", "EK L", "I LZ",
)

# Image layout: the 0x52/0x57 address space is mirrored 1:1 and the APRS
# block (read 0x54, written 0x58 at radio address 0x0000) follows it.
APRS_IMAGE_OFFSET = 0xC100
MEM_SIZE = 0xC180
# Images saved before writes were added (no APRS block). They still open
# and decode, but cannot be written back.
LEGACY_MEM_SIZE = 0xC100
CHANNEL_AREA_END = CHANNEL_COUNT * CHANNEL_RECORD_SIZE      # 0x7800

# (read command, write command, radio address, length, image address) in
# the order ReadRadioData and WriteRadioData walk them. The CPS skips the
# gaps between these ranges; they stay 0xFF in the image.
SEGMENTS = (
    (0x52, 0x57, 0x0000, 0x7800, 0x0000),   # 960 channel records
    (0x52, 0x57, 0x8000, 0x0080, 0x8000),   # VFO A/B/C
    (0x52, 0x57, 0x9000, 0x0080, 0x9000),   # function settings parts 1-3
    (0x52, 0x57, 0xA000, 0x0180, 0xA000),   # DTMF
    (0x52, 0x57, 0xB000, 0x0080, 0xB000),   # modulation
    (0x52, 0x57, 0xC000, 0x0100, 0xC000),   # zone names
    (0x54, 0x58, 0x0000, 0x0080, APRS_IMAGE_OFFSET),   # APRS
)

# WriteStep2: a 1000 ms auto-reset timer, three timer expiries tolerated,
# no resend. The radio therefore has about four seconds to ACK a block.
WRITE_ACK_TIMEOUT = 4.0
# Not from the CPS (it never reads straight after a write): time allowed
# for the radio to leave programming mode after ``E`` before the read-back
# session starts. The handshake itself then retries three times.
POST_WRITE_SETTLE = 2.0

POWER_LEVELS = ["High", "Middle", "Low"]
# These are the 105 codes in the CPS DCS table. Reversed codes follow the
# normal codes in the same order.
DCS_CODES = (
    23, 25, 26, 31, 32, 36, 43, 47, 51, 53, 54, 65, 71, 72, 73, 74,
    114, 115, 116, 122, 125, 131, 132, 134, 143, 145, 152, 155, 156,
    162, 165, 172, 174, 205, 212, 223, 225, 226, 243, 244, 245, 246,
    251, 252, 255, 261, 263, 265, 266, 271, 274, 306, 311, 315, 325,
    331, 332, 343, 346, 351, 356, 364, 365, 371, 411, 412, 413, 423,
    431, 432, 445, 446, 452, 454, 455, 462, 464, 465, 466, 503, 506,
    516, 523, 526, 532, 546, 565, 606, 612, 624, 627, 631, 632, 645,
    654, 662, 664, 703, 712, 723, 731, 732, 734, 743, 754,
)

SCRAMBLE_OPTIONS = (
    "Off",
    "Scramble 1",
    "Scramble 2",
    "Scramble 3",
    "Scramble 4",
    "Scramble 5",
    "Scramble 6",
    "Scramble 7",
    "Scramble 8",
)

ENCRYPTION_OPTIONS = (
    "Off",
    "Encryption 1",
    "Encryption 2",
    "Encryption 3",
)

# FormCHInfo column labels.
PTT_ID_OPTIONS = ("OFF", "BOT", "EOT", "BOTH")
SIGNALLING_GROUPS = tuple(str(n) for n in range(1, 16))
FHSS_DIGITS = "0123456789ABCDEF"


def _blocks():
    for read_cmd, write_cmd, source, length, target in SEGMENTS:
        for offset in range(0, length, BLOCK_SIZE):
            yield read_cmd, write_cmd, source + offset, target + offset


def _send_packet_and_symbol(rng=None):
    """Build the OEM's randomized 25-byte SEND authentication packet."""
    rng = rng or random.Random(int(time.time() * 1000))
    packet = bytearray(25)
    packet[0:4] = b"SEND"
    packet[4] = rng.randrange(1, 3) << 4
    rng.randrange(0, 4)
    packet[4] |= rng.randrange(0, 5)
    if packet[4] & 0x20:
        index = (packet[4] - 32) * 2 + 1
    else:
        index = (packet[4] - 16) * 2
    index += 1
    for offset in range(5, 25):
        packet[offset] = rng.randrange(0, 20)
    symbol = SEND_SYMBOLS[packet[4 + index]].encode("ascii")
    return bytes(packet), symbol


def _decode_payload(payload, symbol):
    """Apply the CPS rotating symbol substitution.

    The rule is its own inverse: WriteStep1 applies it to plaintext and
    ReadStep2 applies the same rule to ciphertext, so this both encrypts
    and decrypts.
    """
    decoded = bytearray(payload)
    for index, value in enumerate(decoded):
        key = symbol[index % 4]
        if (
            key != 0x20
            and value not in (0x00, 0xFF, key, key ^ 0xFF)
        ):
            decoded[index] ^= key
    return bytes(decoded)


def _decode_frequency(raw):
    """Decode the CPS little-endian two-digits-per-byte frequency format."""
    transformed = []
    for value in reversed(raw):
        high, low = value >> 4, value & 0x0F
        if high > 9 or low > 9:
            raise errors.InvalidDataError(
                "Invalid packed frequency 0x%02x" % value
            )
        transformed.append(high * 10 + low)

    value = 0
    for part in transformed:
        value = value * 100 + part
    # Channel frequencies are stored in 10 Hz units.
    return value * 10


def _encode_frequency(hz):
    """SetFreq_StrToHex: 10 Hz units, four little-endian BCD pairs."""
    value = int(round(hz / 10))
    out = bytearray(4)
    for index in range(4):
        pair = value % 100
        value //= 100
        out[index] = ((pair // 10) << 4) | (pair % 10)
    if value:
        raise errors.InvalidValueError("Frequency %i Hz is out of range" % hz)
    return bytes(out)


def _decode_tone(raw):
    """Decode a tone word exactly as the RT-950 CPS does.

    BT-9000_CPS (RT-950 CPS v1.3.0) GetQTInfo_HexToStr /
    GetSubaudioType_HexToStr / GetCTCSS_HexToStr / GetCDCSS_HexToStr: a zero
    high byte means DCS, with the low byte a one-based index (1-210, else
    OFF); otherwise CTCSS, OFF when the low byte is 0x00 or 0xFF, else the
    little-endian word in tenths of a hertz. The CPS displays any CTCSS
    value (2026-11-23 report: channel 26 held 0x5750, which the CPS shows as
    "2235.2"); a value CHIRP cannot represent is shown as no tone here. An
    unedited channel keeps its original bytes on write (see set_memory).
    """
    if raw[1] == 0:
        index = raw[0] - 1
        if 0 <= index < len(DCS_CODES) * 2:
            code = DCS_CODES[index % len(DCS_CODES)]
            polarity = "N" if index < len(DCS_CODES) else "R"
            return "DTCS", code, polarity
        return None, None, None

    if raw[0] in (0x00, 0xFF):
        return None, None, None
    tone = int.from_bytes(raw, "little") / 10.0
    if tone not in chirp_common.TONES:
        LOG.warning("RT-950 tone %.1f Hz (raw %s) is outside the standard "
                    "list; shown as no tone", tone, bytes(raw).hex(" "))
        return None, None, None
    return "Tone", tone, None


def _encode_tone(mode, value, polarity):
    """SetSubaudio_StrToHex: CTCSS tone*10 LE; DCS table index + 1."""
    if mode == "Tone":
        word = int(round(float(value) * 10))
        return bytes((word & 0xFF, word >> 8))
    if mode == "DTCS":
        index = DCS_CODES.index(int(value))
        if polarity == "R":
            index += len(DCS_CODES)
        return bytes((index + 1, 0))
    return b"\x00\x00"


def _extra(name, label, value, doc):
    setting = RadioSetting(name, label, value)
    setting.set_doc(doc)
    return setting


def _extra_value(memory, name, default):
    for setting in memory.extra or []:
        if setting.get_name() == name:
            return setting.value
    return default


def _option_index(value, options, default=0):
    text = str(value)
    return options.index(text) if text in options else default


def encode_channel(memory, cps_tx_bit=True):
    """KDH.RWDataOperation.SetCHInfo_Parameter for one 32-byte record.

    ``cps_tx_bit``: the RT-950 CPS 1.3.0 writes byte 15 bit 1 as
    ``(EnableTx % 1 + 1) << 1`` (IL: rem 1, add 1, shl 1), which is always
    set, and ignores the bit on read. The RT-950 Pro CPS 1.3.3 encoder
    leaves it clear.
    """
    record = bytearray(b"\xFF" * 32)
    if memory.empty:
        return bytes(record)

    rx = int(memory.freq)
    duplex = memory.duplex or ""
    if duplex == "off":
        tx = None                       # CPS: empty TX frequency = TX off
    elif duplex == "+":
        tx = rx + int(memory.offset)
    elif duplex == "-":
        tx = rx - int(memory.offset)
    elif duplex == "split":
        tx = int(memory.offset)
    else:
        tx = rx
    record[0:4] = _encode_frequency(rx)
    if tx is not None:
        record[4:8] = _encode_frequency(tx)

    (tx_mode, tx_value, tx_pol), (rx_mode, rx_value, rx_pol) = (
        chirp_common.split_tone_encode(memory)
    )
    record[8:10] = _encode_tone(rx_mode, rx_value, rx_pol)
    record[10:12] = _encode_tone(tx_mode, tx_value, tx_pol)

    signalling = _option_index(
        _extra_value(memory, "signalling_group", "1"), SIGNALLING_GROUPS)
    ptt_id = _option_index(
        _extra_value(memory, "ptt_id", "OFF"), PTT_ID_OPTIONS)
    scramble = _option_index(
        _extra_value(memory, "scramble", "Off"), SCRAMBLE_OPTIONS)
    encryption = _option_index(
        _extra_value(memory, "encryption", "Off"), ENCRYPTION_OPTIONS)
    power = (POWER_LEVELS.index(str(memory.power))
             if memory.power is not None
             and str(memory.power) in POWER_LEVELS
             else 0)
    record[12] = signalling
    record[13] = ptt_id
    record[14] = (scramble << 4) | power
    record[15] = (
        (int(bool(_extra_value(memory, "hopping", False))) << 7)
        | (int(memory.mode in ("NFM", "NAM")) << 6)
        | (encryption << 4)
        | (int(bool(_extra_value(memory, "bcl", False))) << 3)
        | (int(memory.skip != "S") << 2)
        | (0x02 if cps_tx_bit else 0)
        | int(memory.mode in ("AM", "NAM"))
    )

    code = str(_extra_value(memory, "fhss_code", "") or "").upper()
    if code:
        if (len(code) != 6 or any(c not in FHSS_DIGITS for c in code)
                or code[0] not in "01234567"):
            # GetFHSSCode_HexToStr keeps only three bits of the first digit.
            raise errors.InvalidValueError(
                "FHSS code must be six hexadecimal digits starting 0-7")
        record[16] = int(code[4:6], 16)
        record[17] = int(code[2:4], 16)
        record[18] = int(code[0:2], 16)
        record[19] = 0xA0

    name = (memory.name or "").encode("gb2312", errors="replace")[:12]
    record[20:20 + len(name)] = name
    return bytes(record)


@directory.register
class RT950Radio(chirp_common.CloneModeRadio,
                 chirp_common.ExperimentalRadio):
    """Radtel RT-950 (stock firmware), experimental read/write."""

    VENDOR = "Radtel"
    MODEL = "RT-950"
    _channel_count = CHANNEL_COUNT
    # Writes follow the CPS 1.3.0 WriteRadioData path (ledger
    # w-20261217-8b67) and stay experimental until an owner confirms a
    # write/read-back on a physical radio.
    NEWCHIRP_WRITE_DISABLED = False
    BAUD_RATE = 115200
    READ_TIMEOUT = READ_TIMEOUT
    HARDWARE_FLOW = False
    XON_XOFF = False
    WANTS_DTR = True
    WANTS_RTS = True

    _memsize = MEM_SIZE
    _model_code = None

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "NewChirp RT-950 support follows Radtel's RT-950 CPS 1.3.0 for "
            "reading and writing. Reading has been confirmed on a radio; "
            "writing has been checked against the CPS protocol but not yet "
            "confirmed on a physical radio. Read the radio and save the "
            "image as a backup before your first write. After writing, "
            "NewChirp reads the channels back and reports any channel the "
            "radio did not store. Channels with Duplex set to \"off\" are "
            "receive-only."
        )
        prompts.info = (
            "Connect the radio with its USB programming cable, turn the "
            "radio on, and start the download. The interface uses 115200 "
            "baud, 8 data bits, no parity, one stop bit, RTS and DTR "
            "asserted, and no hardware or XON/XOFF flow control. This "
            "profile is for the standard RT-950; an RT-950 Pro needs the "
            "Radtel RT-950 Pro profile."
        )
        prompts.pre_download = (
            "1. Turn the radio on and connect its USB programming cable.\n"
            "2. Close the Radtel CPS so it does not hold the serial port.\n"
            "3. Start the download and leave the radio powered on.\n"
            "4. Save the image after the first successful read as a backup."
        )
        prompts.pre_upload = (
            "Write only an image that NewChirp read from this radio, and "
            "keep a saved backup.\n"
            "1. Close Radtel CPS and any other serial software.\n"
            "2. Keep the radio powered on and the cable connected until the "
            "write and the automatic read-back finish.\n"
            "3. If the write stops part-way, turn the radio off and on, then "
            "write again or restore your backup."
        )
        return prompts

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_rx_dtcs = True
        rf.has_name = True
        rf.has_settings = False
        rf.has_tuning_step = False
        rf.has_cross = True
        rf.can_odd_split = True
        rf.memory_bounds = (1, self._channel_count)
        # FreqHelper.minFreq/maxFreq: 18-1000 MHz.
        rf.valid_bands = [(18000000, 1000000000)]
        rf.valid_modes = ["FM", "NFM", "AM", "NAM"]
        rf.valid_duplexes = ["", "+", "-", "split", "off"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = list(chirp_common.CROSS_MODES)
        # The CPS stores frequencies to 10 Hz (SetFreq_StrToHex).
        rf.valid_tuning_steps = [2.5, 5.0, 6.25, 10.0, 12.5, 20.0, 25.0,
                                 50.0, 100.0]
        rf.valid_power_levels = list(POWER_LEVELS)
        rf.valid_dtcs_codes = list(DCS_CODES)
        rf.valid_dtcs_pols = ["NN", "NR", "RN", "RR"]
        rf.valid_name_length = 12
        return rf

    # -- image ------------------------------------------------------------

    @property
    def _writable_image(self):
        return (self._mmap is not None
                and len(self._mmap.get_packed()) == MEM_SIZE)

    def process_mmap(self):
        return

    def get_raw_memory(self, number):
        offset = (number - 1) * CHANNEL_RECORD_SIZE
        return repr(self._mmap.get(offset, CHANNEL_RECORD_SIZE))

    @staticmethod
    def _decode_name(raw):
        raw = raw.split(b"\x00", 1)[0].replace(b"\xff", b"")
        return raw.decode("gb2312", errors="replace").strip()

    def get_memory(self, number):
        if not 1 <= number <= self._channel_count:
            raise errors.InvalidMemoryLocation(
                "Channel number must be between 1 and %i"
                % self._channel_count
            )

        offset = (number - 1) * CHANNEL_RECORD_SIZE
        raw = self._mmap.get(offset, CHANNEL_RECORD_SIZE)
        mem = chirp_common.Memory()
        mem.number = number
        mem.empty = raw[:4] in (b"\x00" * 4, b"\xff" * 4)

        bcl = hopping = False
        signalling_group = ptt_id = scramble = encryption = 0
        fhss_code = ""
        if not mem.empty:
            try:
                mem.freq = _decode_frequency(raw[0:4])
            except errors.InvalidDataError as exc:
                # One damaged record must not hide the other channels.
                LOG.warning("RT-950 channel %i RX frequency unreadable: %s",
                            number, exc)
                mem.empty = True
        if not mem.empty:
            tx_raw = bytes(raw[4:8])
            tx_freq = None
            if tx_raw not in (b"\x00" * 4, b"\xff" * 4):
                try:
                    tx_freq = _decode_frequency(tx_raw)
                except errors.InvalidDataError as exc:
                    LOG.warning("RT-950 channel %i TX frequency unreadable: "
                                "%s", number, exc)
            # An empty TX frequency (all 0xFF) is the CPS's only per-channel
            # transmit-off encoding (SetFreq_StrToHex of a blank TxFreq).
            offset_hz = None if tx_freq is None else tx_freq - mem.freq
            if offset_hz is None:
                mem.duplex = "off"
                mem.offset = 0
            elif offset_hz == 0:
                mem.duplex = ""
                mem.offset = 0
            elif abs(offset_hz) < 10_000_000:
                mem.duplex = "+" if offset_hz > 0 else "-"
                mem.offset = abs(offset_hz)
            else:
                mem.duplex = "split"
                mem.offset = tx_freq

            rx_tone = _decode_tone(raw[8:10])
            tx_tone = _decode_tone(raw[10:12])
            chirp_common.split_tone_decode(mem, tx_tone, rx_tone)

            am = bool(raw[15] & 0x01)
            narrow = bool(raw[15] & 0x40)
            if am:
                mem.mode = "NAM" if narrow else "AM"
            else:
                mem.mode = "NFM" if narrow else "FM"
            mem.power = POWER_LEVELS[min(raw[14] & 0x0F, 2)]
            mem.skip = "" if raw[15] & 0x04 else "S"
            mem.name = self._decode_name(raw[20:32])

            # GetCHOtherInfo_Parameter. Byte 15 bit 1 is not decoded: the
            # CPS forces EnableTx to 1 on read and always writes the bit.
            bcl = bool(raw[15] & 0x08)
            heading = (raw[14] >> 4) & 0x0F
            scramble = heading if heading < len(SCRAMBLE_OPTIONS) else 0
            encryption = min((raw[15] >> 4) & 0x03, 3)
            hopping = bool(raw[15] & 0x80)
            signalling_group = (raw[12] & 0x0F) % 15
            ptt_id = (raw[13] & 0x0F) % 4
            if raw[19] == 0xA0:
                # GetFHSSCode_HexToStr reads byte 18 first and masks its
                # high nibble to three bits.
                nibbles = (
                    (raw[18] >> 4) & 0x07,
                    raw[18] & 0x0F,
                    (raw[17] >> 4) & 0x0F,
                    raw[17] & 0x0F,
                    (raw[16] >> 4) & 0x0F,
                    raw[16] & 0x0F,
                )
                fhss_code = "".join(FHSS_DIGITS[value] for value in nibbles)

        mem.extra = RadioSettingGroup("Extra", "extra")
        extras = (
            _extra(
                "bcl", "Busy channel lockout",
                RadioSettingValueBoolean(bcl),
                "Prevents transmitting while the channel is already busy.",
            ),
            _extra(
                "scramble", "Voice inversion",
                RadioSettingValueList(
                    SCRAMBLE_OPTIONS, current_index=scramble
                ),
                "Selects the analog voice-inversion key used by the channel.",
            ),
            _extra(
                "encryption", "Encryption",
                RadioSettingValueList(
                    ENCRYPTION_OPTIONS, current_index=encryption
                ),
                "Selects the digital encryption key reported by the radio.",
            ),
            _extra(
                "hopping", "Frequency hopping",
                RadioSettingValueBoolean(hopping),
                "Shows whether frequency-hopping mode is enabled.",
            ),
            _extra(
                "signalling_group", "Signalling group",
                RadioSettingValueList(
                    SIGNALLING_GROUPS, current_index=signalling_group
                ),
                "Selects the channel's signalling group (1-15).",
            ),
            _extra(
                "ptt_id", "PTT ID",
                RadioSettingValueList(
                    PTT_ID_OPTIONS, current_index=ptt_id
                ),
                "Sends the PTT ID at the beginning (BOT), end (EOT) or "
                "both ends of each transmission.",
            ),
            _extra(
                "fhss_code", "FHSS code",
                RadioSettingValueString(0, 6, fhss_code, autopad=False),
                "Six hexadecimal digits used by frequency-hopping mode.",
            ),
        )
        for setting in extras:
            mem.extra.append(setting)
        return mem

    def _encode_channel(self, memory):
        return encode_channel(memory)

    def set_memory(self, memory):
        if not 1 <= memory.number <= self._channel_count:
            raise errors.InvalidMemoryLocation(
                "Channel number must be between 1 and %i"
                % self._channel_count)
        if not self._writable_image:
            raise errors.RadioError(
                "This %s image was saved by an older NewChirp that did not "
                "read every block the radio's CPS writes. Read the radio "
                "again before editing or writing." % self.MODEL
            )
        record = self._encode_channel(memory)
        # A channel the app sends back unchanged keeps its original bytes,
        # including tones and flags CHIRP cannot represent: if the edit
        # encodes exactly like the stored channel does, nothing changed.
        current = self.get_memory(memory.number)
        if record == self._encode_channel(current):
            return
        self._mmap.set((memory.number - 1) * CHANNEL_RECORD_SIZE, record)

    # -- transport --------------------------------------------------------

    def _read_exact(self, size, timeout=READ_TIMEOUT):
        data = bytearray()
        deadline = time.monotonic() + timeout
        while len(data) < size:
            chunk = self.pipe.read(size - len(data))
            if chunk:
                data.extend(chunk)
            if time.monotonic() >= deadline:
                break
        if len(data) != size:
            raise errors.RadioNoResponse(
                "Expected %i bytes from the RT-950, received %i"
                % (size, len(data))
            )
        return bytes(data)

    def _handshake_once(self, for_write=False):
        if hasattr(self.pipe, "reset_input_buffer"):
            self.pipe.reset_input_buffer()

        self.pipe.write(HANDSHAKE)
        if self._read_exact(1, timeout=1.5) != ACK:
            raise errors.RadioNoResponse(
                "The RT-950 did not acknowledge programming mode"
            )

        # The CPS discards this 16-byte response. Requiring it avoids treating
        # unrelated serial traffic as a valid programming session.
        self.pipe.write(b"F")
        self._read_exact(16)

        self.pipe.write(b"M")
        model = self._read_exact(12).replace(b"\x00", b"").strip()
        if model not in MODEL_ALIASES:
            raise errors.RadioError(
                "RT-950 driver expected BT-9000 or RT-950, radio reported %r"
                % model
            )
        if for_write and model != MODEL_CODE:
            # HandShakeStep4 accepts only strModelCode. "RT-950" is the
            # RT-950 Pro's code; its memory map differs.
            raise errors.RadioError(
                "The connected radio reports model code %r, which is the "
                "RT-950 Pro's. Select \"Radtel RT-950 Pro\" to write it. "
                "The radio was not changed."
                % model.decode("ascii", "replace")
            )
        self._model_code = model

        # The OEM requires this randomized authentication exchange before it
        # accepts memory reads. Its selected four-byte symbol also encrypts
        # every payload in the session.
        send_packet, self._encryption_symbol = _send_packet_and_symbol()
        self.pipe.write(send_packet)
        if self._read_exact(1) != ACK:
            raise errors.RadioNoResponse(
                "The RT-950 did not acknowledge data encryption"
            )

    def _handshake(self, for_write=False):
        last_error = None
        for _attempt in range(3):
            try:
                self._handshake_once(for_write=for_write)
                return
            except errors.RadioNoResponse as exc:
                last_error = exc
        raise last_error

    def _read_block(self, address, command=0x52):
        request = bytes((command, address >> 8, address & 0xFF, BLOCK_SIZE))
        self.pipe.write(request)
        reply = self._read_exact(4 + BLOCK_SIZE)
        # The CPS confirms only the echoed address. It does not require a
        # particular response command byte or re-check the requested length.
        if reply[1:3] != request[1:3]:
            raise errors.RadioError(
                "RT-950 returned the wrong block address for 0x%04x: %r"
                % (address, reply[1:3])
            )
        return _decode_payload(reply[4:], self._encryption_symbol)

    def _write_block(self, command, address, data):
        frame = bytes(
            (command, address >> 8, address & 0xFF, BLOCK_SIZE)
        ) + _decode_payload(data, self._encryption_symbol)
        # WriteRadioData never resends a block: a timer expiry only counts
        # down. NewChirp does the same and stops after the ACK window.
        self.pipe.write(frame)
        deadline = time.monotonic() + WRITE_ACK_TIMEOUT
        ignored = bytearray()
        while time.monotonic() < deadline:
            reply = self.pipe.read(1)
            if reply == ACK:
                if ignored:
                    LOG.warning("RT-950 block 0x%02X %04X: ignored %s before "
                                "ACK", command, address, ignored.hex(" "))
                return
            if reply:
                # WriteStep2 ignores any byte other than ACK.
                ignored.extend(reply)
        raise errors.RadioNoResponse(
            "The RT-950 did not acknowledge the write at block 0x%02X "
            "0x%04X (received %s). The radio may be partly written: turn it "
            "off and on, then write again or restore your saved backup."
            % (command, address, ignored.hex(" ") or "nothing")
        )

    def _status(self, current, maximum, message):
        status = chirp_common.Status()
        status.cur = current
        status.max = maximum
        status.msg = message
        self.status_fn(status)

    def sync_in(self):
        session_started = False
        try:
            self._handshake()
            session_started = True

            memory = memmap.MemoryMapBytes(b"\xff" * MEM_SIZE)
            blocks = tuple(_blocks())
            for current, (command, _write, address, target) in enumerate(
                    blocks, 1):
                self._status(current, len(blocks), "Reading channel memory")
                memory.set(target, self._read_block(address, command))
        except errors.RadioError:
            raise
        except Exception as exc:
            raise errors.RadioError(
                "Failed to communicate with the RT-950: %s" % exc
            ) from exc
        finally:
            if session_started:
                try:
                    self.pipe.write(b"E")
                except Exception:
                    pass

        self._mmap = memory
        self.process_mmap()

    def sync_out(self):
        if not self._writable_image:
            raise errors.RadioError(
                "This RT-950 image is incomplete (saved by an older NewChirp "
                "before writing was supported). Read the radio again, then "
                "write. The radio was not changed."
            )
        image = self._mmap.get_packed()
        blocks = tuple(_blocks())
        try:
            self._handshake(for_write=True)
            for current, (_read, command, address, target) in enumerate(
                    blocks, 1):
                self._status(current, len(blocks), "Writing RT-950")
                self._write_block(command, address,
                                  image[target:target + BLOCK_SIZE])
            # After the last ACK the CPS sends E and closes the port. On a
            # failure it closes the port without E; so does NewChirp.
            self.pipe.write(b"E")
        except errors.RadioError:
            raise
        except Exception as exc:
            raise errors.RadioError(
                "Failed to write the RT-950: %s" % exc
            ) from exc

        self._verify_channels(image)

    def _verify_channels(self, image):
        """Read the channel area back in a new session and compare it."""
        time.sleep(POST_WRITE_SETTLE)
        addresses = range(0, CHANNEL_AREA_END, BLOCK_SIZE)
        mismatched = []
        session_started = False
        try:
            self._handshake()
            session_started = True
            for current, address in enumerate(addresses, 1):
                self._status(current, len(addresses),
                             "Reading RT-950 channels back")
                got = self._read_block(address)
                want = image[address:address + BLOCK_SIZE]
                for offset in range(0, BLOCK_SIZE, CHANNEL_RECORD_SIZE):
                    if (got[offset:offset + CHANNEL_RECORD_SIZE]
                            != want[offset:offset + CHANNEL_RECORD_SIZE]):
                        mismatched.append(
                            (address + offset) // CHANNEL_RECORD_SIZE + 1)
        except errors.RadioError as exc:
            raise errors.RadioError(
                "The radio acknowledged every block of the write, but "
                "NewChirp could not read the channels back to check them "
                "(%s). Turn the radio off and on, read it, and compare the "
                "channels with your image." % exc
            ) from exc
        finally:
            if session_started:
                try:
                    self.pipe.write(b"E")
                except Exception:
                    pass
        if mismatched:
            shown = ", ".join(str(n) for n in mismatched[:10])
            more = (" and %i more" % (len(mismatched) - 10)
                    if len(mismatched) > 10 else "")
            raise errors.RadioError(
                "The write finished, but the read-back differs on channel%s "
                "%s%s. Turn the radio off and on, read it again, and report "
                "this with the image."
                % ("s" if len(mismatched) > 1 else "", shown, more)
            )
        LOG.info("RT-950 write verified: %i channel blocks match",
                 len(addresses))
