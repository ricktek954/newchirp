# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental Yaesu FTX-1 live CAT memory driver.

The FTX-1 exposes memory read/write, tag, mode, and tone controls through its
documented CAT command set.  Channels are edited by selecting one memory at a
time, so this driver uses CHIRP's live-radio interface rather than a clone
memory map.
"""

import logging
import time

from chirp import chirp_common, directory, errors


LOG = logging.getLogger(__name__)

IDENTIFICATION = "0840"
# MR/MW P6 (FTX-1 CAT reference, MD table). Several radio modes share one
# CHIRP mode, so a write keeps the code the channel already has when its
# CHIRP mode is unchanged: 1.0.93 read a DATA-U channel as FM (mailbox UID
# 1461) and would have written it back as FM.
RADIO_TO_MODE = {
    "1": "LSB",
    "2": "USB",
    "3": "CW",
    "4": "FM",
    "5": "AM",
    "6": "RTTY",
    "7": "CWR",
    "8": "DIG",
    "9": "RTTYR",
    "A": "PKT",
    "B": "NFM",
    "C": "DIG",
    "D": "NAM",
    "E": "DIG",
    "F": "PKT",
    "H": "DN",
    "I": "DN",
}
# P6 codes the CAT reference lists as "-" (no mode). A memory can hold one:
# 2026-12-16 report (Windows 1.0.94, mailbox UID 1500) stopped the whole
# read at memory 53 with mode code '0'. Such a memory reads as "Auto" and is
# left as the radio has it unless it is edited.
UNDEFINED_MODE_CODES = ("0", "G", "J")
UNDEFINED_MODE = "Auto"
# The code written for a channel whose mode changed.
MODE_TO_RADIO = {
    "LSB": "1",
    "USB": "2",
    "CW": "3",
    "FM": "4",
    "AM": "5",
    "RTTY": "6",
    "CWR": "7",
    "DIG": "C",
    "RTTYR": "9",
    "PKT": "A",
    "NFM": "B",
    "NAM": "D",
    "DN": "H",
}
CTCSS_TONES = (
    67.0, 69.3, 71.9, 74.4, 77.0, 79.7, 82.5, 85.4,
    88.5, 91.5, 94.8, 97.4, 100.0, 103.5, 107.2, 110.9,
    114.8, 118.8, 123.0, 127.3, 131.8, 136.5, 141.3, 146.2,
    151.4, 156.7, 159.8, 162.2, 165.5, 167.9, 171.3, 173.8,
    177.3, 179.9, 183.5, 186.2, 189.9, 192.8, 196.6, 199.5,
    203.5, 206.5, 210.7, 218.1, 225.7, 229.1, 233.6, 241.8,
    250.3, 254.1,
)
DCS_CODES = (
    23, 25, 26, 31, 32, 36, 43, 47, 51, 53, 54, 65, 71, 72,
    73, 74, 114, 115, 116, 122, 125, 131, 132, 134, 143, 145,
    152, 155, 156, 162, 165, 172, 174, 205, 212, 223, 225, 226,
    243, 244, 245, 246, 251, 252, 255, 261, 263, 265, 266, 271,
    274, 306, 311, 315, 325, 331, 332, 343, 346, 351, 356, 364,
    365, 371, 411, 412, 413, 423, 431, 432, 445, 446, 452, 454,
    455, 462, 464, 465, 466, 503, 506, 516, 523, 526, 532, 546,
    565, 606, 612, 624, 627, 631, 632, 654, 662, 664, 703, 712,
    723, 731, 732, 734, 743, 754,
)


SET_SETTLE_SECONDS = 0.05

# MR/MW P8 and the CT command number the CTCSS modes differently (FTX-1 CAT
# reference): MR/MW 1 = ENC/DEC, 2 = ENC; CT 1 = ENC, 2 = ENC/DEC.
TMODE_TO_MEMORY = {"": "0", "TSQL": "1", "Tone": "2", "DTCS": "3"}
MEMORY_TO_TMODE = {value: key for key, value in TMODE_TO_MEMORY.items()}


def _read_command(pipe, command, timeout=0.8):
    pipe.reset_input_buffer()
    pipe.write(command.encode("ascii"))
    deadline = time.monotonic() + timeout
    response = bytearray()
    while time.monotonic() < deadline:
        chunk = pipe.read(1)
        if chunk:
            response.extend(chunk)
            if chunk == b";":
                break
        else:
            time.sleep(0.005)
    if not response:
        raise errors.RadioNoResponse(
            "No response to FTX-1 CAT command %s" % command
        )
    if not response.endswith(b";"):
        raise errors.RadioNoResponse(
            "Incomplete FTX-1 CAT response to %s: %s"
            % (command, response.decode("ascii", errors="replace"))
        )
    text = response.decode("ascii", errors="replace")
    if text == "?;":
        return ""
    return text[:-1]


def _standard_offset(frequency):
    if 144_000_000 <= frequency <= 148_000_000:
        return 600_000
    if 420_000_000 <= frequency <= 470_000_000:
        return 5_000_000
    if 50_000_000 <= frequency <= 54_000_000:
        return 1_000_000
    if 28_000_000 <= frequency <= 29_700_000:
        return 100_000
    return 0


@directory.register
class YaesuFTX1Radio(
    chirp_common.LiveRadio,
    chirp_common.ExperimentalRadio,
):
    """Yaesu FTX-1/FTX-1 Field CAT memory programmer."""

    VENDOR = "Yaesu"
    MODEL = "FTX-1"
    BAUD_RATE = 38400
    HARDWARE_FLOW = False
    WANTS_RTS = False
    WANTS_DTR = False
    _detected_baud = None

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "Yaesu FTX-1 support is experimental and uses the radio's live "
            "CAT interface. Memory frequency, mode, name, shift, CTCSS and "
            "DCS are read and written through the commands documented by "
            "Yaesu. The radio must be in a CAT-compatible firmware version "
            "1.08 or newer. Nonstandard repeater splits and optional "
            "signalling are not editable."
        )
        prompts.info = (
            "Set one FTX-1 CAT port to 115200, 38400, 19200, 9600, or 4800 "
            "baud, choose the matching serial port in NewChirp, and avoid "
            "using that CAT port from another program."
        )
        return prompts

    @classmethod
    def detect_from_serial(cls, pipe):
        pipe.timeout = 0.35
        for baud in (115200, 38400, 19200, 9600, 4800):
            pipe.baudrate = baud
            try:
                response = _read_command(pipe, "ID;", timeout=0.5)
                if not response:
                    # "?;" is a clean refusal, so this rate is right: the
                    # probe at the previous rate left garbage in the
                    # radio's command buffer, and "?;" cleared it
                    # (Windows 1.0.114 report, mailbox UID 1900).
                    response = _read_command(pipe, "ID;", timeout=0.5)
            except errors.RadioError:
                continue
            if response.endswith(IDENTIFICATION):
                cls._detected_baud = baud
                return cls
        raise errors.RadioNoResponse(
            "FTX-1 CAT identification was not received at any supported "
            "baud rate"
        )

    def __init__(self, pipe):
        if pipe is None:
            raise errors.RadioError(
                "NewChirp programs the FTX-1 live over its CAT port, so it "
                "cannot open saved FTX-1 image files. Connect the radio and "
                "read it instead."
            )
        super().__init__(pipe)
        if not self._detected_baud:
            # Writes open the port without detection (the bridge only
            # detects on reads), so find the CAT rate here; ID; is a read
            # (2026-12-03 FT-991A report: the write opened at 38400 and the
            # radio's ID reply arrived as 4 garbled bytes).
            type(self).detect_from_serial(pipe)
        pipe.baudrate = self._detected_baud
        pipe.timeout = 0.35
        identity = self._command("ID;")
        if not identity.endswith(IDENTIFICATION):
            raise errors.RadioError(
                "Unsupported Yaesu CAT identity %r; expected FTX-1 (%s)"
                % (identity, IDENTIFICATION)
            )
        # AI0 is a set command and the FTX-1 does not answer set commands.
        self._set("AI0;")

    def get_features(self):
        rf = chirp_common.RadioFeatures()
        rf.has_name = True
        rf.has_settings = False
        rf.has_bank = False
        rf.has_tuning_step = False
        rf.has_cross = False
        rf.can_odd_split = False
        rf.valid_name_length = 12
        rf.valid_modes = list(MODE_TO_RADIO) + [UNDEFINED_MODE]
        rf.valid_tmodes = ["", "Tone", "TSQL", "DTCS"]
        rf.valid_duplexes = ["", "+", "-"]
        rf.valid_bands = [
            (30_000, 56_000_000),
            (76_000_000, 108_000_000),
            (118_000_000, 174_000_000),
            (420_000_000, 470_000_000),
        ]
        rf.memory_bounds = (1, 999)
        return rf

    def _command(self, command, timeout=0.8):
        return _read_command(self.pipe, command, timeout=timeout)

    def _send(self, command):
        """Send a CAT set command whose protocol has no response."""
        self.pipe.write(command.encode("ascii"))

    def _set(self, command):
        """Send a no-answer set command and fail if the radio rejects it.

        The FTX-1 CAT reference lists MW as set-only, and every other set
        command (AI, MT with a tag, CT, CN, MC) returns nothing on success.
        A malformed or refused command is answered with "?;".
        """
        self.pipe.reset_input_buffer()
        self.pipe.write(command.encode("ascii"))
        time.sleep(SET_SETTLE_SECONDS)
        waiting = getattr(self.pipe, "in_waiting", 0) or 0
        if waiting:
            reply = bytes(self.pipe.read(waiting))
            if b"?;" in reply:
                raise errors.RadioError(
                    "FTX-1 rejected CAT command %s" % command
                )

    def _memory_write(self, number, frequency, mode, tone_mode, shift):
        # P3 is the clarifier (0-9990 Hz), not the repeater offset. The
        # repeater offset follows the band plan and only P10 selects it.
        command = (
            "MW%05i%09i+000000%s1%s00%s;"
            % (number, frequency, mode, tone_mode, shift)
        )
        self._set(command)
        stored = self._memory_read(number)
        if frequency == 0:
            if stored is None or int(stored[7:16]) == 0:
                return
        elif (
            stored is not None
            and int(stored[7:16]) == frequency
            and stored[23] == mode
            and stored[25] == tone_mode
            and stored[-1] == shift
        ):
            return
        raise errors.RadioError(
            "FTX-1 memory %i did not read back as written (sent %s, "
            "radio has %s)" % (number, command, stored and stored + ";")
        )

    def _memory_read(self, number):
        response = self._command("MR%05i;" % number)
        if not response:
            return None
        if (
            len(response) != 29
            or response[2:7] != "%05i" % number
            or not response[7:16].isdigit()
            or response[16] not in "+-"
            or not response[17:21].isdigit()
            or response[24] != "1"
            or response[26:28] != "00"
        ):
            raise errors.RadioError(
                "Invalid FTX-1 MR response for channel %i: %r"
                % (number, response)
            )
        return response

    def _tag_read(self, number):
        try:
            response = self._command("MT%05i;" % number)
        except errors.RadioError:
            return ""
        if not response.startswith("MT%05i" % number):
            return ""
        return response[7:].strip().replace("\x00", "")[:12]

    def _active_channel(self):
        response = self._command("MC0;")
        if (
            len(response) >= 8
            and response.startswith("MC")
            and response[2] in "01"
            and response[3:8].isdigit()
        ):
            return response[2:8]
        return None

    def _memory_tone(self, number, tmode):
        """Return the CTCSS tone or DCS code stored in memory @number.

        The squelch type comes from MR P8; only the tone number needs the
        channel selected. CN reads take P1 (main) and P2 (0 CTCSS, 1 DCS):
        the 1.0.82 field trace (mailbox UID 1206) shows "CN0;" refused.
        """
        kind = "1" if tmode == "DTCS" else "0"
        previous = self._active_channel()
        try:
            self._send("MC0%05i;" % number)
            tone = self._command("CN0%s;" % kind)
        finally:
            if previous:
                self._send("MC%s;" % previous)
        if (
            len(tone) != 7
            or tone[:4] != "CN0" + kind
            or not tone[4:7].isdigit()
        ):
            return None
        index = int(tone[4:7])
        table = DCS_CODES if kind == "1" else CTCSS_TONES
        return table[index] if index < len(table) else None

    def get_memory(self, number):
        if not 1 <= number <= 999:
            raise errors.InvalidMemoryLocation(
                "FTX-1 memory number must be between 1 and 999"
            )
        memory = chirp_common.Memory(number)
        response = self._memory_read(number)
        if response is None:
            memory.empty = True
            return memory

        frequency = int(response[7:16])
        if frequency <= 0:
            memory.empty = True
            return memory

        memory.freq = frequency
        code = response[23]
        if code in UNDEFINED_MODE_CODES:
            memory.mode = UNDEFINED_MODE
        elif code not in RADIO_TO_MODE:
            raise errors.RadioError(
                "FTX-1 memory %i has mode code %r, which NewChirp does not "
                "know" % (number, code))
        else:
            memory.mode = RADIO_TO_MODE[code]
        shift = response[-1]
        offset = _standard_offset(frequency)
        if shift in ("1", "2") and offset:
            memory.duplex = "+" if shift == "1" else "-"
            memory.offset = offset
        else:
            memory.duplex = ""
            memory.offset = 0
        memory.name = self._tag_read(number)

        tmode = MEMORY_TO_TMODE.get(response[25], "")
        if tmode:
            value = self._memory_tone(number, tmode)
            if value is not None:
                memory.tmode = tmode
                if tmode == "DTCS":
                    memory.dtcs = value
                else:
                    memory.rtone = value
                    memory.ctone = value
        return memory

    @staticmethod
    def _ctcss_index(tone):
        try:
            index = min(
                range(len(CTCSS_TONES)),
                key=lambda pos: abs(CTCSS_TONES[pos] - float(tone)),
            )
        except (TypeError, ValueError):
            return None
        if abs(CTCSS_TONES[index] - float(tone)) > 0.05:
            return None
        return index

    def _validate_tone(self, memory):
        """Refuse a tone the FTX-1 tables do not have, before writing."""
        if (memory.tmode in ("Tone", "TSQL")
                and self._ctcss_index(memory.rtone) is None):
            raise errors.RadioError(
                "FTX-1 does not support CTCSS %.1f Hz" % memory.rtone)
        if memory.tmode == "DTCS" and int(memory.dtcs) not in DCS_CODES:
            raise errors.RadioError(
                "FTX-1 does not support DCS %03i" % memory.dtcs)

    def _check_memory_tone(self, number, memory):
        """Report a channel whose tone number the radio did not keep.

        MW carries the squelch type but no tone number, and the CAT
        reference has no command that stores one in a memory: CT/CN change
        only the main side's working state (macOS 1.0.92, mailbox UID 1442:
        three TSQL channels kept the radio's 100.0 Hz). 1.0.93 stored the
        tone with AM, but AM copies the whole main side into the memory;
        with the radio on its VFO it overwrote memory 1 with the VFO's
        3.573 MHz DATA-U (mailbox UIDs 1459/1461). NewChirp now sends no
        AM, MA, CT or CN while writing. The frequency, mode, shift and name
        are written; a tone the radio holds differently is reported with
        the write and the write continues.
        """
        if memory.tmode not in ("Tone", "TSQL", "DTCS"):
            return
        expected = (int(memory.dtcs) if memory.tmode == "DTCS"
                    else CTCSS_TONES[self._ctcss_index(memory.rtone)])
        stored = self._memory_tone(number, memory.tmode)
        if stored == expected:
            return
        shown = "%03i" % expected if memory.tmode == "DTCS" else expected
        held = ("none" if stored is None else
                "%03i" % stored if memory.tmode == "DTCS" else stored)
        error = errors.RadioError(
            "Channel %i was written, but its tone is still %s instead of "
            "%s. The FTX-1 does not let NewChirp store a tone number over "
            "CAT; set the tone on the radio" % (number, held, shown))
        error.newchirp_skip_channel = True
        raise error

    def set_memory(self, memory):
        number = int(memory.number)
        if not 1 <= number <= 999:
            raise errors.InvalidMemoryLocation(
                "FTX-1 memory number must be between 1 and 999"
            )
        if memory.empty:
            current = self._memory_read(number)
            if current is not None and int(current[7:16]) > 0:
                # The radio answers "?;" to MW with frequency 0 (mailbox
                # UID 1308) and the CAT reference lists no erase command,
                # so a stored channel cannot be cleared from here. Leave it
                # and say so; the bridge reports it with the write.
                error = errors.RadioError(
                    "The FTX-1 cannot erase a memory over CAT, so channel "
                    "%i was left as it is. Erase it on the radio if you "
                    "don't want it" % number)
                error.newchirp_delete_refused = True
                error.channel_name = self._tag_read(number)
                raise error
            return

        if memory.mode == UNDEFINED_MODE:
            self._keep_undefined_mode(number, memory)
            return
        shift = "1" if memory.duplex == "+" else (
            "2" if memory.duplex == "-" else "0"
        )
        if memory.mode not in MODE_TO_RADIO:
            raise errors.RadioError(
                "The FTX-1 has no %s mode" % memory.mode)
        mode = MODE_TO_RADIO[memory.mode]
        current = self._memory_read(number)
        if (current is not None
                and RADIO_TO_MODE.get(current[23]) == memory.mode):
            mode = current[23]
        self._validate_tone(memory)
        tone_mode = TMODE_TO_MEMORY.get(memory.tmode, "0")
        self._memory_write(number, int(memory.freq), mode, tone_mode, shift)
        tag = str(memory.name).encode("ascii", errors="replace")[:12]
        self._set("MT%05i%-12s;" % (number, tag.decode("ascii")))
        self._check_memory_tone(number, memory)

    def _keep_undefined_mode(self, number, memory):
        """Leave a memory with no mode as it is, or report it if edited.

        MW needs a mode, and writing one the radio did not have would change
        the channel, so an unedited memory is not written at all.
        """
        current = self.get_memory(number)
        unchanged = (
            not current.empty
            and current.mode == UNDEFINED_MODE
            and int(current.freq) == int(memory.freq)
            and current.duplex == memory.duplex
            and current.tmode == memory.tmode
            and str(current.name).rstrip() == str(memory.name).rstrip()
            and (memory.tmode not in ("Tone", "TSQL")
                 or abs(float(current.rtone) - float(memory.rtone)) < 0.05)
            and (memory.tmode != "DTCS"
                 or int(current.dtcs) == int(memory.dtcs))
        )
        if unchanged:
            return
        error = errors.RadioError(
            "Channel %i has no mode on the radio (Auto), so NewChirp left "
            "it as it is. Choose its mode to write your changes" % number)
        error.newchirp_skip_channel = True
        raise error

    @classmethod
    def match_model(cls, filedata, filename):
        return False
