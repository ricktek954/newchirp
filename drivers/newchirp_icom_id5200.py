# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental, read-only Icom ID-5200 clone-mode driver.

The ID-5200 uses the same Icom clone transport as the ID-5100 (raw escaped
``FE FE`` frames, 32-bit addresses, high-bit transform, ``E0``/``E2``/``E4``/
``E5`` commands), but its memory map is new. The layout below was recovered
statically from Icom CS-5200 1.02 (``CS5200.exe``) and checked against an
owner-supplied CS-5200 ``.icf`` file and the two factory templates embedded in
the CPS. See ``docs/ICOM_ID5200_PROTOCOL.md`` for the evidence.

Writes are disabled: the owner file holds only factory channels, so the
encoder (including the byte-8 frequency-resolution flags and the group and
free-list chains) has not been checked against a radio.
"""

import logging

from chirp import bitwise, chirp_common, directory, errors
from chirp.drivers import icf
from chirp.settings import (
    RadioSetting,
    RadioSettingGroup,
    RadioSettingValueString,
)


LOG = logging.getLogger(__name__)

MODEL_ID = b"\x45\x37\x00\x01"
IMAGE_SIZE = 0x3F7C0
FORMAT_TAG_OFFSET = 0x3F7B0
FORMAT_TAG = b"IcomCloneFormat3"

RECORD_SIZE = 50
MEMORY_BASE = 0x51
MEMORY_COUNT = 1000
CALL_BASE = 0xD729
CALL_CHANNELS = ["144-C1", "144-C2", "430-C1", "430-C2"]

GROUP_COUNT = 100
GROUP_SLOTS = 100
GROUP_TABLE = 0x3A680        # 100 x {u8 next, u16le first, char name[16]}
GROUP_ENTRY_SIZE = 19
CHANNEL_NEXT = 0x3ADEC       # 1000 x u16le next channel in the same group
GROUP_SLOT_EMPTY = 0x3B5BC   # 100 x 13-byte bitmaps, bit set = slot unused
GROUP_SLOT_BYTES = 13
GROUP_HEAD = 0x3BAD0         # first group in display order
SKIP_FLAGS = 0x3BD57         # bit set = Skip (also set for PSkip)
PSKIP_FLAGS = 0x3BDD4        # bit set = PSkip
EMPTY_FLAGS = 0x3BE51        # bit set = memory unused
END_OF_LIST = 0xFFFF

MEM_FORMAT = """
#seekto 0x0051;
struct {
  ul32 freq;
  ul32 offset;
  u8 resolution;
  u8 mode:4,
     duplex:4;
  u8 tuning_step;
  u8 squelch_mode;
  u8 code_or_polarity;
  u8 data[21];
  char name[16];
} memory[1000];

#seekto 0xD729;
struct {
  ul32 freq;
  ul32 offset;
  u8 resolution;
  u8 mode:4,
     duplex:4;
  u8 tuning_step;
  u8 squelch_mode;
  u8 code_or_polarity;
  u8 data[21];
  char name[16];
} call[4];
"""

DUPLEX = {0: "", 1: "-", 2: "+"}

# CS-5200 byte-9 high nibble (raw) -> CS mode list (FM, FM-N, AM, AM-N, DV).
MODES = {0: "FM", 1: "NFM", 2: "AM", 3: "NAM", 4: "DV"}

# CS-5200 table 0x5635B6: raw byte 10 -> tuning step.  Raw 0x0E is "Auto",
# which CHIRP cannot express; the CHIRP default step is kept for it.
TUNING_STEPS = {
    0x00: 5.0, 0x01: 6.25, 0x02: 8.33, 0x03: 9.0, 0x04: 10.0, 0x05: 12.5,
    0x06: 15.0, 0x07: 20.0, 0x08: 25.0, 0x09: 30.0, 0x0A: 50.0,
    0x0B: 100.0, 0x0C: 125.0, 0x0D: 200.0,
}
TUNING_STEP_AUTO = 0x0E

# CS-5200 table 0x5635E4 swaps the stored DTCS and TSQL-R codes relative to
# the option list; these are the stored (raw) values.
TONE_MODES = {
    0: ("", None),
    1: ("Tone", None),
    2: ("TSQL", None),
    3: ("DTCS", None),
    4: ("TSQL-R", None),
    5: ("DTCS-R", None),
    6: ("Cross", "DTCS->"),
    7: ("Cross", "Tone->DTCS"),
    8: ("Cross", "DTCS->Tone"),
    9: ("Cross", "Tone->Tone"),
}
TRAIN_MODES = {10: "TRAIN1", 11: "TRAIN2"}

# CS-5200 table 0x5635FC: raw byte 12 -> polarity.  Bit 0 is transmit
# reversed and bit 1 receive reversed ("TR-RN" is raw 1).
DTCS_POLARITY = {0: "NN", 1: "RN", 2: "NR", 3: "RR"}

DIGITAL_SQUELCH = {0: "Off", 1: "DSQL", 2: "CSQL"}


def _bit(data, base, index):
    return bool(data[base + (index >> 3)] & (1 << (index & 7)))


def _u16le(data, offset):
    return data[offset] | (data[offset + 1] << 8)


def _ascii(raw):
    text = bytes(raw).split(b"\x00", 1)[0]
    try:
        return text.decode("ascii").rstrip()
    except UnicodeDecodeError:
        return text.decode("shift_jis", errors="replace").rstrip()


def _call(raw):
    return "".join(
        chr(value) for value in icf.warp_byte_size(bytes(raw), 7, 8)
    ).rstrip()


def decode_groups(data):
    """Return ({channel: (group, slot)}, [group names]) like CS-5200.

    Mirrors CS5200.exe 0x447F34: walk the group chain from GROUP_HEAD; for
    each group walk its channel chain, assigning channels to the slots whose
    "unused" bit is clear in that group's slot bitmap.
    """
    placement = {}
    names = []
    group = data[GROUP_HEAD]
    seen_groups = set()
    for position in range(GROUP_COUNT):
        if group == 0xFF or group >= GROUP_COUNT or group in seen_groups:
            break
        seen_groups.add(group)
        entry = GROUP_TABLE + group * GROUP_ENTRY_SIZE
        names.append(_ascii(data[entry + 3:entry + 3 + 16]))
        channel = _u16le(data, entry + 1)
        bitmap = GROUP_SLOT_EMPTY + position * GROUP_SLOT_BYTES
        steps = 0
        for slot in range(GROUP_SLOTS):
            if channel == END_OF_LIST or channel >= MEMORY_COUNT:
                break
            if _bit(data, bitmap, slot):
                continue
            if channel in placement:
                LOG.warning("ID-5200 channel %i is linked twice", channel)
                break
            placement[channel] = (position, slot)
            channel = _u16le(data, CHANNEL_NEXT + channel * 2)
            steps += 1
            if steps > MEMORY_COUNT:
                break
        group = data[entry]
    while len(names) < GROUP_COUNT:
        names.append("")
    return placement, names


class ID5200Group(chirp_common.NamedBank):
    pass


class ID5200GroupModel(chirp_common.BankModel,
                       chirp_common.MappingModelIndexInterface):
    """Read-only view of the ID-5200 memory groups (00-99)."""

    def __init__(self, radio):
        super().__init__(radio, "Groups")

    def get_num_mappings(self):
        return GROUP_COUNT

    def get_mappings(self):
        _placement, names = self._radio._groups()
        groups = []
        for index in range(GROUP_COUNT):
            group = ID5200Group(self, "%02i" % index,
                                names[index] or "Group %02i" % index)
            group.index = index
            groups.append(group)
        return groups

    def get_memory_mappings(self, memory):
        placement, _names = self._radio._groups()
        where = placement.get(memory.number)
        if where is None:
            return []
        return [self.get_mappings()[where[0]]]

    def get_mapping_memories(self, mapping):
        placement, _names = self._radio._groups()
        memories = []
        for channel, (group, _slot) in sorted(placement.items()):
            if group == mapping.index:
                memories.append(self._radio.get_memory(channel))
        return memories

    def get_index_bounds(self):
        return (0, GROUP_SLOTS - 1)

    def get_memory_index(self, memory, mapping):
        placement, _names = self._radio._groups()
        return placement[memory.number][1]

    def set_memory_index(self, memory, mapping, index):
        raise errors.RadioError("ID-5200 groups are read-only")

    def get_next_mapping_index(self, mapping):
        raise errors.RadioError("ID-5200 groups are read-only")


@directory.register
class IcomID5200Radio(icf.IcomCloneModeRadio,
                      chirp_common.IcomDstarSupport,
                      chirp_common.ExperimentalRadio):
    """Icom ID-5200 experimental read-only driver."""

    VENDOR = "Icom"
    MODEL = "ID-5200"
    BAUD_RATE = 9600
    # Read-only until a physical write/read-back is validated; the app
    # explains this before a write starts (see chirp_bridge model-info).
    NEWCHIRP_WRITE_DISABLED = True

    _model = MODEL_ID
    _memsize = IMAGE_SIZE
    _endframe = "Icom Inc."
    _ranges = [(0, IMAGE_SIZE, 64)]
    _raw_frames = True
    _highbit_flip = True
    # CS-5200 has no 38400-baud switch; it clones at 9600 over USB.
    _can_hispeed = False
    _icf_data = {
        "MapRev": 3,
        "EtcData": 0x8001,
    }

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "Icom ID-5200 support is experimental and read-only. The memory "
            "layout was recovered from Icom CS-5200 1.02 and checked against "
            "a CS-5200 file, but it has not yet been confirmed with a "
            "programmed radio. Uploads are disabled. Keep a CS-5200 backup "
            "of your radio.\n"
        )
        prompts.info = (
            "Connect the radio to the computer with its USB cable, turn it "
            "on, and close CS-5200 or any other program using the port. The "
            "clone interface runs at 9600 baud, 8 data bits, no parity, one "
            "stop bit."
        )
        prompts.pre_download = (
            "1. Turn the ID-5200 on and connect its USB cable.\n"
            "2. Close CS-5200 and any other program using the port.\n"
            "3. Start the download and leave the radio powered on.\n\n"
            "This driver is read-only. Save the downloaded image as a "
            "backup."
        )
        return prompts

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_settings = False
        rf.has_bank = True
        rf.has_bank_index = True
        rf.has_bank_names = True
        rf.has_ctone = True
        rf.has_dtcs = True
        rf.has_dtcs_polarity = True
        rf.has_rx_dtcs = False
        rf.has_cross = True
        rf.has_tuning_step = True
        rf.can_odd_split = False
        rf.requires_call_lists = False
        rf.memory_bounds = (0, MEMORY_COUNT - 1)
        rf.valid_special_chans = list(CALL_CHANNELS)
        rf.valid_bands = [(118000000, 550000000)]
        rf.valid_modes = ["FM", "NFM", "AM", "NAM", "DV"]
        rf.valid_duplexes = ["", "-", "+"]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS", "TSQL-R", "DTCS-R",
                           "Cross"]
        rf.valid_cross_modes = ["DTCS->", "Tone->DTCS", "DTCS->Tone",
                                "Tone->Tone"]
        rf.valid_skips = ["", "S", "P"]
        rf.valid_tuning_steps = sorted(set(TUNING_STEPS.values()))
        rf.valid_characters = chirp_common.CHARSET_ASCII
        rf.valid_name_length = 16
        return rf

    def process_mmap(self):
        data = self._mmap.get_packed()
        if len(data) != IMAGE_SIZE:
            raise errors.InvalidDataError(
                "The ID-5200 sent %i bytes; this driver knows the %i-byte "
                "map used by CS-5200 1.02. Please send the debug log so the "
                "new firmware layout can be added." % (len(data), IMAGE_SIZE))
        tag = data[FORMAT_TAG_OFFSET:FORMAT_TAG_OFFSET + len(FORMAT_TAG)]
        if tag != FORMAT_TAG:
            raise errors.InvalidDataError(
                "The ID-5200 image does not end with the IcomCloneFormat3 "
                "marker CS-5200 checks for.")
        self._memobj = bitwise.parse(MEM_FORMAT, self._mmap)
        self._group_cache = None

    def _groups(self):
        if getattr(self, "_group_cache", None) is None:
            self._group_cache = decode_groups(self._mmap.get_packed())
        return self._group_cache

    def get_bank_model(self):
        return ID5200GroupModel(self)

    def _raw(self, number):
        if isinstance(number, str):
            if number not in CALL_CHANNELS:
                raise errors.InvalidMemoryLocation(
                    "Unknown special channel %s" % number)
            index = CALL_CHANNELS.index(number)
            return MEMORY_COUNT + index, self._memobj.call[index]
        if not 0 <= number < MEMORY_COUNT:
            raise errors.InvalidMemoryLocation(
                "Channel number must be between 0 and %i" % (MEMORY_COUNT - 1))
        return number, self._memobj.memory[number]

    def get_raw_memory(self, number):
        _number, raw = self._raw(number)
        return repr(raw)

    def get_memory(self, number):
        index, raw = self._raw(number)
        memory = chirp_common.DVMemory()
        memory.number = index
        data = self._mmap.get_packed()
        if isinstance(number, str):
            memory.extd_number = number
        else:
            if _bit(data, EMPTY_FLAGS, index):
                memory.empty = True
                return memory
            if _bit(data, PSKIP_FLAGS, index):
                memory.skip = "P"
            elif _bit(data, SKIP_FLAGS, index):
                memory.skip = "S"

        freq = int(raw.freq)
        if freq in (0, 0xFFFFFFFF):
            memory.empty = True
            return memory
        memory.freq = freq
        record = bytes(raw.get_raw())
        memory.name = _ascii(record[0x22:0x32])

        duplex = int(raw.duplex)
        memory.duplex = DUPLEX.get(duplex, "")
        if duplex not in DUPLEX:
            LOG.warning("ID-5200 channel %s: unknown duplex %i", number,
                        duplex)
        memory.offset = int(raw.offset) if memory.duplex else 0

        mode = int(raw.mode)
        if mode in MODES:
            memory.mode = MODES[mode]
        else:
            LOG.warning("ID-5200 channel %s: unknown mode code %i; showing "
                        "FM", number, mode)
            memory.mode = "FM"

        step = int(raw.tuning_step)
        if step in TUNING_STEPS:
            memory.tuning_step = TUNING_STEPS[step]
        elif step != TUNING_STEP_AUTO:
            LOG.warning("ID-5200 channel %s: unknown tuning step code 0x%02X",
                        number, step)

        extra = RadioSettingGroup("extra", "Extra")
        if memory.mode in ("FM", "NFM"):
            self._decode_analog(memory, record, extra, number)
        elif memory.mode == "DV":
            self._decode_digital(memory, record, extra)
        if step == TUNING_STEP_AUTO:
            self._readonly(extra, "tuning_step_auto", "Tuning step", "Auto")
        if not isinstance(number, str):
            where = self._groups()[0].get(index)
            if where is not None:
                self._readonly(extra, "group", "Group", "%02i" % where[0])
                self._readonly(extra, "group_channel", "Group channel",
                               "%02i" % where[1])
        memory.extra = extra
        if isinstance(number, str):
            memory.immutable = ["empty", "skip"]
        return memory

    @staticmethod
    def _readonly(extra, key, label, value):
        setting = RadioSettingValueString(0, 32, value, autopad=False)
        setting.set_mutable(False)
        extra.append(RadioSetting(key, label, setting))

    def _decode_analog(self, memory, record, extra, number):
        squelch = record[0x0B]
        polarity = record[0x0C]
        rtone, ctone, dtcs = record[0x0D], record[0x0E], record[0x0F]
        if rtone < len(chirp_common.TONES):
            memory.rtone = chirp_common.TONES[rtone]
        if ctone < len(chirp_common.TONES):
            memory.ctone = chirp_common.TONES[ctone]
        if dtcs < len(chirp_common.DTCS_CODES):
            memory.dtcs = chirp_common.DTCS_CODES[dtcs]
        memory.dtcs_polarity = DTCS_POLARITY.get(polarity & 0x03, "NN")
        if squelch in TONE_MODES:
            memory.tmode, cross = TONE_MODES[squelch]
            if cross:
                memory.cross_mode = cross
        else:
            memory.tmode = ""
            label = TRAIN_MODES.get(squelch)
            if label:
                self._readonly(extra, "squelch_mode", "Tone", label)
            else:
                LOG.warning("ID-5200 channel %s: unknown tone mode %i",
                            number, squelch)

    def _decode_digital(self, memory, record, extra):
        squelch = record[0x0B]
        memory.dv_code = record[0x0C] if record[0x0C] < 100 else 0
        memory.dv_urcall = _call(record[0x0D:0x14])
        memory.dv_rpt1call = _call(record[0x14:0x1B])
        memory.dv_rpt2call = _call(record[0x1B:0x22])
        self._readonly(extra, "digital_squelch", "Digital squelch",
                       DIGITAL_SQUELCH.get(squelch, "Unknown (%i)" % squelch))

    def set_memory(self, memory):
        raise errors.RadioError(
            "The ID-5200 driver is read-only until its write path is "
            "confirmed on a radio.")

    def sync_out(self):
        raise errors.RadioError(
            "The ID-5200 driver is read-only until its write path is "
            "confirmed on a radio.")
