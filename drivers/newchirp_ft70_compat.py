# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Keep FT-70D clone reads aligned on the radio's ID block.

Yaesu ADMS-10 1.0.1.0 (adms10.exe, SerialProtocol.backgroundWorker1_DoWork)
reads 10 ID bytes, rejects them unless they start with "AH51G", sends one
ACK (0x06), then reads 65216 data bytes and one checksum byte. The checksum
is the low byte of the sum of the ID and data bytes, the same range as
CHIRP's YaesuChecksum(0x0000, 0xFEC9).

Stock CHIRP reads the first 10 bytes as the ID without checking them. One
stray byte ahead of the ID (left over from an attempt where [BAND] was
pressed early, for example) shifts the whole image by one byte and the read
ends with "Checksum Failed [0000-FEC9 (@FECA)]". This override discards
stale input before the read and anything received ahead of "AH51G", and it
explains a real checksum failure in terms the operator can act on. The
memory layout, checksum and write path stay stock.

Squelch types: the radio stores one of 12 squelch types per memory in the
4-bit tone_mode field, but the pinned CHIRP driver knows only the first 4
(OFF, TONE, TSQL, DCS) and raises "list index out of range" for the rest, so
those memories cannot be read (mailbox UID 1657; CHIRP #8725). Like CHIRP
master (49b6c7021f), RV TN reads as TSQL-R and the SQL EXPANSION types
D CD, T DCS and D TC read as the Cross modes DTCS->, Tone->DTCS and
DTCS->Tone. JR FRQ, PR FRQ, PAGER and any value the radio menu never writes
have no CHIRP equivalent: they read as no tone and the stored value is kept
on write unless another tone mode is chosen.

Tuning steps: the 4-bit tune_step field indexes the pinned STEPS list
[5, 6.25, 0, 10, 12.5, 15, 20, 25, 50, 100], so step 2 read as 0 kHz and
values 10-15 raised "list index out of range". As in CHIRP master
(ce03843098), 2 is 8.33 kHz and 10 is 9 kHz (medium wave). Values 11-15
are never written by the radio menu: they read as 5 kHz and the stored
value is kept on write unless another step is chosen.
"""

import logging

from chirp import errors, memmap, util
from chirp.drivers import ft70, yaesu_clone


LOG = logging.getLogger(__name__)

# Index = stored tune_step value (CHIRP master ce03843098).
STEPS = [5, 6.25, 8.33, 10, 12.5, 15, 20, 25, 50, 100, 9]
UNKNOWN_STEP_SHOWN = 5

# Index = stored tone_mode value. None: no CHIRP equivalent (5-8 are JR FRQ,
# PR FRQ, PAGER and an unused value; 12-15 are never written by the radio).
TMODES = ("", "Tone", "TSQL", "DTCS", "TSQL-R", None, None, None, None,
          "DTCS->", "Tone->DTCS", "DTCS->Tone")

ID_PREFIX = b"AH51G"
ID_LENGTH = 10
BODY_LENGTH = 65217  # 65216 data bytes and the checksum byte
MAX_READS = 60  # About 15 s at the bridge's 0.25 s serial timeout
MAX_DISCARD = 64

CHECKSUM_HELP = (
    "The FT-70D image arrived damaged (checksum mismatch), so NewChirp did "
    "not load it. Nothing was written to the radio. Enter ADMS mode from "
    "cold: remove power, then hold [AMS] while reconnecting the battery or "
    "DC plug until \"ADMS\" appears. Start the read in NewChirp and press "
    "[BAND] only after NewChirp says the radio is ready. Use the USB cable "
    "directly on the computer rather than a hub."
)


def _reset_input(pipe):
    reset = getattr(pipe, "reset_input_buffer", None)
    if reset is None:
        reset = getattr(pipe, "flushInput", None)
    if reset is not None:
        try:
            reset()
        except Exception:  # pragma: no cover - transport specific
            LOG.debug("Could not clear the serial input buffer")


def _read_ident(pipe, cmd_ack=yaesu_clone.CMD_ACK):
    buf = b""
    discarded = 0
    had_data = False
    for _attempt in range(MAX_READS):
        need = ID_LENGTH - len(buf) if buf.startswith(ID_PREFIX) else ID_LENGTH
        chunk = pipe.read(max(1, need))
        if not chunk:
            continue
        had_data = True
        buf += chunk
        index = buf.find(ID_PREFIX)
        if index < 0:
            keep = len(ID_PREFIX) - 1
            discarded += max(0, len(buf) - keep)
            buf = buf[-keep:]
        elif index:
            discarded += index
            buf = buf[index:]
        if discarded > MAX_DISCARD:
            raise errors.RadioError(
                "The radio did not send an FT-70D identification block. "
                "Check that the FT-70D model is selected and that the radio "
                "is in ADMS mode."
            )
        if buf.startswith(ID_PREFIX) and len(buf) >= ID_LENGTH:
            if discarded:
                LOG.warning(
                    "Discarded %i byte(s) received before the FT-70D ID block",
                    discarded,
                )
            return buf[:ID_LENGTH], buf[ID_LENGTH:]
    if not had_data:
        raise errors.RadioNoResponse()
    raise errors.RadioError("Timed out reading the FT-70D identification block")


def _clone_in(radio):
    pipe = radio.pipe
    _reset_input(pipe)
    ident, extra = _read_ident(pipe, radio._cmd_ack)
    if extra:
        # The radio waits for the ACK before it sends memory data.
        raise errors.RadioError(
            "The FT-70D sent data before NewChirp acknowledged its ID. "
            "Turn the radio off and start the read again."
        )
    LOG.debug("ID block: %s", util.hexprint(ident))
    pipe.write(bytes([radio._cmd_ack]))
    body = yaesu_clone._chunk_read(
        pipe, BODY_LENGTH, radio.status_fn, radio._cmd_ack
    )
    data = ident + body
    if len(data) != radio.get_memsize():
        raise errors.RadioError("Received incomplete image from radio")
    return memmap.MemoryMapBytes(data)


def _sync_in(self):
    try:
        self._mmap = _clone_in(self)
    except errors.RadioError:
        raise
    except Exception as exc:
        raise errors.RadioError(
            "Failed to communicate with the radio: %s" % exc
        )
    try:
        self.check_checksums()
    except errors.RadioError as exc:
        if "Checksum Failed" not in str(exc):
            raise
        raise errors.RadioError("%s\n\n(%s)" % (CHECKSUM_HELP, exc))
    self.process_mmap()


def _stored_tmode(raw):
    return TMODES[raw] if 0 <= raw < len(TMODES) else None


def _get_tmode(self, mem, _mem):
    raw = int(_mem.tone_mode)
    tmode = _stored_tmode(raw)
    if tmode is None:
        LOG.debug("Memory %s has squelch type %i, shown as none",
                  mem.number, raw)
        mem.tmode = ""
    elif "->" in tmode:
        mem.tmode = "Cross"
        mem.cross_mode = tmode
    else:
        mem.tmode = tmode


def _set_tmode(self, _mem, mem):
    if mem.tmode == "Cross":
        _mem.tone_mode = TMODES.index(mem.cross_mode)
    elif mem.tmode == "" and _stored_tmode(int(_mem.tone_mode)) is None:
        # Read as no tone: keep the squelch type CHIRP cannot show.
        pass
    else:
        _mem.tone_mode = TMODES.index(mem.tmode)


def _wrap_get_features(get_features):
    def wrapped(self):
        rf = get_features(self)
        rf.valid_tmodes = [
            x for x in TMODES if x is not None and "->" not in x
        ] + ["Cross"]
        rf.valid_cross_modes = [x for x in TMODES if x and "->" in x]
        return rf

    wrapped.newchirp_ft70_tmodes = True
    return wrapped


def _unknown_step(raw):
    return not 0 <= raw < len(STEPS)


def _wrap_get_memory(get_memory):
    def wrapped(self, number):
        _mem = self._memobj.memory[number - 1]
        raw = int(_mem.tune_step)
        if not _unknown_step(raw):
            return get_memory(self, number)
        # Decode with a known index, then put the stored bits back.
        _mem.tune_step = 0
        try:
            mem = get_memory(self, number)
        finally:
            _mem.tune_step = raw
        if not mem.empty:
            LOG.debug("Memory %i has tuning step %i, shown as %s kHz",
                      number, raw, UNKNOWN_STEP_SHOWN)
            mem.tuning_step = UNKNOWN_STEP_SHOWN
        return mem

    wrapped.newchirp_ft70_steps = True
    return wrapped


def _wrap_set_memory(set_memory):
    def wrapped(self, mem):
        _mem = self._memobj.memory[mem.number - 1]
        flag = self._memobj.flag[mem.number - 1]
        raw = int(_mem.tune_step)
        keep = bool(flag.valid) and _unknown_step(raw)
        set_memory(self, mem)
        if keep and not mem.empty and \
                mem.tuning_step == UNKNOWN_STEP_SHOWN:
            # Read as the placeholder: keep the step CHIRP cannot show.
            _mem.tune_step = raw

    wrapped.newchirp_ft70_steps = True
    return wrapped


_get_tmode.newchirp_ft70_tmodes = True
if not getattr(ft70.FT70Radio._get_tmode, "newchirp_ft70_tmodes", False):
    ft70.FT70Radio._get_tmode = _get_tmode
    ft70.FT70Radio._set_tmode = _set_tmode
    ft70.FT70Radio.get_features = _wrap_get_features(
        ft70.FT70Radio.get_features
    )

if not getattr(ft70.FT70Radio.get_memory, "newchirp_ft70_steps", False):
    # get_memory, set_memory and get_features read the module-level list.
    ft70.STEPS = STEPS
    ft70.FT70Radio.get_memory = _wrap_get_memory(ft70.FT70Radio.get_memory)
    ft70.FT70Radio.set_memory = _wrap_set_memory(ft70.FT70Radio.set_memory)

_sync_in.newchirp_ft70_aligned = True
if not getattr(ft70.FT70Radio.sync_in, "newchirp_ft70_aligned", False):
    ft70.FT70Radio.sync_in = _sync_in
