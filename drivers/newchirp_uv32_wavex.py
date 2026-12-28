# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental channel programmer for Baofeng UV-32 radios on WaveX 9.

WaveX (wavexradio.com, GPL-3.0) replaces the UV-32's firmware. It does not
answer the stock Baofeng programming protocol; instead it opens its own
"website link" on the programming cable. Everything here comes from the
WaveX 9.0 source (github.com/uv32-wavex/wavex-uv32 at 678ec87f, src/main.c
lk_run / chx_init / ch_edit, docs/HARDWARE.md) and its own web programmer
(wavexradio.com/assets/radio.js, channels.js, myradio.js). See
docs/UV32_WAVEX_PROTOCOL.md.

WaveX 9.2, 9.3 and 9.4 (tags v9.2 to v9.4) keep the same channel record,
flags, addresses and H/V/R/E/W/Q commands. 9.4 adds a command that shows
progress on the radio's screen; NewChirp does not send it.

This is a memory programmer only. It never sends the firmware update
commands (the loader's AA 42 frame or the Bluetooth U command), never
changes settings in the processor's flash, and erases or writes only the
two areas of the radio's memory chip that WaveX's own channel editor
writes: the channel list (0x1F0000) and the zone names (0x1F8000).
"""

import logging
import struct
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettingValueList,
    RadioSettingValueString,
    RadioSettings,
)

LOG = logging.getLogger(__name__)
_sleep = time.sleep

BAUD = 115200
# 9.1 was never released on its own. Check the source before adding a version.
SUPPORTED_VERSIONS = {(9, 0), (9, 2), (9, 3), (9, 4)}
SUPPORTED_TEXT = "WaveX 9.0, 9.2, 9.3 and 9.4"

# The memory chip (SPI NOR, 2 MB) as WaveX 9 uses it.
CHX_BASE = 0x1F0000          # channel list: "CHXB", count, 8 spare, records
ZON_BASE = 0x1F8000          # zone names: "WXZN", 15 x 12 bytes
JRN_SEC = 0x1EF000           # on-radio edit journal ("JRNL" + sector)
PROGRAM_BASE = 0x801000      # link address of the program (read-only)
PROGRAM_SIZE = 0x1E000
SECTOR = 4096
PAGE = 256

CHX_MAGIC = b"CHXB"
CHTB_MAGIC = b"CHTB"
ZON_MAGIC = b"WXZN"
JRN_MAGIC = b"JRNL"
CHANNELS = 1000
BUILTIN_MAX = 128
RECORD = 28
ZONES = 15
ZONE_NAME = 12
ZON_SIZE = 4 + ZONES * ZONE_NAME           # 184

# Writes stay inside these chip areas, whatever the image says.
WRITABLE = ((CHX_BASE, CHX_BASE + 16 + CHANNELS * RECORD),
            (ZON_BASE, ZON_BASE + SECTOR))

# The NewChirp image: our header, the chip id, the channel head, 1000
# records and the zone block.
IMG_MAGIC = b"WAVEXUV32\x00"
HDR = 0x0000
CHIP = 0x0010
HEAD = 0x0020
RECS = 0x0030
ZON = RECS + CHANNELS * RECORD             # 0x6D90
IMAGE_SIZE = ZON + 192                     # 0x6E50
SOURCE_CHIP = 1
SOURCE_BUILTIN = 0

# Record flags (src/chans.h and main.c)
F_SKIP = 0x01
F_NOTX = 0x02
F_DCS = 0x04       # transmits its DCS code
F_XT = 0x08        # 9.0: the channel says what it receives
F_RXD = 0x10       # 9.0: ... on its DCS code (else CTCSS in dcs bits 9-14)
F_INV = 0x20       # 9.0: DCS sent inverted
F_RINV = 0x40      # 9.0c: DCS received inverted
F_KNOWN = 0x7F

TONES = (67.0, 69.3, 71.9, 74.4, 77.0, 79.7, 82.5, 85.4, 88.5, 91.5, 94.8,
         97.4, 100.0, 103.5, 107.2, 110.9, 114.8, 118.8, 123.0, 127.3,
         131.8, 136.5, 141.3, 146.2, 151.4, 156.7, 159.8, 162.2, 165.5,
         167.9, 171.3, 173.8, 177.3, 179.9, 183.5, 186.2, 189.9, 192.8,
         196.6, 199.5, 203.5, 206.5, 210.7, 218.1, 225.7, 229.1, 233.6,
         241.8, 250.3, 254.1)
DCS_CODES = (23, 25, 26, 31, 32, 36, 43, 47, 51, 53, 54, 65, 71, 72, 73, 74,
             114, 115, 116, 122, 125, 131, 132, 134, 143, 145, 152, 155,
             156, 162, 165, 172, 174, 205, 212, 223, 225, 226, 243, 244,
             245, 246, 251, 252, 255, 261, 263, 265, 266, 271, 274, 306,
             311, 315, 325, 331, 332, 343, 346, 351, 356, 364, 365, 371,
             411, 412, 413, 423, 431, 432, 445, 446, 452, 454, 455, 462,
             464, 465, 466, 503, 506, 516, 523, 526, 532, 546, 565, 606,
             612, 624, 627, 631, 632, 654, 662, 664, 703, 712, 723, 731,
             732, 734, 743, 754)
MODES = ["Auto", "FM", "NFM", "AM", "USB"]          # mp bits 2-4
POWER_NAMES = ["Radio setting", "Low", "Mid", "High"]  # mp bits 0-1
# Nominal watts as in CHIRP's stock UV-32 profile (WaveX uses the factory's
# power values; README: not measured). PowerLevel compares by watts, so
# each level needs its own value.
POWER_LEVELS = [chirp_common.PowerLevel(name, watts=watts) for name, watts
                in zip(POWER_NAMES, (0, 2, 5, 10))]
ZONE_CHOICES = ["None"] + [str(i) for i in range(1, ZONES + 1)]
RX_SOURCES = ["Channel", "Radio (Ch squelch)"]
NAME_CHARS = "".join(chr(c) for c in range(0x20, 0x7F) if chr(c) != ";")
NAME_LENGTH = 11

LINK_TIMEOUT = 0.6       # first answer byte (radio.js frame())
ERASE_TIMEOUT = 2.5
WRITE_TIMEOUT = 1.2
READ_TIMEOUT = 0.8
BYTE_GAP = 0.5           # between the bytes of one answer
HELLO_TRIES = 12
HELLO_WAIT = 1.2
KNOCK = b"\xff" * 2048   # 8.5+: a run of >= 24 FF opens the link


def crc16_xmodem(data):
    crc = 0
    for byte in bytes(data):
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


def build_frame(cmd, addr=0, data=b""):
    """5A A5, command letter, 3-byte address, 2-byte length, data, CRC."""
    data = bytes(data)
    if len(data) > PAGE or not 0 <= addr < 1 << 24:
        raise ValueError("Bad WaveX link frame")
    body = (cmd.encode("ascii") + addr.to_bytes(3, "big")
            + len(data).to_bytes(2, "big") + data)
    return b"\x5a\xa5" + body + crc16_xmodem(body).to_bytes(2, "big")


class LinkRefused(errors.RadioError):
    def __init__(self, cmd, why):
        self.cmd = cmd
        self.why = why
        reasons = {
            "C": "the frame arrived damaged",
            "A": "that part of the memory may not be written",
            "T": "the memory chip did not finish in time",
            "V": "what was written did not read back the same",
            "F": "this firmware does not know the command",
        }
        super().__init__("The radio refused the %s command: %s." % (
            cmd, reasons.get(why, "reason %r" % why)))


def _read_byte(pipe, timeout):
    deadline = time.monotonic() + timeout
    while True:
        byte = pipe.read(1)
        if byte:
            return byte[0]
        if time.monotonic() >= deadline:
            return None


def _read_exact(pipe, count, gap=BYTE_GAP):
    out = bytearray()
    deadline = time.monotonic() + gap
    while len(out) < count:
        chunk = pipe.read(count - len(out))
        if chunk:
            out += chunk
            deadline = time.monotonic() + gap
        elif time.monotonic() >= deadline:
            return None
    return bytes(out)


def _drain(pipe, quiet=0.2):
    """Let late answers to earlier hellos pass (radio.js waits likewise)."""
    seen = bytearray()
    calm = 0
    for _ in range(25):
        _sleep(quiet)
        chunk = pipe.read(4096)
        if chunk:
            seen += chunk
            calm = 0
        else:
            calm += 1
            if calm >= 2:
                break
    return bytes(seen)


def frame(pipe, cmd, addr=0, data=b"", timeout=LINK_TIMEOUT, more=0,
          tries=3):
    """One command. Returns the bytes after the 06, or None on silence.

    Like radio.js, a frame is sent up to three times when nothing (or a
    damaged answer) comes back, or when the radio reports a bad CRC. Every
    command used here is safe to repeat: R reads, E erases the same sector
    and W programs the same bytes into the same page, which the radio reads
    back and compares.
    """
    packet = build_frame(cmd, addr, data)
    for _ in range(tries):
        pipe.reset_input_buffer()
        pipe.write(packet)
        first = _read_byte(pipe, timeout)
        if first == 0x06:
            if not more:
                return b""
            rest = _read_exact(pipe, more)
            if rest is not None:
                return rest
            continue
        if first == 0x15:
            why = _read_byte(pipe, 0.3)
            why = chr(why) if why is not None else "?"
            if why == "C":
                continue
            raise LinkRefused(cmd, why)
    return None


def _writable(addr, length):
    return any(start <= addr and addr + length <= end
               for start, end in WRITABLE)


class WaveXLink(object):
    """The WaveX 9 cable link (wavexradio.com's radio.js, in Python)."""

    def __init__(self, pipe, status=None):
        self.pipe = pipe
        self.status = status or (lambda *args: None)
        self.chip = 0
        self.version = None
        self.caps = 0
        self.nchan = 0
        self.dirty = False

    def open(self):
        pipe = self.pipe
        pipe.timeout = 0.05
        # The radio prints "#st ..." lines on the cable; skip them.
        _drain(pipe, 0.1)
        hello = None
        text = bytearray()
        packet = build_frame("H")
        for attempt in range(HELLO_TRIES):
            pipe.reset_input_buffer()
            pipe.write(KNOCK)
            pipe.write(packet)
            deadline = time.monotonic() + HELLO_WAIT
            while time.monotonic() < deadline:
                byte = pipe.read(1)
                if not byte:
                    continue
                if byte[0] == 0x06:
                    hello = _read_exact(pipe, 4)
                    break
                text += byte
            if hello:
                break
            self.status("Looking for the WaveX radio", attempt + 1,
                        HELLO_TRIES)
        if not hello:
            if b"#st " in text or b"#UV32" in text:
                raise errors.RadioError(
                    "The radio is running WaveX (it prints its status on "
                    "the cable) but did not open its programming link. "
                    "Press Back until the home screen shows, make sure it "
                    "is not transmitting and no phone is linked over "
                    "Bluetooth, then try again. You can also open TOOLS > "
                    "Website link on the radio first. Nothing was changed.")
            raise errors.RadioNoResponse(
                "No answer from a WaveX radio. Check the cable, switch the "
                "radio on and leave it on its home screen. This profile is "
                "only for UV-32 radios running WaveX 9 firmware; for "
                "Baofeng's own firmware choose Baofeng UV-32 instead.")
        self.chip = int.from_bytes(hello[:3], "big")
        _drain(pipe)
        try:
            ver = frame(pipe, "V", more=7)
        except LinkRefused as exc:
            if exc.why == "F":
                self.close()
                raise errors.RadioError(
                    "This radio runs WaveX 8.4 or older, which cannot "
                    "read its channels back. Update it to WaveX 9.4 "
                    "(wavexradio.com) and try again. Nothing was "
                    "changed.")
            raise
        if ver is None:
            self.close()
            raise errors.RadioNoResponse(
                "The WaveX radio answered hello but not the version "
                "request. Try again.")
        self.version = (ver[0], ver[1])
        self.caps = ver[2]
        self.nchan = ver[3] | ver[4] << 8
        if self.version not in SUPPORTED_VERSIONS:
            self.close()
            raise errors.RadioError(
                "This radio runs WaveX %d.%d. NewChirp's Baofeng UV-32 "
                "(WaveX) profile has been checked against %s only, so it "
                "will not touch this one. Use wavexradio.com with this "
                "radio, and send a report so the version can be added. "
                "Nothing was changed." % (self.version + (SUPPORTED_TEXT,)))
        if not self.caps & 1:
            self.close()
            raise errors.RadioError(
                "This WaveX build cannot read its memory back. Nothing was "
                "changed.")
        capacity = self.chip & 0xFF
        if self.chip in (0, 0xFFFFFF) or not 0x15 <= capacity <= 0x19:
            self.close()
            raise errors.RadioError(
                "The radio's memory chip reported id %06X. WaveX keeps its "
                "channel list at the end of a 2 MB chip, and this one does "
                "not look like one. Nothing was changed." % self.chip)
        return self

    def read(self, addr, length, progress=None):
        out = bytearray()
        while len(out) < length:
            count = min(PAGE, length - len(out))
            where = addr + len(out)
            for _ in range(4):
                reply = frame(self.pipe, "R", where,
                              count.to_bytes(2, "big"), READ_TIMEOUT,
                              more=count + 2)
                if reply and crc16_xmodem(reply[:count]) == int.from_bytes(
                        reply[count:], "big"):
                    out += reply[:count]
                    break
            else:
                raise errors.RadioError(
                    "Reading stopped at %06X. Try again." % where)
            if progress:
                progress(len(out), length)
        return bytes(out)

    def erase(self, addr):
        if addr % SECTOR or not _writable(addr, 1):
            raise errors.RadioError("Refusing to erase %06X" % addr)
        self.dirty = True
        if frame(self.pipe, "E", addr, timeout=ERASE_TIMEOUT) is None:
            raise errors.RadioError(
                "The radio stopped answering while erasing. Upload again; "
                "until then it uses its built-in channel list.")

    def write(self, addr, data):
        data = bytes(data)
        if (not data or len(data) > PAGE
                or (addr % PAGE) + len(data) > PAGE
                or not _writable(addr, len(data))):
            raise errors.RadioError("Refusing to write %06X" % addr)
        self.dirty = True
        if frame(self.pipe, "W", addr, data, timeout=WRITE_TIMEOUT) is None:
            raise errors.RadioError(
                "The radio stopped answering at %06X. Upload again; until "
                "then it uses its built-in channel list." % addr)

    def write_block(self, base, image, sectors, progress=None):
        """radio.js link.write: erase, pages after the head, head last."""
        for sector in range(sectors):
            self.erase(base + sector * SECTOR)
        pages = (len(image) + PAGE - 1) // PAGE
        for page in range(pages):
            start = 16 if page == 0 else page * PAGE
            end = min(len(image), (page + 1) * PAGE)
            if end > start:
                self.write(base + start, image[start:end])
            if progress:
                progress(page + 1, pages)
        self.write(base, image[:16])

    def close(self):
        """Q: the radio leaves the link (and restarts if anything changed)."""
        try:
            frame(self.pipe, "Q", tries=1)
        except Exception as exc:  # never hide the error that got us here
            LOG.debug("WaveX finish failed: %s", exc)


def _tone_index(hz):
    for index, tone in enumerate(TONES):
        if abs(tone - hz) < 0.05:
            return index + 1
    raise errors.RadioError("WaveX has no %.1f Hz tone" % hz)


def _dcs_raw(code):
    if code not in DCS_CODES:
        raise errors.RadioError("WaveX has no DCS code %03d" % code)
    return int(str(code), 8)


def _dcs_code(raw):
    return int("%o" % raw)


def _name(raw):
    out = []
    for byte in raw:
        if byte in (0, 0xFF):
            break
        out.append(chr(byte) if 0x20 <= byte < 0x7F else "?")
    return "".join(out).rstrip()


def _empty(raw):
    freq = struct.unpack_from("<I", raw, 0)[0]
    return freq in (0, 0xFFFFFFFF)


@directory.register
class BaofengUV32WaveX(chirp_common.CloneModeRadio,
                       chirp_common.ExperimentalRadio):
    """Baofeng UV-32 running WaveX 9 firmware."""

    VENDOR = "Baofeng"
    MODEL = "UV-32"
    VARIANT = "WaveX"
    BAUD_RATE = BAUD
    NEEDS_COMPAT_SERIAL = False
    _memsize = IMAGE_SIZE

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "Experimental profile for UV-32 radios running WaveX 9 "
            "firmware (wavexradio.com). It was built from the WaveX source "
            "and its own web programmer and has not yet been checked on a "
            "real radio. Read first and keep the saved image. Radios on "
            "Baofeng's own firmware need the Baofeng UV-32 profile.")
        prompts.info = (
            "Reads and writes the WaveX channel list (up to 1000 channels, "
            "zones 1-15, per-channel mode and power) and the 15 zone "
            "names over the programming cable at 115200 baud. Settings, "
            "repeaters, satellites, Studio and the firmware itself are "
            "left alone; use wavexradio.com for those.")
        prompts.pre_download = (
            "Plug in the programming cable, switch the radio on and leave "
            "it on its home screen (press Back). Do not transmit and "
            "disconnect any Bluetooth phone link. The radio opens its "
            "link by itself; its speaker is silent while the cable is in.")
        prompts.pre_upload = (
            "Leave the radio on its home screen and keep the cable still. "
            "NewChirp replaces the radio's channel list (and zone names if "
            "they changed), writing the list header last. The radio "
            "restarts when the upload finishes. If the upload stops "
            "half way, the radio falls back to its built-in list until "
            "you upload again.")
        return prompts

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_settings = True
        rf.has_bank = False
        rf.has_name = True
        rf.has_ctone = True
        rf.has_cross = True
        rf.has_rx_dtcs = True
        rf.has_dtcs_polarity = True
        rf.has_offset = True
        rf.has_mode = True
        rf.has_tuning_step = False
        rf.has_nostep_tuning = True
        rf.has_comment = False
        rf.can_odd_split = True
        rf.valid_modes = list(MODES)
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "Cross"]
        rf.valid_cross_modes = ["Tone->Tone", "Tone->DTCS", "DTCS->Tone",
                                "DTCS->DTCS", "->Tone", "->DTCS", "Tone->",
                                "DTCS->"]
        rf.valid_duplexes = ["", "+", "-", "split", "off"]
        rf.valid_tones = list(TONES)
        rf.valid_dtcs_codes = list(DCS_CODES)
        rf.valid_power_levels = list(POWER_LEVELS)
        rf.valid_skips = ["", "S"]
        rf.valid_characters = NAME_CHARS
        rf.valid_name_length = NAME_LENGTH
        rf.valid_bands = [(100000000, 600000000)]
        rf.memory_bounds = (1, CHANNELS)
        return rf

    @classmethod
    def match_model(cls, filedata, filename):
        return (len(filedata) == IMAGE_SIZE
                and bytes(filedata[:len(IMG_MAGIC)]) == IMG_MAGIC)

    # ---- image ---------------------------------------------------------

    def process_mmap(self):
        data = self._mmap.get_packed()
        if isinstance(data, str):
            data = data.encode("latin-1")
        if len(data) != IMAGE_SIZE or data[:len(IMG_MAGIC)] != IMG_MAGIC:
            raise errors.RadioError("This is not a Baofeng UV-32 (WaveX) "
                                    "image.")
        version = (data[10], data[11])
        if version not in SUPPORTED_VERSIONS:
            raise errors.RadioError(
                "This image was read from WaveX %d.%d; this profile "
                "supports %s only." % (version + (SUPPORTED_TEXT,)))

    def _bytes(self, offset, length):
        data = self._mmap.get_packed()[offset:offset + length]
        if isinstance(data, str):
            data = data.encode("latin-1")
        return bytes(data)

    def _put(self, offset, data):
        self._mmap[offset] = bytes(data)

    @property
    def firmware_version(self):
        raw = self._bytes(HDR, 16)
        return "%d.%d" % (raw[10], raw[11])

    def get_raw_memory(self, number):
        return repr(self._bytes(RECS + (number - 1) * RECORD, RECORD))

    # ---- channels ------------------------------------------------------

    def get_memory(self, number):
        raw = self._bytes(RECS + (number - 1) * RECORD, RECORD)
        mem = chirp_common.Memory()
        mem.number = number
        if _empty(raw):
            mem.empty = True
            return mem
        freq, shift, _num, dcs, tone, flags = struct.unpack_from(
            "<IiHHBB", raw)
        zone, mp = raw[26], raw[27]
        mem.freq = freq * 10
        mem.name = _name(raw[14:26])
        if flags & F_NOTX:
            mem.duplex = "off"
            mem.offset = 0
        elif shift > 0:
            mem.duplex, mem.offset = "+", shift * 10
        elif shift < 0:
            mem.duplex, mem.offset = "-", -shift * 10
        mem.skip = "S" if flags & F_SKIP else ""
        mode = (mp >> 2) & 7
        mem.mode = MODES[mode] if mode < len(MODES) else "Auto"
        mem.power = POWER_LEVELS[mp & 3]

        code = dcs & 0x1FF
        rx_tone = (dcs >> 9) & 63
        xt = flags & F_XT
        tx_dcs = code if (flags & F_DCS if xt else code) else 0
        tx_tone = tone if 1 <= tone <= len(TONES) else 0
        if tx_dcs and _dcs_code(tx_dcs) not in DCS_CODES:
            tx_dcs = 0
        txpol = "R" if flags & F_INV else "N"
        rxpol = "R" if flags & F_RINV else "N"
        if tx_dcs:
            tx = ("DTCS", _dcs_code(tx_dcs), txpol)
        elif tx_tone:
            tx = ("Tone", TONES[tx_tone - 1], None)
        else:
            tx = ("", None, None)
        if xt:
            if flags & F_RXD and code and _dcs_code(code) in DCS_CODES:
                rx = ("DTCS", _dcs_code(code), rxpol)
            elif 1 <= rx_tone <= len(TONES):
                rx = ("Tone", TONES[rx_tone - 1], None)
            else:
                rx = ("", None, None)
            source = 0
        else:
            # Settings > CTCSS > Ch squelch decides; shown as the code sent.
            rx = ("DTCS", tx[1], rxpol) if tx[0] == "DTCS" else (
                "", None, None)
            source = 1 if tx[0] else 0
        chirp_common.split_tone_decode(mem, tx, rx)

        mem.extra = RadioSettingGroup("extra", "Extra")
        mem.extra.append(RadioSetting(
            "zone", "Zone",
            RadioSettingValueList(ZONE_CHOICES,
                                  current_index=min(zone & 15, ZONES))))
        mem.extra.append(RadioSetting(
            "rxsource", "Receive tone from",
            RadioSettingValueList(RX_SOURCES, current_index=source)))
        return mem

    def validate_memory(self, mem):
        msgs = super().validate_memory(mem)
        if mem.empty:
            return msgs
        try:
            self._encode(mem, bytes(RECORD))
        except errors.RadioError as exc:
            msgs.append(chirp_common.ValidationError(str(exc)))
        return msgs

    def _encode(self, mem, old):
        freq = mem.freq // 10
        if mem.freq % 10:
            raise errors.RadioError("WaveX stores frequencies in 10 Hz steps")
        flags = old[13] & ~F_KNOWN & 0xFF
        shift = 0
        if mem.duplex == "off":
            flags |= F_NOTX
        elif mem.duplex in ("+", "-"):
            shift = mem.offset // 10 * (1 if mem.duplex == "+" else -1)
        elif mem.duplex == "split":
            shift = mem.offset // 10 - freq
        tx_hz = (freq + shift) * 10
        if shift and not 100000000 <= tx_hz < 600000000:
            raise errors.RadioError(
                "The transmit frequency must be between 100 and 600 MHz")
        if mem.skip == "S":
            flags |= F_SKIP

        tone = dcs = 0
        source = 0
        if mem.extra and "rxsource" in mem.extra:
            source = RX_SOURCES.index(str(mem.extra["rxsource"].value))
        (txmode, txval, txpol), (rxmode, rxval, rxpol) = \
            chirp_common.split_tone_encode(mem)
        if txmode == "DTCS" and rxmode == "DTCS" and txval != rxval:
            raise errors.RadioError(
                "WaveX keeps one DCS code per channel: use the same code "
                "to send and receive")
        if txmode == "Tone":
            tone = _tone_index(txval)
        elif txmode == "DTCS":
            flags |= F_DCS
            dcs = _dcs_raw(txval)
            if txpol == "R":
                flags |= F_INV
        legacy = source == 1 and mem.tmode in ("", "Tone", "DTCS")
        if not legacy and mem.tmode:
            flags |= F_XT
            if rxmode == "Tone":
                dcs |= _tone_index(rxval) << 9
            elif rxmode == "DTCS":
                flags |= F_RXD
                dcs = (dcs & ~0x1FF) | _dcs_raw(rxval)
        if rxmode == "DTCS" and rxpol == "R":
            flags |= F_RINV

        name = mem.name.rstrip()[:NAME_LENGTH]
        if any(ch not in NAME_CHARS for ch in name):
            raise errors.RadioError("Names use plain ASCII without ';'")
        zone = old[26] & 0xF0
        if mem.extra and "zone" in mem.extra:
            zone |= ZONE_CHOICES.index(str(mem.extra["zone"].value))
        mode = MODES.index(mem.mode) if mem.mode in MODES else 0
        power = 0
        if mem.power is not None:
            power = POWER_NAMES.index(str(mem.power)) if str(
                mem.power) in POWER_NAMES else 0
        mp = (old[27] & 0xE0) | mode << 2 | power
        return struct.pack("<IiHHBB12sBB", freq, shift, mem.number & 0xFFFF,
                           dcs, tone, flags, name.encode("ascii"), zone, mp)

    def set_memory(self, mem):
        offset = RECS + (mem.number - 1) * RECORD
        if mem.empty:
            self._put(offset, bytes(RECORD))
            return
        old = self._bytes(offset, RECORD)
        if _empty(old):
            old = bytes(RECORD)
        self._put(offset, self._encode(mem, old))

    # ---- zone names ----------------------------------------------------

    def get_settings(self):
        zones = RadioSettingGroup("zones", "Zone names")
        block = self._bytes(ZON, ZON_SIZE)
        named = block[:4] == ZON_MAGIC
        for index in range(ZONES):
            raw = block[4 + index * ZONE_NAME:4 + (index + 1) * ZONE_NAME]
            value = _name(raw)[:NAME_LENGTH] if named else ""
            entry = RadioSettingValueString(0, NAME_LENGTH, value,
                                            autopad=False,
                                            charset=NAME_CHARS)
            zones.append(RadioSetting("zone%d" % (index + 1),
                                      "Zone %d" % (index + 1), entry))
        info = RadioSettingGroup("info", "Radio")
        header = self._bytes(HDR, 16)
        chip = self._bytes(CHIP, 4)
        for key, label, value in (
                ("fw", "Firmware", "WaveX %s" % self.firmware_version),
                ("chip", "Memory chip", chip[:3].hex().upper()),
                ("list", "Channel list",
                 "Sent list" if header[13] == SOURCE_CHIP
                 else "Built-in list (an upload replaces it)")):
            entry = RadioSettingValueString(0, 64, value, autopad=False)
            entry.set_mutable(False)
            info.append(RadioSetting(key, label, entry))
        return RadioSettings(zones, info)

    def set_settings(self, settings):
        block = bytearray(self._bytes(ZON, ZON_SIZE))
        if block[:4] != ZON_MAGIC:
            block = bytearray(ZON_MAGIC + bytes(ZONES * ZONE_NAME))
        changed = False
        for group in settings:
            if group.get_name() != "zones":
                continue
            for setting in group:
                index = int(setting.get_name()[4:]) - 1
                name = str(setting.value).rstrip()[:NAME_LENGTH]
                raw = name.encode("ascii").ljust(ZONE_NAME, b"\x00")
                at = 4 + index * ZONE_NAME
                if block[at:at + ZONE_NAME] != raw:
                    block[at:at + ZONE_NAME] = raw
                    changed = True
        if changed:
            self._put(ZON, bytes(block))

    # ---- transfers -----------------------------------------------------

    def _status(self, message, cur, total):
        if self.status_fn:
            status = chirp_common.Status()
            status.msg = message
            status.cur = cur
            status.max = total
            self.status_fn(status)

    def _builtin_list(self, link):
        """The firmware's own table ("CHTB", count, 128 records)."""
        seen = bytearray()
        scanned = 0
        for offset in range(0, PROGRAM_SIZE, PAGE):
            seen += link.read(PROGRAM_BASE + offset, PAGE)
            self._status("Looking for the built-in channel list",
                         offset + PAGE, PROGRAM_SIZE)
            start, scanned = scanned, max(scanned, len(seen) - 8)
            for at in range(start, len(seen) - 8, 4):
                if seen[at:at + 4] != CHTB_MAGIC:
                    continue
                count = struct.unpack_from("<I", seen, at + 4)[0]
                if not 1 <= count <= BUILTIN_MAX:
                    continue
                need = at + 8 + count * RECORD
                while len(seen) < need:
                    seen += link.read(PROGRAM_BASE + len(seen), PAGE)
                return count, bytes(seen[at + 8:need])
        raise errors.RadioError("No channel list found on the radio.")

    def sync_in(self):
        link = WaveXLink(self.pipe, self._status)
        link.open()
        try:
            head = link.read(CHX_BASE, 16)
            count = struct.unpack_from("<I", head, 4)[0]
            if head[:4] == CHX_MAGIC and 1 <= count <= CHANNELS:
                source = SOURCE_CHIP
                records = link.read(
                    CHX_BASE + 16, count * RECORD,
                    lambda cur, total: self._status(
                        "Reading channels", cur, total))
            else:
                source = SOURCE_BUILTIN
                count, records = self._builtin_list(link)
                head = CHX_MAGIC + struct.pack("<I", count) + bytes(8)
            zones = link.read(ZON_BASE, ZON_SIZE)
        finally:
            link.close()
        image = bytearray(b"\xff" * IMAGE_SIZE)
        image[HDR:HDR + 16] = (IMG_MAGIC + bytes(link.version)
                               + bytes((link.caps, source)) + bytes(2))
        image[CHIP:CHIP + 16] = link.chip.to_bytes(3, "big") + bytes(13)
        image[HEAD:HEAD + 16] = head
        image[RECS:RECS + len(records)] = records
        image[ZON:ZON + ZON_SIZE] = zones
        self._mmap = memmap.MemoryMapBytes(bytes(image))
        self.process_mmap()

    def _channel_image(self):
        records = [self._bytes(RECS + i * RECORD, RECORD)
                   for i in range(CHANNELS)]
        used = [i for i, raw in enumerate(records) if not _empty(raw)]
        if not used:
            raise errors.RadioError(
                "There are no channels to send. WaveX needs at least one.")
        count = used[-1] + 1
        body = b"".join(raw if not _empty(raw) else bytes(RECORD)
                        for raw in records[:count])
        return CHX_MAGIC + struct.pack("<I", count) + bytes(8) + body

    def sync_out(self):
        self.process_mmap()
        chx = self._channel_image()
        zones = self._bytes(ZON, ZON_SIZE)
        link = WaveXLink(self.pipe, self._status)
        link.open()
        try:
            journal = link.read(JRN_SEC, 8)
            if journal[:4] == JRN_MAGIC:
                raise errors.RadioError(
                    "The radio is in the middle of a channel change of its "
                    "own (power was cut while saving). Switch it off and on "
                    "once so it can finish, then upload again. Nothing was "
                    "changed.")
            head = link.read(CHX_BASE, 16)
            if head[:4] != CHX_MAGIC and head != b"\xff" * 16:
                raise errors.RadioError(
                    "The radio's channel-list area holds data WaveX did not "
                    "put there. Save a backup on wavexradio.com/radio and "
                    "ask on the WaveX project before writing. Nothing was "
                    "changed.")
            current_zones = link.read(ZON_BASE, ZON_SIZE)
            write_zones = (zones[:4] == ZON_MAGIC
                           and zones != current_zones)
            if write_zones and current_zones[:4] not in (ZON_MAGIC,
                                                         b"\xff" * 4):
                raise errors.RadioError(
                    "The radio's zone-name area holds data WaveX did not "
                    "put there. Nothing was changed.")
            sectors = (len(chx) + SECTOR - 1) // SECTOR
            link.write_block(
                CHX_BASE, chx, sectors,
                lambda cur, total: self._status(
                    "Sending channels", cur, total))
            if write_zones:
                link.write_block(ZON_BASE, zones, 1)
            self._status("Done; the radio restarts", 1, 1)
        finally:
            link.close()
