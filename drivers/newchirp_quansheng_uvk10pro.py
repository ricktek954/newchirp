# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Quansheng UV-K10 Pro (999 channels).

Transport and layout recovered from Quansheng's own CPS, "UV-K10 Pro
0.57" (docs/QUANSHENG_UVK10PRO_PROTOCOL.md):

- 38400 8N1, DTR and RTS off
- frames AB CD <u16 len> <body> <u16 CRC-16/X-25> DC BA; body and CRC are
  XORed with the UV-K5's 16-byte key
- connect: message 700 (magic code, UTC time) -> 701 (firmware version,
  password flag, parameter version)
- read: message 707 (u32 address, u16 length <= 128, magic) -> 708
  (address, length, data)
- write: message 709 (u32 address, u16 length, magic, 128 data bytes) ->
  710; then message 1501 reboots the radio
- channel-in-use table at 0x11000 (999 bytes, band index 0-6, FF empty);
  64-byte channel records from 0x0000

The CPS reads only the channels the table marks, so this driver does the
same and stores a 0x11400-byte image (channels and table; everything else
FF). Writing (experimental) follows the CPS's WriteChannel(): every
channel the table marks, one 64-byte write each, then the 1024-byte table,
then a reboot. Nothing outside 0x00000-0x113FF is written. A CPS backup
(.dat, the CPS's raw 880,640-byte memory image) opens as an image.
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
MSG_WRITE_REQ = 709
MSG_WRITE_RSP = 710
MSG_REBOOT_REQ = 1501

CHANNELS = 999
RECORD_SIZE = 64
FLAG_ADDR = 0x11000
IMAGE_SIZE = 0x11400
# The CPS writes the in-use table as 1024 bytes: 999 channel bytes, the
# seven VFO band indices 0-6 (GetChannelFlagParam) and FF padding.
FLAG_WRITE_SIZE = 1024
FLAG_TAIL = bytes(range(7)) + b"\xFF" * (FLAG_WRITE_SIZE - CHANNELS - 7)
# main.CpsData: the CPS's whole memory image, saved as-is as a .dat file.
DAT_SIZE = 880640
BLOCK = 128
EXPECTED_PARAMS_VERSION = 0

CONNECT_ATTEMPTS = 3
CONNECT_TIMEOUT = 1.0
READ_ATTEMPTS = 2
READ_TIMEOUT = 2.0
# protocol_struct.Write(): one attempt, 1 s for the 710 reply.
WRITE_ATTEMPTS = 1
WRITE_TIMEOUT = 1.0
# wfm_progress: Thread.Sleep(1000), reboot, Thread.Sleep(500).
PRE_REBOOT_DELAY = 1.0
POST_REBOOT_DELAY = 0.5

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
# param_string.CtcssString / DcsString in the CPS: CHIRP's 50 tones plus
# 63.0 Hz, and 107 DCS codes.
CTCSS_TONES = [63.0] + list(chirp_common.TONES)
DCS_CODES = [
    17, 23, 25, 26, 31, 32, 36, 43, 47, 50, 51, 53, 54, 65, 71, 72, 73, 74,
    114, 115, 116, 122, 125, 131, 132, 134, 143, 145, 152, 155, 156, 162,
    165, 172, 174, 205, 212, 223, 225, 226, 243, 244, 245, 246, 251, 252,
    255, 261, 263, 265, 266, 271, 274, 306, 311, 315, 325, 331, 332, 343,
    346, 351, 356, 364, 365, 371, 411, 412, 413, 423, 431, 432, 445, 446,
    452, 454, 455, 462, 464, 465, 466, 503, 506, 516, 523, 526, 532, 546,
    565, 606, 612, 624, 627, 631, 632, 645, 654, 662, 664, 703, 712, 723,
    731, 732, 734, 743, 754]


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


def write_block(radio, address, data):
    """One 709 write as protocol_struct.Write() sends it.

    The data field is always 128 bytes (zero padded) and the header's
    length field is 12, exactly as the CPS's MSG_CALMS_ParaWriteReq. The
    CPS sends it once and accepts any 710 reply; so does this driver.
    """
    if not 0 < len(data) <= BLOCK:
        raise errors.RadioError("Internal error: bad write length %i."
                                % len(data))
    body = struct.pack("<HHIHBBI", MSG_WRITE_REQ, 12, address, len(data),
                       0, 0, radio._magic) + bytes(data).ljust(BLOCK, b"\x00")
    reply, _heard = _exchange(radio, body, MSG_WRITE_RSP, WRITE_TIMEOUT,
                              WRITE_ATTEMPTS)
    if reply is None:
        raise errors.RadioError(
            "The %s did not confirm the write at address 0x%05x. The radio "
            "may hold a mix of old and new channels: read it again, check, "
            "and write once more." % (radio.MODEL, address))


def reboot(radio):
    body = struct.pack("<HH", MSG_REBOOT_REQ, 0)
    radio.pipe.write(make_frame(body))


def _dcs_code(value):
    return int("%o" % (value & 0x1FF))


def _dcs_value(code):
    # cps_convert.conver_qt_dcs: the three octal digits as a number
    return int(str(code), 8)


def band_index(freq_10hz):
    """GetChnFreqRang(): first of the seven bands holding the frequency."""
    for index, (low, high) in enumerate(BANDS):
        if low // 10 <= freq_10hz <= high // 10:
            return index
    return None


def is_dat_image(data):
    """True for a UV-K10 Pro CPS .dat backup (raw CpsData)."""
    if len(data) != DAT_SIZE:
        return False
    table = data[FLAG_ADDR:FLAG_ADDR + FLAG_WRITE_SIZE]
    if table[CHANNELS:] != FLAG_TAIL:
        return False
    return all(b < 7 or b == 0xFF for b in table[:CHANNELS])


@directory.register
class QuanshengUVK10Pro(chirp_common.CloneModeRadio):
    """Quansheng UV-K10 Pro (CPS 0.57); channel writing is experimental."""
    VENDOR = "Quansheng"
    MODEL = "UV-K10 Pro"
    BAUD_RATE = 38400
    WANTS_DTR = False
    WANTS_RTS = False

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "NewChirp's UV-K10 Pro support is new. Reading has been checked "
            "on radios; writing channels follows Quansheng's own programming "
            "software (UV-K10 Pro 0.57) but has not yet been confirmed on a "
            "radio. Save a backup (Quansheng CPS .dat or a NewChirp image) "
            "before writing. Only channels are written; radio settings, "
            "scan lists, VFOs and APRS are left as they are.")
        prompts.pre_download = (
            "Connect the programming cable, turn the radio on, close the "
            "Quansheng CPS and any other program using the port, then click "
            "OK.")
        prompts.pre_upload = (
            "Connect the programming cable, turn the radio on, close the "
            "Quansheng CPS and any other program using the port, then click "
            "OK. The radio restarts by itself when the write is finished.")
        return prompts

    @classmethod
    def match_model(cls, filedata, filename):
        # A Quansheng CPS backup (.dat) is the CPS's raw memory image at
        # radio addresses, so it opens directly.
        return is_dat_image(filedata)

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
        # The record stores the frequency in 10 Hz units with no step
        # rule (the CPS saves PMR 446.05625 as-is). CHIRP's default step
        # list lacks 6.25/12.5 kHz and refused it (owner report, mailbox
        # UID 1629).
        rf.has_nostep_tuning = True
        rf.has_comment = False
        rf.valid_modes = ["FM", "NFM", "AM", "CW"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = ["Tone->Tone", "DTCS->", "->DTCS", "Tone->DTCS",
                                "DTCS->Tone", "->Tone", "DTCS->DTCS"]
        rf.valid_tones = CTCSS_TONES
        rf.valid_dtcs_codes = DCS_CODES
        rf.valid_duplexes = ["", "+", "-", "split"]
        rf.can_odd_split = True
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
        return repr(self._mmap.get(start, RECORD_SIZE))

    def get_memory(self, number):
        mem = chirp_common.Memory(number)
        flag = self._mmap.get(FLAG_ADDR + number - 1, 1)[0]
        record = self._mmap.get((number - 1) * RECORD_SIZE, RECORD_SIZE)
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

    def validate_memory(self, mem):
        msgs = super().validate_memory(mem)
        if mem.empty:
            return msgs
        tx = self._tx_freq(mem)
        if band_index((tx + 5) // 10) is None:
            msgs.append(chirp_common.ValidationError(
                "Transmit frequency %s is outside the UV-K10 Pro's bands." %
                chirp_common.format_freq(tx)))
        return msgs

    @staticmethod
    def _tx_freq(mem):
        if mem.duplex == "+":
            return mem.freq + mem.offset
        if mem.duplex == "-":
            return mem.freq - mem.offset
        if mem.duplex == "split":
            return mem.offset
        return mem.freq

    def set_memory(self, mem):
        index = mem.number - 1
        start = index * RECORD_SIZE
        if mem.empty:
            # The CPS marks the slot FF in the table and does not write the
            # record; the image shows it as FF, like a CPS .dat.
            self._mmap[FLAG_ADDR + index] = b"\xFF"
            self._mmap[start] = b"\xFF" * RECORD_SIZE
            return

        old = self._mmap.get(start, RECORD_SIZE)
        was_used = self._mmap.get(FLAG_ADDR + index, 1)[0] < 7 and \
            struct.unpack_from("<I", old, 0)[0] not in (0, 0xFFFFFFFF)
        if was_used:
            # Keep every byte NewChirp does not edit (step, reserved
            # bytes, APRS RX switch) as the radio had it.
            record = bytearray(old)
        else:
            # cps_convert.convert_data() of the CPS's InitChannelInfo():
            # zeros except high power, no scan list and squelch 4.
            record = bytearray(RECORD_SIZE)
            record[0x10] = 1
            record[0x16] = 0xFF
            record[0x17] = 4

        rx = (mem.freq + 5) // 10
        tx = (self._tx_freq(mem) + 5) // 10
        band = band_index(rx)
        if band is None or band_index(tx) is None:
            raise errors.RadioError(
                "Channel %i: frequency outside the UV-K10 Pro's bands." %
                mem.number)
        struct.pack_into("<I", record, 0x00, rx)
        if tx == rx:
            # Radios store simplex channels entered on the keypad with a
            # leftover offset (UID 1401 image: 10 MHz, direction 0); keep
            # it. The CPS itself writes 0, which the radio also accepts.
            direction = 0
            diff = struct.unpack_from("<I", old, 4)[0] if was_used else 0
        elif tx > rx:
            direction, diff = 1, tx - rx
        else:
            direction, diff = 2, rx - tx
        struct.pack_into("<I", record, 0x04, diff)
        record[0x0C] = direction

        (txmode, txval, txpol), (rxmode, rxval, rxpol) = \
            chirp_common.split_tone_encode(mem)

        def tone(mode, value, pol):
            if mode == "Tone":
                return 1, int(round(value * 10))
            if mode == "DTCS":
                return (3 if pol == "R" else 2), _dcs_value(value)
            return 0, 0

        tx_type, tx_value = tone(txmode, txval, txpol)
        rx_type, rx_value = tone(rxmode, rxval, rxpol)
        record[0x0A], record[0x0B] = rx_type, tx_type
        struct.pack_into("<II", record, 0x28, rx_value, tx_value)

        if mem.mode == "AM":
            record[0x15] = 1
        elif mem.mode == "CW":
            record[0x15] = 2
        else:
            record[0x15] = 0
            record[0x0D] = 1 if mem.mode == "NFM" else 0

        if mem.power in POWER_LEVELS:
            record[0x10] = POWER_LEVELS.index(mem.power)

        name = mem.name.rstrip()
        old_name = old[24:40].split(b"\x00")[0].split(b"\xFF")[0]
        if not (was_used and
                old_name.decode("gb2312", "replace").rstrip() == name):
            # The CPS writes the name in the Windows code page, zero
            # padded; NewChirp writes new names as ASCII.
            encoded = name.encode("ascii", "replace")[:16]
            record[24:40] = encoded.ljust(16, b"\x00")

        settings = {}
        for setting in (mem.extra or []):
            settings[setting.get_name()] = setting.value
        lists = {
            "squelch": (0x17, SQUELCH_CHOICES),
            "encrypt": (0x0F, ENCRYPT_CHOICES),
            "pttid": (0x14, PTTID_CHOICES),
            "signal": (0x3C, SIGNAL_CHOICES),
            "aprs_ptt": (0x08, APRS_PTT_CHOICES),
            "aprs_tx": (0x09, APRS_TX_CHOICES),
        }
        for key, (offset, choices) in lists.items():
            if key in settings and str(settings[key]) in choices:
                record[offset] = choices.index(str(settings[key]))
        for key, offset in (("busy", 0x11), ("reverse", 0x12),
                            ("dtmf_decode", 0x13)):
            if key in settings:
                record[offset] = 1 if bool(settings[key]) else 0
        if "scanlist" in settings and \
                str(settings["scanlist"]) in SCANLIST_CHOICES:
            choice = SCANLIST_CHOICES.index(str(settings["scanlist"]))
            record[0x16] = 0xFF if choice == 33 else choice
        # Skip decides whether the channel scans; the scan list setting
        # picks which list.
        if mem.skip == "S":
            record[0x16] = 0xFF
        elif record[0x16] == 0xFF:
            record[0x16] = 0

        self._mmap[start] = bytes(record)
        self._mmap[FLAG_ADDR + index] = bytes([band])

    def upload_plan(self):
        """The (address, data) writes the CPS's WriteChannel() would send."""
        data = bytearray(self._mmap.get_packed()[:IMAGE_SIZE])
        writes = []
        for index in range(CHANNELS):
            if data[FLAG_ADDR + index] >= 7:
                continue
            start = index * RECORD_SIZE
            record = bytes(data[start:start + RECORD_SIZE])
            if struct.unpack_from("<I", record, 0)[0] in (0, 0xFFFFFFFF):
                # Marked in use but holds no frequency: never send it.
                data[FLAG_ADDR + index] = 0xFF
                continue
            writes.append((start, record))
        table = bytes(data[FLAG_ADDR:FLAG_ADDR + CHANNELS]) + FLAG_TAIL
        for offset in range(0, FLAG_WRITE_SIZE, BLOCK):
            writes.append((FLAG_ADDR + offset, table[offset:offset + BLOCK]))
        for address, block in writes:
            in_channels = address + len(block) <= CHANNELS * RECORD_SIZE
            in_table = (FLAG_ADDR <= address and
                        address + len(block) <= FLAG_ADDR + FLAG_WRITE_SIZE)
            if not (in_channels or in_table):
                raise errors.RadioError(
                    "Internal error: refusing to write 0x%05x." % address)
        return writes

    def sync_out(self):
        writes = self.upload_plan()
        status = chirp_common.Status()
        status.msg = "Connecting to %s..." % self.MODEL
        status.cur, status.max = 0, len(writes)
        self.status_fn(status)
        connect(self)
        status.msg = "Cloning to %s..." % self.MODEL
        for address, block in writes:
            write_block(self, address, block)
            status.cur += 1
            self.status_fn(status)
        time.sleep(PRE_REBOOT_DELAY)
        reboot(self)
        time.sleep(POST_REBOOT_DELAY)
