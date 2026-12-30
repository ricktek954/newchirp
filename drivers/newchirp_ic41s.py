# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental Icom IC-41S UHF CB clone-mode driver.

The transport and image layout were recovered from Icom CS-41S Cloning
Software Rev. 1.3.  The CPS identifies only the IC-41S, never the IC-41W.

Each memory channel is a 22-byte record:

    u32 rx_hz
    u32 tx_hz
    u16 rx_tone
    u16 tx_tone
    char name[8]
    u16 flags

Only the fields proven by the CPS and sample image are exposed.  Tone,
power, scan, and zone values remain byte-for-byte intact but are not edited
until physical radio validation establishes their exact encodings.
"""

import logging
import struct
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.settings import (RadioSetting, RadioSettingGroup,
                            RadioSettingValueBoolean)
from chirp.drivers import icf


LOG = logging.getLogger(__name__)

MODEL_ID = b"\x29\x28\x00\x00"
MODEL_FIELD = "\x29\x28\x00\x00"
# CS-41S and CS-41S ADJ both identify with E0 29 28 00 00, and the owner's
# radio answers E1 29 28 01 00 "IC-41S 15092011 Icom Aust" (captures in
# mailbox UIDs 1269/1271; the same reply reached NewChirp 1.0.90, UID 1353).
# CHIRP's icf clone compares the reply with the query bytes exactly, so
# every real read stopped there. Accept the IC-41S model words and let the
# radio's own reply carry the revision.
MODEL_PREFIX = b"\x29\x28"
END_FRAME = "Icom Inc."
# CS-41S files (.icf/.ics) hold 0x7D80 bytes, but the radio clones only
# 0x0000-0x197F and then sends E5: 408 16-byte E4 frames in both owner
# captures (CS-41S at 38400 and CS-41S ADJ at 9600, mailbox UIDs 1269 and
# 1271). Everything after 0x1980 in the owner's CS-41S backup is zero fill.
MEM_SIZE = 0x7D80
RADIO_SIZE = 0x1980
BLOCK_SIZE = 16

# The serialized zone table is 200 bytes when the CPS emits channel data.
SERIALIZED_START = 0x0178
ZONE_TABLE_SIZE = 0x00C8
CHANNEL_START_WITH_ZONES = SERIALIZED_START + ZONE_TABLE_SIZE
CHANNEL_START_WITHOUT_ZONES = SERIALIZED_START
CHANNEL_RECORD_SIZE = 22

# Global settings immediately follow the variable zone/channel section.
# "FEC" is the stable feature marker observed in both the initial image and
# the populated CPS sample.
SETTINGS_SIGNATURE = bytes.fromhex("500f0102464543100000000000000000")
SETTINGS_MAGIC_OFFSET = 4

FLAG_ACTIVE = 0x40
# The radio shows the channel's name only when this bit is set. In all three of
# the owner's CS-41S backups (2026-12-21 and 2026-12-29) it is set on every
# named channel, simplex or repeater, and on no unnamed one. It was first
# taken for a duplex flag because the first sample named only its repeaters;
# clearing it on simplex channels hid their names (2026-12-30, mailbox UID
# 1934). A split channel is one whose TX frequency differs from RX.
FLAG_NAME = 0x20
# From the owner's CS-41S backup (2026-12-15, mailbox UID 1479), read with
# the owner's account of the CPS settings:
# - 0x10 is scan inclusion. It is clear only on the emergency pair (channel
#   5 and its CB-R05 / channel 35 slots), which the owner skips; every other
#   live channel has it.
# - The TX frequency's top bit inhibits transmit. It is set on the data
#   channels 22 and 23 (476.950 / 476.975 MHz), where ACMA forbids voice,
#   and on every unused slot. Writing a channel without it would have
#   enabled transmit there.
# 0x08 is set on every simplex record and on none of the repeater records;
# its meaning is unproven, so it is preserved, like the tone words.
FLAG_SCAN = 0x10
TX_INHIBIT = 0x80000000

# Australian UHF CB frequencies where this voice radio must never transmit
# (ACMA CB class licence): channels 22 and 23 carry telemetry and
# telecommand only, and channels 61-63 are reserved with no transmission
# allowed. CS-41S inhibits 22/23; an owner pointed out 61-63 need the same
# (2026-12-17, mailbox UID 1536). Any channel whose transmit frequency is one
# of these is written with transmit inhibited, whatever duplex it asks for.
TX_FORBIDDEN_HZ = {
    476950000: "22",
    476975000: "23",
    476937500: "61",
    476962500: "62",
    476987500: "63",
}
TONE_OFF_BYTES = b"\x80\x00"

# Scan group membership (2026-12-21 owner test, mailbox UID 1624): three
# 16-byte bitmaps in the settings block, one bit per channel slot, most
# significant bit first, set = member. The owner left every channel in
# Open, Group and Priority except slots 91-93 (radio channels 78-80):
# 78 Group + Priority, 79 Priority only, 80 none. The bitmaps at +0x20,
# +0x32 and +0x44 read c7, e7 and f7 in byte 11, which is exactly that.
# They belong to the slot, not the record, so they are exposed per channel
# and move with it when channels are inserted or reordered.
SCAN_GROUPS = (
    ("scan_open", "Open scan", 0x20),
    ("scan_group", "Group scan", 0x32),
    ("scan_priority", "Priority scan", 0x44),
)
SCAN_BITMAP_BYTES = 16

VALID_BANDS = [(450000000, 520000000)]
TUNING_STEPS = [2.5, 3.125, 12.5, 25.0]


def _flags(raw):
    return struct.unpack("<H", raw[20:22])[0]


def _u32(raw, offset):
    return struct.unpack(">I", raw[offset:offset + 4])[0]


def _pack_flags(value):
    return struct.pack("<H", value)


def _pack_u32(value):
    return struct.pack(">I", value)


def _valid_frequency(freq):
    return any(start <= freq <= stop for start, stop in VALID_BANDS)


def _find_settings_offset(image):
    start = SERIALIZED_START
    while True:
        offset = image.find(SETTINGS_SIGNATURE, start)
        if offset < 0:
            return None
        if image.startswith(b"FEC\x10", offset + SETTINGS_MAGIC_OFFSET):
            return offset
        start = offset + 1


def _find_channel_layout(image):
    """Return (channel_start, channel_count) for a CPS image."""
    settings = _find_settings_offset(image)
    if settings is None:
        raise errors.InvalidDataError(
            "IC-41S settings block not found; this is not a recognizable "
            "CS-41S image"
        )

    body_size = settings - SERIALIZED_START
    if body_size >= 0 and body_size % CHANNEL_RECORD_SIZE == 0:
        return SERIALIZED_START, body_size // CHANNEL_RECORD_SIZE

    body_without_zones = body_size - ZONE_TABLE_SIZE
    if (
        body_size >= ZONE_TABLE_SIZE
        and body_without_zones >= 0
        and body_without_zones % CHANNEL_RECORD_SIZE == 0
    ):
        return (
            CHANNEL_START_WITH_ZONES,
            body_without_zones // CHANNEL_RECORD_SIZE,
        )

    raise errors.InvalidDataError(
        "IC-41S channel table has an unsupported length"
    )


def _decode_name(name):
    return name.rstrip(b"\xff\x00 ").decode("ascii", "replace")


def _encode_name(name):
    return name.encode("ascii", "replace")[:8].ljust(8, b" ")


def _record(image, channel_start, number):
    offset = channel_start + (number - 1) * CHANNEL_RECORD_SIZE
    return offset, bytes(image[offset:offset + CHANNEL_RECORD_SIZE])


# CS-41S Rev. 1.3 (EX2928E.exe, Ghidra 2026-12-01): every clone starts with
# FUN_00433230 -> FUN_00432f38, which at 9600 baud sets the session's FE fill
# count (+0x14) to 12 (48 at 38400). The E0 identify, E2 clone-out and E3
# clone-in requests are then sent as that many FE bytes followed by
# "FEFE EE EF Ex %04X %04X FD" formatted with the model words 0x2928 and 0
# (FUN_00418590 sets +0x1C = 0x2928). E4 data and E5 end frames use other
# fill counts and are sent unchanged.
FE_FILL = 12
FILLED_COMMANDS = (0xE0, 0xE2, 0xE3)


# CS-41S Rev. 1.3 writing the owner's radio (serial-monitor capture
# cs41WRITE.txt, mailbox UID 1297, 2026-12-05), with the normal-speed path
# taken from EX2928E.exe (Ghidra 12.2, 2026-12-17):
#
#   E8 preamble      -> three fixed frames, no answer (WRITE_PREAMBLE)
#   E3 clone-in      -> radio answers FB about 280 ms later
#   E4 0x0100-0x197F -> 392 16-byte records, ascending, in groups of eight;
#                       the radio answers FB after each group (49 groups)
#   E5 "Icom Inc.88" -> radio answers E6 00
#
# CS-41S never writes 0x0000-0x00FF. That block holds the radio's
# alignment data (it differs from radio to radio and the ADJ program edits
# it), so NewChirp never sends it either.
WRITE_START = 0x0100
WRITE_STOP = RADIO_SIZE
WRITE_GROUP = 8
ACK = 0xFB
# CS-41S treats FA in place of FB as a refusal and stops (FUN_00434f34,
# states 0x0A/0x0C).
NAK = 0xFA
END_PREFIX = b"Icom Inc."
CLONE_OK = 0xE6
# Seconds to wait for each FB and for the E6 result. CS-41S gets FB within
# 0.3 s; eight 46-byte frames take about 0.4 s to send at 9600. CS-41S
# itself allows 2 s per answer (FUN_00433230 -> FUN_00434bc4(2000)).
ACK_TIMEOUT = 3.0

# The E5 suffix is the number of E4 frames in the transfer, as two hex
# digits of its low byte: FUN_00434f34 state 0x0D formats "%02X" with the
# frame counter it increments for every E4 (param_4[0x15]), and
# FUN_004366a0 checks the radio's E5 the same way. 392 frames written ->
# "88" (capture UID 1297); 408 frames read -> "98" (every radio read in
# UIDs 1269, 1271 and 1383, whatever the data).
def _end_frame(frames):
    return END_PREFIX + b"%02X" % (frames & 0xFF)


# Before E3, CS-41S plays a fixed E8 preamble (FUN_00432f38, built at
# 0x432fac-0x4330f2; its arguments are the model word 2928, 0, and two
# ASCII digits pushed as immediates):
#
#   38400  20 x FE, EE EF E8 29 28 00 00 01 '2' '7' FD
#    9600  FE FE EE EF E8 29 28 00 00 55 '0' d FD     d = '1' clone-in,
#                                                     '0' clone-out
#   then at normal speed (the high-speed path sends 01 '0' '9' at 9600
#   and moves to 38400 instead):
#   38400  20 x FE, EE EF E8 29 28 00 00 01 '2' '7' FD
#
# after which the port returns to 9600 and E3 follows with 12 FE. The
# capture shows the same frames, each in its own port session about
# 0.19 s apart, and the radio answers none of them. CS-41S plays this
# preamble before every identify, read and write. These are the only E8
# frames NewChirp sends: fixed bytes, word 0000. The ADJ program's
# alignment registers use E8 29 28 01 00 and are never sent.
NORMAL_BAUD = 9600
PREAMBLE_BAUD = 38400
PREAMBLE_GAP = 0.2
_E8_PREFIX = b"\xee\xef\xe8" + MODEL_ID
WRITE_PREAMBLE = (
    (PREAMBLE_BAUD, b"\xfe" * 20 + _E8_PREFIX + b"\x0127\xfd"),
    (NORMAL_BAUD, b"\xfe\xfe" + _E8_PREFIX + b"\x5501\xfd"),
    (PREAMBLE_BAUD, b"\xfe" * 20 + _E8_PREFIX + b"\x0127\xfd"),
)


def _read_byte(pipe, deadline):
    while time.monotonic() < deadline:
        data = pipe.read(1)
        if data:
            return data[0]
    return None


def _wait_for_ack(pipe, timeout=ACK_TIMEOUT):
    """Wait for the radio's FB or FA, skipping the cable's echo.

    Returns ACK, NAK, or None on timeout. Echoed E3/E4/E5 frames never
    contain FB or FA: E4 data is ASCII hex.
    """
    deadline = time.monotonic() + timeout
    while True:
        byte = _read_byte(pipe, deadline)
        if byte is None or byte in (ACK, NAK):
            return byte


def _wait_for_result(pipe, timeout=ACK_TIMEOUT):
    """Return the status byte of the radio's E6 frame, or None."""
    deadline = time.monotonic() + timeout
    window = b""
    while True:
        byte = _read_byte(pipe, deadline)
        if byte is None:
            return None
        window = (window + bytes((byte,)))[-3:]
        if window == bytes((0xEF, 0xEE, CLONE_OK)):
            return _read_byte(pipe, deadline)


def _discard_input(pipe):
    reset = getattr(pipe, "reset_input_buffer", None)
    if reset is not None:
        reset()


def _identify(radio):
    """E0 identify as CS-41S sends it; returns the radio's model words."""
    model = icf.get_model_data(radio, mdata=icf._id_query_payload(radio))
    if model[:2] != MODEL_PREFIX:
        raise errors.RadioError(
            "The radio did not identify as an IC-41S (model words %s)"
            % model[:4].hex(" "))
    LOG.info("IC-41S identified as %s", model[:4].hex(" "))
    return bytes(model[:4])


def _download(radio):
    """Clone 0x0000-0x197F out of the radio.

    CHIRP's icf._clone_from_radio, with the model check above. E2 carries
    the model words the radio reported, as CS-41S ADJ does at 9600
    (E2 29 28 01 00, capture UID 1271).
    """
    model = _identify(radio)
    icf.send_clone_frame(radio, icf.CMD_CLONE_OUT, model, raw=True)

    stream = icf.RadioStream(radio.pipe)
    image = memmap.MemoryMapBytes(b"\x00" * radio.get_memsize())
    addr = 0
    got_end = False
    last_frame = time.time()
    while not got_end:
        frames = stream.get_frames()
        if not frames and time.time() - last_frame > 10:
            break
        for frame in frames:
            last_frame = time.time()
            if frame.cmd == icf.CMD_CLONE_DAT:
                _src, addr = icf.process_data_frame(radio, frame, image)
            elif frame.cmd == icf.CMD_CLONE_END:
                image.truncate(addr)
                got_end = True
        if radio.status_fn:
            status = chirp_common.Status()
            status.msg = "Cloning from radio"
            status.max = radio.get_memsize()
            status.cur = addr
            radio.status_fn(status)
    if not got_end:
        raise errors.RadioError(
            "The IC-41S stopped sending at 0x%04X before the end of the "
            "clone. Turn the radio off and on and read again." % addr)
    return image


def _upload(radio):
    """Write 0x0100-0x197F the way CS-41S does (see the notes above)."""
    image = radio._mmap.get_packed()
    if len(image) < WRITE_STOP:
        raise errors.RadioError("IC-41S image is too short to write")

    try:
        _identify(radio)
    except errors.RadioNoResponse:
        raise
    except errors.RadioError as error:
        raise errors.RadioError("%s; nothing was written" % error)

    _discard_input(radio.pipe)
    _send_write_preamble(radio.pipe)
    icf.send_clone_frame(radio, icf.CMD_CLONE_IN, MODEL_ID, raw=True)
    answer = _wait_for_ack(radio.pipe)
    if answer != ACK:
        raise errors.RadioError(
            "The IC-41S %s the write request; nothing was written. Turn "
            "the radio off and on and try again."
            % ("refused" if answer == NAK else "did not accept"))

    status = chirp_common.Status()
    status.msg = "Cloning to radio"
    status.max = WRITE_STOP
    addresses = list(range(WRITE_START, WRITE_STOP, BLOCK_SIZE))
    for group in range(0, len(addresses), WRITE_GROUP):
        for address in addresses[group:group + WRITE_GROUP]:
            chunk = struct.pack(">HB", address, BLOCK_SIZE)
            chunk += image[address:address + BLOCK_SIZE]
            icf.send_clone_frame(radio, icf.CMD_CLONE_DAT, chunk,
                                 raw=False, checksum=True)
        last = addresses[min(group + WRITE_GROUP, len(addresses)) - 1]
        answer = _wait_for_ack(radio.pipe)
        if answer != ACK:
            raise errors.RadioError(
                "The IC-41S %s after address 0x%04X. Its channels may be "
                "partly written: write again, or restore your backup "
                "image." % ("refused the data" if answer == NAK
                            else "stopped answering", last))
        if radio.status_fn:
            status.cur = last + BLOCK_SIZE
            radio.status_fn(status)

    icf.send_clone_frame(radio, icf.CMD_CLONE_END,
                         _end_frame(len(addresses)), raw=True)
    result = _wait_for_result(radio.pipe)
    if result is None:
        raise errors.RadioError(
            "The IC-41S did not confirm the write. Read it back and check "
            "the channels before using it.")
    if result != 0x00:
        raise errors.RadioError(
            "The IC-41S rejected the write (status %02X). Read it back and "
            "check the channels before using it." % result)


def _send_write_preamble(pipe):
    """Send CS-41S's normal-speed clone-in preamble, then return to 9600."""
    try:
        for baud, frame in WRITE_PREAMBLE:
            pipe.baudrate = baud
            pipe.write(frame)
            flush = getattr(pipe, "flush", None)
            if flush is not None:
                flush()
            time.sleep(PREAMBLE_GAP)
            _discard_input(pipe)
    finally:
        pipe.baudrate = NORMAL_BAUD


class _FillPipe:
    """Serial wrapper that adds the CS-41S FE fill before request frames."""

    def __init__(self, pipe):
        self._pipe = pipe

    def write(self, data):
        data = bytes(data)
        if (len(data) > 4 and data[:2] == b"\xfe\xfe"
                and data[4] in FILLED_COMMANDS):
            data = b"\xfe" * FE_FILL + data
        return self._pipe.write(data)

    def __getattr__(self, name):
        return getattr(self._pipe, name)

    def __setattr__(self, name, value):
        # The write preamble changes the port speed; it must reach the
        # real port, not this wrapper.
        if name == "_pipe":
            object.__setattr__(self, name, value)
        else:
            setattr(self._pipe, name, value)


@directory.register
class IcomIC41SRadio(icf.IcomCloneModeRadio, chirp_common.ExperimentalRadio):
    """Icom IC-41S UHF CB transceiver."""

    VENDOR = "Icom"
    MODEL = "IC-41S"
    BAUD_RATE = 9600
    _model = MODEL_FIELD
    _memsize = RADIO_SIZE
    _endframe = END_FRAME
    _ranges = [(0x0000, RADIO_SIZE, BLOCK_SIZE)]
    # Writing follows CS-41S's normal-speed clone-in (capture UID 1297 and
    # EX2928E.exe, see _upload): E8 preamble, E3 at 9600, 0x0100-0x197F in
    # groups of eight with FB, E5 with the frame count. Experimental until
    # an owner's write reads back correctly after a power cycle.
    _can_hispeed = False
    _raw_frames = False
    _highbit_flip = False
    # CS-41S sends the model words 2928 0000 in the E0 identify request;
    # an IC-41S that CS-41S reads ignored the all-zero query (UIDs 1090,
    # 1151, 1159).
    _id_query_with_model = True
    # Serial monitor captures (UIDs 1269, 1271): CS-41S opens the port with
    # RTS set and DTR cleared, and the radio's E1 identify reply starts
    # about 300 ms after the E0 request. NewChirp waited 250 ms and saw only
    # the cable echo. CS-41S ADJ reads the same radio with DTR set, so the
    # wait is the likely cause; DTR follows CS-41S anyway. NewChirp clones at
    # 9600. Reads send no E8; writes send only CS-41S's fixed normal-speed
    # E8 preamble (docs/IC41S_PROTOCOL.md, "E8 preamble").
    WANTS_DTR = False
    WANTS_RTS = True
    NEWCHIRP_READ_TIMEOUT = 1.0
    _num_banks = 8
    _icf_data = {
        "MapRev": 1,
        "recordsize": BLOCK_SIZE,
    }

    def __init__(self, pipe):
        if pipe is not None and hasattr(pipe, "write") \
                and not isinstance(pipe, (str, bytes)):
            pipe = _FillPipe(pipe)
        super().__init__(pipe)
        self._channel_start = CHANNEL_START_WITHOUT_ZONES
        self._channel_count = 1

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "Icom IC-41S support is experimental. Reads have matched "
            "CS-41S byte for byte on a real radio. Writing sends exactly "
            "what CS-41S Rev. 1.3 sends, but it has not yet been confirmed "
            "on a radio. Read first, save the unedited image as a backup, "
            "and read the radio back after writing.\n"
        )
        prompts.info = (
            "Use an Icom OPC-478/U/UC programming cable in the [SP] jack. "
            "Turn the radio off, connect the cable, then turn the radio on "
            "with [VOL]. "
            "Close Icom CS-41S before starting a transfer. The radio uses "
            "9600 baud, 8 data bits, no parity, and one stop bit."
        )
        prompts.pre_download = (
            "1. Turn the IC-41S off.\n"
            "2. Connect the OPC-478/U/UC cable to the [SP] jack and tighten "
            "the jack-cover screw.\n"
            "3. Turn the radio on with [VOL].\n"
            "4. Close CS-41S and any other program using the serial port.\n"
            "5. Read the radio and save the unedited image as a backup.\n\n"
            "Check channel order, RX/TX frequencies, split operation and "
            "8-character labels against CS-41S."
        )
        prompts.pre_upload = (
            "Experimental IC-41S write. Keep the backup image from your first "
            "unedited download. Do not disconnect the cable or turn off the "
            "radio during the transfer (about 25 seconds). NewChirp writes "
            "channels and settings from 0x0100 on, as CS-41S does, and "
            "never the radio's alignment block. Turn the radio off and on, "
            "read it back, and check every channel before relying on it."
        )
        return prompts

    def sync_in(self):
        self.pipe.baudrate = self.BAUD_RATE
        try:
            self._mmap = _download(self)
        except errors.RadioError:
            raise
        except Exception as error:
            LOG.exception("IC-41S read failed")
            raise errors.RadioError(
                "Failed to communicate with the radio: %s" % error)
        self.process_mmap()

    def sync_out(self):
        self.pipe.baudrate = self.BAUD_RATE
        try:
            _upload(self)
        except errors.RadioError:
            raise
        except Exception as error:
            LOG.exception("IC-41S write failed")
            raise errors.RadioError(
                "Failed to communicate with the radio: %s" % error)

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.memory_bounds = (1, max(1, self._channel_count))
        rf.valid_bands = list(VALID_BANDS)
        # The Australian 80-channel model ("IC-41S 15092011 Icom Aust") is
        # narrowband only; the record has no bandwidth bit to edit.
        rf.valid_modes = ["NFM"]
        rf.has_mode = False
        rf.valid_tmodes = [""]
        rf.has_ctone = False
        rf.has_dtcs = False
        rf.has_offset = False
        rf.valid_duplexes = ["", "split", "off"]
        rf.can_odd_split = True
        rf.has_tuning_step = False
        rf.valid_tuning_steps = list(TUNING_STEPS)
        rf.has_bank = False
        rf.has_settings = False
        rf.valid_name_length = 8
        rf.valid_characters = chirp_common.CHARSET_UPPER_NUMERIC + "-./"
        rf.valid_skips = ["", "S"]
        return rf

    def process_mmap(self):
        image = self._mmap.get_packed()
        if len(image) not in (RADIO_SIZE, MEM_SIZE):
            raise errors.InvalidDataError(
                "IC-41S image is %i bytes; expected %i from the radio or %i "
                "from a CS-41S file" % (len(image), RADIO_SIZE, MEM_SIZE)
            )
        self._channel_start, self._channel_count = _find_channel_layout(image)
        self._settings_offset = _find_settings_offset(image)
        self._memsize = len(image)
        LOG.info(
            "IC-41S image has %i channels at 0x%04X",
            self._channel_count,
            self._channel_start,
        )

    def load_mmap(self, filename):
        if filename.lower().endswith((".icf", ".ics")):
            self._icf_data, self._mmap = icf.read_file(filename)
            self.process_mmap()
        else:
            super().load_mmap(filename)

    def save_mmap(self, filename):
        if filename.lower().endswith((".icf", ".ics")):
            icf.write_file(self, filename)
        else:
            super().save_mmap(filename)

    @classmethod
    def match_model(cls, filedata, filename):
        if (
            filename.lower().endswith((".icf", ".ics"))
            and filedata[:4] == b"2928"
        ):
            return True
        return super().match_model(filedata, filename)

    @staticmethod
    def _transmit_frequency(mem):
        """The frequency mem would transmit on, or None for TX off."""
        if mem.duplex == "off":
            return None
        if mem.duplex == "split":
            return mem.offset
        return mem.freq

    def validate_memory(self, mem):
        problems = super().validate_memory(mem)
        if mem.empty:
            return problems
        tx_freq = self._transmit_frequency(mem)
        channel = TX_FORBIDDEN_HZ.get(tx_freq)
        if channel is not None:
            problems.append(chirp_common.ValidationWarning(
                "%s is UHF CB channel %s, where voice transmission is not "
                "allowed; transmit will be inhibited on this channel"
                % (chirp_common.format_freq(tx_freq), channel)))
        return problems

    def _scan_bit(self, number, bitmap):
        index = number - 1
        if index >= SCAN_BITMAP_BYTES * 8:
            return None
        return self._settings_offset + bitmap + index // 8, 0x80 >> (index % 8)

    def _scan_groups(self, number):
        group = RadioSettingGroup("extra", "Extra")
        for key, label, bitmap in SCAN_GROUPS:
            where = self._scan_bit(number, bitmap)
            if where is None:
                continue
            offset, mask = where
            value = bool(self._mmap[offset][0] & mask)
            group.append(RadioSetting(key, label,
                                      RadioSettingValueBoolean(value)))
        return group

    def _set_scan_groups(self, mem):
        values = {key: True for key, _label, _bitmap in SCAN_GROUPS}
        for setting in (mem.extra or []):
            if setting.get_name() in values:
                values[setting.get_name()] = bool(setting.value)
        for key, _label, bitmap in SCAN_GROUPS:
            where = self._scan_bit(mem.number, bitmap)
            if where is None:
                continue
            offset, mask = where
            byte = self._mmap[offset][0]
            byte = byte | mask if values[key] else byte & ~mask
            self._mmap[offset] = bytes([byte & 0xFF])

    def get_raw_memory(self, number):
        _offset, raw = _record(self._mmap, self._channel_start, number)
        return repr(raw)

    def get_memory(self, number):
        mem = chirp_common.Memory()
        mem.number = number

        _offset, raw = _record(self._mmap, self._channel_start, number)
        rx_freq = _u32(raw, 0)
        tx_freq = _u32(raw, 4)
        flags = _flags(raw)

        if not (flags & FLAG_ACTIVE) or not _valid_frequency(rx_freq):
            mem.empty = True
            return mem

        # The radio stores whole hertz. CHIRP's fix_rounded_step is for
        # radios that drop the last digits, and it stopped every 12.5 kHz
        # UHF CB channel such as 476.4375 MHz with "Unable to correct
        # rounded frequency": channels 49-93 did not decode on a real
        # read (2026-12-10, mailbox UID 1383).
        mem.freq = rx_freq
        mem.name = _decode_name(raw[12:20])
        mem.mode = "NFM"
        mem.skip = "" if flags & FLAG_SCAN else "S"
        mem.extra = self._scan_groups(number)

        if tx_freq & TX_INHIBIT:
            mem.duplex = "off"
            mem.offset = 0
        elif (
            _valid_frequency(tx_freq)
            and tx_freq != rx_freq
        ):
            mem.duplex = "split"
            mem.offset = tx_freq
        else:
            mem.duplex = ""
            mem.offset = 0

        return mem

    def set_memory(self, mem):
        offset, raw = _record(
            self._mmap, self._channel_start, mem.number
        )
        updated = bytearray(raw)
        flags = _flags(raw)

        if mem.empty:
            updated[0:4] = _pack_u32(0)
            updated[4:8] = _pack_u32(0x80000000)
            updated[8:10] = TONE_OFF_BYTES
            updated[10:12] = TONE_OFF_BYTES
            updated[12:20] = b" " * 8
            flags &= ~(FLAG_ACTIVE | FLAG_NAME)
        else:
            if not _valid_frequency(mem.freq):
                raise errors.RadioError(
                    "IC-41S receive frequency must be between 450 and "
                    "520 MHz"
                )

            flags |= FLAG_ACTIVE
            if mem.skip == "S":
                flags &= ~FLAG_SCAN
            else:
                flags |= FLAG_SCAN
            tx_freq = mem.freq
            if mem.duplex == "off":
                tx_freq = mem.freq | TX_INHIBIT
            elif mem.duplex == "split":
                tx_freq = mem.offset
                if not _valid_frequency(tx_freq):
                    raise errors.RadioError(
                        "IC-41S transmit frequency must be between 450 and "
                        "520 MHz"
                    )
            if tx_freq in TX_FORBIDDEN_HZ:
                # Never enable transmit on 22/23 or 61-63. Write the
                # channel exactly as TX off (CS-41S's own encoding); the
                # receive side and the rest of the channel are kept.
                tx_freq = mem.freq | TX_INHIBIT

            updated[0:4] = _pack_u32(mem.freq)
            updated[4:8] = _pack_u32(tx_freq)
            updated[12:20] = _encode_name(mem.name or "")
            if updated[12:20].strip():
                flags |= FLAG_NAME
            else:
                flags &= ~FLAG_NAME
            # A channel with no scan-group values (a new one) joins all
            # three groups, as CS-41S's own default image does.
            self._set_scan_groups(mem)

        updated[20:22] = _pack_flags(flags)
        self._mmap.set(offset, bytes(updated))
