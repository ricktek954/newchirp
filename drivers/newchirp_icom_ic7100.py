# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""IC-7100 CI-V memory handling: DV mode, variable replies, unknown modes.

IC-7100 Full Manual section 20 ("Operating Modes" p. 20-11, "Memory
Channel Setting" p. 20-16): the memory mode byte is BCD 00-08 for
LSB..RTTY-R and 17 for DV, so the raw byte for DV is 0x17. Stock CHIRP keeps
DV at list index 24 (0x18), so a DV channel read as an unknown mode and a DV
channel written by stock CHIRP received the undocumented byte 0x18.

A memory reply is always the full 114-byte record (121 bytes on the wire
with the FE FE header and FD). An owner first measured 90-121 bytes, then
showed the short replies came from a virtual serial port (VSPE's CI-V
router) shared with other programs and from too-short CI-V timings; with a
direct connection every channel returned 121 (mailbox UID 1580). A shorter
record is therefore a cut-off reply, not a different layout: it is read
again, and if it stays short the read or write stops before anything is
sent to the radio. Writes to DV channels start from the channel's own
reply bytes so the D-STAR call signs, transmit block and anything else
NewChirp does not edit are sent back unchanged.
"""

import copy

from chirp import directory, errors
from chirp.drivers import icomciv


directory.enable_reregistrations()

DV_MODE_BYTE = 0x17
FULL_REPLY_LENGTH = 114   # bank (1) .. name end (114), manual indexes 1-114
NAME_OFFSET = 98
FIXED_PREFIX_LENGTH = 51  # bank .. R2 call sign, always present
FILTER_OFFSET = 10
NG_COMMAND = 0xFA
TRUNCATED_READ_ATTEMPTS = 3


def _truncated_message(number, length):
    return (
        "The IC-7100 sent a cut-off record for channel %i (%i of %i bytes) "
        "three times. That happens when another program shares the CI-V "
        "port (a virtual serial port splitter such as VSPE, or flrig, "
        "HDSDR or logging software) or the CI-V timing is too short. Close "
        "those programs, connect NewChirp directly to the radio's USB port, "
        "and try again. Nothing was written to the radio."
        % (number, length, FULL_REPLY_LENGTH))


def _is_truncated(data):
    data = bytes(data or b"")
    return bool(data) and data[-1] != 0xFF and len(data) < FULL_REPLY_LENGTH


def _ic7100_modes():
    modes = list(icomciv.IcomCIVRadio._MODES)
    while len(modes) <= DV_MODE_BYTE + 1:
        modes.append(None)
    # Stock CHIRP lists DV at index 24 (0x18); the IC-7100 uses BCD 17.
    modes = [None if mode == "DV" else mode for mode in modes]
    modes[DV_MODE_BYTE] = "DV"
    return modes


IC7100_MODES = _ic7100_modes()


def _is_known_mode(index):
    return (
        0 <= int(index) < len(IC7100_MODES)
        and IC7100_MODES[int(index)] is not None
    )


class _FallbackModes(list):
    def __init__(self, values):
        super().__init__(values)
        self.last_unknown_index = None

    def __getitem__(self, index):
        self.last_unknown_index = None
        if not _is_known_mode(index):
            self.last_unknown_index = int(index)
            return "FM"
        return super().__getitem__(index)


def _append_comment(memory, note):
    memory.comment = (
        "%s %s" % (memory.comment, note) if memory.comment else note
    )


def _mark_opaque_mode(memory, index):
    memory.mode = "FM"
    if "mode" not in memory.immutable:
        memory.immutable.append("mode")
    _append_comment(
        memory,
        "Unrecognized CI-V mode byte 0x%02x is preserved; this channel "
        "cannot be uploaded until its mode is supported." % int(index),
    )


def _pad_short_reply(frame):
    """Pad a short (variable-length) record to the full CHIRP layout.

    The stock bitwise decoder, including its debug ``repr``, raises
    IndexError when the optional TX block or name is missing. Missing name
    bytes read as spaces and missing TX bytes as zero.
    """
    data = bytes(frame.get_data())
    if not _is_truncated(data):
        return
    padded = bytearray(data)
    if len(padded) < NAME_OFFSET:
        padded += b"\x00" * (NAME_OFFSET - len(padded))
    padded += b" " * (FULL_REPLY_LENGTH - len(padded))
    frame.set_data(bytes(padded))


@directory.register
class NewChirpIcom7100(icomciv.Icom7100Radio):
    """IC-7100 with DV mode, variable-length replies and unknown modes."""

    def __init__(self, *args, **kwargs):
        self._base_frame = None
        self._base_length = None
        self._checking_write = False
        self._last_reply_length = None
        self._last_reply_truncated = False
        super().__init__(*args, **kwargs)
        self._MODES = _FallbackModes(IC7100_MODES)

    @classmethod
    def get_prompts(cls):
        prompts = super().get_prompts()
        prompts.experimental = (
            "NewChirp reads IC-7100 DV (D-STAR) channels and keeps their "
            "call signs when you edit them. Channels with undocumented CI-V "
            "mode bytes are read-only. Check a few channels on the radio "
            "after your first upload."
        )
        return prompts

    def get_memory(self, number):
        for _attempt in range(TRUNCATED_READ_ATTEMPTS):
            self._MODES.last_unknown_index = None
            self._last_reply_length = None
            memory = super().get_memory(number)
            if not self._last_reply_truncated:
                break
        else:
            raise errors.RadioError(
                _truncated_message(number + 1, self._last_reply_length))
        unknown_index = self._MODES.last_unknown_index
        if unknown_index is not None:
            _mark_opaque_mode(memory, unknown_index)
        return memory

    def _recv_frame(self, frame=None):
        frame = super()._recv_frame(frame)
        if self._checking_write and frame._cmd == NG_COMMAND:
            raise errors.RadioError(
                "The IC-7100 rejected the channel (CI-V NG reply).")
        if isinstance(frame, icomciv.IC7100MemFrame):
            data = frame.get_data()
            self._last_reply_length = len(data)
            self._last_reply_truncated = _is_truncated(data)
            # Pad only so the stock decoder does not crash on a cut-off
            # record; get_memory discards it and reads the channel again.
            _pad_short_reply(frame)
        return frame

    def _send_frame(self, frame):
        base = self._base_frame
        if base is not None and frame is base and self._base_length:
            # Send the record back at the length the radio reported.
            data = frame.get_data()
            if hasattr(data, "get_packed"):
                data = data.get_packed()
            frame.set_data(bytes(data[:self._base_length]))
        return super()._send_frame(frame)

    def _read_existing_frame(self, number):
        """Return the channel's current memory frame, or None if empty.

        A cut-off reply is read again; if it stays short the write stops
        here, before anything is sent to the radio.
        """
        for _attempt in range(TRUNCATED_READ_ATTEMPTS):
            frame = self._classes["mem"]()
            if self._rf.has_bank:
                channel, bank = self.mem_to_ch_bnk(number)
                frame.set_location(channel, bank)
            else:
                frame.set_location(number)
            self._send_frame(frame)
            frame = super()._recv_frame(frame)
            data = frame.get_data()
            if not data or data[-1] == 0xFF:
                return None
            if not _is_truncated(data):
                return frame
        raise errors.RadioError(_truncated_message(number + 1, len(data)))

    def _get_template_memory(self):
        if self._base_frame is not None:
            return self._base_frame
        return super()._get_template_memory()

    def set_memory(self, memory):
        self._detect_baudrate()
        existing = None
        if not memory.empty:
            existing = self._read_existing_frame(memory.number)
        if existing is not None:
            mode_index = int(existing.get_data()[9])
            if not _is_known_mode(mode_index):
                raise errors.InvalidValueError(
                    "IC-7100 channel %i contains unsupported CI-V mode "
                    "0x%02x. Upload stopped before radio I/O to preserve it."
                    % (memory.number + 1, mode_index)
                )
            if mode_index == DV_MODE_BYTE:
                # Edit the channel's own bytes instead of the template so
                # call signs, DSQL, the TX block and the name survive.
                existing.set_data(bytes(existing.get_data()))
                self._base_frame = existing
                self._base_length = FULL_REPLY_LENGTH
        if memory.mode == "DV":
            memory = memory.dupe()
            memory.extra = copy.deepcopy(memory.extra)
            for setting in memory.extra or []:
                if setting.get_name() == "filter":
                    # DV has a fixed bandwidth; the radio expects FIL1.
                    setting.value.set_value("Wide")
        self._checking_write = True
        try:
            return super().set_memory(memory)
        finally:
            self._base_frame = None
            self._base_length = None
            self._checking_write = False
