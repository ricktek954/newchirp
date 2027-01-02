# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Abbree AR-8118 / Hiroyasu IC-980Pro driver (USB HID).

The protocol and memory layout were recovered statically from Abbree's
SF-8118 / 8118.exe CPS and Hiroyasu's "IC-980Pro" CPS (both Borland C++
Builder; Ghidra). See docs/ABBREE_AR8118_PROTOCOL.md. The read path matches
the NewChirp Web Programmer profile that read a real AR-8118 on 2026-12-01
(mailbox UID 1184). The write path follows the CPS `Write` routine; owners
confirmed it on AR-8118 radios (see docs/DRIVER_STATUS.md).

The image is the CPS's 64 KB buffer cut after 0xC01F, so addresses are image
offsets. It is the same layout the Web Programmer saves.
"""

import logging
import struct
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import RadioSetting, RadioSettingGroup, RadioSettings
from chirp.settings import RadioSettingValueBoolean, RadioSettingValueList
from chirp.settings import RadioSettingValueString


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
# Seconds to wait before reopening the USB interface when the program request
# itself fails. On Linux a write started right after a read can fail here with
# EPROTO (forum report, 2026-12-27).
USB_RETRY_DELAYS = (0.5, 1.0, 2.0)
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

# Radio settings, from the CPS pack routine and the control handlers (SF-8118
# FUN_0041c984; the IC-980Pro and dual-band 8118.exe store them at the same
# addresses). Only controls the CPS shows are listed. Each choice is
# (label, stored value).
VFO_A = 0xA000
VFO_B = 0xA030
VFO_MODE = 0x1E
VFO_CHANNEL_MODE = 1
CHANNEL_LOCK = 0xB025
MESSAGE_FLAG = 0xB0B5  # 1: the radio uses the 10-character message at 0xB0AB
MESSAGE_LONG = 0xB0AB

_OFF_ON = [("Off", 0), ("On", 1)]


def _numbered(labels):
    return [(label, index) for index, label in enumerate(labels)]


_CHANNEL_CHOICES = [("Channel %i" % n, n) for n in range(1, CHANNELS + 1)]

# (name, label, address, struct format, choices, help)
_GENERAL = (
    ("squelch", "Squelch", 0xB01B, "B",
     [(str(n), n) for n in range(10)], "0 is open; 9 is the tightest."),
    ("tot", "Transmit time-out", 0xB00E, "<H",
     [("Off", 0)] + [("%i seconds" % n, n) for n in range(30, 271, 30)],
     "Stops a transmission that runs longer than this."),
    ("toa", "Time-out warning", 0xB010, "B",
     [("Off", 0), ("1 second", 1)]
     + [("%i seconds" % n, n) for n in range(2, 11)],
     "How long before the transmit time-out the radio warns you."),
    ("apo", "Automatic power off", 0xB016, "<H",
     [("Off", 0), ("10 minutes", 10), ("30 minutes", 30), ("1 hour", 60)]
     + [("%i hours" % n, n * 60) for n in range(2, 13)], None),
    ("ab_switch", "A/B switch", 0xB021, "B",
     _numbered(["Auto", "On", "Off"]), None),
    ("double_watch", "Double watch", 0xB0A9, "B", _OFF_ON, None),
    ("power_on_mode", "Power-on mode", 0xB0AA, "B",
     _numbered(["Off", "On", "Auto"]),
     "What the radio does when its supply is switched on."),
)
_AUDIO = (
    ("key_beep", "Key beep", 0xB018, "B", _OFF_ON, None),
    ("roger", "Roger beep", 0xB086, "B",
     _numbered(["Off", "1", "2", "3"]), None),
    ("vox", "VOX", 0xB01C, "B",
     [("Off", 0)] + [(str(n), n) for n in range(1, 10)],
     "Voice-operated transmit level."),
    ("vox_delay", "VOX delay", 0xB01D, "<H",
     [("0.3 seconds", 300), ("0.5 seconds", 500), ("1 second", 1000),
      ("1.5 seconds", 1500), ("2 seconds", 2000), ("3 seconds", 3000)],
     None),
    ("mic", "Microphone", 0xB0A7, "B",
     _numbered(["Hand microphone", "Radio body"]), None),
    ("denoise", "Microphone noise reduction", 0xB0A8, "B", _OFF_ON, None),
)
_DISPLAY = (
    ("backlight", "Backlight", 0xB014, "B",
     [("5 seconds", 5), ("10 seconds", 10), ("15 seconds", 15),
      ("20 seconds", 20), ("Always on", 0xFF)], None),
    ("key_lock", "Key lock", 0xB015, "B",
     _numbered(["Manual", "Auto"]), None),
    ("language", "Language", 0xB030, "B",
     _numbered(["Chinese", "English"]), None),
    ("channel_names", "Show channel names", 0xB01F, "B", _OFF_ON, None),
    ("single_frequency", "Show a single frequency", 0xB0A6, "B", _OFF_ON,
     None),
    ("menu", "Menu", 0xB026, "B", _OFF_ON,
     "The manufacturer's software labels this only \"Menu\". On is the "
     "normal setting."),
)
_SCAN = (
    ("scan_resume", "Scan resume", 0xB011, "B",
     _numbered(["Time", "Carrier", "Seek"]), None),
    ("priority", "Priority scan channel", 0xB012, "<H",
     [("Off", 0)] + _CHANNEL_CHOICES, None),
    ("home", "Home channel", 0xB0A4, "<H", _CHANNEL_CHOICES, None),
    ("channel_lock", "Lock in channel mode", CHANNEL_LOCK, "B", _OFF_ON,
     "Turning this on also puts A and B in channel mode, as the "
     "manufacturer's software does."),
)
_VFO = (
    ("mode", "Display", VFO_MODE, "B",
     _numbered(["Frequency", "Channel", "Channel and frequency"]), None),
    ("step", "Tuning step", 0x1F, "<I",
     [("%g kHz" % (hz / 1000), hz) for hz in
      (2500, 5000, 6250, 10000, 12500, 20000, 25000, 30000, 50000)], None),
)
# VFO flag bits: (name, label, offset, shift, mask, labels)
_VFO_BITS = (
    ("power", "Transmit power", 0x0D, 5, 1, ["Low", "High"]),
    ("width", "Bandwidth", 0x0D, 4, 1, ["Narrow", "Wide"]),
    ("compander", "Compander", 0x0D, 1, 1, ["Off", "On"]),
)
# (name, label, length, addresses and sizes the CPS copies the text to)
_CALL_SIGN = ("call_sign", "User name or call sign", 8, ((0xB040, 8),))
_MESSAGE_2 = ("message_2", "Power-on message, line 2", 20,
              ((0xB08C, 20), (0xB038, 8)))
_MESSAGE_SHORT = ("message_1", "Power-on message, line 1", 8,
                  ((0xB006, 8),))
_MESSAGE_FULL = ("message_1", "Power-on message, line 1", 10,
                 ((MESSAGE_LONG, 10), (0xB006, 8)))
# The CPS text boxes refuse ! " # $ % & ' ( ) and { | } ~.
TEXT_CHARSET = " " + "".join(chr(c) for c in range(0x2A, 0x7B))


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
    """Whether 0xB048 holds band limits (VHF lo/hi, UHF lo/hi, u32 Hz).

    This only tells a radio read from a blank image. Radios with opened
    limits are normal: an owner's stores 110-299.9999 and 300-590 MHz
    (mailbox UID 1789). A GMRS radio stores 462.55-467.725 MHz for both
    bands (mailbox UID 1971), so the pairs are checked on their own.
    """
    vlo, vhi, ulo, uhi = struct.unpack_from("<IIII", image, BAND_LIMITS)
    return (10000000 <= vlo < vhi <= 1300000000
            and 10000000 <= ulo < uhi <= 1300000000)


def stamp_write_time(image, now):
    """CPS pack routine: year (big endian), month, day, hour, minute."""
    image[WRITE_STAMP:WRITE_STAMP + 6] = bytes([
        (now.tm_year >> 8) & 0xFF, now.tm_year & 0xFF, now.tm_mon,
        now.tm_mday, now.tm_hour, now.tm_min])


def message_layout(image):
    """The power-on text field this radio uses, or None if it is unknown."""
    if image[MESSAGE_FLAG] == 1:
        return _MESSAGE_FULL
    unread = (image[LATE_SETTINGS_BLOCK:LATE_SETTINGS_BLOCK + BLOCK]
              == b"\xff" * BLOCK)
    start = bytes(image[MESSAGE_LONG:LATE_SETTINGS_BLOCK])
    if unread and start.strip(b"\x00\xff"):
        # A Web Programmer image of a newer radio: the end of its
        # 10-character text was never read, so it cannot be edited safely.
        return None
    return _MESSAGE_SHORT


def decode_text(image, spec):
    address, size = spec[3][0]
    raw = bytes(image[address:address + size])
    raw = raw.split(b"\x00", 1)[0].split(b"\xff", 1)[0]
    return "".join(chr(c) if chr(c) in TEXT_CHARSET else " "
                   for c in raw).rstrip()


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
        """Enter programming mode.

        Only this request is ever repeated: nothing has been read or written
        yet, so sending it again is safe.
        """
        last = "no reply"
        attempts = usb_failures = 0
        while attempts < CONNECT_ATTEMPTS:
            try:
                if usb_failures:
                    self.transport.reopen()
                self.transport.discard_input()
                self._send(PROGRAM_REQUEST)
                report = self.transport.read_report(1.5)
            except Exception as exc:
                LOG.warning("USB failure on the program request: %s", exc)
                if usb_failures == len(USB_RETRY_DELAYS):
                    raise errors.RadioError(
                        "The USB connection to the %s failed before anything "
                        "was sent to its memory (%s). Turn the radio off for "
                        "3 seconds, turn it back on, then try again. The USB "
                        "cable can stay connected." % (self.model, exc))
                time.sleep(USB_RETRY_DELAYS[usb_failures])
                usb_failures += 1
                continue
            attempts += 1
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
class AbbreeAR8118Radio(chirp_common.CloneModeRadio):
    """Abbree AR-8118 25 W VHF/UHF mobile (USB-C, USB HID)."""

    VENDOR = "Abbree"
    MODEL = "AR-8118"
    NEWCHIRP_TRANSPORT = "usb_hid"
    BAUD_RATE = 0
    _memsize = MEMSIZE

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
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
            "and the radio settings. Write only an "
            "image read from this radio, and keep the radio on until "
            "NewChirp finishes.")
        return prompts

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_name = True
        rf.has_bank = False
        rf.has_settings = True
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

    def _fields(self, image):
        """Settings groups for this image: (name, label, fields).

        A field is (name, label, help, kind, spec); kind is "choice",
        "bits" or "text".
        """
        newer = image[MESSAGE_FLAG] == 1
        message = message_layout(image)
        texts = [_MESSAGE_2, _CALL_SIGN]
        if message:
            texts.insert(0, message)
        groups = []
        for name, label, table in (
                ("general", "General", _GENERAL),
                ("audio", "Audio and VOX", _AUDIO),
                ("display", "Display and keys", _DISPLAY),
                ("scan", "Scan and channels", _SCAN)):
            fields = [
                (item[0], item[1], item[5], "choice", item[2:5])
                for item in table
                # The older dual-band software has no power-on mode.
                if item[0] != "power_on_mode" or newer]
            groups.append((name, label, fields))
        groups.append(("texts", "Power-on text", [
            (spec[0], spec[1], None, "text", spec) for spec in texts]))
        for name, label, base in (("vfo_a", "VFO A", VFO_A),
                                  ("vfo_b", "VFO B", VFO_B)):
            fields = [
                ("%s_%s" % (name, item[0]), item[1], item[5], "choice",
                 (base + item[2],) + item[3:5]) for item in _VFO]
            fields += [
                ("%s_%s" % (name, item[0]), item[1], None, "bits",
                 (base + item[2],) + item[3:6]) for item in _VFO_BITS]
            groups.append((name, label, fields))
        return groups

    @staticmethod
    def _choices(image, kind, spec):
        """(choices, stored value) of a list field."""
        if kind == "bits":
            address, shift, mask, labels = spec
            return _numbered(labels), (image[address] >> shift) & mask
        address, form, choices = spec
        stored = struct.unpack_from(form, image, address)[0]
        if stored not in [value for _label, value in choices]:
            # Not a value the manufacturer's software writes: show it, and
            # keep it unless the user picks something else.
            choices = choices + [("Radio value %i" % stored, stored)]
        return choices, stored

    def get_settings(self):
        image = self._image()
        groups = []
        for group_name, group_label, fields in self._fields(image):
            group = RadioSettingGroup(group_name, group_label)
            for name, label, doc, kind, spec in fields:
                if kind == "text":
                    value = RadioSettingValueString(
                        0, spec[2], decode_text(image, spec), False,
                        TEXT_CHARSET)
                else:
                    choices, stored = self._choices(image, kind, spec)
                    if [text for text, _value in choices] == ["Off", "On"]:
                        value = RadioSettingValueBoolean(bool(stored))
                    else:
                        value = RadioSettingValueList(
                            [text for text, _value in choices],
                            current_index=[
                                v for _text, v in choices].index(stored))
                setting = RadioSetting(name, label, value)
                if doc:
                    setting.set_doc(doc)
                group.append(setting)
            groups.append(group)
        return RadioSettings(*groups)

    def set_settings(self, settings):
        image = self._image()
        fields = {field[0]: field for _name, _label, group in
                  self._fields(image) for field in group}
        changed = set()
        for setting in self._walk_settings(settings):
            name = setting.get_name()
            if name not in fields:
                raise errors.InvalidValueError(
                    "Unknown %s setting: %s" % (self.MODEL, name))
            _name, _label, _doc, kind, spec = fields[name]
            if kind == "text":
                text = str(setting.value).rstrip()
                if text != decode_text(image, spec):
                    self._store_text(image, spec, text)
                    changed.add(name)
                continue
            choices, stored = self._choices(image, kind, spec)
            if isinstance(setting.value, RadioSettingValueBoolean):
                value = int(bool(setting.value))
            else:
                value = dict(choices)[str(setting.value)]
            if value == stored:
                continue
            if kind == "bits":
                address, shift, mask, _labels = spec
                image[address] = (image[address] & ~(mask << shift) & 0xFF
                                  ) | (value << shift)
            else:
                struct.pack_into(spec[1], image, spec[0], value)
            changed.add(name)
        if image[CHANNEL_LOCK] == 1 and changed & {
                "channel_lock", "vfo_a_mode", "vfo_b_mode"}:
            # Same rule as the CPS (cWorkModeLockClick).
            if not any(channel_used(image, n)
                       for n in range(1, CHANNELS + 1)):
                raise errors.InvalidValueError(
                    "Add at least one channel before locking the radio in "
                    "channel mode.")
            image[VFO_A + VFO_MODE] = VFO_CHANNEL_MODE
            image[VFO_B + VFO_MODE] = VFO_CHANNEL_MODE
        if changed:
            self._mmap = memmap.MemoryMapBytes(bytes(image))

    def _walk_settings(self, elements):
        for element in elements:
            if isinstance(element, RadioSetting):
                yield element
            else:
                yield from self._walk_settings(element)

    @staticmethod
    def _store_text(image, spec, text):
        data = text.encode("ascii")
        for address, size in spec[3]:
            image[address:address + size] = data[:size].ljust(size, b"\x00")

    @classmethod
    def match_model(cls, filedata, filename):
        return False


class HiroyasuIC980Pro(chirp_common.Alias):
    """Same radio and software as the AR-8118 (see the protocol notes)."""

    VENDOR = "Hiroyasu"
    MODEL = "IC-980Pro"


AbbreeAR8118Radio.ALIASES = [HiroyasuIC980Pro]
