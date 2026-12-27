# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental Icom IC-7110 and IC-705 driver over CI-V.

Icom's IC-7110 CI-V Reference Guide documents the whole memory record
(command 1A 00, p. 22), so channels are read and written one at a time with
the radio's own acknowledged commands. CS-7110 clones the complete radio
image instead; it was used to check the option lists and the split layout.
See docs/ICOM_IC7110_PROTOCOL.md for the evidence.

The radio keeps up to 500 channels anywhere in 100 groups of 100 slots, plus
four Call channels. Each group is a sub-device (a zone in NewChirp), so one
read asks for 100 addresses instead of 10,000.

The IC-705 CI-V Reference Guide (p. 18) documents the same 115-byte record,
groups and limits at address A4h, but only tone codes 0-3. See
docs/ICOM_IC705_PROTOCOL.md.

Neither radio has been tested yet. Every write therefore reads the
slot first, sends nothing when the channel is unchanged, requires the
radio's OK reply, and reads the slot back before the next one is written.
"""

import collections
import logging

from chirp import chirp_common, directory, errors
from chirp.drivers import icf
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettingValueBoolean,
    RadioSettingValueInteger,
    RadioSettingValueList,
    RadioSettingValueString,
)


LOG = logging.getLogger(__name__)

CONTROLLER_ADDRESS = 0xE0
CMD_OK = 0xFB
CMD_NG = 0xFA
# USB ignores the rate; [REMOTE] is 4800-19200 or Auto.
BAUD_RATES = (115200, 19200, 9600, 4800, 38400, 57600)

GROUP_COUNT = 100
GROUP_SLOTS = 100
CALL_GROUP = 100
CALL_COUNT = 4
MAX_CHANNELS = 500
MAX_SKIPPED_FRAMES = 50

# Record offsets, zero based (guide indexes minus one).
SPLIT_SELECT = 4
RX_BLOCK = 5
BLOCK_SIZE = 47
TX_BLOCK = RX_BLOCK + BLOCK_SIZE
NAME = TX_BLOCK + BLOCK_SIZE
NAME_LENGTH = 16
RECORD_SIZE = NAME + NAME_LENGTH

# Fields inside a 47-byte RX or TX block.
FREQ = slice(0, 5)
MODE = slice(5, 6)
FILTER = slice(6, 7)
DATA = slice(7, 8)
DUPLEX_TONE = slice(8, 9)
DSQL = slice(9, 10)
RTONE = slice(10, 13)
CTONE = slice(13, 16)
DTCS_POLARITY = slice(16, 17)
DTCS = slice(17, 19)
CSQL = slice(19, 20)
OFFSET = slice(20, 23)
UR_CALL = slice(23, 31)
R1_CALL = slice(31, 39)
R2_CALL = slice(39, 47)
BLOCK_FIELDS = (FREQ, MODE, FILTER, DATA, DUPLEX_TONE, DSQL, RTONE, CTONE,
                DTCS_POLARITY, DTCS, CSQL, OFFSET, UR_CALL, R1_CALL, R2_CALL)

MODES = {
    0x00: "LSB", 0x01: "USB", 0x02: "AM", 0x03: "CW", 0x04: "RTTY",
    0x05: "FM", 0x06: "WFM", 0x07: "CWR", 0x08: "RTTYR", 0x17: "DV",
}
MODE_CODES = {name: code for code, name in MODES.items()}
DUPLEXES = {0: "", 1: "-", 2: "+"}
DUPLEX_CODES = {name: code for code, name in DUPLEXES.items()}
TONE_MODES = {
    0: ("", None),
    1: ("Tone", None),
    2: ("TSQL", None),
    3: ("DTCS", None),
    4: ("Cross", "DTCS->"),
    5: ("Cross", "Tone->DTCS"),
    6: ("Cross", "DTCS->Tone"),
    7: ("Cross", "Tone->Tone"),
}
# High nibble transmit, low nibble receive; 1 = reverse (guide p. 27).
POLARITIES = {0x00: "NN", 0x01: "NR", 0x10: "RN", 0x11: "RR"}
POLARITY_CODES = {name: code for code, name in POLARITIES.items()}

FILTERS = ["FIL1", "FIL2", "FIL3"]
SELECTS = ["OFF", "Select 1", "Select 2", "Select 3"]
DIGITAL_SQUELCH = ["OFF", "DSQL", "CSQL"]
CALL_CHARSET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 /"
NAME_CHARSET = (chirp_common.CHARSET_ALPHANUMERIC
                + "!#$%&\\?\"'`^+-*/.,:;=<>()[]{}|_~@")

# What differs between the radios sharing this record. tones holds the memory
# tone codes the radio's CI-V guide documents.
Model = collections.namedtuple("Model", "name address help tones")

IC7110_HELP = (
    "Connect a USB cable to the RF unit or the controller and choose "
    "\"Serial Port A (CI-V)\", not port B. For the controller's USB port, "
    "set USB (Controller) on FUNCTION screen 2 to COM. In MENU > SET > "
    "Connectors > CI-V, CI-V Address must be BAh. Close CS-7110 and any "
    "logging or remote-control program using the port."
)
IC705_HELP = (
    "Connect a USB cable to the radio's [microUSB] port. The radio shows up "
    "as two serial ports; choose \"Serial Port A (CI-V)\", not port B. If "
    "they are not labeled, try the other one. In MENU > SET > Connectors > "
    "CI-V, CI-V Address must be A4h. Close CS-705 and any logging or "
    "remote-control program using the port."
)
IC7110 = Model("IC-7110", 0xBA, IC7110_HELP, frozenset(TONE_MODES))
# The IC-705 has cross tones too (command 16 5D), but its guide does not say
# how a memory stores them, so those channels are never rewritten.
IC705 = Model("IC-705", 0xA4, IC705_HELP, frozenset(range(4)))


def _to_bcd(value, length):
    """Big-endian BCD."""
    return bytes.fromhex("%0*d" % (length * 2, value))


def _from_bcd(raw):
    text = bytes(raw).hex()
    if not text.isdigit():
        raise ValueError("invalid BCD %s" % text)
    return int(text)


def _to_lbcd(value, length):
    return _to_bcd(value, length)[::-1]


def _from_lbcd(raw):
    return _from_bcd(bytes(raw)[::-1])


def _text(raw):
    return bytes(raw).replace(b"\x00", b" ").decode(
        "ascii", errors="replace").rstrip()


def _pad(text, length):
    return str(text).encode("ascii", errors="replace")[:length].ljust(length)


def _address(group, channel):
    return _to_bcd(group, 2) + _to_bcd(channel, 2)


def _blank_block():
    block = bytearray(BLOCK_SIZE)
    block[MODE] = bytes([MODE_CODES["FM"]])
    block[FILTER] = b"\x01"
    block[RTONE] = block[CTONE] = _to_bcd(885, 3)
    block[DTCS] = _to_bcd(23, 2)
    block[UR_CALL] = _pad("CQCQCQ", 8)
    block[R1_CALL] = block[R2_CALL] = _pad("", 8)
    return block


def _option(options, index):
    return options[index] if index < len(options) else options[0]


def _build_extra(select, block):
    extra = RadioSettingGroup("extra", "Extra")

    def add(key, label, value, doc):
        setting = RadioSetting(key, label, value)
        setting.set_doc(doc)
        extra.append(setting)

    def choice(options, index):
        return RadioSettingValueList(options, _option(options, index))

    def call(field):
        text = "".join(char for char in _text(block[field]).upper()
                       if char in CALL_CHARSET)
        return RadioSettingValueString(0, 8, text, False, CALL_CHARSET)

    try:
        code = _from_bcd(block[CSQL])
    except ValueError:
        code = 0
    add("filter", "Filter", choice(FILTERS, max(block[FILTER][0] - 1, 0)),
        "IF filter FIL1, FIL2 or FIL3")
    add("data_mode", "Data mode", RadioSettingValueBoolean(
        block[DATA][0] == 1), "Data mode for this channel")
    add("select", "Select scan", choice(SELECTS, select),
        "Select memory scan group")
    add("digital_squelch", "Digital squelch",
        choice(DIGITAL_SQUELCH, block[DSQL][0] >> 4),
        "D-STAR call sign (DSQL) or code (CSQL) squelch")
    add("csql_code", "CSQL code", RadioSettingValueInteger(0, 99, code),
        "D-STAR digital code squelch code")
    add("ur_call", "UR call sign", call(UR_CALL),
        "D-STAR destination call sign")
    add("r1_call", "R1 call sign", call(R1_CALL),
        "D-STAR access repeater call sign")
    add("r2_call", "R2 call sign", call(R2_CALL),
        "D-STAR gateway or link repeater call sign")
    return extra


def _blank_extra():
    return _build_extra(0, _blank_block())


def _undocumented(receive, tones):
    """Name the first receive value this driver cannot write back."""
    mode = receive[MODE][0]
    if mode not in MODES:
        return "mode 0x%02X" % mode
    tone = receive[DUPLEX_TONE][0] & 0x0F
    if tone not in tones:
        return "tone setting %i" % tone
    duplex = receive[DUPLEX_TONE][0] >> 4
    if duplex not in DUPLEXES:
        return "duplex setting %i" % duplex
    return None


def decode_record(record, memory, tones=IC7110.tones):
    """Fill memory from a complete 115-byte record."""
    record = bytes(record)
    if len(record) != RECORD_SIZE:
        raise errors.InvalidDataError(
            "expected %i bytes, got %i" % (RECORD_SIZE, len(record)))
    receive = record[RX_BLOCK:TX_BLOCK]
    transmit = record[TX_BLOCK:NAME]

    memory.freq = _from_lbcd(receive[FREQ])
    memory.name = _text(record[NAME:])
    memory.mode = MODES.get(receive[MODE][0], "FM")
    unknown = _undocumented(receive, tones)
    if unknown:
        memory.immutable = list(memory.immutable) + ["mode"]
        memory.comment = (
            "Unknown %s; this channel cannot be changed" % unknown)

    tone = receive[DUPLEX_TONE][0] & 0x0F
    memory.tmode, cross = (
        TONE_MODES[tone] if tone in tones else ("", None))
    if cross:
        memory.cross_mode = cross
    for attribute, field in (("rtone", RTONE), ("ctone", CTONE)):
        try:
            value = _from_bcd(receive[field]) / 10.0
        except ValueError:
            value = 0
        setattr(memory, attribute,
                value if value in chirp_common.TONES else 88.5)
    try:
        code = _from_bcd(receive[DTCS])
    except ValueError:
        code = 0
    memory.dtcs = code if code in chirp_common.DTCS_CODES else 23
    memory.dtcs_polarity = POLARITIES.get(receive[DTCS_POLARITY][0], "NN")

    if record[SPLIT_SELECT] >> 4:
        memory.duplex = "split"
        memory.offset = _from_lbcd(transmit[FREQ])
    else:
        memory.duplex = DUPLEXES.get(receive[DUPLEX_TONE][0] >> 4, "")
        memory.offset = _from_lbcd(receive[OFFSET]) * 100
    memory.extra = _build_extra(record[SPLIT_SELECT] & 0x0F, receive)
    return memory


def encode_record(memory, address, existing=None):
    """Build the record for memory.

    Values the memory does not carry (a CSV row has no extras) come from
    the existing record, but only when it holds the same frequency: another
    channel's filter or call signs must not leak into this one.
    """
    old = None
    if existing is not None:
        old = bytes(existing)
        if _from_lbcd(old[RX_BLOCK:TX_BLOCK][FREQ]) != int(memory.freq):
            old = None
    old_receive = old[RX_BLOCK:TX_BLOCK] if old else None
    block = bytearray(old_receive) if old else _blank_block()
    select = old[SPLIT_SELECT] & 0x0F if old else 0

    block[FREQ] = _to_lbcd(int(memory.freq), 5)
    block[MODE] = bytes([MODE_CODES[memory.mode]])
    split = memory.duplex == "split"
    tone = next(code for code, (tmode, cross) in TONE_MODES.items()
                if tmode == memory.tmode
                and (cross is None or cross == memory.cross_mode))
    duplex = 0 if split else DUPLEX_CODES[memory.duplex]
    block[DUPLEX_TONE] = bytes([duplex << 4 | tone])
    block[RTONE] = _to_bcd(int(round(memory.rtone * 10)), 3)
    block[CTONE] = _to_bcd(int(round(memory.ctone * 10)), 3)
    block[DTCS_POLARITY] = bytes([POLARITY_CODES[memory.dtcs_polarity]])
    block[DTCS] = _to_bcd(int(memory.dtcs), 2)
    if not split:
        block[OFFSET] = _to_lbcd(int(memory.offset) // 100, 3)

    for setting in memory.extra or []:
        key, value = setting.get_name(), setting.value
        if key == "filter":
            block[FILTER] = bytes([FILTERS.index(str(value)) + 1])
        elif key == "data_mode":
            block[DATA] = bytes([1 if bool(value) else 0])
        elif key == "select":
            select = SELECTS.index(str(value))
        elif key == "digital_squelch":
            block[DSQL] = bytes([DIGITAL_SQUELCH.index(str(value)) << 4])
        elif key == "csql_code":
            block[CSQL] = _to_bcd(int(value), 1)
        elif key in ("ur_call", "r1_call", "r2_call"):
            field = {"ur_call": UR_CALL, "r1_call": R1_CALL,
                     "r2_call": R2_CALL}[key]
            block[field] = _pad(str(value).upper(), 8)

    # Icom asks for the same data in the transmit block when split is off.
    transmit = bytearray(block)
    if split:
        if old and old[SPLIT_SELECT] >> 4:
            # A split channel can transmit with its own mode or tone. Keep
            # those unless the matching receive value was edited.
            old_transmit = old[TX_BLOCK:NAME]
            for field in BLOCK_FIELDS:
                if bytes(block[field]) == old_receive[field]:
                    transmit[field] = old_transmit[field]
        transmit[FREQ] = _to_lbcd(int(memory.offset), 5)

    if address[:2] == _to_bcd(CALL_GROUP, 2):
        select = 0
    return (bytes(address) + bytes([(1 if split else 0) << 4 | select])
            + bytes(block) + bytes(transmit)
            + _pad(memory.name, NAME_LENGTH))


def _canonical(record, tones):
    """The record as this driver would write it back unedited."""
    record = bytes(record)
    memory = decode_record(record, chirp_common.Memory(), tones)
    return encode_record(memory, record[:4], record)


class _CivLink:
    """One CI-V connection, shared by the radio and its groups."""

    def __init__(self, pipe, model):
        self.pipe = pipe
        self.model = model
        self.detected = False

    def _discard_input(self):
        reset = getattr(self.pipe, "reset_input_buffer", None)
        if callable(reset):
            reset()

    def _read_frame(self):
        data = bytearray()
        while True:
            char = self.pipe.read(1)
            if not char:
                raise errors.RadioNoResponse(
                    "The %s did not answer (%i bytes received). %s"
                    % (self.model.name, len(data), self.model.help))
            data += char
            if char != b"\xfd":
                continue
            start = data.rfind(b"\xfe\xfe")
            if start >= 0 and len(data) - start >= 6:
                return bytes(data[start:])
            data.clear()

    def transact(self, payload):
        """Send 1A 00 + payload; return (command, data) of the reply.

        Echoes of our own command and CI-V Transceive broadcasts (sent when
        someone turns the dial) are not replies and are skipped.
        """
        self._discard_input()
        self.pipe.write(
            bytes([0xFE, 0xFE, self.model.address, CONTROLLER_ADDRESS,
                   0x1A, 0x00])
            + bytes(payload) + b"\xfd")
        for _attempt in range(MAX_SKIPPED_FRAMES):
            frame = self._read_frame()
            if (frame[2] != CONTROLLER_ADDRESS
                    or frame[3] != self.model.address):
                continue
            if frame[4] in (CMD_OK, CMD_NG):
                return frame[4], b""
            if frame[4:6] == b"\x1a\x00":
                return 0x1A, frame[6:-1]
        raise errors.RadioError(
            "The CI-V port is busy with other traffic. Close other programs "
            "using the radio and turn CI-V Transceive off, then try again.")

    def detect(self):
        if self.detected:
            return
        self.pipe.timeout = 0.5
        try:
            for baud in BAUD_RATES:
                self.pipe.baudrate = baud
                try:
                    self.transact(_address(0, 0))
                except errors.RadioError:
                    continue
                LOG.info("%s answered at %i baud", self.model.name, baud)
                self.detected = True
                return
        finally:
            self.pipe.timeout = 1
        raise errors.RadioNoResponse(
            "The %s did not answer at any CI-V speed. %s"
            % (self.model.name, self.model.help))

    def read_record(self, group, channel):
        """Return the channel's record, or None when the slot is blank."""
        self.detect()
        address = _address(group, channel)
        command, data = self.transact(address)
        if command != 0x1A:
            raise errors.RadioError(
                "The %s refused to read group %s channel %02i (CI-V reply "
                "%02X)." % (self.model.name, _group_label(group), channel,
                            command))
        if data[:4] != address:
            raise errors.RadioError(
                "The %s answered for a different channel (%s instead of "
                "%s)." % (self.model.name, data[:4].hex(), address.hex()))
        if data[4:] == b"\xff":
            return None
        if len(data) != RECORD_SIZE:
            raise errors.RadioError(
                "The %s sent %i bytes for group %s channel %02i; its "
                "CI-V guide documents %i. Close other programs sharing the "
                "port and try again. If it happens again, please send the "
                "debug log." % (self.model.name, len(data),
                                _group_label(group), channel, RECORD_SIZE))
        return data


def _group_label(group):
    return "CALL" if group == CALL_GROUP else "%02i" % group


class _GroupRadio(icf.IcomLiveRadio):
    VENDOR = "Icom"
    BAUD_RATE = 115200
    # RTS can key the transmitter (USB SEND/Keying menu); DTR stays on as in
    # CHIRP's other CI-V drivers.
    WANTS_RTS = False
    # Snapshots are CSV and lose extras; the bridge asks the radio for them.
    NEWCHIRP_LIVE_EXTRAS = True

    _civ = None
    _group = 0
    _slots = GROUP_SLOTS

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_settings = False
        rf.has_bank = False
        rf.has_ctone = True
        rf.has_dtcs = True
        rf.has_dtcs_polarity = True
        rf.has_rx_dtcs = False
        cross_modes = [TONE_MODES[code][1] for code in sorted(self._civ.tones)
                       if TONE_MODES[code][1]]
        rf.has_cross = bool(cross_modes)
        rf.has_tuning_step = False
        rf.has_nostep_tuning = True
        rf.can_odd_split = True
        rf.memory_bounds = (0, self._slots - 1)
        rf.valid_modes = list(MODES.values())
        rf.valid_duplexes = ["", "-", "+", "split"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS"]
        if cross_modes:
            rf.valid_tmodes.append("Cross")
            rf.valid_cross_modes = cross_modes
        rf.valid_skips = []
        rf.valid_bands = [(30000, 200000000), (400000000, 470000000)]
        rf.valid_characters = NAME_CHARSET
        rf.valid_name_length = NAME_LENGTH
        return rf

    def validate_memory(self, mem):
        messages = super().validate_memory(mem)
        if not mem.empty and mem.duplex in ("+", "-"):
            if not 0 <= mem.offset < 10000000 or mem.offset % 100:
                messages.append(chirp_common.ValidationError(
                    "The %s stores offsets below 10 MHz in 100 Hz steps; "
                    "use split for this channel" % self._civ.name))
        return messages

    def _check_number(self, number):
        if (not isinstance(number, int)
                or not 0 <= number < self._slots):
            raise errors.InvalidMemoryLocation(
                "Channel must be between 0 and %i" % (self._slots - 1))

    def get_raw_memory(self, number):
        self._check_number(number)
        record = self._link.read_record(self._group, number)
        return "blank" if record is None else record.hex(" ")

    def get_memory(self, number):
        self._check_number(number)
        memory = chirp_common.Memory()
        memory.number = number
        record = self._link.read_record(self._group, number)
        if record is None:
            memory.empty = True
            memory.extra = _blank_extra()
            return memory
        try:
            return decode_record(record, memory, self._civ.tones)
        except ValueError as exc:
            raise errors.InvalidDataError(
                "Group %s channel %02i: %s"
                % (_group_label(self._group), number, exc)) from exc

    def erase_memory(self, number):
        self._check_number(number)
        existing = self._link.read_record(self._group, number)
        if existing is None:
            return
        if self._group == CALL_GROUP:
            error = errors.RadioError(
                "The %s cannot clear a Call channel" % self._civ.name)
            error.newchirp_delete_refused = True
            error.channel_name = _text(existing[NAME:])
            raise error
        address = _address(self._group, number)
        self._send(address + b"\xff", number)
        if self._link.read_record(self._group, number) is not None:
            raise errors.RadioError(
                "The %s accepted the command but did not clear group %s "
                "channel %02i." % (self._civ.name,
                                   _group_label(self._group), number))

    def set_memory(self, memory):
        if memory.empty:
            self.erase_memory(memory.number)
            return
        self._check_number(memory.number)
        tones = self._civ.tones
        if not any(TONE_MODES[code][0] == memory.tmode for code in tones):
            raise errors.InvalidValueError(
                "NewChirp cannot write %s tones to the %s."
                % (memory.tmode, self._civ.name))
        existing = self._link.read_record(self._group, memory.number)
        address = _address(self._group, memory.number)
        record = encode_record(memory, address, existing)
        if existing is not None:
            if record == _canonical(existing, tones):
                return
            unknown = _undocumented(existing[RX_BLOCK:TX_BLOCK], tones)
            if unknown:
                raise errors.InvalidValueError(
                    "Group %s channel %02i uses unknown %s, so NewChirp "
                    "will not change it."
                    % (_group_label(self._group), memory.number, unknown))
        self._send(record, memory.number)
        stored = self._link.read_record(self._group, memory.number)
        if stored is None or _canonical(stored, tones) != record:
            raise errors.RadioError(
                "The %s accepted group %s channel %02i but stored it "
                "differently. The write stopped there. Please send the "
                "debug log." % (self._civ.name, _group_label(self._group),
                                memory.number))

    def _send(self, payload, number):
        command, _data = self._link.transact(payload)
        if command != CMD_OK:
            raise errors.RadioError(
                "The %s rejected group %s channel %02i. Check the "
                "frequency and mode, and that the radio is not already "
                "holding its limit of %i channels. The write stopped there."
                % (self._civ.name, _group_label(self._group), number,
                   MAX_CHANNELS))


class _GroupedRadio(_GroupRadio, chirp_common.ExperimentalRadio):
    """The whole radio: one sub-device per memory group."""

    _software = ""

    def __init__(self, pipe):
        super().__init__(pipe)
        self._link = _CivLink(pipe, self._civ)

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "Icom %s support is new and has not been tried on a real "
            "radio. It follows Icom's published CI-V guide. Before your "
            "first write, save the radio's settings to its microSD card or "
            "with %s, then change one channel and check it on the "
            "radio.\n" % (cls.MODEL, cls._software)
        )
        prompts.info = cls._civ.help
        prompts.pre_download = (
            cls._civ.help + "\n\nNewChirp reads one memory group (00-99) or "
            "the Call channels at a time. It starts with group 00; choose "
            "another group after the read."
        )
        prompts.pre_upload = (
            "Only the selected group is written, and only channels that "
            "changed. Keep the radio on and do not use its controls until "
            "the write finishes."
        )
        return prompts

    def get_features(self):
        rf = super().get_features()
        rf.has_sub_devices = True
        return rf

    def get_sub_devices(self):
        return [_Group(self, group) for group in range(GROUP_COUNT + 1)]


class _Group(_GroupRadio):
    """One memory group, or the Call channels."""

    def __init__(self, parent, group):
        super().__init__(parent.pipe)
        self._parent = parent
        self._link = parent._link
        self._civ = parent._civ
        self.MODEL = parent.MODEL
        self._group = group
        if group == CALL_GROUP:
            self._slots = CALL_COUNT
            self.VARIANT = "Call (144 C1, C2, 430 C1, C2)"
        else:
            self.VARIANT = "Group %02i" % group


directory.enable_reregistrations()


@directory.register
class IcomIC7110Radio(_GroupedRadio):
    """Icom IC-7110."""

    MODEL = "IC-7110"
    _civ = IC7110
    _software = "CS-7110"


@directory.register
class IcomIC705Radio(_GroupedRadio):
    """Icom IC-705."""

    MODEL = "IC-705"
    _civ = IC705
    _software = "CS-705"
