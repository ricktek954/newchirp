# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Quansheng UV-K10 Pro (999 channels), read-only.

Transport and layout recovered from Quansheng's own CPS, "UV-K10 Pro
0.57" (docs/QUANSHENG_UVK10PRO_PROTOCOL.md):

- 38400 8N1, DTR and RTS off
- frames AB CD <u16 len> <body> <u16 CRC-16/X-25> DC BA; body and CRC are
  XORed with the UV-K5's 16-byte key
- connect: message 700 (magic code, UTC time) -> 701 (firmware version,
  password flag, parameter version)
- read: message 707 (u32 address, u16 length <= 128, magic) -> 708
  (address, length, data)
- channel-in-use table at 0x11000 (999 bytes, band index 0-6, FF empty);
  64-byte channel records from 0x0000

The CPS reads only the channels the table marks, so this driver does the
same and stores a 0x11400-byte image (channels and table; everything else
FF). Writing stays disabled until an owner's read has been checked
against the radio.
"""

import random
import struct
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettingValueBoolean,
    RadioSettingValueList,
    RadioSettings,
)


XOR_KEY = bytes([0x16, 0x6C, 0x14, 0xE6, 0x2E, 0x91, 0x0D, 0x40,
                 0x21, 0x35, 0xD5, 0x40, 0x13, 0x03, 0xE9, 0x80])

MSG_CONN_REQ = 700
MSG_CONN_RSP = 701
MSG_READ_REQ = 707
MSG_READ_RSP = 708

CHANNELS = 999
RECORD_SIZE = 64
FLAG_ADDR = 0x11000
IMAGE_SIZE = 0x11400
BLOCK = 128
EXPECTED_PARAMS_VERSION = 0

CONNECT_ATTEMPTS = 3
CONNECT_TIMEOUT = 1.0
READ_ATTEMPTS = 2
READ_TIMEOUT = 2.0

# Util.IsValidFreq in the CPS; the in-use table stores the index.
BANDS = [(25_000_000, 76_000_000), (108_000_000, 136_000_000),
         (136_000_000, 174_000_000), (174_000_000, 350_000_000),
         (350_000_000, 400_000_000), (400_000_000, 470_000_000),
         (470_000_000, 600_000_000)]

# The CPS names the levels but gives no wattage; these watts are only
# CHIRP's required ordering values, not measured output.
POWER_LEVELS = [chirp_common.PowerLevel("Low", watts=1.0),
                chirp_common.PowerLevel("High", watts=5.0),
                chirp_common.PowerLevel("Ultra High", watts=10.0)]
SCANLIST_CHOICES = ["%i" % n for n in range(1, 33)] + ["All", "None"]
PTTID_CHOICES = ["Off", "Start", "End", "Start and End"]
SIGNAL_CHOICES = ["DTMF", "5-Tone"]
ENCRYPT_CHOICES = ["Off"] + ["%i" % n for n in range(1, 11)]
APRS_PTT_CHOICES = ["Off", "Start", "End"]
APRS_TX_CHOICES = ["Current channel"] + ["%i" % n for n in range(1, 9)]
SQUELCH_CHOICES = ["%i" % n for n in range(0, 10)]


def crc16_x25(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return ~crc & 0xFFFF


def _xor(data):
    return bytes(b ^ XOR_KEY[i % 16] for i, b in enumerate(data))


def make_frame(body):
    tail = struct.pack("<H", crc16_x25(body))
    return (b"\xAB\xCD" + struct.pack("<H", len(body)) + _xor(body + tail)
            + b"\xDC\xBA")


def parse_frame(frame):
    """Return the plain body of one AB CD ... DC BA frame, or None."""
    if len(frame) < 8 or frame[:2] != b"\xAB\xCD":
        return None
    length = struct.unpack_from("<H", frame, 2)[0]
    end = 4 + length + 2
    if len(frame) < end + 2 or frame[end:end + 2] != b"\xDC\xBA":
        return None
    # Like the CPS (PareData), ignore the reply CRC: the UV-K5 family's
    # firmware is known to send unreliable ones.
    return _xor(frame[4:end])[:length]


def _receive(pipe, timeout):
    deadline = time.monotonic() + timeout
    data = bytearray()
    while time.monotonic() < deadline:
        chunk = pipe.read(1 if len(data) < 4 else 256)
        if not chunk:
            continue
        data.extend(chunk)
        start = data.find(b"\xAB\xCD")
        if start > 0:
            del data[:start]
        if len(data) >= 4:
            length = struct.unpack_from("<H", data, 2)[0]
            # header 4 + body + CRC 2 + DC BA 2
            if len(data) >= length + 8:
                return bytes(data[:length + 8])
    return bytes(data)


def _exchange(radio, body, want, timeout, attempts):
    """Send one request; return (reply body or None, whether any byte came)."""
    heard = False
    for _ in range(attempts):
        try:
            radio.pipe.write(make_frame(body))
        except Exception as exc:
            raise errors.RadioError(
                "Could not send to the %s." % radio.MODEL) from exc
        raw = _receive(radio.pipe, timeout)
        heard = heard or bool(raw)
        reply = parse_frame(raw)
        if reply and len(reply) >= 4 and \
                struct.unpack_from("<H", reply)[0] == want:
            return reply, heard
    return None, heard


def connect(radio):
    radio.pipe.baudrate = 38400
    radio.pipe.timeout = 0.05
    for attr in ("dtr", "rts"):
        try:
            setattr(radio.pipe, attr, False)
        except Exception:
            pass
    radio._magic = random.getrandbits(31)
    # MSG_CALMS_ConnReq: header, magic, UTC seconds, APRS fixed position
    # (left zero, as the CPS's Link() does).
    body = struct.pack("<HHII4BIII", MSG_CONN_REQ, 4, radio._magic,
                       int(time.time()) & 0xFFFFFFFF, 0, 0, 0, 0, 0, 0, 0)
    reply, heard = _exchange(radio, body, MSG_CONN_RSP, CONNECT_TIMEOUT,
                             CONNECT_ATTEMPTS)
    if reply is None and heard:
        raise errors.RadioError(
            "The %s answered, but not as a UV-K10 Pro. Check that UV-K10 Pro "
            "is the radio selected." % radio.MODEL)
    if reply is None:
        raise errors.RadioNoResponse(
            "The %s did not answer. Turn the radio on, close the Quansheng "
            "CPS and any other program using the port, check that the cable "
            "is pushed fully into the radio, and try again." % radio.MODEL)
    if len(reply) < 24:
        raise errors.RadioError(
            "The %s sent an unexpected answer to the connect request. Check "
            "that UV-K10 Pro is the radio selected." % radio.MODEL)
    version = reply[4:20].split(b"\x00")[0].decode("ascii", "replace")
    password, start_lock, params = reply[20], reply[21], reply[22]
    if params != EXPECTED_PARAMS_VERSION:
        raise errors.RadioError(
            "This %s reports parameter version %i; the Quansheng CPS this "
            "support comes from only reads version %i, so NewChirp will not "
            "guess its layout. Please send a bug report." % (
                radio.MODEL, params, EXPECTED_PARAMS_VERSION))
    if password == 1:
        raise errors.RadioError(
            "This %s has a programming password set. NewChirp cannot read "
            "password-protected K10 Pro radios yet; remove the password in "
            "the Quansheng CPS first." % radio.MODEL)
    return {"firmware": version.strip(), "start_lock": start_lock}


def read_block(radio, address, length):
    body = struct.pack("<HHIH2sI", MSG_READ_REQ, 12, address, length,
                       b"\x00\x00", radio._magic)
    reply, _heard = _exchange(radio, body, MSG_READ_RSP, READ_TIMEOUT,
                              READ_ATTEMPTS)
    if reply is None:
        raise errors.RadioError(
            "The %s stopped answering while reading address 0x%05x." % (
                radio.MODEL, address))
    if len(reply) < 12 + length:
        raise errors.RadioError(
            "Short reply from the %s at address 0x%05x: expected %i data "
            "bytes, received %i." % (
                radio.MODEL, address, length, max(0, len(reply) - 12)))
    got_address, got_length = struct.unpack_from("<IH", reply, 4)
    if got_address != address or got_length != length:
        raise errors.RadioError(
            "The %s returned %i bytes at 0x%05x for a read of %i bytes at "
            "0x%05x." % (radio.MODEL, got_length, got_address, length,
                         address))
    return reply[12:12 + length]


def _read_range(radio, image, start, length, status=None):
    offset = start
    while offset < start + length:
        size = min(BLOCK, start + length - offset)
        image[offset:offset + size] = read_block(radio, offset, size)
        offset += size
        if status is not None:
            status.cur += 1
            radio.status_fn(status)


def _dcs_code(value):
    return int("%o" % (value & 0x1FF))


@directory.register
class QuanshengUVK10Pro(chirp_common.CloneModeRadio):
    """Quansheng UV-K10 Pro (CPS 0.57), read-only."""
    VENDOR = "Quansheng"
    MODEL = "UV-K10 Pro"
    BAUD_RATE = 38400
    NEWCHIRP_WRITE_DISABLED = True
    WANTS_DTR = False
    WANTS_RTS = False

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "NewChirp's UV-K10 Pro support is new and read-only. The "
            "connection and channel layout come from Quansheng's own "
            "programming software (UV-K10 Pro 0.57) and have not been "
            "checked on a radio yet. Please compare a few channels with the "
            "radio after reading and send a report.")
        prompts.pre_download = (
            "Connect the programming cable, turn the radio on, close the "
            "Quansheng CPS and any other program using the port, then click "
            "OK.")
        return prompts

    @classmethod
    def match_model(cls, filedata, filename):
        return False

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.memory_bounds = (1, CHANNELS)
        rf.has_bank = False
        rf.has_settings = False
        rf.has_ctone = True
        rf.has_cross = True
        rf.has_rx_dtcs = True
        rf.has_dtcs_polarity = True
        rf.has_tuning_step = False
        rf.has_comment = False
        rf.valid_modes = ["FM", "NFM", "AM", "CW"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = ["Tone->Tone", "DTCS->", "->DTCS", "Tone->DTCS",
                                "DTCS->Tone", "->Tone", "DTCS->DTCS"]
        rf.valid_duplexes = ["", "+", "-"]
        rf.valid_power_levels = POWER_LEVELS
        rf.valid_bands = BANDS
        rf.valid_name_length = 16
        rf.valid_characters = chirp_common.CHARSET_ASCII
        rf.valid_skips = ["", "S"]
        return rf

    def sync_in(self):
        status = chirp_common.Status()
        status.msg = "Connecting to %s..." % self.MODEL
        status.cur, status.max = 0, 8
        self.status_fn(status)
        info = connect(self)
        image = bytearray(b"\xFF" * IMAGE_SIZE)
        _read_range(self, image, FLAG_ADDR, CHANNELS)
        used = [i for i in range(CHANNELS) if image[FLAG_ADDR + i] < 7]
        status.msg = "Cloning from %s..." % self.MODEL
        status.cur, status.max = 0, max(1, len(used))
        self.status_fn(status)
        for index in used:
            _read_range(self, image, index * RECORD_SIZE, RECORD_SIZE, status)
        self._mmap = memmap.MemoryMapBytes(bytes(image))
        self.metadata = dict(self.metadata or {},
                             uvk10pro_firmware=info["firmware"])
        self.process_mmap()

    def process_mmap(self):
        if len(self._mmap.get_packed()) < IMAGE_SIZE:
            raise errors.RadioError("This is not a UV-K10 Pro image.")

    def get_raw_memory(self, number):
        start = (number - 1) * RECORD_SIZE
        return repr(self._mmap.get_packed()[start:start + RECORD_SIZE])

    def get_memory(self, number):
        data = self._mmap.get_packed()
        mem = chirp_common.Memory(number)
        flag = data[FLAG_ADDR + number - 1]
        record = data[(number - 1) * RECORD_SIZE:number * RECORD_SIZE]
        rx_freq = struct.unpack_from("<I", record, 0)[0]
        if flag >= 7 or rx_freq in (0, 0xFFFFFFFF):
            mem.empty = True
            return mem
        (diff,) = struct.unpack_from("<I", record, 4)
        (aprs_ptt, aprs_tx, rx_type, tx_type, direction, bandwidth, _step,
         encrypt, power, busy, reverse, dtmf_decode, pttid, demod, scanlist,
         squelch) = record[8:24]
        mem.freq = rx_freq * 10
        mem.duplex = {1: "+", 2: "-"}.get(direction, "")
        mem.offset = diff * 10 if mem.duplex else 0
        name = record[24:40].split(b"\x00")[0].split(b"\xFF")[0]
        mem.name = name.decode("gb2312", "replace").rstrip()
        rx_value, tx_value = struct.unpack_from("<II", record, 40)

        def tone(kind, value):
            if kind == 1:
                return ("Tone", value / 10.0, None)
            if kind in (2, 3):
                return ("DTCS", _dcs_code(value), "N" if kind == 2 else "R")
            return ("", None, None)

        chirp_common.split_tone_decode(mem, tone(tx_type, tx_value),
                                       tone(rx_type, rx_value))
        if demod == 1:
            mem.mode = "AM"
        elif demod == 2:
            mem.mode = "CW"
        else:
            mem.mode = "NFM" if bandwidth == 1 else "FM"
        mem.power = POWER_LEVELS[power] if power < 3 else POWER_LEVELS[0]
        mem.skip = "S" if scanlist == 0xFF else ""

        def choice(key, label, choices, value):
            index = value if value < len(choices) else 0
            return RadioSetting(key, label, RadioSettingValueList(
                choices, current_index=index))

        def flag(key, label, value):
            return RadioSetting(key, label,
                                RadioSettingValueBoolean(bool(value)))

        extra = RadioSettingGroup("extra", "Extra")
        extra.append(choice("scanlist", "Scan list", SCANLIST_CHOICES,
                            33 if scanlist == 0xFF else min(scanlist, 32)))
        extra.append(choice("squelch", "Squelch", SQUELCH_CHOICES, squelch))
        extra.append(flag("busy", "Busy lockout", busy))
        extra.append(flag("reverse", "Frequency reverse", reverse))
        extra.append(choice("encrypt", "Scrambler", ENCRYPT_CHOICES, encrypt))
        extra.append(flag("dtmf_decode", "Signalling decode", dtmf_decode))
        extra.append(choice("pttid", "PTT ID", PTTID_CHOICES, pttid))
        extra.append(choice("signal", "Signalling", SIGNAL_CHOICES,
                            record[60]))
        extra.append(choice("aprs_ptt", "APRS PTT", APRS_PTT_CHOICES,
                            aprs_ptt))
        extra.append(choice("aprs_tx", "APRS TX channel", APRS_TX_CHOICES,
                            aprs_tx))
        mem.extra = extra
        return mem

    def get_settings(self):
        return RadioSettings()

    def sync_out(self):
        raise errors.RadioError(
            "%s support is read-only until a read has been checked against "
            "a real radio." % self.MODEL)

    def set_memory(self, memory):
        raise errors.RadioError("%s support is read-only." % self.MODEL)
