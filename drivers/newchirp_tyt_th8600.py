# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental driver for the TYT TH-8600 dual-band mini mobile.

Sources:

- TYT CPS ``TH-8600.exe`` Ver1.0 (2016.08.05, a .NET fork of TYT's 8890D
  software), analysed statically. See docs/TH8600_PROTOCOL.md.
- The community CHIRP beta module on chirpmyradio.com issue 4851
  (``th8600 v2025_01_05b.py``), whose read/write sessions owners report
  working on real radios. NewChirp keeps its session framing and channel
  layout and fixes what the CPS does differently:

  * reads and writes only the CPS address ranges (the beta also wrote
    0x22A0-0x23FF, which the CPS never touches);
  * the write checksum covers address, length and data, as the CPS's does;
  * the identity check accepts any radio the CPS accepts and stops cleanly
    when the radio has a programming password;
  * RX DCS polarity lives in TX-word bit 14 (RX-word bits 12-15 are the
    scrambler), tone words are masked to 12 bits, and edits keep every bit
    NewChirp does not model;
  * names are 16 bytes (6 in the record, 10 at 0x1960);
  * the valid bands come from the radio's own band table at 0x1680.

Session (9600 8N1, DTR and RTS on; every command starts ``FE FE EE EF``):

  E0 26 98 00 00 FD  identify, 36-byte reply ``FE FE EF EE E1 26 98 00 00``
  E2 / E3 ...        enter read / write, 7-byte ack ``FE FE EF EE E6 00 FD``
  EB "AAAA20" FD     read 32 bytes; 78-byte ASCII-hex reply
  E4 <hex> FD        write 32 bytes; 7-byte ack
  E5 26 98 00 00 FD  exit
"""

import logging
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettings,
    RadioSettingValueBoolean,
    RadioSettingValueInteger,
    RadioSettingValueList,
    RadioSettingValueString,
)


LOG = logging.getLogger(__name__)

MEM_SIZE = 0x2400           # image size of CHIRP-beta .img files
BLOCK_SIZE = 0x20
REPLY_TIMEOUT = 3.0         # the CPS restarts a 3000 ms timer per frame

CMD_PREFIX = b"\xFE\xFE\xEE\xEF"
REPLY_PREFIX = b"\xFE\xFE\xEF\xEE"
SESSION_TAIL = b"\x26\x98\x00\x00\xFD"
IDENT_HEADER = REPLY_PREFIX + b"\xE1\x26\x98\x00\x00"
IDENT_LENGTH = 36
ACK = REPLY_PREFIX + b"\xE6\x00\xFD"
READ_REPLY_LENGTH = 78
PASSWORD_FLAG = b"45"       # ident bytes 29-30; "43" = no password

# TongXun.ConMaxReadAdrr and the address jumps in serialPort1_DataReceived.
READ_RANGES = ((0x0000, 0x16C0), (0x1940, 0x22A0))
WRITE_RANGES = ((0x0000, 0x1680), (0x1940, 0x22A0))

CHANNEL_COUNT = 200
RECORD_SIZE = 21
RECORD_COUNT = 204          # 200 memories + L1, U1, L2, U2 scan edges
VALID_BITMAP = 0x1180
SCAN_BITMAP = 0x11A0
SETTINGS = 0x1160
BAND_TABLE = 0x1680
INTRO_LINES = 0x1940
NAME_TAIL = 0x1960          # name characters 6-15, 10 bytes per record
NAME_HEAD_LENGTH = 6
NAME_TAIL_LENGTH = 10
NAME_LENGTH = NAME_HEAD_LENGTH + NAME_TAIL_LENGTH

NO_FREQUENCY = 0xFFFFFFFF
TONE_OFF = 0x0FFF

# Byte 12 (flags A), byte 13 (flags B), byte 14 (flags C).
POWER_LEVELS = [
    chirp_common.PowerLevel("High", watts=25),
    chirp_common.PowerLevel("Mid", watts=10),
    chirp_common.PowerLevel("Low", watts=5),
]
STEPS = [2.5, 5.0, 6.25, 7.5, 8.33, 10.0, 12.5, 15.0, 20.0, 25.0, 30.0, 50.0]
DEFAULT_STEP_INDEX = STEPS.index(12.5)    # CPS template channels
BUSY_LOCK = ["Off", "Sub/QT", "Carrier"]
OPTIONAL_SIGNAL = ["Off", "DTMF", "2-Tone", "5-Tone"]
PTT_ID = ["Off", "Begin", "End", "Both"]
SCRAMBLER = ["Off"] + ["%02d" % index for index in range(1, 9)]
SQUELCH_MODES = ["SQ", "CT", "Tone", "CT/Tone", "CT&Tone"]

FALLBACK_BANDS = [(136_000_000, 174_000_001), (400_000_000, 480_000_001)]
BAND_NAMES = ("VHF", "220 MHz", "UHF")

VALID_CHARS = "".join(chr(code) for code in range(0x20, 0x7F))


# -- transport ------------------------------------------------------------


def _command(code, body=SESSION_TAIL):
    return CMD_PREFIX + bytes([code]) + body


def _recv(radio, length):
    """Read exactly ``length`` bytes within the CPS's 3 s reply window."""
    data = b""
    deadline = time.monotonic() + REPLY_TIMEOUT
    while len(data) < length and time.monotonic() < deadline:
        chunk = radio.pipe.read(length - len(data))
        if chunk:
            data += chunk
    return data


def _send(radio, frame):
    radio.pipe.write(frame)


def _expect_ack(radio, what):
    reply = _recv(radio, len(ACK))
    if reply != ACK:
        raise errors.RadioError(
            "The radio did not acknowledge %s (got %s)"
            % (what, reply.hex(" ").upper() or "nothing"))


def _identify(radio):
    """ConHandCom: identify and refuse a radio with a programming password."""
    try:
        radio.pipe.reset_input_buffer()
    except Exception:
        pass
    _send(radio, _command(0xE0))
    reply = _recv(radio, IDENT_LENGTH)
    if not reply:
        raise errors.RadioError(
            "No answer from the radio. Check the cable, the COM port and that "
            "the TH-8600 is turned on.")
    if (len(reply) != IDENT_LENGTH or not reply.startswith(IDENT_HEADER)
            or reply[-1:] != b"\xFD"):
        raise errors.RadioError(
            "Unexpected identity reply; this does not look like a TH-8600 "
            "(%s)" % reply.hex(" ").upper())
    LOG.info("TH-8600 identity: %s", reply.hex(" ").upper())
    if reply[29:31] == PASSWORD_FLAG:
        raise errors.RadioError(
            "This TH-8600 has a programming password set. NewChirp cannot "
            "send the password yet. Remove it with TYT's programming "
            "software (Radio Setup > programming password), then try again.")
    return reply


def _exit(radio):
    _send(radio, _command(0xE5))
    reply = _recv(radio, len(ACK))
    if reply != ACK:
        LOG.warning("TH-8600 exit ack missing (got %s)", reply.hex(" "))


def _checksum(address, data):
    """Class1.GetChkSumPro over address, length and data."""
    total = (address >> 8) + (address & 0xFF) + BLOCK_SIZE + sum(data)
    return (256 - (total & 0xFF)) & 0xFF


def _read_frame(address):
    return _command(0xEB, b"%04X%02X\xFD" % (address, BLOCK_SIZE))


def _write_frame(address, data):
    raw = bytes([address >> 8, address & 0xFF, BLOCK_SIZE]) + bytes(data)
    raw += bytes([_checksum(address, data)])
    return _command(0xE4, raw.hex().upper().encode("ascii") + b"\xFD")


def _parse_read_reply(address, reply):
    if (len(reply) != READ_REPLY_LENGTH
            or not reply.startswith(REPLY_PREFIX + b"\xE4")
            or reply[-1:] != b"\xFD"):
        raise errors.RadioError(
            "Bad reply reading block 0x%04X (%i bytes)" % (address, len(reply)))
    try:
        raw = bytes.fromhex(reply[5:-1].decode("ascii"))
    except ValueError:
        raise errors.RadioError(
            "Block 0x%04X reply is not hexadecimal" % address)
    returned = (raw[0] << 8) | raw[1]
    if returned != address or raw[2] != BLOCK_SIZE:
        raise errors.RadioError(
            "Asked for block 0x%04X but the radio sent 0x%04X (length %i)"
            % (address, returned, raw[2]))
    data = raw[3:3 + BLOCK_SIZE]
    if raw[-1] != _checksum(address, data):
        # The CPS ignores the read checksum; keep it as evidence only.
        LOG.warning("TH-8600 block 0x%04X checksum %02X, expected %02X",
                    address, raw[-1], _checksum(address, data))
    return data


def _blocks(ranges):
    for start, end in ranges:
        for address in range(start, end, BLOCK_SIZE):
            yield address


def _status(radio, current, total, message):
    status = chirp_common.Status()
    status.cur = current
    status.max = total
    status.msg = message
    radio.status_fn(status)


def _download(radio):
    _identify(radio)
    _send(radio, _command(0xE2))
    _expect_ack(radio, "read mode")
    image = bytearray(b"\xFF" * MEM_SIZE)
    addresses = list(_blocks(READ_RANGES))
    for index, address in enumerate(addresses):
        _send(radio, _read_frame(address))
        reply = _recv(radio, READ_REPLY_LENGTH)
        image[address:address + BLOCK_SIZE] = _parse_read_reply(address, reply)
        _status(radio, index + 1, len(addresses), "Cloning from radio")
    _exit(radio)
    return memmap.MemoryMapBytes(bytes(image))


def _upload(radio):
    image = radio.get_mmap().get_packed()
    if len(image) != MEM_SIZE:
        raise errors.RadioError("TH-8600 image has the wrong size")
    if not _band_rows(image):
        raise errors.RadioError(
            "This image has no TH-8600 band table. Read the radio first and "
            "edit that image before writing.")
    _identify(radio)
    _send(radio, _command(0xE3))
    _expect_ack(radio, "write mode")
    addresses = list(_blocks(WRITE_RANGES))
    for index, address in enumerate(addresses):
        _send(radio, _write_frame(address, image[address:address + BLOCK_SIZE]))
        _expect_ack(radio, "block 0x%04X" % address)
        _status(radio, index + 1, len(addresses), "Cloning to radio")
    _exit(radio)


# -- image helpers ----------------------------------------------------------


def _u32(data, offset):
    return int.from_bytes(data[offset:offset + 4], "little")


def _u16(data, offset):
    return int.from_bytes(data[offset:offset + 2], "little")


def _band_rows(image):
    """Class2.GetRfRangPro: (rx_lo, rx_hi, tx_lo, tx_hi) Hz per band present."""
    rows = []
    for index in range(3):
        values = [_u32(image, BAND_TABLE + 16 * index + 4 * item)
                  for item in range(4)]
        if NO_FREQUENCY in values or 0 in values[:2]:
            continue
        rows.append((index, [value * 10 for value in values]))
    return rows


def _decode_tone(word):
    """Class2.Rx_TxChgToSubDataPro on the low 12 bits."""
    value = word & 0x0FFF
    if value > 2600:
        return "", None
    if value > 511:
        return "Tone", value / 10.0
    code = int("%o" % (value & 0x1FF))
    return "DTCS", code


def _encode_tone(mode, value):
    if mode == "Tone":
        return int(round(value * 10))
    if mode == "DTCS":
        return int(str(value), 8)
    return TONE_OFF


def _decode_name(data):
    """GBKTOHanzi_ChangePro: GBK pairs from 0xA1, otherwise ASCII."""
    text = bytes(data).split(b"\x00", 1)[0].rstrip(b" \xFF")
    return text.decode("gbk", errors="replace").rstrip()


def _bit(image, base, index):
    return bool(image[base + index // 8] & (1 << (index % 8)))


class _Image:
    """Small helper for reading and patching the radio image."""

    def __init__(self, mmap):
        self.mmap = mmap

    def bytes(self, offset, length):
        return bytearray(self.mmap[offset:offset + length])

    def put(self, offset, data):
        self.mmap[offset] = bytes(data)

    def byte(self, offset):
        return self.mmap[offset:offset + 1][0]

    def set_bit(self, base, index, value):
        offset = base + index // 8
        current = self.byte(offset)
        mask = 1 << (index % 8)
        self.put(offset, [(current | mask) if value else (current & ~mask)])


# -- radio ----------------------------------------------------------------


@directory.register
class TYTTH8600Radio(chirp_common.CloneModeRadio,
                     chirp_common.ExperimentalRadio):
    """TYT TH-8600."""

    VENDOR = "TYT"
    MODEL = "TH-8600"
    BAUD_RATE = 9600
    # TongXun.serialPortResSetPro opens the port with RTS and DTR on.
    WANTS_RTS = True
    WANTS_DTR = True
    NEWCHIRP_READ_TIMEOUT = 0.5
    _memsize = MEM_SIZE

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "TYT TH-8600 support is experimental. It follows TYT's own "
            "programming software and a community CHIRP driver that owners "
            "have used, but NewChirp's version has not yet been confirmed on "
            "a radio. Read first, save the unedited image as a backup, and "
            "read the radio back after writing.\n")
        prompts.pre_download = (
            "1. Turn the TH-8600 on.\n"
            "2. Connect the programming cable to the radio's MIC/data jack "
            "and to the computer.\n"
            "3. Close TYT's programming software and any other program "
            "using the serial port.\n"
            "4. Read, then save the unedited image as a backup.\n\n"
            "The radio's display may stop counting at \"CLONE OUT 104\"; all "
            "200 channels are still transferred.")
        prompts.pre_upload = (
            "Experimental TH-8600 write. Keep the backup image from your "
            "first unedited read. NewChirp writes the same areas as TYT's "
            "software and never the radio's band limits or calibration. "
            "Keep the cable connected until the write finishes, then turn "
            "the radio off and on and read it back to check the channels.")
        return prompts

    def sync_in(self):
        try:
            self._mmap = _download(self)
        except errors.RadioError:
            raise
        except Exception as error:
            LOG.exception("TH-8600 read failed")
            raise errors.RadioError(
                "Failed to communicate with the radio: %s" % error)
        self.process_mmap()

    def sync_out(self):
        try:
            _upload(self)
        except errors.RadioError:
            raise
        except Exception as error:
            LOG.exception("TH-8600 write failed")
            raise errors.RadioError(
                "Failed to communicate with the radio: %s" % error)

    def process_mmap(self):
        if len(self._mmap.get_packed()) != MEM_SIZE:
            raise errors.InvalidDataError(
                "TH-8600 images are %i bytes" % MEM_SIZE)
        self._image = _Image(self._mmap)

    # -- features ---------------------------------------------------------

    def _bands(self):
        rows = _band_rows(self._mmap.get_packed()) if self._mmap else []
        if not rows:
            return list(FALLBACK_BANDS), list(FALLBACK_BANDS)
        rx = [(row[0], row[1] + 1) for _, row in rows]
        tx = [(row[2], row[3] + 1) for _, row in rows]
        return rx, tx

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_settings = True
        rf.has_bank = False
        rf.has_tuning_step = True
        rf.valid_tuning_steps = list(STEPS)
        rf.has_name = True
        rf.valid_name_length = NAME_LENGTH
        rf.valid_characters = VALID_CHARS
        rf.has_offset = True
        rf.can_odd_split = True
        rf.has_mode = True
        rf.valid_modes = ["FM", "NFM"]
        rf.has_dtcs = True
        rf.has_rx_dtcs = True
        rf.has_dtcs_polarity = True
        rf.has_ctone = True
        rf.has_cross = True
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = ["Tone->Tone", "DTCS->", "->DTCS",
                                "Tone->DTCS", "DTCS->Tone", "->Tone",
                                "DTCS->DTCS"]
        rf.valid_dtcs_codes = list(chirp_common.DTCS_CODES)
        rf.valid_duplexes = ["", "-", "+", "split", "off"]
        rf.valid_power_levels = list(POWER_LEVELS)
        rf.valid_skips = ["", "S"]
        rf.memory_bounds = (0, CHANNEL_COUNT - 1)
        rf.valid_bands = self._bands()[0]
        return rf

    def validate_memory(self, mem):
        problems = super().validate_memory(mem)
        if mem.empty or mem.duplex == "off":
            return problems
        tx = mem.freq
        if mem.duplex == "split":
            tx = mem.offset
        elif mem.duplex == "+":
            tx = mem.freq + mem.offset
        elif mem.duplex == "-":
            tx = mem.freq - mem.offset
        if not any(low <= tx < high for low, high in self._bands()[1]):
            problems.append(chirp_common.ValidationWarning(
                "Transmit frequency %.5f MHz is outside this radio's "
                "transmit range; it will not transmit there." % (tx / 1e6)))
        return problems

    # -- memories ---------------------------------------------------------

    def _record_offset(self, number):
        return number * RECORD_SIZE

    def get_raw_memory(self, number):
        return repr(self._image.bytes(self._record_offset(number),
                                      RECORD_SIZE))

    def get_memory(self, number):
        image = self._mmap.get_packed()
        mem = chirp_common.Memory()
        mem.number = number
        if not _bit(image, VALID_BITMAP, number):
            mem.empty = True
            return mem
        record = image[self._record_offset(number):
                       self._record_offset(number) + RECORD_SIZE]
        rx = _u32(record, 0)
        tx = _u32(record, 4)
        flags_a, flags_b, flags_c = record[12], record[13], record[14]
        mem.freq = rx * 10
        if tx == NO_FREQUENCY or flags_a & 0x01:
            mem.duplex = "off"
            mem.offset = 0
        elif tx == rx:
            mem.duplex = ""
            mem.offset = 0
        else:
            chirp_common.split_to_offset(mem, rx * 10, tx * 10)

        rx_word = _u16(record, 8)
        tx_word = _u16(record, 10)
        tx_mode, tx_value = _decode_tone(tx_word)
        rx_mode, rx_value = _decode_tone(rx_word)
        tx_pol = "R" if tx_word & 0x8000 else "N"
        rx_pol = "R" if tx_word & 0x4000 else "N"
        chirp_common.split_tone_decode(
            mem, (tx_mode, tx_value, tx_pol), (rx_mode, rx_value, rx_pol))

        mem.power = POWER_LEVELS[min((flags_a >> 6) & 0x03, 2)]
        bandwidth = (flags_a >> 4) & 0x03
        mem.mode = "NFM" if bandwidth == 2 else "FM"
        step = flags_c & 0x0F
        mem.tuning_step = STEPS[step] if step < len(STEPS) else 12.5

        tail = NAME_TAIL + number * NAME_TAIL_LENGTH
        mem.name = _decode_name(record[15:21] + image[tail:tail + 10])
        mem.skip = "" if _bit(image, SCAN_BITMAP, number) else "S"

        mem.extra = self._channel_extras(rx_word, flags_a, flags_b, flags_c)
        return mem

    def _channel_extras(self, rx_word, flags_a, flags_b, flags_c):
        group = RadioSettingGroup("extra", "Extra")

        def add(key, label, value):
            group.append(RadioSetting(key, label, value))

        add("mid_bandwidth", "Mid bandwidth (FM only)",
            RadioSettingValueBoolean(((flags_a >> 4) & 0x03) == 1))
        add("busy_lock", "Busy lock",
            RadioSettingValueList(BUSY_LOCK,
                                  current_index=min((flags_a >> 2) & 3, 2)))
        add("reverse", "Reverse", RadioSettingValueBoolean(bool(flags_a & 0x02)))
        add("talkaround", "Talk around",
            RadioSettingValueBoolean(bool(flags_b & 0x02)))
        add("optional_signal", "Optional signalling",
            RadioSettingValueList(OPTIONAL_SIGNAL,
                                  current_index=(flags_b >> 3) & 3))
        add("dtmf_pttid", "DTMF PTT-ID",
            RadioSettingValueList(PTT_ID, current_index=(flags_c >> 4) & 3))
        add("five_tone_pttid", "5-Tone PTT-ID",
            RadioSettingValueList(PTT_ID, current_index=(flags_c >> 6) & 3))
        scrambler = (rx_word >> 12) & 0x0F
        add("scrambler", "Scrambler",
            RadioSettingValueList(SCRAMBLER,
                                  current_index=min(scrambler,
                                                    len(SCRAMBLER) - 1)))
        sql = (flags_b >> 5) & 0x07
        add("squelch_mode", "Squelch mode",
            RadioSettingValueList(SQUELCH_MODES,
                                  current_index=sql if sql < 5 else 0))
        return group

    def set_memory(self, mem):
        number = mem.number
        offset = self._record_offset(number)
        image = self._image
        if mem.empty:
            # Class1.SavOneChgDatPro: clear valid, set scan.
            image.set_bit(VALID_BITMAP, number, False)
            image.set_bit(SCAN_BITMAP, number, True)
            return

        was_valid = _bit(self._mmap.get_packed(), VALID_BITMAP, number)
        record = image.bytes(offset, RECORD_SIZE)
        if not was_valid:
            # A fresh channel: CPS template defaults, nothing left over.
            record = bytearray(RECORD_SIZE)
            record[8:12] = (TONE_OFF.to_bytes(2, "little") * 2)
            record[14] = DEFAULT_STEP_INDEX
            record[15:21] = b" " * NAME_HEAD_LENGTH

        rx = mem.freq // 10
        record[0:4] = rx.to_bytes(4, "little")
        flags_a = record[12]
        if mem.duplex == "off":
            if not flags_a & 0x01:
                record[4:8] = NO_FREQUENCY.to_bytes(4, "little")
        else:
            flags_a &= ~0x01
            if mem.duplex == "split":
                tx = mem.offset
            elif mem.duplex == "+":
                tx = mem.freq + mem.offset
            elif mem.duplex == "-":
                tx = mem.freq - mem.offset
            else:
                tx = mem.freq
            record[4:8] = (tx // 10).to_bytes(4, "little")

        (tx_mode, tx_value, tx_pol), (rx_mode, rx_value, rx_pol) = \
            chirp_common.split_tone_encode(mem)
        rx_word = _u16(record, 8)
        tx_word = _u16(record, 10)
        rx_word = (rx_word & 0xF000) | _encode_tone(rx_mode, rx_value)
        tx_word = (tx_word & 0x3000) | _encode_tone(tx_mode, tx_value)
        if tx_mode == "DTCS" and tx_pol == "R":
            tx_word |= 0x8000
        if rx_mode == "DTCS" and rx_pol == "R":
            tx_word |= 0x4000

        power = POWER_LEVELS.index(mem.power) if mem.power in POWER_LEVELS \
            else 0
        bandwidth = 2 if mem.mode == "NFM" else 0
        flags_b = record[13]
        flags_c = record[14]
        if mem.tuning_step in STEPS:
            flags_c = (flags_c & 0xF0) | STEPS.index(mem.tuning_step)

        extras = {setting.get_name(): setting.value.get_value()
                  for setting in (mem.extra or [])}
        if bandwidth == 0 and "mid_bandwidth" in extras:
            if bool(extras["mid_bandwidth"]):
                bandwidth = 1
        elif bandwidth == 0 and ((flags_a >> 4) & 0x03) == 1:
            bandwidth = 1
        if "busy_lock" in extras:
            flags_a = (flags_a & ~0x0C) | (
                BUSY_LOCK.index(str(extras["busy_lock"])) << 2)
        if "reverse" in extras:
            flags_a = (flags_a & ~0x02) | (0x02 if bool(extras["reverse"])
                                            else 0)
        if "talkaround" in extras:
            flags_b = (flags_b & ~0x02) | (0x02 if bool(extras["talkaround"])
                                            else 0)
        if "optional_signal" in extras:
            flags_b = (flags_b & ~0x18) | (
                OPTIONAL_SIGNAL.index(str(extras["optional_signal"])) << 3)
        if "dtmf_pttid" in extras:
            flags_c = (flags_c & ~0x30) | (
                PTT_ID.index(str(extras["dtmf_pttid"])) << 4)
        if "five_tone_pttid" in extras:
            flags_c = (flags_c & ~0xC0) | (
                PTT_ID.index(str(extras["five_tone_pttid"])) << 6)
        if "scrambler" in extras:
            rx_word = (rx_word & 0x0FFF) | (
                SCRAMBLER.index(str(extras["scrambler"])) << 12)

        flags_a = (flags_a & 0x0F) | (bandwidth << 4) | (power << 6)
        flags_a &= 0xFF

        # Squelch mode as the CPS derives it (ChinfDetail comboBox handlers).
        has_rx_tone = rx_mode != ""
        signalling = (flags_b >> 3) & 0x03
        current_sql = (flags_b >> 5) & 0x07
        if not signalling:
            sql = 1 if has_rx_tone else 0
        elif has_rx_tone:
            sql = 4 if current_sql == 4 else 3
        else:
            sql = 2
        if "squelch_mode" in extras:
            chosen = SQUELCH_MODES.index(str(extras["squelch_mode"]))
            # Only the CT&Tone choice is free; the rest follow the tones.
            if chosen == 4 and signalling and has_rx_tone:
                sql = 4
        flags_b = (flags_b & 0x1F) | (sql << 5)

        name = mem.name.rstrip()[:NAME_LENGTH]
        encoded = name.encode("ascii", errors="replace").ljust(NAME_LENGTH,
                                                                b" ")
        # Display name when one is set (CPS rule).
        flags_b = (flags_b & ~0x04) | (0x04 if name else 0)

        record[8:10] = rx_word.to_bytes(2, "little")
        record[10:12] = tx_word.to_bytes(2, "little")
        record[12] = flags_a
        record[13] = flags_b & 0xFF
        record[14] = flags_c & 0xFF
        record[15:21] = encoded[:NAME_HEAD_LENGTH]
        image.put(offset, record)
        image.put(NAME_TAIL + number * NAME_TAIL_LENGTH,
                  encoded[NAME_HEAD_LENGTH:])
        image.set_bit(VALID_BITMAP, number, True)
        image.set_bit(SCAN_BITMAP, number, mem.skip != "S")

    # -- settings ---------------------------------------------------------

    def _setting_fields(self):
        """(key, label, offset, shift, width, options) from RadioSet."""
        on_off = ["Off", "On"]
        keys = ["A/B", "Low", "MONI", "SCAN", "TONE", "M/V", "MHZ", "MUTE"]
        return [
            ("squelch", "Squelch level", 0x116C, 0, 5,
             ["Off"] + [str(level) for level in range(1, 10)]),
            ("sub_screen", "Sub screen", 0x116C, 5, 3,
             ["Off", "Frequency", "Voltage"]),
            ("tx_select", "TX channel", 0x116D, 0, 1, ["Last CH", "Main CH"]),
            ("power_on_screen", "Power-on screen", 0x116D, 3, 2,
             ["Off", "Text", "Picture"]),
            ("tone_burst", "Tone burst", 0x116D, 5, 2,
             ["1750 Hz", "2100 Hz", "1000 Hz", "1450 Hz"]),
            ("beep", "Key beep", 0x116D, 7, 1, on_off),
            ("tot", "Time-out timer", 0x116E, 0, 5,
             ["Off"] + ["%i min" % minute for minute in range(1, 31)]),
            ("auto_power_off", "Auto power off", 0x116E, 5, 3,
             ["Off", "30 min", "1 h", "2 h"]),
            ("inhibit_menu", "Lock menu setup", 0x116F, 0, 1, on_off),
            ("inhibit_reset", "Lock reset", 0x116F, 1, 1, on_off),
            ("tail_elimination", "Squelch tail elimination", 0x116F, 2, 2,
             ["Off", "Frequency", "No frequency"]),
            ("ptt_release", "PTT release tone", 0x116F, 6, 2,
             ["Off", "Begin", "End", "Both"]),
            ("backlight", "Backlight", 0x1170, 0, 2, ["On", "5 s", "10 s"]),
            ("scan_type", "Scan resume method", 0x1170, 2, 2,
             ["TO", "CO", "SE"]),
            ("display_mode", "Display mode", 0x1170, 4, 2,
             ["Frequency", "Channel", "Name"]),
            ("scan_resume", "Scan resume time", 0x1170, 6, 2,
             ["2 s", "5 s", "10 s", "15 s"]),
            ("logo", "Logo", 0x1172, 4, 1, ["Com logo", "TYT logo"]),
            ("power_on_password", "Power-on password", 0x1172, 7, 1, on_off),
            ("key_lo", "LO key", 0x1174, 0, 4, keys),
            ("key_mz", "Mz key", 0x1174, 4, 4, keys),
            ("key_ct", "CT key", 0x1175, 0, 4, keys),
            ("key_vm", "V/M key", 0x1175, 4, 4, keys),
            ("key_ab", "A/B key", 0x1176, 5, 3, keys),
        ]

    def get_settings(self):
        image = self._mmap.get_packed()
        basic = RadioSettingGroup("basic", "Basic Settings")
        for key, label, offset, shift, width, options in \
                self._setting_fields():
            value = (image[offset] >> shift) & ((1 << width) - 1)
            if key == "power_on_screen" and value > 2:
                value = 1       # RadioSet.DisSetDataPro shows > 2 as text
            if value >= len(options):
                # Unknown value: show it read-only rather than guess.
                LOG.info("TH-8600 %s has unlisted value %i", key, value)
                continue
            basic.append(RadioSetting(
                key, label,
                RadioSettingValueList(options, current_index=value)))
        basic.append(RadioSetting(
            "volume", "Volume",
            RadioSettingValueInteger(0, 15, image[0x1176] & 0x1F
                                     if image[0x1176] & 0x1F <= 15 else 0)))
        password = bytes(image[0x117A:0x1180]).decode(
            "ascii", errors="replace").strip()
        basic.append(RadioSetting(
            "password", "Power-on password (6 digits)",
            RadioSettingValueString(0, 6, password, autopad=False,
                                    charset="0123456789")))
        lines = RadioSettingGroup("intro", "Power-on Text")
        for index in range(2):
            start = INTRO_LINES + 16 * index
            text = _decode_name(image[start:start + 16])
            lines.append(RadioSetting(
                "intro_line%i" % (index + 1), "Line %i" % (index + 1),
                RadioSettingValueString(0, 16, text, autopad=False,
                                        charset=VALID_CHARS)))
        bands = RadioSettingGroup("bands", "Band Limits (read-only)")
        for index, row in _band_rows(image):
            text = "RX %.3f-%.3f, TX %.3f-%.3f MHz" % tuple(
                value / 1e6 for value in row)
            value = RadioSettingValueString(0, 64, text, autopad=False)
            value.set_mutable(False)
            bands.append(RadioSetting("band%i" % index, BAND_NAMES[index],
                                      value))
        return RadioSettings(basic, lines, bands)

    def set_settings(self, settings):
        fields = {field[0]: field for field in self._setting_fields()}
        image = self._image
        for group in settings:
            for element in group:
                name = element.get_name()
                if not element.changed():
                    continue
                if name in fields:
                    _, _, offset, shift, width, options = fields[name]
                    index = options.index(str(element.value))
                    mask = ((1 << width) - 1) << shift
                    current = image.byte(offset)
                    image.put(offset, [(current & ~mask) | (index << shift)])
                elif name == "volume":
                    current = image.byte(0x1176)
                    image.put(0x1176, [(current & 0xE0) | int(element.value)])
                elif name == "password":
                    text = str(element.value).strip()[:6]
                    image.put(0x117A, text.encode("ascii").ljust(6, b" "))
                elif name.startswith("intro_line"):
                    index = int(name[-1]) - 1
                    text = str(element.value).rstrip()[:16]
                    encoded = text.encode("ascii", errors="replace")
                    image.put(INTRO_LINES + 16 * index,
                              encoded.ljust(16, b" "))
                    if index == 0:
                        # RadioSet keeps an upper-cased 12-byte copy.
                        image.put(SETTINGS,
                                  encoded.upper()[:12].ljust(12, b" "))

    @classmethod
    def match_model(cls, filedata, filename):
        # Images from the CHIRP beta module carry the same TYT_TH-8600 id in
        # their metadata, which CHIRP matches before calling this.
        return False
