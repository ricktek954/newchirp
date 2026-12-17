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
FLAG_DUPLEX = 0x20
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
TONE_OFF_BYTES = b"\x80\x00"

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
# cs41WRITE.txt, mailbox UID 1297, 2026-12-05):
#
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
WRITE_END_FRAME = b"Icom Inc.88"
CLONE_OK = 0xE6
# Seconds to wait for each FB and for the E6 result. CS-41S gets FB within
# 0.3 s at 38400; eight 46-byte frames take about 0.4 s to send at 9600.
ACK_TIMEOUT = 3.0


def _read_byte(pipe, deadline):
    while time.monotonic() < deadline:
        data = pipe.read(1)
        if data:
            return data[0]
    return None


def _wait_for_ack(pipe, timeout=ACK_TIMEOUT):
    """Wait for the radio's FB, skipping the cable's echo of our frames.

    Echoed E3/E4 frames never contain FB: E4 data is ASCII hex.
    """
    deadline = time.monotonic() + timeout
    while True:
        byte = _read_byte(pipe, deadline)
        if byte is None:
            return False
        if byte == ACK:
            return True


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
    icf.send_clone_frame(radio, icf.CMD_CLONE_IN, MODEL_ID, raw=True)
    if not _wait_for_ack(radio.pipe):
        raise errors.RadioError(
            "The IC-41S did not accept the write request; nothing was "
            "written. Turn the radio off and on and try again.")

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
        if not _wait_for_ack(radio.pipe):
            raise errors.RadioError(
                "The IC-41S stopped answering after address 0x%04X. Its "
                "channels may be partly written: write again, or restore "
                "your backup image." % last)
        if radio.status_fn:
            status.cur = last + BLOCK_SIZE
            radio.status_fn(status)

    icf.send_clone_frame(radio, icf.CMD_CLONE_END, WRITE_END_FRAME, raw=True)
    result = _wait_for_result(radio.pipe)
    if result is None:
        raise errors.RadioError(
            "The IC-41S did not confirm the write. Read it back and check "
            "the channels before using it.")
    if result != 0x00:
        raise errors.RadioError(
            "The IC-41S rejected the write (status %02X). Read it back and "
            "check the channels before using it." % result)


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
    # The write path follows the CS-41S capture (UID 1297), but stays off
    # until a NewChirp read has worked on a real radio, and because two
    # details are unconfirmed: CS-41S wrote at 38400 after its E8 speed
    # switch, while NewChirp writes at 9600 and never sends E8 (an unanswered
    # E3 aborts before any data is sent); and whether the E5 suffix "88" is
    # fixed or depends on the data (CHIRP's other Icom drivers use a fixed
    # suffix per model).
    NEWCHIRP_WRITE_DISABLED = True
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
    # wait is the likely cause; DTR follows CS-41S anyway. NewChirp stays at
    # 9600 and never sends E8, which is also the radio's alignment command
    # (docs/IC41S_PROTOCOL.md, "E8 and clone speed").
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
            "Icom IC-41S support is experimental. The clone transport and "
            "22-byte channel records were recovered from CS-41S Cloning "
            "Software Rev. 1.3, but this driver has not been validated on "
            "physical hardware. NewChirp reads the radio only for now; "
            "writing stays disabled until a NewChirp read has been checked "
            "against CS-41S. Save the unedited image as a backup.\n"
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
            "radio during the transfer. Read the radio back afterward and "
            "verify every channel before relying on it."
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

        if tx_freq & TX_INHIBIT:
            mem.duplex = "off"
            mem.offset = 0
        elif (
            flags & FLAG_DUPLEX
            and _valid_frequency(tx_freq)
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
            flags &= ~(FLAG_ACTIVE | FLAG_DUPLEX)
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
                flags &= ~FLAG_DUPLEX
            elif mem.duplex == "split":
                tx_freq = mem.offset
                if not _valid_frequency(tx_freq):
                    raise errors.RadioError(
                        "IC-41S transmit frequency must be between 450 and "
                        "520 MHz"
                    )
                flags |= FLAG_DUPLEX
            else:
                flags &= ~FLAG_DUPLEX

            updated[0:4] = _pack_u32(mem.freq)
            updated[4:8] = _pack_u32(tx_freq)
            updated[12:20] = _encode_name(mem.name or "")

        updated[20:22] = _pack_flags(flags)
        self._mmap.set(offset, bytes(updated))
