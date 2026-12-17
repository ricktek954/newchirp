# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental Abbree AR-8118 / Hiroyasu IC-980Pro driver (USB HID).

The protocol and memory layout were recovered statically from Abbree's
SF-8118 / 8118.exe CPS and Hiroyasu's "IC-980Pro" CPS (both Borland C++
Builder; Ghidra). See docs/ABBREE_AR8118_PROTOCOL.md. The read path matches
the NewChirp Web Programmer profile that read a real AR-8118 on 2026-12-01
(mailbox UID 1184). The write path follows the CPS `Write` routine and has
not been tried on a radio yet.

The image is the CPS's 64 KB buffer cut after 0xC01F, so addresses are image
offsets. It is the same layout the Web Programmer saves.
"""

import logging
import struct
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import RadioSetting, RadioSettingGroup
from chirp.settings import RadioSettingValueBoolean


LOG = logging.getLogger(__name__)

MEMSIZE = 0xC020
PRODUCT = "ASER-471"

PROGRAM_REQUEST = b"PROGR81\xff"
PROGRAM_REPLY = b"S"
READ = 0x52   # "R" hi lo len
DATA = 0x57   # "W" hi lo len + data (read reply and write frame)
ACK = 0x06
END = b"E"
CONNECT_ATTEMPTS = 3
REPLY_TIMEOUT = 5.0  # Timer_TimeOut re-armed for every step

BLOCK = 0x10
RECORD_SIZE = 0x1A
NAME_OFFSET = 16
NAME_LENGTH = 10
CHANNELS = 240
BITMAP = 0x0000
BITMAP_SIZE = 0x20
ID_BLOCK = 0xC000
SETTINGS_REGIONS = (
    (0xA000, 0xA060),  # VFO A (0xA000) / VFO B (0xA030)
    # Settings; band limits at 0xB048-0xB057. The GMRS SF-8118 and the
    # Hiroyasu IC-980Pro CPS loop while address < 0xB0B6 (12 blocks, up to
    # 0xB0BF: a 10-character welcome text at 0xB0AB, flag 0xB0B5); the older
    # dual-band 8118.exe stops at < 0xB0AA (11 blocks).
    (0xB000, 0xB0C0),
)
LATE_SETTINGS_BLOCK = 0xB0B0
WRITE_STAMP = 0xB000  # CPS stores the write date and time here
BAND_LIMITS = 0xB048

# _config.ini [Band] in both CPS packages and the IC-980Pro CPS. The radio
# itself refuses frequencies below 136 MHz (owner test, mailbox UID 1229).
FREQUENCY_RANGES = [(136000000, 174000000), (400000000, 470000000)]
DCS_BASE = 0x2800
TONE_OFF = 0x0000
POWER_LEVELS = [
    chirp_common.PowerLevel("Low", watts=5),
    chirp_common.PowerLevel("High", watts=25),
]


def channel_address(number):
    """Record address of channel n: 31 records per 0x1000 page."""
    return 0x1000 + (number // 31) * 0x1000 + (number % 31) * RECORD_SIZE


def channel_used(image, number):
    return bool(image[BITMAP + (number >> 3)] & (1 << (number & 7)))


def set_channel_used(image, number, used):
    mask = 1 << (number & 7)
    if used:
        image[BITMAP + (number >> 3)] |= mask
    else:
        image[BITMAP + (number >> 3)] &= ~mask & 0xFF


def decode_tone(word, kind):
    """(mode, value, polarity) for a tone word and its 2-bit type."""
    if kind == 1:
        hz = word / 10.0
        if hz in chirp_common.TONES:
            return "Tone", hz, "N"
        return "", None, "N"
    if kind in (2, 3) and (word & 0xFE00) == DCS_BASE:
        code = int("%o" % (word & 0x1FF))
        return "DTCS", code, "R" if kind == 3 else "N"
    return "", None, "N"


def encode_tone(mode, value, polarity):
    """(word, 2-bit type) for one direction."""
    if mode == "Tone":
        return int(round(value * 10)), 1
    if mode == "DTCS":
        return DCS_BASE + int(str(value), 8), 3 if polarity == "R" else 2
    return TONE_OFF, 0


def band_limits_plausible(image):
    """The radio's band limits at 0xB048 (VHF lo/hi, UHF lo/hi, u32 Hz)."""
    vlo, vhi, ulo, uhi = struct.unpack_from("<IIII", image, BAND_LIMITS)
    return (100000000 <= vlo < vhi <= 200000000
            and 300000000 <= ulo < uhi <= 600000000)


def stamp_write_time(image, now):
    """CPS pack routine: year (big endian), month, day, hour, minute."""
    image[WRITE_STAMP:WRITE_STAMP + 6] = bytes([
        (now.tm_year >> 8) & 0xFF, now.tm_year & 0xFF, now.tm_mon,
        now.tm_mday, now.tm_hour, now.tm_min])


class AR8118Protocol(object):
    """CPS session over a NewChirp HID transport (whole reports)."""

    def __init__(self, transport, status_fn=None, model="AR-8118"):
        self.transport = transport
        self.status_fn = status_fn
        self.model = model

    def _send(self, payload):
        self.transport.write(bytes(payload))

    def _reply(self, minimum, what):
        report = self.transport.read_report(REPLY_TIMEOUT)
        if report is None:
            raise errors.RadioError(
                "The %s did not answer %s" % (self.model, what))
        if len(report) < minimum:
            raise errors.RadioError(
                "The %s sent a %i-byte reply to %s; expected %i"
                % (self.model, len(report), what, minimum))
        return bytes(report)

    def _status(self, current, total, message):
        if self.status_fn:
            status = chirp_common.Status()
            status.cur = current
            status.max = total
            status.msg = message
            self.status_fn(status)

    def connect(self):
        last = "no reply"
        for _attempt in range(CONNECT_ATTEMPTS):
            self.transport.discard_input()
            self._send(PROGRAM_REQUEST)
            report = self.transport.read_report(1.5)
            if report is None:
                continue
            if report[:1] == PROGRAM_REPLY:
                return
            last = "0x%02x" % report[0] if report else "an empty report"
        raise errors.RadioError(
            "The %s did not answer the program request (%s). Check that "
            "the radio is on and connected with its USB-C data cable, and "
            "that the manufacturer's software is closed." % (self.model, last))

    def end(self):
        try:
            self._send(END)
        except Exception as exc:  # pragma: no cover - best effort
            LOG.warning("Could not send the end byte: %s", exc)

    def read_block(self, address, length):
        self._send(bytes([READ, address >> 8, address & 0xFF, length]))
        what = "the 0x%04X read" % address
        reply = self._reply(4 + length, what)
        if reply[:4] != bytes([DATA, address >> 8, address & 0xFF, length]):
            raise errors.RadioError(
                "The %s read got an unexpected reply (%s)"
                % ("0x%04X" % address, reply[:4].hex(" ")))
        return reply[4:4 + length]

    def write_block(self, address, data):
        data = bytes(data)
        self._send(bytes([DATA, address >> 8, address & 0xFF, len(data)])
                   + data)
        reply = self._reply(1, "the 0x%04X write" % address)
        if reply[0] != ACK:
            raise errors.RadioError(
                "The %s refused the 0x%04X write (reply 0x%02x). Nothing "
                "after this block was written; read the radio before trying "
                "again." % (self.model, address, reply[0]))

    def read_id_block(self, image):
        for address in range(ID_BLOCK, ID_BLOCK + 0x20, BLOCK):
            image[address:address + BLOCK] = self.read_block(address, BLOCK)
        password = image[ID_BLOCK]
        if password not in (0x00, 0xFF):
            self.end()
            raise errors.RadioError(
                "This %s has a programming password. NewChirp cannot enter "
                "it: remove the password in the manufacturer's software, "
                "then try again." % self.model)

    def download(self):
        image = bytearray(b"\xff" * MEMSIZE)
        self.connect()
        try:
            self.read_id_block(image)
            blocks = [(BITMAP, BITMAP + BITMAP_SIZE)] + list(SETTINGS_REGIONS)
            addresses = [a for start, end in blocks
                         for a in range(start, end, BLOCK)]
            total = len(addresses) + CHANNELS
            done = 0
            for address in addresses:
                image[address:address + BLOCK] = self.read_block(
                    address, BLOCK)
                done += 1
                self._status(done, total, "Reading settings")
            for number in range(1, CHANNELS + 1):
                if channel_used(image, number):
                    address = channel_address(number)
                    image[address:address + RECORD_SIZE] = self.read_block(
                        address, RECORD_SIZE)
                done += 1
                self._status(done, total, "Reading channels")
        finally:
            self.end()
        return image

    def upload(self, image):
        """CPS `Write` order: used channels, bitmap, VFOs, settings."""
        image = bytes(image)
        self.connect()
        try:
            # The CPS reads the ID/password block before any write too.
            scratch = bytearray(image)
            self.read_id_block(scratch)
            frames = []
            for number in range(1, CHANNELS + 1):
                if channel_used(image, number):
                    address = channel_address(number)
                    frames.append(
                        (address, image[address:address + RECORD_SIZE]))
            for start, end in ((BITMAP, BITMAP + BITMAP_SIZE),) + tuple(
                    SETTINGS_REGIONS):
                for address in range(start, end, BLOCK):
                    data = image[address:address + BLOCK]
                    if (address == LATE_SETTINGS_BLOCK
                            and data == b"\xff" * BLOCK):
                        # Never read (a Web Programmer image stops at
                        # 0xB0AF): leave the radio's copy alone.
                        continue
                    frames.append((address, data))
            for index, (address, data) in enumerate(frames, 1):
                self.write_block(address, data)
                self._status(index, len(frames), "Writing")
        finally:
            self.end()


@directory.register
class AbbreeAR8118Radio(
    chirp_common.CloneModeRadio,
    chirp_common.ExperimentalRadio,
):
    """Abbree AR-8118 25 W VHF/UHF mobile (USB-C, USB HID)."""

    VENDOR = "Abbree"
    MODEL = "AR-8118"
    NEWCHIRP_TRANSPORT = "usb_hid"
    BAUD_RATE = 0
    _memsize = MEMSIZE

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "%s %s support is experimental. NewChirp talks to the radio's "
            "USB programming interface (ASER-471) the way the manufacturer's "
            "software does. Reading has been confirmed on an AR-8118; "
            "writing has not been tried on a radio yet. Read the radio and "
            "save a backup before writing, change one channel at a time, and "
            "check it on the radio after a power cycle."
            % (cls.VENDOR, cls.MODEL))
        prompts.info = (
            "Turn the radio on and connect it with its USB-C data cable. "
            "Choose the ASER-471 USB programming interface. Close the "
            "Abbree or Hiroyasu software first.")
        prompts.pre_download = (
            "1. Turn the radio on and connect the USB-C data cable.\n"
            "2. Close the Abbree or Hiroyasu programming software.\n"
            "3. Choose the ASER-471 interface and start the read.")
        prompts.pre_upload = (
            "Writing sends every used channel, the channel list, the VFO "
            "and the radio settings read from this radio. Write only an "
            "image read from this radio, and keep the radio on until "
            "NewChirp finishes.")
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
        # CHIRP band ends are exclusive; the CPS limits are inclusive.
        rf.valid_bands = [(lo, hi + 1) for lo, hi in FREQUENCY_RANGES]
        rf.valid_skips = ["", "S"]
        rf.valid_dtcs_codes = list(chirp_common.DTCS_CODES)
        rf.memory_bounds = (1, CHANNELS)
        rf.valid_tuning_steps = [2.5, 5.0, 6.25, 10.0, 12.5, 25.0]
        return rf

    def process_mmap(self):
        data = self._mmap.get_packed()
        if len(data) < MEMSIZE:
            raise errors.RadioError(
                "%s image is %i bytes; expected %i"
                % (self.MODEL, len(data), MEMSIZE))
        if len(data) > MEMSIZE:
            self._mmap = memmap.MemoryMapBytes(data[:MEMSIZE])

    def _image(self):
        return bytearray(self._mmap.get_packed())

    def _protocol(self):
        return AR8118Protocol(self.pipe, self.status_fn, self.MODEL)

    def sync_in(self):
        try:
            image = self._protocol().download()
        except errors.RadioError:
            raise
        except Exception as exc:
            LOG.exception("AR-8118 read failed")
            raise errors.RadioError("Failed to read the radio: %s" % exc)
        self._mmap = memmap.MemoryMapBytes(bytes(image))
        self.process_mmap()

    def sync_out(self):
        image = self._image()
        if not band_limits_plausible(image):
            # The settings blocks are written back as they are, so they
            # must have come from a radio read (not a blank image).
            raise errors.RadioError(
                "This image has no %s settings from a radio read. Read the "
                "radio first, then edit and write that image." % self.MODEL)
        stamp_write_time(image, time.localtime())
        if image[ID_BLOCK] not in (0x00, 0xFF):
            raise errors.RadioError(
                "This image comes from a radio with a programming password; "
                "NewChirp will not write it.")
        try:
            self._protocol().upload(image)
        except errors.RadioError:
            raise
        except Exception as exc:
            LOG.exception("AR-8118 write failed")
            raise errors.RadioError("Failed to write the radio: %s" % exc)

    def get_raw_memory(self, number):
        address = channel_address(number)
        return repr(self._image()[address:address + RECORD_SIZE])

    def get_memory(self, number):
        image = self._image()
        mem = chirp_common.Memory()
        mem.number = number
        address = channel_address(number)
        record = image[address:address + RECORD_SIZE]
        rx, tx = struct.unpack_from("<II", record)
        if not channel_used(image, number) or rx in (0, 0xFFFFFFFF):
            mem.empty = True
            return mem
        mem.freq = rx
        if tx in (0, 0xFFFFFFFF):
            mem.duplex = "off"
            mem.offset = 0
        else:
            chirp_common.split_to_offset(mem, rx, tx)
        flags = record[13]
        mem.mode = "FM" if flags & 0x10 else "NFM"
        mem.power = POWER_LEVELS[1 if flags & 0x20 else 0]
        mem.skip = "" if flags & 0x80 else "S"
        rx_word, tx_word = struct.unpack_from("<HH", record, 8)
        types = record[15]
        txtone = decode_tone(tx_word, (types >> 6) & 3)
        rxtone = decode_tone(rx_word, (types >> 4) & 3)
        chirp_common.split_tone_decode(mem, txtone, rxtone)
        name = bytes(record[NAME_OFFSET:NAME_OFFSET + NAME_LENGTH])
        name = name.split(b"\x00", 1)[0].split(b"\xff", 1)[0]
        mem.name = "".join(
            chr(c) if 0x20 <= c < 0x7F else " " for c in name).rstrip()
        mem.extra = RadioSettingGroup("Extra", "extra")
        mem.extra.append(RadioSetting(
            "busy_lock", "Busy channel lockout",
            RadioSettingValueBoolean(bool(record[12] & 0x18))))
        mem.extra.append(RadioSetting(
            "compander", "Compander",
            RadioSettingValueBoolean(bool(flags & 0x02))))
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
            if freq % 5000 and freq % 6250:
                problems.append(chirp_common.ValidationError(
                    "%s is not a multiple of 5 kHz or 6.25 kHz"
                    % chirp_common.format_freq(freq)))
            if not any(lo <= freq <= hi for lo, hi in FREQUENCY_RANGES):
                problems.append(chirp_common.ValidationError(
                    "%s is outside 136-174 MHz and 400-470 MHz"
                    % chirp_common.format_freq(freq)))
        return problems

    def set_memory(self, mem):
        image = self._image()
        number = mem.number
        address = channel_address(number)
        if mem.empty:
            set_channel_used(image, number, False)
            self._mmap = memmap.MemoryMapBytes(bytes(image))
            return
        was_used = channel_used(image, number)
        record = bytearray(image[address:address + RECORD_SIZE])
        if not was_used or record[:4] in (b"\xff" * 4, b"\x00" * 4):
            # Defaults of the radio's own channels (UID 1184 read): tone
            # words 0, byte 12/14/15 0, wide + scan add.
            record = bytearray(RECORD_SIZE)
            record[13] = 0x90
        if mem.duplex == "off":
            tx = 0
        elif mem.duplex == "split":
            tx = mem.offset
        elif mem.duplex == "+":
            tx = mem.freq + mem.offset
        elif mem.duplex == "-":
            tx = mem.freq - mem.offset
        else:
            tx = mem.freq
        struct.pack_into("<II", record, 0, mem.freq, tx)
        txtone, rxtone = chirp_common.split_tone_encode(mem)
        tx_word, tx_type = encode_tone(*txtone)
        rx_word, rx_type = encode_tone(*rxtone)
        struct.pack_into("<HH", record, 8, rx_word, tx_word)
        record[15] = (record[15] & 0x0F) | (rx_type << 4) | (tx_type << 6)
        flags = record[13] & ~0xB0 & 0xFF
        if mem.mode != "NFM":
            flags |= 0x10
        if mem.power is not None and str(mem.power) == "High":
            flags |= 0x20
        if mem.skip != "S":
            flags |= 0x80
        for setting in mem.extra or []:
            if setting.get_name() == "busy_lock":
                record[12] = (record[12] & ~0x18 & 0xFF) | (
                    0x18 if bool(setting.value) else 0)
            elif setting.get_name() == "compander":
                flags = (flags & ~0x02 & 0xFF) | (
                    0x02 if bool(setting.value) else 0)
        record[13] = flags
        name = mem.name[:NAME_LENGTH].encode("ascii", errors="replace")
        record[NAME_OFFSET:NAME_OFFSET + NAME_LENGTH] = name.ljust(
            NAME_LENGTH, b"\x00")
        image[address:address + RECORD_SIZE] = record
        set_channel_used(image, number, True)
        self._mmap = memmap.MemoryMapBytes(bytes(image))

    @classmethod
    def match_model(cls, filedata, filename):
        return False


class HiroyasuIC980Pro(chirp_common.Alias):
    """Same radio and software as the AR-8118 (see the protocol notes)."""

    VENDOR = "Hiroyasu"
    MODEL = "IC-980Pro"


AbbreeAR8118Radio.ALIASES = [HiroyasuIC980Pro]
