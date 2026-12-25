# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Radtel RT-1000 Pro, read-only for now (Radtel RT-1000 Pro CPS).

Built from Radtel's own Windows programming software, decompiled and never
run: ``Radtel_RT-1000_Pro_CPS_260806.zip`` (V1.09, SHA-256
``afa7470c134255418d6a81e2a8658e0706c67f47509022ec66c9d5677fd54804``;
executable ``d1bd734958a70a1a3893142f42b1c52e5305d7d5b27116c9e0eaaf0b729d5543``)
and V1.06 ``Radtel_RT-1000_Pro_CPS_260611.zip``
(``eb13a5f61780bf5c12719ae9e427fa748778af62152b16475bb0db5d9f5c4cf2``),
from radtels.com/pages/software-download. The serial code is identical in
both. See docs/RADTEL_RT1000PRO_PROTOCOL.md.

Transport (``ProcessUartData``, ``TaskProcessPCUart``), 115200 8N1, DTR on,
RTS off:

* Connect ``34 52 05 10 9B`` -> ``06``; end ``34 52 05 EE 79`` (no reply).
* Read ``52 hi lo sum`` -> ``52 hi lo`` + 1024 bytes + sum, where ``hi lo``
  is the 1 KiB block number and sum is the 8-bit sum of the bytes before
  it. The CPS reads blocks 8, 16-63, 112, 120-247, 960-964, 1016-1019.
* Write (CPS order, after reading block 0 and block 8): ``op idx`` + 1024
  bytes + sum -> ``06`` for 0x90 x1 (settings, merged with the live block
  8), 0x91 x48 (channels), 0x92 x1, 0x93 x128 (zones), 0x98 x4, 0x99 x4.

The image is the CPS's own 1 MiB file layout (absolute addresses), with
blocks the CPS never reads left as FF. Writing is off: the CPS writes the
scan "Remove" flag to channel byte 3 bit 7 but reads it from bit 6, so
which one the radio honours needs a read of a channel the radio itself
set to skip.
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

BLOCK_SIZE = 0x400
IMAGE_SIZE = 0x100000
CMD_CONNECT = b"\x34\x52\x05\x10\x9B"
CMD_END = b"\x34\x52\x05\xEE\x79"
ACK = 0x06
READ_OP = 0x52
REFUSALS = (0xA4, 0x4A)      # accepted by the CPS parser, then ignored

READ_BLOCKS = ((8,) + tuple(range(16, 64)) + (112,) + tuple(range(120, 248))
               + tuple(range(960, 965)) + tuple(range(1016, 1020)))

# WriteForm / ProcessUartData state 3: (opcode, first image block, count).
WRITE_REGIONS = (
    (0x90, 8, 1),            # settings, merged with the radio's block 8
    (0x91, 16, 48),          # channels
    (0x92, 112, 1),          # unknown + VFO + second settings area
    (0x93, 120, 128),        # zones
    (0x98, 960, 4),          # broadcast presets (block 964 is never written)
    (0x99, 1016, 4),         # Bluetooth, GPS, APRS, block 1019
)

CFG = 0x2000
CFG_RADIO_OWNED = (960, 1024)    # always taken from the live block
CFG_PASSWORD = (0, 12)
CHAN_BASE = 0x4000
CHAN_SIZE = 48
CHANNELS = 1024
ZONE_BASE = 0x1E000
ZONE_SIZE = 520
ZONES = 250
ZONE_SLOTS = 250
ZONE_NAME = (6, 20)
NAME_LEN = 16

# CheckRxFreq / CheckTxFreq: 18-660 MHz and 840-1000 MHz, 10 Hz steps.
VALID_BANDS = [(18000000, 660000001), (840000000, 1000000001)]

POWER_LEVELS = [chirp_common.PowerLevel("Low", watts=1.0),
                chirp_common.PowerLevel("High", watts=5.0)]
RXTX = ["RX+TX", "Only RX", "Only TX"]
TAIL_TONES = ["Off", "55 Hz", "120\u00b0", "180\u00b0", "240\u00b0"]
BUSY_LOCK = ["Allow TX", "Carrier busy", "CTCSS/DCS busy"]
SCRAMBLER = ["Off"] + ["%i" % i for i in range(1, 9)]
TOT = ["Off", "5 s", "10 s", "15 s", "30 s"] + [
    "%i s" % (30 + 15 * i) for i in range(1, 39)]   # index 42 = 600 s

# New channel defaults (txtRxFreq_VisibleChanged): valid, colour code 1,
# High power, TOT 180 s, 55 Hz tail tone, channel ID 1.
NEW_CHANNEL = bytes([0x40, 0x10, 0x40 | 14, 0x01, 0x00]) + bytes(17) + \
    bytes([0x01, 0x00, 0x00, 0x00]) + bytes(6) + b"\xFF" * NAME_LEN

TIMEOUT = 3.0
READ_TRIES = 3


def sum8(data):
    return sum(data) & 0xFF


def read_request(block):
    frame = bytes([READ_OP, (block >> 8) & 0xFF, block & 0xFF])
    return frame + bytes([sum8(frame)])


def write_frame(opcode, index, payload):
    frame = bytes([opcode, (index >> 8) & 0xFF, index & 0xFF]) + bytes(payload)
    return frame + bytes([sum8(frame)])


def merge_settings(image_cfg, live_cfg):
    """The 0x90 payload, built as WriteForm does: the image's settings with
    the radio's own password (0-11) and bytes 960-1023, bytes 12-13 CD AB
    and bytes 14-15 FF."""
    out = bytearray(image_cfg)
    lo, hi = CFG_PASSWORD
    out[lo:hi] = live_cfg[lo:hi]
    lo, hi = CFG_RADIO_OWNED
    out[lo:hi] = live_cfg[lo:hi]
    out[12:14] = b"\xCD\xAB"
    out[14:16] = b"\xFF\xFF"
    return bytes(out)


def upload_frames(image, live_cfg):
    """Every write frame, in the CPS's order."""
    frames = []
    for opcode, first, count in WRITE_REGIONS:
        for index in range(count):
            start = (first + index) * BLOCK_SIZE
            payload = bytes(image[start:start + BLOCK_SIZE])
            if opcode == 0x90:
                payload = merge_settings(payload, live_cfg)
            frames.append(write_frame(opcode, index, payload))
    return frames


class _Link:
    def __init__(self, radio):
        self.pipe = radio.pipe

    def send(self, data):
        self.pipe.write(data)

    def _read(self, count, deadline):
        data = b""
        while len(data) < count and time.monotonic() < deadline:
            chunk = self.pipe.read(count - len(data))
            if chunk:
                data += chunk
        return data

    def clear(self):
        try:
            self.pipe.reset_input_buffer()
        except Exception:
            pass

    def expect_ack(self, what):
        deadline = time.monotonic() + TIMEOUT
        while time.monotonic() < deadline:
            byte = self._read(1, deadline)
            if not byte:
                break
            if byte[0] == ACK:
                return
            if byte[0] in REFUSALS:
                raise errors.RadioError(
                    "The radio answered %02X instead of OK to %s. Check that "
                    "the Radtel software is closed and try again." %
                    (byte[0], what))
            LOG.debug("Skipping %02X while waiting for ACK", byte[0])
        raise errors.RadioNoResponse(
            "The radio did not answer %s. Check the cable, that the radio "
            "is switched on, and that RT-1000 Pro is the selected model."
            % what)

    def read_block(self, block):
        """One block, re-requested on a timeout, a bad checksum or another
        block's number (reads change nothing in the radio)."""
        problem = "no reply"
        for attempt in range(READ_TRIES):
            self.clear()
            self.send(read_request(block))
            deadline = time.monotonic() + TIMEOUT
            # TaskProcessPCUart: skip bytes until a frame start.
            start = b""
            while time.monotonic() < deadline:
                start = self._read(1, deadline)
                if not start or start[0] == READ_OP:
                    break
                if start[0] in REFUSALS:
                    problem = "refusal %02X" % start[0]
                    start = b""
                    break
            if not start:
                LOG.debug("Block %i: %s (try %i)", block, problem,
                          attempt + 1)
                continue
            rest = self._read(BLOCK_SIZE + 3, deadline)
            frame = start + rest
            if len(frame) != BLOCK_SIZE + 4:
                problem = "%i of %i bytes" % (len(frame), BLOCK_SIZE + 4)
            elif frame[-1] != sum8(frame[:-1]):
                problem = "bad checksum"
            elif (frame[1] << 8 | frame[2]) != block:
                problem = "block %i returned" % (frame[1] << 8 | frame[2])
            else:
                return frame[3:3 + BLOCK_SIZE]
            LOG.debug("Block %i: %s (try %i)", block, problem, attempt + 1)
        raise errors.RadioError(
            "The radio stopped answering at block %i (%s). Switch it off "
            "and on and read again." % (block, problem))


def _status(radio, msg, cur, total):
    status = chirp_common.Status()
    status.msg = msg
    status.cur = cur
    status.max = total
    radio.status_fn(status)


def do_download(radio):
    link = _Link(radio)
    link.clear()
    link.send(CMD_CONNECT)
    link.expect_ack("the connect command")
    image = bytearray(b"\xFF" * IMAGE_SIZE)
    try:
        for count, block in enumerate(READ_BLOCKS, start=1):
            start = block * BLOCK_SIZE
            image[start:start + BLOCK_SIZE] = link.read_block(block)
            _status(radio, "Cloning from radio...", count, len(READ_BLOCKS))
    finally:
        link.send(CMD_END)
    return memmap.MemoryMapBytes(bytes(image))


def do_upload(radio):
    """The CPS write sequence. Not reachable while writing is disabled."""
    link = _Link(radio)
    link.clear()
    link.send(CMD_CONNECT)
    link.expect_ack("the connect command")
    try:
        link.read_block(0)               # read and discarded, as the CPS does
        live_cfg = link.read_block(8)
        frames = upload_frames(radio.get_mmap().get_packed(), live_cfg)
        for count, frame in enumerate(frames, start=1):
            link.send(frame)
            link.expect_ack("write frame %i of %i" % (count, len(frames)))
            _status(radio, "Cloning to radio...", count, len(frames))
    finally:
        link.send(CMD_END)


def decode_tone(word):
    """SetSubaudio: 0x1000|Hz*10, 0x2000|code (DCS-N), 0x3000|code (DCS-I),
    code being the octal DCS number taken as binary."""
    kind = (word >> 12) & 0xF
    value = word & 0x0FFF
    if word in (0x0000, 0xFFFF) or not value:
        return "", None, None
    if kind == 1:
        return "Tone", value / 10.0, None
    if kind in (2, 3):
        code = int("%o" % value)
        if code in chirp_common.ALL_DTCS_CODES:
            return "DTCS", code, "N" if kind == 2 else "R"
    return "", None, None


def encode_tone(mode, value, polarity):
    if mode == "Tone":
        return 0x1000 | int(round(value * 10))
    if mode == "DTCS":
        return (0x3000 if polarity == "R" else 0x2000) | int(str(value), 8)
    return 0x0000


def _u32(raw, offset):
    return int.from_bytes(bytes(raw[offset:offset + 4]), "little")


def _u16(raw, offset):
    return int.from_bytes(bytes(raw[offset:offset + 2]), "little")


def decode_text(raw):
    raw = bytes(raw).split(b"\xFF", 1)[0].rstrip(b"\x00")
    try:
        text = raw.decode("gbk")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    return "".join(c if c.isprintable() else " " for c in text).rstrip()


def encode_text(text, length):
    data = text.rstrip()[:length].encode("ascii", "replace")
    return data + b"\xFF" * (length - len(data))


def channel_is_empty(raw):
    return (raw[0] >> 6) != 0b01


def skip_flag(raw):
    """"S" when the CPS's write bit (byte 3 bit 7) is set. Unconfirmed: the
    CPS reads bit 6 back, which also belongs to an old DMR field."""
    return "S" if raw[3] & 0x80 else ""


def decode_channel(number, raw):
    mem = chirp_common.Memory()
    mem.number = number
    if channel_is_empty(raw):
        mem.empty = True
        return mem
    rx = _u32(raw, 5) * 10
    tx = _u32(raw, 9) * 10
    rxtx = (raw[0] >> 4) & 0x3
    mem.freq = rx
    if rxtx == 1:
        mem.duplex = "off"
        mem.offset = 0
    elif tx == rx:
        mem.duplex = ""
        mem.offset = 0
    elif (abs(tx - rx) < 70000000
          and not chirp_common.is_split(VALID_BANDS, rx, tx)):
        mem.duplex = "+" if tx > rx else "-"
        mem.offset = abs(tx - rx)
    else:
        mem.duplex = "split"
        mem.offset = tx
    narrow = (raw[4] >> 6) & 0x3
    demod = (raw[4] >> 4) & 0x3
    if demod == 1:
        mem.mode = "NAM" if narrow else "AM"
    elif demod == 2:
        mem.mode = "USB"
    else:
        mem.mode = "NFM" if narrow else "FM"
    mem.power = POWER_LEVELS[1 if (raw[2] >> 6) & 0x3 else 0]
    mem.skip = skip_flag(raw)
    mem.name = decode_text(raw[32:48])
    chirp_common.split_tone_decode(
        mem, decode_tone(_u16(raw, 15)), decode_tone(_u16(raw, 13)))

    def choice(key, label, options, index):
        index = index if index < len(options) else 0
        mem.extra.append(RadioSetting(
            key, label, RadioSettingValueList(options, current_index=index)))

    mem.extra = RadioSettingGroup("extra", "Extra")
    choice("rxtx", "RX/TX", RXTX, rxtx)
    choice("tot", "Time-out timer", TOT, raw[2] & 0x3F)
    choice("tail", "Tail tone", TAIL_TONES, raw[3] & 0x7)
    choice("busy", "Busy lock", BUSY_LOCK, (raw[3] >> 3) & 0x3)
    choice("scrambler", "Scrambler", SCRAMBLER, raw[1] & 0xF)
    return mem


def encode_channel(mem, raw):
    """SaveCHData, for when writing is enabled: returns the 48 bytes."""
    if mem.empty:
        return b"\xFF" * CHAN_SIZE
    rec = bytearray(NEW_CHANNEL if channel_is_empty(raw) else raw)
    rx = mem.freq
    if mem.duplex == "+":
        tx = rx + mem.offset
    elif mem.duplex == "-":
        tx = rx - mem.offset
    elif mem.duplex == "split":
        tx = mem.offset
    elif mem.duplex == "off":
        tx = _u32(rec, 9) * 10 or rx    # the CPS never writes TX 0
    else:
        tx = rx
    rec[5:9] = (rx // 10).to_bytes(4, "little")
    rec[9:13] = (tx // 10).to_bytes(4, "little")
    rxtx = (rec[0] >> 4) & 0x3
    if mem.duplex == "off":
        rxtx = 1
    elif rxtx == 1:
        rxtx = 0
    narrow = 1 if mem.mode in ("NFM", "NAM") else 0
    demod = {"AM": 1, "NAM": 1, "USB": 2}.get(mem.mode, 0)
    if demod == 2:
        narrow = (rec[4] >> 6) & 0x3     # keep the radio's SSB bandwidth
    rec[4] = (narrow << 6) | (demod << 4) | (rec[4] & 0x0F)
    high = 0 if mem.power == POWER_LEVELS[0] else 1
    rec[2] = (high << 6) | (rec[2] & 0x3F)
    rec[3] = (rec[3] & 0x7F) | (0x80 if mem.skip == "S" else 0)
    ((txmode, txval, txpol),
     (rxmode, rxval, rxpol)) = chirp_common.split_tone_encode(mem)
    rec[13:15] = encode_tone(rxmode, rxval, rxpol).to_bytes(2, "little")
    rec[15:17] = encode_tone(txmode, txval, txpol).to_bytes(2, "little")
    rec[32:48] = encode_text(mem.name, NAME_LEN)
    for setting in mem.extra or []:
        key = setting.get_name()
        value = str(setting.value)
        if key == "rxtx" and mem.duplex != "off":
            rxtx = RXTX.index(value)
        elif key == "tot":
            rec[2] = (rec[2] & 0xC0) | TOT.index(value)
        elif key == "tail":
            rec[3] = (rec[3] & 0xF8) | TAIL_TONES.index(value)
        elif key == "busy":
            rec[3] = (rec[3] & 0xE7) | (BUSY_LOCK.index(value) << 3)
        elif key == "scrambler":
            rec[1] = (rec[1] & 0xF0) | SCRAMBLER.index(value)
    rec[0] = 0x40 | (rxtx << 4) | (rec[0] & 0x0F)
    return bytes(rec)


class RT1000ProZone(chirp_common.Bank):
    pass


class RT1000ProZoneModel(chirp_common.BankModel):
    """The radio's 250 zones (SetZone): a 14-byte name, then 250 member
    slots holding 0-based channel numbers, FFFF for an empty slot."""

    def __init__(self, radio):
        super().__init__(radio, "Zones")

    def _zone(self, index):
        start = ZONE_BASE + index * ZONE_SIZE
        return self._radio.get_mmap()[start:start + ZONE_SIZE]

    def get_num_mappings(self):
        return ZONES

    def get_mappings(self):
        zones = []
        for index in range(ZONES):
            raw = self._zone(index)
            name = decode_text(raw[ZONE_NAME[0]:ZONE_NAME[1]])
            zones.append(RT1000ProZone(self, index, name or
                                       "Zone%i" % (index + 1)))
        return zones

    def zone_members(self, index):
        raw = self._zone(index)
        members = []
        for slot in range(ZONE_SLOTS):
            value = _u16(raw, 20 + slot * 2)
            if value != 0xFFFF and value < CHANNELS:
                members.append(value + 1)
        return members

    def get_mapping_memories(self, bank):
        return [self._radio.get_memory(n)
                for n in self.zone_members(bank.get_index())]

    def get_memory_mappings(self, memory):
        zones = self.get_mappings()
        return [zones[i] for i in range(ZONES)
                if memory.number in self.zone_members(i)]

    def add_memory_to_mapping(self, memory, bank):
        raise errors.RadioError("RT-1000 Pro support is read-only.")

    def remove_memory_from_mapping(self, memory, bank):
        raise errors.RadioError("RT-1000 Pro support is read-only.")


@directory.register
class RadtelRT1000Pro(chirp_common.CloneModeRadio,
                     chirp_common.ExperimentalRadio):
    """Radtel RT-1000 Pro, read-only until a read settles the skip bit."""

    VENDOR = "Radtel"
    MODEL = "RT-1000 Pro"
    BAUD_RATE = 115200
    WANTS_DTR = True
    WANTS_RTS = False
    NEWCHIRP_WRITE_DISABLED = True
    _memsize = IMAGE_SIZE

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "NewChirp's Radtel RT-1000 Pro support is new and read-only. "
            "It follows Radtel's own RT-1000 Pro software and has not yet "
            "been checked on a real radio. Writing stays off until a read "
            "has been checked. Please save the image you read and send a "
            "report.")
        prompts.info = (
            "Shows the 1024 channels (frequency, duplex, tones, mode, "
            "power, skip, 16-character name, RX/TX, time-out timer, tail "
            "tone, busy lock, scrambler) and the 250 zones as banks.")
        prompts.pre_download = (
            "Connect the RT-1000 Pro programming cable, switch the radio "
            "on, close the Radtel software, then click OK.")
        prompts.pre_upload = None
        return prompts

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.memory_bounds = (1, CHANNELS)
        rf.has_bank = True
        rf.has_bank_names = True
        rf.has_bank_index = False
        rf.has_ctone = True
        rf.has_cross = True
        rf.has_rx_dtcs = True
        rf.has_dtcs_polarity = True
        rf.has_tuning_step = False
        # Frequencies are stored in 10 Hz units; CHIRP's default step list
        # (5 kHz and up) refused 6.25/12.5 kHz channels such as
        # PMR446 446.00625 (mailbox UID 1721).
        rf.valid_tuning_steps = [2.5, 5.0, 6.25, 10.0, 12.5, 20.0, 25.0, 30.0, 50.0, 100.0]
        rf.has_settings = False
        rf.can_odd_split = True
        rf.valid_duplexes = ["", "+", "-", "split", "off"]
        rf.valid_modes = ["FM", "NFM", "AM", "NAM", "USB"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = ["Tone->Tone", "DTCS->", "->DTCS",
                                "Tone->DTCS", "DTCS->Tone", "->Tone",
                                "DTCS->DTCS"]
        rf.valid_dtcs_codes = list(chirp_common.ALL_DTCS_CODES)
        rf.valid_power_levels = POWER_LEVELS
        rf.valid_name_length = NAME_LEN
        rf.valid_characters = chirp_common.CHARSET_ASCII
        rf.valid_skips = ["", "S"]
        rf.valid_bands = VALID_BANDS
        return rf

    def sync_in(self):
        try:
            self._mmap = do_download(self)
        except errors.RadioError:
            raise
        except Exception as exc:
            LOG.exception("Download failed")
            raise errors.RadioError("Failed to read the radio: %s" % exc)
        self.process_mmap()

    def sync_out(self):
        raise errors.RadioError(
            "RT-1000 Pro support is read-only until a read has been checked "
            "against a real radio.")

    def process_mmap(self):
        self._zones = None

    def get_bank_model(self):
        if getattr(self, "_zones", None) is None:
            self._zones = RT1000ProZoneModel(self)
        return self._zones

    def _raw_channel(self, number):
        start = CHAN_BASE + (number - 1) * CHAN_SIZE
        return self._mmap[start:start + CHAN_SIZE]

    def get_raw_memory(self, number):
        return bytes(self._raw_channel(number)).hex(" ")

    def get_memory(self, number):
        return decode_channel(number, self._raw_channel(number))

    def set_memory(self, memory):
        raise errors.RadioError("RT-1000 Pro support is read-only.")
