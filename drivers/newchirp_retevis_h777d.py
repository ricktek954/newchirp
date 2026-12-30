# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental driver for the Retevis H777D (FRS and PMR446 versions).

Built from Retevis's own programming software, which uses the classic
UV-5R cable protocol on a 16-channel memory map. Evidence:
``H777D-Programming-Software(FRS).zip`` (SHA-256
``e98b080c4905fcd48aeaac8511983b94290fe0f5573ece241655e216c3914b27``) and
``H777D-Programming-Software(PMR).zip``
(``2874a7df2ed7d202d9f952d307458210cfb7d48de0f7ae4a0e310be21385b3f0``),
from retevis.com/downloads/software (2025-11-04). Their .NET programs
(internal name BF480) were decompiled, not run. See
docs/RETEVIS_H777D_PROTOCOL.md.

Transport (``SC_SendHand``, ``SC_Send02``, ``SC_Send06``, ``AFRW``,
``RW2_write``), 9600 8N1, DTR and RTS on:

* ``50 BB FF 20 12 07 25`` -> ``06`` (up to three tries), wait 300 ms,
  ``02`` -> 8 identification bytes, ``06`` -> ``06``.
* Read: ``S 00 00 40`` -> ``X 00 00 40`` + 64 bytes; then each further
  block as ``06 S hi lo 40`` -> ``06 X hi lo 40`` + 64 bytes; ``06`` at
  the end. Blocks 0x0000-0x00FF and 0x0800-0x10FF only.
* Write: ``X hi lo 10`` + 16 bytes -> ``06`` for the CPS's rows; an
  empty channel or name is ``X hi lo 01 FF`` -> ``06``; the CPS always
  ends with ``X 11 00 01 FF`` and ``X 18 00 01 FF``.
"""

import logging
import time

from chirp import bitwise, chirp_common, directory, errors, memmap
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettingValueBoolean,
    RadioSettingValueList,
)

LOG = logging.getLogger(__name__)

MAGIC = b"\x50\xBB\xFF\x20\x12\x07\x25"
ACK = b"\x06"
# SC_Send.SCsend1 also takes a 00 reply as success ("ToDouble(reply) == 0"),
# and an owner's PMR radio answers 00 to a written row (2026-12-29, mailbox
# UID 1918).
WRITE_OK = (ACK, b"\x00")
# SCsend1 clears both buffers and waits RwLatency + 15 ms (20 + 15 to start
# with) after each row before it looks for the reply.
WRITE_PAUSE = 0.035
BLOCK = 0x40
READ_RANGES = [(0x0000, 0x0100), (0x0800, 0x1100)]
IMAGE_SIZE = 0x1100
CHANNELS = 16
NAME_BASE = 0x1000
NAME_LEN = 12

# RW2_write.WriteWTdata: rows of 16 bytes, by row number (address / 16).
SETTINGS_ROWS = ([128] + list(range(160, 192)) + list(range(192, 208))
                 + list(range(224, 233)) + list(range(240, 247)))
CLOSING_FF = (0x1100, 0x1800)

# SC_CTCSS: CTCSS as frequency x 10; DCS 1-105 normal, 106-210 inverted.
DTCS = (23, 25, 26, 31, 32, 36, 43, 47, 51, 53, 54, 65, 71, 72, 73, 74,
        114, 115, 116, 122, 125, 131, 132, 134, 143, 145, 152, 155, 156,
        162, 165, 172, 174, 205, 212, 223, 225, 226, 243, 244, 245, 246,
        251, 252, 255, 261, 263, 265, 266, 271, 274, 306, 311, 315, 325,
        331, 332, 343, 346, 351, 356, 364, 365, 371, 411, 412, 413, 423,
        431, 432, 445, 446, 452, 454, 455, 462, 464, 465, 466, 503, 506,
        516, 523, 526, 532, 546, 565, 606, 612, 624, 627, 631, 632, 645,
        654, 662, 664, 703, 712, 723, 731, 732, 734, 743, 754)

MEM_FORMAT = """
#seekto 0x0000;
struct {
  lbcd rxfreq[4];
  lbcd txfreq[4];
  ul16 rxtone;
  ul16 txtone;
  u8 unknown12;
  u8 unknown13;
  u8 unknown14:5,
     scramble:1,
     nohop:1,
     lowpower:1;
  u8 unknown15:1,
     wide:1,
     unknown15b:2,
     bcl:1,
     scan:1,
     pttid:2;
} memory[16];

#seekto 0x1000;
struct {
  char name[12];
  u8 unused[4];
} names[16];
"""

PTTID = ["Off", "BOT", "EOT", "Both"]
POWER_LEVELS = [chirp_common.PowerLevel("High", watts=2.00),
                chirp_common.PowerLevel("Low", watts=0.50)]

# SC_Send.SCsend1 waits DT ms, then polls up to 500 x 1 ms.
TIMEOUT = 1.0


def _read_exact(radio, count):
    data = b""
    deadline = time.monotonic() + TIMEOUT
    while len(data) < count and time.monotonic() < deadline:
        chunk = radio.pipe.read(count - len(data))
        if chunk:
            data += chunk
    return data


def _send(radio, data):
    radio.pipe.write(data)


def _clean(radio):
    try:
        radio.pipe.reset_input_buffer()
    except Exception:
        pass


def _handshake(radio):
    """SC_SendHand, SC_Send02, SC_Send06."""
    for attempt in range(3):
        _clean(radio)
        _send(radio, MAGIC)
        if _read_exact(radio, 1) == ACK:
            break
        LOG.debug("No ACK to magic (attempt %i)", attempt + 1)
    else:
        raise errors.RadioNoResponse()
    time.sleep(0.3)
    _clean(radio)
    _send(radio, b"\x02")
    ident = _read_exact(radio, 8)
    if len(ident) < 8:
        raise errors.RadioError(
            "The radio acknowledged programming mode but sent only %i of "
            "8 identification bytes." % len(ident))
    LOG.info("H777D identification: %s", ident.hex())
    _clean(radio)
    _send(radio, ACK)
    if _read_exact(radio, 1) != ACK:
        raise errors.RadioError(
            "The radio did not confirm the programming session.")
    return ident


def _read_block(radio, addr, first):
    frame = b"S" + bytes([addr >> 8, addr & 0xFF, BLOCK])
    header = b"X" + frame[1:]
    if first:
        _send(radio, frame)
        reply = _read_exact(radio, 4 + BLOCK)
        if reply[:4] != header or len(reply) != 4 + BLOCK:
            raise errors.RadioError(
                "Unexpected reply to the read of block 0x%04X." % addr)
        return reply[4:]
    _send(radio, ACK + frame)
    reply = _read_exact(radio, 5 + BLOCK)
    if reply[:1] != ACK or reply[1:5] != header or len(reply) != 5 + BLOCK:
        raise errors.RadioError(
            "Unexpected reply to the read of block 0x%04X." % addr)
    return reply[5:]


def do_download(radio):
    radio._ident = _handshake(radio)
    image = bytearray(b"\xFF" * IMAGE_SIZE)
    status = chirp_common.Status()
    status.msg = "Cloning from radio..."
    status.max = sum((end - start) // BLOCK for start, end in READ_RANGES)
    status.cur = 0
    first = True
    for start, end in READ_RANGES:
        for addr in range(start, end, BLOCK):
            image[addr:addr + BLOCK] = _read_block(radio, addr, first)
            first = False
            status.cur += 1
            radio.status_fn(status)
    _send(radio, ACK)
    return memmap.MemoryMapBytes(bytes(image))


def _write_row(radio, addr, data):
    _clean(radio)
    _send(radio, b"X" + bytes([addr >> 8, addr & 0xFF, len(data)]) + data)
    time.sleep(WRITE_PAUSE)
    reply = _read_exact(radio, 1)
    if reply not in WRITE_OK:
        raise errors.RadioError(
            "The radio %s the write at 0x%04X. Some channels may already be "
            "written: turn the radio off and on and write again."
            % ("refused" if reply else "did not answer", addr))


def _channel_empty(raw):
    """A deleted channel starts with FF: the CPS deletes one by writing
    the single byte FF at its address (RW2_write.WriteFF)."""
    return raw[0] == 0xFF


def upload_plan(image):
    """The CPS's write list as (address, data) pairs."""
    plan = []
    for ch in range(CHANNELS):
        addr = ch * 16
        raw = image[addr:addr + 16]
        if ch > 0 and _channel_empty(raw):
            plan.append((addr, b"\xFF"))
        else:
            plan.append((addr, raw))
    for row in SETTINGS_ROWS:
        addr = row * 16
        plan.append((addr, image[addr:addr + 16]))
    for ch in range(CHANNELS):
        addr = NAME_BASE + ch * 16
        raw = image[addr:addr + 16]
        # Always the full row: the CPS writes one FF only for a name that
        # was all FF when read (CHacN 0), but an image cannot tell that
        # from a name cleared since, and one FF would leave the rest of
        # an old name in the radio. The row is the 16 bytes read.
        plan.append((addr, raw))
    for addr in CLOSING_FF:
        plan.append((addr, b"\xFF"))
    return plan


def do_upload(radio):
    radio._ident = _handshake(radio)
    plan = upload_plan(radio.get_mmap().get_packed())
    status = chirp_common.Status()
    status.msg = "Cloning to radio..."
    status.max = len(plan)
    status.cur = 0
    for addr, data in plan:
        _write_row(radio, addr, bytes(data))
        status.cur += 1
        radio.status_fn(status)


def _decode_tone(val):
    if val in (0, 0xFFFF):
        return "", None, None
    if 1 <= val <= 2 * len(DTCS):
        index = (val - 1) % len(DTCS)
        return "DTCS", DTCS[index], "N" if val <= len(DTCS) else "R"
    return "Tone", val / 10.0, None


def _encode_tone(mode, value, polarity):
    if mode == "Tone":
        return int(round(value * 10))
    if mode == "DTCS":
        index = DTCS.index(value) + 1
        return index if polarity == "N" else index + len(DTCS)
    return 0x0000      # SC_CTCSS CTCD0/CTCD1[0]: OFF is 00 00


@directory.register
class RetevisH777D(chirp_common.CloneModeRadio,
                   chirp_common.ExperimentalRadio):
    """Retevis H777D (FRS)."""

    VENDOR = "Retevis"
    MODEL = "H777D"
    BAUD_RATE = 9600
    WANTS_DTR = True
    WANTS_RTS = True
    _memsize = IMAGE_SIZE
    _power_locked = False

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "Experimental driver built from Retevis's H777D programming "
            "software and not yet checked on a real radio. Read first and "
            "keep the saved image before writing.")
        prompts.info = (
            "Edits the 16 channels: receive frequency (transmit follows "
            "it, as in Retevis's software), tones, power, PTT-ID, busy "
            "lockout, scan, scramble, frequency hopping and a 12-character "
            "name. Radio settings are kept as read.")
        prompts.pre_download = (
            "Connect the two-pin programming cable, then switch the radio "
            "on.")
        prompts.pre_upload = prompts.pre_download
        return prompts

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.memory_bounds = (1, CHANNELS)
        rf.has_bank = False
        rf.has_ctone = True
        rf.has_cross = False
        rf.has_rx_dtcs = True
        rf.has_dtcs_polarity = True
        rf.has_offset = False
        rf.has_tuning_step = False
        # Frequencies are stored in 10 Hz BCD; CHIRP's default step list
        # (5 kHz and up) refused 6.25/12.5 kHz channels such as
        # PMR446 446.00625 (mailbox UID 1721).
        rf.valid_tuning_steps = [2.5, 5.0, 6.25, 10.0, 12.5, 20.0, 25.0, 30.0, 50.0, 100.0]
        rf.has_settings = False
        rf.can_odd_split = False
        rf.valid_duplexes = [""]
        rf.valid_modes = ["FM", "NFM"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS"]
        rf.valid_dtcs_codes = list(DTCS)
        rf.valid_power_levels = POWER_LEVELS
        rf.valid_name_length = NAME_LEN
        rf.valid_characters = chirp_common.CHARSET_ASCII
        rf.valid_skips = ["", "S"]
        # Z_sub.FreqRangeCheck1: 136-174, 400-470 and 450-520 MHz.
        rf.valid_bands = [(136000000, 174000000), (400000000, 520000000)]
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
        try:
            do_upload(self)
        except errors.RadioError:
            raise
        except Exception as exc:
            LOG.exception("Upload failed")
            raise errors.RadioError("Failed to write the radio: %s" % exc)

    def process_mmap(self):
        self._memobj = bitwise.parse(MEM_FORMAT, self._mmap)

    def get_raw_memory(self, number):
        return repr(self._memobj.memory[number - 1])

    def get_memory(self, number):
        _mem = self._memobj.memory[number - 1]
        _name = self._memobj.names[number - 1]
        mem = chirp_common.Memory()
        mem.number = number
        if _channel_empty(_mem.get_raw()):
            mem.empty = True
            return mem
        mem.freq = int(_mem.rxfreq) * 10
        mem.duplex = ""
        mem.offset = 0
        mem.mode = "FM" if _mem.wide else "NFM"
        mem.power = POWER_LEVELS[int(_mem.lowpower)]
        mem.skip = "" if _mem.scan else "S"
        name = bytes(_name.name.get_raw())
        mem.name = "".join(chr(b) if 0x20 <= b <= 0x7E else " "
                           for b in name).rstrip()

        txmode, txval, txpol = _decode_tone(int(_mem.txtone))
        rxmode, rxval, rxpol = _decode_tone(int(_mem.rxtone))
        chirp_common.split_tone_decode(
            mem, (txmode, txval, txpol), (rxmode, rxval, rxpol))

        # RX/TX frequency and bandwidth are read-only for a programmed
        # channel in Retevis's software (AFCH); PMR also locks power.
        mem.immutable = ["duplex", "offset", "mode"]
        if self._power_locked:
            mem.immutable.append("power")

        mem.extra = RadioSettingGroup("extra", "Extra")
        mem.extra.append(RadioSetting(
            "pttid", "PTT-ID",
            RadioSettingValueList(PTTID, current_index=int(_mem.pttid))))
        mem.extra.append(RadioSetting(
            "bcl", "Busy Channel Lockout",
            RadioSettingValueBoolean(bool(_mem.bcl))))
        mem.extra.append(RadioSetting(
            "scramble", "Scramble",
            RadioSettingValueBoolean(bool(_mem.scramble))))
        mem.extra.append(RadioSetting(
            "hop", "Frequency Hopping",
            RadioSettingValueBoolean(not _mem.nohop)))
        return mem

    def set_memory(self, mem):
        _mem = self._memobj.memory[mem.number - 1]
        _name = self._memobj.names[mem.number - 1]
        if mem.empty:
            # AFCH DGVclearline: 16 channel bytes and 12 name bytes FF.
            _mem.set_raw(b"\xFF" * 16)
            _name.name.set_raw(b"\xFF" * NAME_LEN)
            return
        if _channel_empty(_mem.get_raw()):
            # AFCH new channel: bytes 8-15 cleared, wide, scan on.
            _mem.set_raw(b"\xFF" * 8 + b"\x00" * 8)
            _mem.wide = 1
            _mem.scan = 1
            _name.name.set_raw(b"\xFF" * NAME_LEN)
        _mem.rxfreq = mem.freq // 10
        _mem.txfreq = mem.freq // 10       # TX follows RX (AFCH case 2)
        if not self._power_locked:
            _mem.lowpower = (mem.power == POWER_LEVELS[1]
                             if mem.power else 0)
        _mem.scan = 0 if mem.skip == "S" else 1

        ((txmode, txval, txpol),
         (rxmode, rxval, rxpol)) = chirp_common.split_tone_encode(mem)
        _mem.txtone = _encode_tone(txmode, txval, txpol)
        _mem.rxtone = _encode_tone(rxmode, rxval, rxpol)

        # AFCH case 13: 12 bytes FF, then the name's bytes; 12-15 kept.
        name = mem.name.rstrip()[:NAME_LEN].encode("ascii", "replace")
        _name.name.set_raw(name + b"\xFF" * (NAME_LEN - len(name)))

        for setting in mem.extra or []:
            key = setting.get_name()
            if key == "pttid":
                _mem.pttid = PTTID.index(str(setting.value))
            elif key == "bcl":
                _mem.bcl = int(bool(setting.value))
            elif key == "scramble":
                _mem.scramble = int(bool(setting.value))
            elif key == "hop":
                _mem.nohop = 0 if bool(setting.value) else 1


@directory.register
class RetevisH777DPMR(RetevisH777D):
    """Retevis H777D (PMR446): power is fixed, as in its software."""

    VARIANT = "PMR"
    _power_locked = True
