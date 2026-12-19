# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental Hiroyasu CQ-7373 driver (USB-C, USB CDC virtual serial port).

Recovered statically from Hiroyasu's "HIROYASU CQ-7373 Eng CPS" v1.00
(MFC; Ghidra 12.2 headless). No radio has been read or written with this
driver yet. Full notes: docs/HIROYASU_CQ7373_PROTOCOL.md.

Evidence
  hiroyasu-cq-7373-eng-cps-setup-v1.00.zip
      ba9d319a589bd15e0084a4bad85edeb6ce3949699406771b87269856b0d46b2b
  HIROYASU CQ-7373 Eng CPS Setup v1.00.exe (zip self-extractor)
      2761a3ad71bd05c64761010f3b77919f9d7fa24ff56b3b3e7406ffe3b66a4754
  CPS.exe (installed program)
      d2fb5fae21c78b9bc88324397a596988a76d605873ce3a493ceb7f8598338da2

Transport
  The CPS has no serial-port code. It opens the USB device interface
  (GUID_DEVINTERFACE_USB_DEVICE) whose path starts with
  "\\\\?\\usb#vid_0483&pid_5770" (0x42E780) and talks to it with overlapped
  ReadFile/WriteFile plus ClearCommError (0x42EF30, 0x42EFF0). That only
  works when the device's function driver handles reads and writes, which
  Windows' usbser.sys does for a USB CDC-ACM device. The radio is therefore
  expected to appear as a virtual serial port (macOS /dev/cu.usbmodem*,
  Linux /dev/ttyACM*, Windows COMn). This is an inference from static
  analysis, not an observation. Baud rate is irrelevant on CDC; the CPS never
  sets one or touches DTR/RTS, so NewChirp leaves both lines low.

Commands (no handshake, no checksum)
  Read:  52 FF 00 <addr lo> <addr hi> 20             (6 bytes)
         reply 0x26 bytes within 2 s: header 6 + 32 data bytes. The CPS
         checks reply[1:4] == request[1:4] and copies reply[6:38].
  Write: 57 FF 00 <addr lo> <addr hi> 20 <32 bytes>  (0x26 bytes)
         reply 06 within 500 ms; anything else stops the write.
  End:   00 FF FF 00 00 00 after a write only (no reply awaited).

Session (CPS thread 0x414AE0)
  1. Read 0x0340 (password block). Byte 0x18 == A5: write password set;
     byte 0x19 == A5: read password set. Passwords are checked by the CPS,
     not the radio; NewChirp refuses a locked radio instead.
  2. Read or write every 32-byte block from 0x0300 to 0xBFFF, skipping
     0x1F00-0x2FFF, in ascending order.
  3. After a write, send the end frame.

Channel records (32 bytes; channel n, 1-1000, at 0x3040 + (n-1)*0x20)
  0-3   RX frequency, little-endian BCD, 10 Hz units; FF FF FF FF = empty
  4-7   TX frequency, same encoding
  8-9   RX tone (decode), 10-11 TX tone (encode): little-endian 16 bits;
        high byte < 0x80 CTCSS BCD in 0.1 Hz; 0x80|d DCS normal, 0xC0|d DCS
        inverted with the three octal digits as nibbles; FF FF = none
  12    bits 0-1 power (Low/Middle/High), 2-3 spacing (12.5/20/25 kHz),
        4-5 PTT-ID, 6 busy lockout
  13    bit 7 TX prohibited
  14    bit 6 scan skip
  21-30 name, 10 bytes, NUL padded (all FF when the CPS clears it)
  Other bits are kept as read. VFO A/B are at 0x3000/0x3020.
"""

import logging
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import RadioSetting, RadioSettingGroup
from chirp.settings import RadioSettingValueBoolean, RadioSettingValueList


LOG = logging.getLogger(__name__)

MEMSIZE = 0xC000
BLOCK = 0x20
READ = 0x52
WRITE = 0x57
ACK = 0x06
REPLY_LENGTH = 6 + BLOCK
READ_TIMEOUT = 2.0   # FUN_0042eff0(..., 2000)
ACK_TIMEOUT = 1.5    # CPS waits 500 ms; a little more over USB is harmless
END_FRAME = bytes([0x00, 0xFF, 0xFF, 0x00, 0x00, 0x00])

PASSWORD_BLOCK = 0x0340
LOCKED = 0xA5
WRITE_LOCK = PASSWORD_BLOCK + 0x18
READ_LOCK = PASSWORD_BLOCK + 0x19

FIRST = 0x0300
GAP = (0x1F00, 0x3000)
CHANNELS = 1000
CHANNEL_BASE = 0x3040
RECORD_SIZE = 0x20
NAME_OFFSET = 0x15
NAME_LENGTH = 10

# CPS _config.ini [modelV]/[modelU] and its built-in defaults (0x41B2F0):
# 108-300 MHz and 300-616 MHz. The radio decides where it may transmit.
FREQUENCY_RANGES = [(108000000, 300000000), (300000000, 616000000)]
POWER_LEVELS = [
    # The CPS names three levels; the watts are the seller's 50 W rating
    # split nominally, not measured.
    chirp_common.PowerLevel("Low", watts=10),
    chirp_common.PowerLevel("Middle", watts=25),
    chirp_common.PowerLevel("High", watts=50),
]
SPACINGS = ["12.5 kHz", "20 kHz", "25 kHz"]
PTT_ID = ["Off", "BOT", "EOT", "Both"]


def block_addresses():
    """Every block the CPS reads and writes, in its order."""
    return [address for address in range(FIRST, MEMSIZE, BLOCK)
            if not GAP[0] <= address < GAP[1]]


def channel_address(number):
    return CHANNEL_BASE + (number - 1) * RECORD_SIZE


def read_frame(address):
    return bytes([READ, 0xFF, 0x00, address & 0xFF, address >> 8, BLOCK])


def write_frame(address, data):
    return bytes([WRITE, 0xFF, 0x00, address & 0xFF, address >> 8,
                  BLOCK]) + bytes(data)


def decode_freq(raw):
    """Little-endian BCD in 10 Hz units; None when empty or invalid."""
    raw = bytes(raw)
    if raw[3] >= 0x9A or (raw[3] == 0 and raw[2] == 0):
        return None
    digits = "".join("%02x" % b for b in reversed(raw))
    if not digits.isdigit():
        return None
    return int(digits) * 10


def encode_freq(hz):
    text = "%08d" % (int(hz) // 10)
    return bytes(int(text[i:i + 2], 16) for i in (6, 4, 2, 0))


def decode_tone(raw):
    """(mode, value, polarity) from the two tone bytes."""
    low, high = raw[0], raw[1]
    if high in (0x00, 0xFF):
        return "", None, "N"
    if high < 0x80:
        digits = "%02x%02x" % (high, low)
        if not digits.isdigit():
            return "", None, "N"
        hz = int(digits) / 10.0
        if hz in chirp_common.TONES:
            return "Tone", hz, "N"
        return "", None, "N"
    digits = "%x%02x" % (high & 0x0F, low)
    if not digits.isdigit() or int(digits) not in chirp_common.DTCS_CODES:
        return "", None, "N"
    return "DTCS", int(digits), "R" if high >= 0xC0 else "N"


def encode_tone(mode, value, polarity):
    if mode == "Tone":
        digits = "%04d" % int(round(value * 10))
        return bytes([int(digits[2:], 16), int(digits[:2], 16)])
    if mode == "DTCS":
        digits = "%03d" % int(value)
        high = (0xC0 if polarity == "R" else 0x80) | int(digits[0])
        return bytes([int(digits[1:], 16), high])
    return b"\xff\xff"


class CQ7373Protocol(object):
    """CPS session over a byte stream (the radio's virtual serial port)."""

    def __init__(self, pipe, status_fn=None):
        self.pipe = pipe
        self.status_fn = status_fn

    def _status(self, current, total, message):
        if self.status_fn:
            status = chirp_common.Status()
            status.cur = current
            status.max = total
            status.msg = message
            self.status_fn(status)

    def _read_exact(self, length, timeout):
        data = b""
        deadline = time.monotonic() + timeout
        while len(data) < length and time.monotonic() < deadline:
            chunk = self.pipe.read(length - len(data))
            if chunk:
                data += bytes(chunk)
        return data

    def read_block(self, address):
        request = read_frame(address)
        self.pipe.write(request)
        reply = self._read_exact(REPLY_LENGTH, READ_TIMEOUT)
        if len(reply) < REPLY_LENGTH:
            raise errors.RadioError(
                "The CQ-7373 sent %i of %i bytes for block 0x%04X. Check "
                "that the radio is on, connected with its USB-C data cable, "
                "and that the Hiroyasu software is closed."
                % (len(reply), REPLY_LENGTH, address))
        if reply[1:4] != request[1:4]:
            raise errors.RadioError(
                "The CQ-7373 answered block 0x%04X with an unexpected "
                "header (%s)" % (address, reply[:6].hex(" ")))
        return reply[6:REPLY_LENGTH]

    def write_block(self, address, data):
        self.pipe.write(write_frame(address, data))
        reply = self._read_exact(1, ACK_TIMEOUT)
        if reply != bytes([ACK]):
            raise errors.RadioError(
                "The CQ-7373 did not accept block 0x%04X (%s). Blocks before "
                "it were written; read the radio before trying again."
                % (address, reply.hex() or "no reply"))

    def _reset(self):
        try:
            self.pipe.reset_input_buffer()
        except Exception:
            pass

    def check_password_block(self, image, writing):
        image[PASSWORD_BLOCK:PASSWORD_BLOCK + BLOCK] = self.read_block(
            PASSWORD_BLOCK)
        locked = image[WRITE_LOCK if writing else READ_LOCK] == LOCKED
        if locked:
            raise errors.RadioError(
                "This CQ-7373 has a %s password. NewChirp does not enter or "
                "bypass it: remove the password in the Hiroyasu software, "
                "then try again." % ("write" if writing else "read"))

    def download(self):
        image = bytearray(b"\xff" * MEMSIZE)
        self._reset()
        self.check_password_block(image, writing=False)
        addresses = block_addresses()
        for index, address in enumerate(addresses, 1):
            image[address:address + BLOCK] = self.read_block(address)
            self._status(index, len(addresses), "Reading")
        return image

    def upload(self, image):
        image = bytes(image)
        self._reset()
        self.check_password_block(bytearray(b"\xff" * MEMSIZE), writing=True)
        addresses = block_addresses()
        for index, address in enumerate(addresses, 1):
            self.write_block(address, image[address:address + BLOCK])
            self._status(index, len(addresses), "Writing")
        self.pipe.write(END_FRAME)


def image_from_radio(image):
    """True when the image holds blocks read from a radio, not a blank."""
    data = bytes(image)
    settings = data[FIRST:PASSWORD_BLOCK]
    return len(data) >= MEMSIZE and settings != b"\xff" * len(settings)


@directory.register
class HiroyasuCQ7373Radio(chirp_common.CloneModeRadio,
                          chirp_common.ExperimentalRadio):
    """Hiroyasu CQ-7373 50 W VHF/UHF mobile, 1000 channels."""

    VENDOR = "Hiroyasu"
    MODEL = "CQ-7373"
    BAUD_RATE = 115200  # ignored by a USB CDC port
    WANTS_DTR = False
    WANTS_RTS = False
    _memsize = MEMSIZE

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "Hiroyasu CQ-7373 support is experimental. NewChirp follows "
            "Hiroyasu's CQ-7373 programming software, but it has not been "
            "tried on a radio yet. Read the radio and save the image before "
            "writing, change one channel at a time, and check it on the "
            "radio after a power cycle.")
        prompts.info = (
            "Connect the USB-C data cable to the DATA port on the back of "
            "the radio body and turn the radio on. Choose the radio's USB "
            "serial port (usbmodem on macOS, ttyACM on Linux, a COM port on "
            "Windows). Close the Hiroyasu software first.")
        prompts.pre_download = (
            "1. Turn the radio on and connect the USB-C data cable to the "
            "DATA port.\n"
            "2. Close the Hiroyasu programming software.\n"
            "3. Choose the radio's USB serial port and start the read.")
        prompts.pre_upload = (
            "Writing sends the whole image (channels and settings) the way "
            "the Hiroyasu software does. Write only an image read from this "
            "radio and keep the radio on until NewChirp finishes.")
        return prompts

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_name = True
        rf.has_bank = False
        rf.has_settings = False
        rf.has_tuning_step = False
        rf.has_ctone = True
        rf.has_rx_dtcs = True
        rf.has_cross = True
        rf.has_dtcs_polarity = True
        rf.can_odd_split = True
        rf.valid_name_length = NAME_LENGTH
        rf.valid_characters = chirp_common.CHARSET_ASCII
        rf.valid_modes = ["FM", "NFM"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = [
            "Tone->Tone", "DTCS->", "->DTCS", "Tone->DTCS", "DTCS->Tone",
            "->Tone", "DTCS->DTCS"]
        rf.valid_duplexes = ["", "+", "-", "split", "off"]
        rf.valid_power_levels = list(POWER_LEVELS)
        rf.valid_bands = [(lo, hi + 1) for lo, hi in FREQUENCY_RANGES]
        rf.valid_skips = ["", "S"]
        rf.valid_dtcs_codes = list(chirp_common.DTCS_CODES)
        rf.valid_tuning_steps = [2.5, 5.0, 6.25, 10.0, 12.5, 25.0]
        rf.memory_bounds = (1, CHANNELS)
        return rf

    def process_mmap(self):
        data = self._mmap.get_packed()
        if len(data) < MEMSIZE:
            raise errors.RadioError("CQ-7373 image is %i bytes; expected %i"
                                    % (len(data), MEMSIZE))
        if len(data) > MEMSIZE:
            self._mmap = memmap.MemoryMapBytes(data[:MEMSIZE])

    def _image(self):
        return bytearray(self._mmap.get_packed())

    def sync_in(self):
        try:
            image = CQ7373Protocol(self.pipe, self.status_fn).download()
        except errors.RadioError:
            raise
        except Exception as exc:
            LOG.exception("CQ-7373 read failed")
            raise errors.RadioError("Failed to read the radio: %s" % exc)
        self._mmap = memmap.MemoryMapBytes(bytes(image))
        self.process_mmap()

    def sync_out(self):
        image = self._image()
        if not image_from_radio(image):
            raise errors.RadioError(
                "This image has no CQ-7373 settings from a radio read. Read "
                "the radio first, then edit and write that image.")
        if image[WRITE_LOCK] == LOCKED:
            raise errors.RadioError(
                "This image comes from a radio with a write password; "
                "NewChirp will not write it.")
        try:
            CQ7373Protocol(self.pipe, self.status_fn).upload(image)
        except errors.RadioError:
            raise
        except Exception as exc:
            LOG.exception("CQ-7373 write failed")
            raise errors.RadioError("Failed to write the radio: %s" % exc)

    def get_raw_memory(self, number):
        address = channel_address(number)
        return repr(self._image()[address:address + RECORD_SIZE])

    def get_memory(self, number):
        mem = chirp_common.Memory()
        mem.number = number
        address = channel_address(number)
        record = self._image()[address:address + RECORD_SIZE]
        rx = decode_freq(record[0:4])
        if rx is None:
            mem.empty = True
            return mem
        mem.freq = rx
        tx = decode_freq(record[4:8])
        if record[13] & 0x80 or tx is None:
            mem.duplex = "off"
            mem.offset = 0
        else:
            chirp_common.split_to_offset(mem, rx, tx)
        flags = record[12]
        spacing = (flags >> 2) & 3
        mem.mode = "NFM" if spacing == 0 else "FM"
        mem.power = POWER_LEVELS[min(flags & 3, 2)]
        mem.skip = "S" if record[14] & 0x40 else ""
        rxtone = decode_tone(record[8:10])
        txtone = decode_tone(record[10:12])
        chirp_common.split_tone_decode(mem, txtone, rxtone)
        name = bytes(record[NAME_OFFSET:NAME_OFFSET + NAME_LENGTH])
        name = name.split(b"\x00", 1)[0].split(b"\xff", 1)[0]
        mem.name = "".join(
            chr(c) if 0x20 <= c < 0x7F else " " for c in name).rstrip()
        mem.extra = RadioSettingGroup("Extra", "extra")
        mem.extra.append(RadioSetting(
            "spacing", "Channel spacing",
            RadioSettingValueList(SPACINGS, current_index=min(spacing, 2))))
        mem.extra.append(RadioSetting(
            "pttid", "PTT-ID",
            RadioSettingValueList(PTT_ID, current_index=(flags >> 4) & 3)))
        mem.extra.append(RadioSetting(
            "busy_lock", "Busy channel lockout",
            RadioSettingValueBoolean(bool(flags & 0x40))))
        return mem

    def validate_memory(self, mem):
        problems = super().validate_memory(mem)
        if mem.empty:
            return problems
        freqs = [mem.freq]
        if mem.duplex == "split":
            freqs.append(mem.offset)
        elif mem.duplex == "+":
            freqs.append(mem.freq + mem.offset)
        elif mem.duplex == "-":
            freqs.append(mem.freq - mem.offset)
        for freq in freqs:
            if freq % 2500 and freq % 6250:
                problems.append(chirp_common.ValidationError(
                    "%s is not a multiple of 2.5 kHz or 6.25 kHz"
                    % chirp_common.format_freq(freq)))
            if not FREQUENCY_RANGES[0][0] <= freq <= FREQUENCY_RANGES[-1][1]:
                problems.append(chirp_common.ValidationError(
                    "%s is outside 108-616 MHz"
                    % chirp_common.format_freq(freq)))
        return problems

    def set_memory(self, mem):
        image = self._image()
        address = channel_address(mem.number)
        if mem.empty:
            image[address:address + RECORD_SIZE] = b"\xff" * RECORD_SIZE
            self._mmap = memmap.MemoryMapBytes(bytes(image))
            return
        record = bytearray(image[address:address + RECORD_SIZE])
        if decode_freq(record[0:4]) is None:
            # CPS new-channel defaults (0x41CA20): 25 kHz, High power,
            # PTT-ID off, busy lockout off, other flag bits clear.
            record = bytearray(b"\xff" * RECORD_SIZE)
            record[12] = 0x0A
            record[13] = 0x00
            record[14] = 0x00
            record[15] = 0x00
            record[16:NAME_OFFSET] = b"\x00" * (NAME_OFFSET - 16)
        if mem.duplex == "split":
            tx = mem.offset
        elif mem.duplex == "+":
            tx = mem.freq + mem.offset
        elif mem.duplex == "-":
            tx = mem.freq - mem.offset
        else:
            tx = mem.freq
        record[0:4] = encode_freq(mem.freq)
        record[4:8] = encode_freq(tx)
        if mem.duplex == "off":
            record[13] |= 0x80
        else:
            record[13] &= 0x7F
        txtone, rxtone = chirp_common.split_tone_encode(mem)
        record[8:10] = encode_tone(*rxtone)
        record[10:12] = encode_tone(*txtone)
        flags = record[12]
        spacing = (flags >> 2) & 3
        if mem.mode == "NFM":
            spacing = 0
        elif spacing == 0 or spacing > 2:
            spacing = 2
        power = 2
        if mem.power is not None:
            power = [str(p) for p in POWER_LEVELS].index(str(mem.power))
        flags = (flags & 0xF0) | (spacing << 2) | power
        for setting in mem.extra or []:
            name = setting.get_name()
            if name == "spacing" and mem.mode != "NFM":
                chosen = SPACINGS.index(str(setting.value))
                if chosen:
                    flags = (flags & ~0x0C & 0xFF) | (chosen << 2)
            elif name == "pttid":
                flags = (flags & ~0x30 & 0xFF) | (
                    PTT_ID.index(str(setting.value)) << 4)
            elif name == "busy_lock":
                flags = (flags & ~0x40 & 0xFF) | (
                    0x40 if bool(setting.value) else 0)
        record[12] = flags
        if mem.skip == "S":
            record[14] |= 0x40
        else:
            record[14] &= ~0x40 & 0xFF
        text = mem.name[:NAME_LENGTH].rstrip().encode("ascii", "replace")
        if text:
            record[NAME_OFFSET:NAME_OFFSET + NAME_LENGTH] = text.ljust(
                NAME_LENGTH, b"\x00")
        else:
            record[NAME_OFFSET:NAME_OFFSET + NAME_LENGTH] = (
                b"\xff" * NAME_LENGTH)
        image[address:address + RECORD_SIZE] = record
        self._mmap = memmap.MemoryMapBytes(bytes(image))

    @classmethod
    def match_model(cls, filedata, filename):
        return False
