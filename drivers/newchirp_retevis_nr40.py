# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Retevis NR40 (UHF DMR/analog, 128 channels), read-only.

Transport and layout recovered statically from Retevis's own programming
software, RetevisCps Client V1.3.8 ("NR40-Programming-Software.zip"; see
docs/RETEVIS_NR40_PROTOCOL.md):

- 115200 8N1, no flow control.
- RDTP frames, the family CHIRP's retevis_ha1g driver uses:
  "RDTP" 01 00*7 | u16 len (payload + 6) | type | code | u16 index |
  u16 count | payload | CRC-16/ARC (LE) over everything before it | FF.
- Handshake: type 0, code 0, payload 32 zero bytes + 00 + 8-byte read
  password (zeros when none). Reply type 0 code 1 with "NR40" at byte 20;
  byte 20 = 01 means the password was refused.
- Read: for each region type the CPS reads (3, 4, 5, 6, 7, 8, 9, 11, 13,
  20, 30, 32, 33, 34, 35, 36, 37) request page 0..count-1 with code 2 and
  a u16 page index; the reply has code 3, the page count at bytes 18-19
  and the data at 20..-3. The CPS places each region at a fixed offset of
  its NewProgramData structure, which is this driver's image layout.
- Finish: type 111 (0x6F), code 0, payload 00 00 (the CPS's exit/reboot).

Writing is disabled. The CPS rewrites sixteen regions, several truncated
to lengths computed from counters in the GroupNumberInfo region, and its
own zone and settings lengths disagree with its structures (292 vs 296
bytes per zone, 420 vs 436 bytes of settings). That cannot be reproduced
safely without an OEM capture or a confirmed read from a real radio.
"""

import logging
import struct
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import (
    RadioSetting, RadioSettingGroup, RadioSettings,
    RadioSettingValueString)

LOG = logging.getLogger(__name__)

BAUD_RATE = 115200
HEADER = b"RDTP\x01" + b"\x00" * 7
MODEL_ID = b"NR40"

HANDSHAKE_ATTEMPTS = 15        # Handshake(): i < 15
HANDSHAKE_TIMEOUT = 1.0        # HandShakeDone(): 10 x 100 ms
HANDSHAKE_DELAY = 0.06         # Task.Delay(60) between attempts
PAGE_ATTEMPTS = 5              # ReadAllBytes(): sendNum < 5
PAGE_TIMEOUT = 2.5             # 50 x 50 ms per attempt
EXIT_TYPE = 111                # GetStepReadStr(111, 0, 0)

# (type, image offset, slot length): NewCloneTypeEnum values in the order
# NR40Cps.NewRead() requests them, NewFileAddrReadEnum offsets, and the
# size of the matching NewProgramData field.
REGIONS = (
    ("ModeInfo", 3, 14, 68),
    ("VerInfo", 4, 82, 10),
    ("GroupNumberInfo", 5, 92, 80),
    ("CommSetting", 6, 172, 436),
    ("ZoneData", 7, 608, 592),
    ("ChannelData", 8, 1200, 32832),
    ("VFOChannelData", 9, 34032, 128),
    ("ScanData", 11, 100686, 72000),
    ("EmergencyData", 13, 189102, 2304),
    ("WorkAlone", 20, 189070, 32),
    ("RadioIDData", 30, 34176, 8222),
    ("ConcatData", 32, 42398, 23040),
    ("RxGroupListData", 33, 65438, 17408),
    ("BasicDMR", 34, 34160, 16),
    ("EncryptListData", 35, 82846, 2048),
    ("QuickTextData", 36, 84894, 3200),
    ("OneTouchCall", 37, 191406, 144),
)
IMAGE_SIZE = 191550             # NewFileAddrReadEnum.APRSInfo

CHANNEL_REGION = 1200
CHANNEL_BITMAP = 64             # 512 bits; a clear bit marks a used slot
CHANNEL_SIZE = 64               # sizeof(StChanel)
CHANNEL_COUNT = 128             # the CPS adds and shows at most 128

CHANNEL_TYPES = ["Analog", "Digital", "Mixed analog", "Mixed digital"]
POWER_LEVELS = [chirp_common.PowerLevel("Low", watts=1),
                chirp_common.PowerLevel("High", watts=2)]
BUSY_LOCK = ["Always", "Channel free", "Color code / tone mismatch", "3"]
REVERSAL = ["Off", "Offline/talkaround", "Reversal", "3"]


def crc16_arc(data):
    """CRCUtil.getCRCBytes: table 0xA001, initial value 0."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def build_frame(frame_type, code, index, count, payload):
    body = (HEADER + struct.pack("<HBBHH", len(payload) + 6, frame_type,
                                 code, index, count) + bytes(payload))
    return body + struct.pack("<H", crc16_arc(body)) + b"\xFF"


def handshake_frame(password=b""):
    """NR40Cps.StartHandshake with PasswordUtil.GetPwd(read)."""
    pwd = bytes(password)[:8].ljust(8, b"\x00")
    return build_frame(0, 0, 0, 1, b"\x00" * 32 + b"\x00" + pwd)


def read_frame(frame_type, page):
    """RDTP_RRCP_ReadAndWrite.GetStepReadStr(type, page)."""
    return build_frame(frame_type, 2, 0, 1, struct.pack("<H", page))


def exit_frame():
    return build_frame(EXIT_TYPE, 0, 0, 1, b"\x00\x00")


def _write(radio, data):
    try:
        radio.pipe.write(data)
    except Exception as exc:
        raise errors.RadioError(
            "Could not send to the Retevis NR40: %s" % exc) from exc


def _read_frame(radio, timeout):
    """Read one CRC-checked RDTP frame, or return None on timeout."""
    deadline = time.monotonic() + timeout
    buf = bytearray()
    want = 14
    while time.monotonic() < deadline:
        chunk = radio.pipe.read(want - len(buf))
        if chunk:
            buf.extend(chunk)
        if len(buf) >= 4 and not buf.startswith(b"RDTP"):
            # Resynchronise on the next frame header.
            start = buf.find(b"RDTP", 1)
            del buf[:start if start > 0 else len(buf)]
            want = 14
            continue
        if len(buf) >= 14 and want == 14:
            length = struct.unpack_from("<H", buf, 12)[0]
            if length < 6:
                raise errors.RadioError(
                    "The Retevis NR40 sent a frame with length %i." % length)
            want = 14 + length + 3
        if len(buf) >= want and want > 14:
            frame = bytes(buf[:want])
            crc = struct.unpack_from("<H", frame, want - 3)[0]
            if crc != crc16_arc(frame[:-3]):
                raise errors.RadioError(
                    "Checksum error in a frame from the Retevis NR40.")
            return frame
    return None


def _handshake(radio):
    reply = None
    for attempt in range(HANDSHAKE_ATTEMPTS):
        if attempt:
            time.sleep(HANDSHAKE_DELAY)
        _write(radio, handshake_frame())
        reply = _read_frame(radio, HANDSHAKE_TIMEOUT)
        if reply is not None and reply[14] == 0 and reply[15] == 1:
            break
        reply = None
    if reply is None:
        raise errors.RadioNoResponse(
            "The Retevis NR40 did not answer the programming handshake. "
            "Check that the radio is on, the cable is fully inserted, and "
            "that the Retevis software is closed.")
    if len(reply) > 20 and reply[20] == 1:
        raise errors.RadioError(
            "The Retevis NR40 has a read password. NewChirp cannot send a "
            "password yet; remove it with the Retevis software and try "
            "again.")
    model = reply[20:24]
    if model != MODEL_ID:
        raise errors.RadioError(
            "The radio identified itself as %r, not as a Retevis NR40. "
            "Choose the model that matches the radio." %
            reply[20:36].rstrip(b"\x00").decode("ascii", "replace"))
    return reply


def _read_region(radio, frame_type, status):
    data = bytearray()
    count = 1
    page = 0
    while page < count:
        reply = None
        for _attempt in range(PAGE_ATTEMPTS):
            _write(radio, read_frame(frame_type, page))
            reply = _read_frame(radio, PAGE_TIMEOUT)
            if reply is not None:
                break
        if reply is None:
            raise errors.RadioError(
                "The Retevis NR40 did not answer the read of region %i "
                "page %i." % (frame_type, page))
        if reply[14] != frame_type or reply[15] != 3:
            # The CPS accepts any checked frame as the end of the page but
            # only keeps data from a type/code-3 reply.
            LOG.warning("NR40 region %i page %i: unexpected reply %02x/%02x",
                        frame_type, page, reply[14], reply[15])
            break
        count = struct.unpack_from("<H", reply, 18)[0]
        data.extend(reply[20:-3])
        status.cur += 1
        radio.status_fn(status)
        page += 1
    return bytes(data)


def do_download(radio):
    radio.pipe.baudrate = BAUD_RATE
    radio.pipe.timeout = 0.25
    status = chirp_common.Status()
    status.msg = "Cloning from radio"
    status.cur = 0
    status.max = 40
    radio.status_fn(status)

    reset = getattr(radio.pipe, "reset_input_buffer", None)
    if reset is not None:
        reset()
    _handshake(radio)
    image = bytearray(IMAGE_SIZE)
    lengths = {}
    try:
        for name, frame_type, offset, size in REGIONS:
            data = _read_region(radio, frame_type, status)
            lengths[name] = len(data)
            if len(data) > size:
                LOG.warning("NR40 region %s: %i bytes, keeping %i",
                            name, len(data), size)
            image[offset:offset + min(size, len(data))] = data[:size]
    finally:
        try:
            _write(radio, exit_frame())
        except errors.RadioError:
            LOG.warning("NR40: could not send the exit command")
    if lengths.get("ChannelData", 0) < CHANNEL_BITMAP:
        raise errors.RadioError(
            "The Retevis NR40 returned no channel data.")
    radio.metadata = dict(radio.metadata or {},
                          nr40_region_lengths=lengths)
    return memmap.MemoryMapBytes(bytes(image))


def _ascii(raw):
    """NR40CpsUtil.Get_ValidAliasStr, ASCII part."""
    out = []
    for byte in raw:
        if not 32 <= byte <= 127:
            break
        out.append(chr(byte))
    return "".join(out).rstrip()


def _tone(kind, code):
    """Get_NewDecodeSubaudioStr / Get_NewEncodeSubaudioStr."""
    if kind == 1:
        return ("Tone", code / 10.0, None)
    if kind in (2, 3):
        return ("DTCS", int("%o" % (code & 0x1FF)), "N" if kind == 2 else "R")
    return ("", None, None)


@directory.register
class RetevisNR40(chirp_common.CloneModeRadio):
    """Retevis NR40 (RetevisCps Client V1.3.8)."""
    VENDOR = "Retevis"
    MODEL = "NR40"
    BAUD_RATE = BAUD_RATE
    NEWCHIRP_WRITE_DISABLED = True

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "NewChirp's Retevis NR40 support is new and read-only. The "
            "connection sequence and channel layout come from Retevis's own "
            "programming software and have not been checked on a real radio "
            "yet. Please compare a few channels with the radio after "
            "reading and send a report.")
        prompts.pre_download = (
            "Connect the programming cable to the radio, turn it on, close "
            "the Retevis software and any other program using the port, "
            "then click OK.")
        return prompts

    @classmethod
    def match_model(cls, filedata, filename):
        return False

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.memory_bounds = (1, CHANNEL_COUNT)
        rf.has_bank = False
        rf.has_ctone = True
        rf.has_rx_dtcs = True
        rf.has_cross = True
        rf.has_dtcs_polarity = True
        rf.has_tuning_step = False
        # Frequencies are stored in 10 Hz units; CHIRP's default step list
        # (5 kHz and up) refused 6.25/12.5 kHz channels such as
        # PMR446 446.00625 (mailbox UID 1721).
        rf.valid_tuning_steps = [2.5, 5.0, 6.25, 10.0, 12.5, 20.0, 25.0, 30.0, 50.0, 100.0]
        rf.has_settings = False
        rf.has_comment = False
        rf.valid_modes = ["FM", "NFM", "DMR"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = ["Tone->Tone", "DTCS->", "->DTCS", "Tone->DTCS",
                                "DTCS->Tone", "->Tone", "DTCS->DTCS"]
        rf.valid_duplexes = ["", "-", "+", "split", "off"]
        rf.valid_power_levels = POWER_LEVELS
        rf.valid_name_length = 16
        rf.valid_characters = "".join(chr(x) for x in range(32, 127))
        rf.valid_skips = []
        rf.valid_bands = [(136000000, 174000000), (400000000, 480000000)]
        rf.can_odd_split = True
        return rf

    def sync_in(self):
        try:
            self._mmap = do_download(self)
        except errors.RadioError:
            raise
        except Exception as exc:
            LOG.exception("NR40 download failed")
            raise errors.RadioError(
                "Failed to communicate with the Retevis NR40: %s" % exc)
        self.process_mmap()

    def sync_out(self):
        raise errors.RadioError(
            "Retevis NR40 support is read-only until a read has been "
            "checked against a real radio.")

    def process_mmap(self):
        self._data = self._mmap.get_packed()

    def _slot(self, number):
        offset = CHANNEL_REGION + CHANNEL_BITMAP + (number - 1) * CHANNEL_SIZE
        return self._data[offset:offset + CHANNEL_SIZE]

    def _used(self, number):
        index = number - 1
        bits = self._data[CHANNEL_REGION + index // 8]
        return not bits & (1 << (index % 8))

    def get_raw_memory(self, number):
        return self._slot(number).hex(" ")

    def get_settings(self):
        return RadioSettings()

    def set_memory(self, memory):
        raise errors.RadioError("Retevis NR40 support is read-only.")

    def get_memory(self, number):
        mem = chirp_common.Memory()
        mem.number = number
        raw = self._slot(number)
        if not self._used(number):
            mem.empty = True
            return mem

        (rx, tx, _adj, _rvd, _tot, _pre, _rekey, _reset, scanlist,
         flag1, flag2, flag3, flag4, flag5, _rxsig, _txsig, _anaemg,
         dec_code, enc_code) = struct.unpack_from(
            "<IIhBBBBBBBBBBBBBBHH", raw, 16)
        (flag6, flag7, radio_id, _gps, tx_contact, _scr, func1bit,
         _enctype, _enckey, rx_group) = struct.unpack_from(
            "<BBBHHBBBBB", raw, 51)

        mem.name = _ascii(raw[0:16])
        mem.freq = rx * 10
        tx_hz = tx * 10
        ch_type = flag1 & 3
        tx_prohibit = bool(flag2 & 0x02)
        if tx_prohibit:
            mem.duplex = "off"
        elif tx_hz == mem.freq:
            mem.duplex = ""
        elif abs(tx_hz - mem.freq) > 70000000 or not tx_hz:
            mem.duplex = "split"
            mem.offset = tx_hz
        else:
            mem.duplex = "+" if tx_hz > mem.freq else "-"
            mem.offset = abs(tx_hz - mem.freq)

        power = (flag1 >> 2) & 3
        mem.power = POWER_LEVELS[1 if power else 0]
        wide = (flag5 >> 6) & 3
        if ch_type in (1, 3):
            mem.mode = "DMR"
        else:
            mem.mode = "FM" if wide == 1 else "NFM"
            chirp_common.split_tone_decode(
                mem, _tone(flag4 & 3, enc_code), _tone(flag3 & 3, dec_code))

        contact = ((func1bit & 7) << 16) | tx_contact
        mem.extra = RadioSettingGroup("extra", "Extra")
        for key, label, value in (
                ("chtype", "Channel type", CHANNEL_TYPES[ch_type]),
                ("scanlist", "Scan list",
                 str(scanlist) if scanlist else "None"),
                ("busylock", "Busy lock", BUSY_LOCK[(flag1 >> 4) & 3]),
                ("reversal", "Talkaround/reversal",
                 REVERSAL[(flag1 >> 6) & 3]),
                ("txprohibit", "TX prohibit", "Yes" if tx_prohibit else "No"),
                ("colorcode", "Color code", str(flag6 & 0x0F)),
                ("timeslot", "Time slot",
                 "TS2" if flag7 & 0x40 else "TS1"),
                ("txcontact", "TX contact", str(contact)),
                ("rxgroup", "RX group list", str(rx_group)),
                ("radioid", "Radio ID", str(radio_id)),
                ("encrypt", "Encryption", "On" if flag7 & 0x80 else "Off")):
            setting = RadioSetting(key, label,
                                   RadioSettingValueString(
                                       0, 32, value, autopad=False))
            setting.set_doc("Read-only (raw from the radio)")
            mem.extra.append(setting)
        return mem
