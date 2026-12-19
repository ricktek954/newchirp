# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Bluetooth link fixes for CHIRP's BTECH UV-PRO driver.

CHIRP's driver expects the first four bytes from the radio to be a GAIA
header (FF 01 flags len) and stops at anything else. A UV-PRO on firmware
0.9.6 answered the first GET_DEV_INFO request over Bluetooth SPP with
"fe 00 00 00", and the read failed with "Unexpected data from radio (cmd 4):
fe 00" (2026-12-06 report, mailbox UID 1281; ledger w-20261206-cdba).

HTCommander, which talks to these radios over the same link
(Ylianst/HTCommander a9f9e09, src/lib/radio):

- waits 200 ms after the link opens before its first command
  (radio.dart _onTransportConnected: "Some radios need time to initialize
  the RFCOMM channel");
- skips any byte that does not start an FF 01 frame and keeps scanning
  (radio.dart around line 3399: "Error, skip one byte"; gaia_protocol.dart
  GaiaProtocol.decode returns -1 for a bad header);
- resends GET_DEV_INFO (body 03) up to three times when nothing arrives
  (radio.dart _maxInitRetries = 3).

This module does the same. The commands, their bodies and the write path
are unchanged.

Writes: CHIRP allows WRITE_RF_CH only on soft_ver 147 (firmware 0.9.3).
The reporter's radio is soft_ver 150 (0.9.6) and every write stopped with
"Writes refused: firmware soft_ver 150 is not the tested 147" (2026-12-09,
mailbox UID 1375). Neither HTCommander (a9f9e09) nor benlink varies the
25-byte channel record by firmware; benlink picks the record type by its
length alone (protocol/command/rf_ch.py), and its only firmware-gated layout
is BSS settings (bss_settings.py, threshold 136), which this driver never
touches. CHIRP's write path still reads each channel first, refuses DMR and
records that are not 25 bytes, reads every write back and restores the
original record on any mismatch, so 0.9.6 is allowed with those checks.

Erasing: a 0.9.6 radio keeps bit 0x04 of byte 13 set on an empty channel
(read back as 00 ... 04 ... 00), so CHIRP's erase of an already-empty slot
wrote 25 zero bytes, read the bit back and stopped the write with
"Read-back mismatch on memory 0" (2026-12-10 report, mailbox UID 1390).
A slot the driver already reads as empty (RX frequency 0) is now left
alone: nothing is written to it.

Read-back: the same radio sets that bit (the record's "sign" flag) on
every record it stores, not only on empty ones. Erasing an occupied slot
(sent 18 00 ... 00, got ... 04 ...) and writing a channel (byte 13 sent 80,
got 84) both stopped as "Read-back mismatch" on macOS/Windows 1.0.93
(2026-12-13, mailbox UIDs 1450-1452), leaving a channel group half written.
The write, erase and restore checks now compare records with that one bit
masked; every other byte must still match exactly.

Numbering: CHIRP numbers the 30 channels of the active group 0-29. The
BTECH app numbers them 1-30, and owners asked for the same numbers
(ledger w-20261217-9a3f). NewChirp memory N is radio channel index N - 1:
only the wire (READ_RF_CH body, WRITE_RF_CH record byte 0 and its
acknowledgement) uses the index, so the radio is addressed exactly as
before. Live snapshots saved before this change hold 0-29;
NEWCHIRP_LEGACY_SNAPSHOT_OFFSET tells the bridge to move them up by one
when it opens a snapshot without its numbering marker.
"""

import logging
import time

from chirp import errors
from chirp.drivers import btech_uvpro


LOG = logging.getLogger(__name__)

# Firmware (radio-reported soft_ver) that may receive WRITE_RF_CH: CHIRP's
# tested 147 (0.9.3) and 150 (0.9.6), see the module notes.
WRITABLE_SOFT_VERS = frozenset({btech_uvpro.TESTED_SOFT_VER, 150})

# Bytes to discard while looking for a frame before giving up.
MAX_SKIPPED_BYTES = 256
CONNECT_SETTLE_SECONDS = 0.2
CONNECT_ATTEMPTS = 3

# Byte 13 bit 0x04 ("sign") is set by firmware 0.9.6 on every stored
# record; see the module notes.
RADIO_SET_FLAG_BYTE = 13
RADIO_SET_FLAG_MASK = 0x04

# First channel number shown (BTECH app numbering); radio index 0.
FIRST_CHANNEL = 1
LAST_CHANNEL = FIRST_CHANNEL + btech_uvpro.CHANNELS_PER_GROUP - 1

_original_connect = btech_uvpro.BTECHUVPRORadio._connect
_original_get_features = btech_uvpro.BTECHUVPRORadio.get_features
_original_read_raw = btech_uvpro.BTECHUVPRORadio._read_raw
_original_write_raw = btech_uvpro.BTECHUVPRORadio._write_raw
_original_apply = btech_uvpro.BTECHUVPRORadio._apply


def _hex(data):
    return ' '.join('%02x' % b for b in data)


def _read_frame_resyncing(self, cmd):
    """Read one GAIA frame, discarding bytes before its FF 01 header."""
    skipped = bytearray()
    previous = None
    while True:
        try:
            byte = self._read_exact(1, cmd)[0]
        except errors.RadioError:
            if skipped or previous is not None:
                stray = bytes(skipped) + (
                    bytes([previous]) if previous is not None else b'')
                raise errors.RadioError(
                    'Unexpected data from radio (cmd %i): %s, then no '
                    'reply' % (cmd, _hex(stray[:16])))
            raise
        if previous == 0xFF and byte == 0x01:
            break
        if previous is not None:
            skipped.append(previous)
            if len(skipped) > MAX_SKIPPED_BYTES:
                raise errors.RadioError(
                    'Unexpected data from radio (cmd %i): %s' %
                    (cmd, _hex(skipped[:16])))
        previous = byte
    if skipped:
        LOG.warning('Skipped %i bytes before a GAIA frame (cmd %i): %s',
                    len(skipped), cmd, _hex(skipped[:32]))
    flags, length = self._read_exact(2, cmd)
    # 4 bytes group+command, body, optional checksum byte (flags & 1)
    msg = self._read_exact(4 + length + (flags & 1), cmd)
    return msg[:4 + length]


def _discard_input(pipe):
    reset = getattr(pipe, 'reset_input_buffer', None)
    if reset is not None:
        try:
            reset()
        except Exception as error:  # noqa: BLE001 - best effort only
            LOG.debug('Could not clear the input buffer: %s', error)


def _connect_with_retries(self):
    time.sleep(CONNECT_SETTLE_SECONDS)
    for attempt in range(1, CONNECT_ATTEMPTS + 1):
        try:
            return _original_connect(self)
        except errors.RadioError as error:
            # Retry only when the radio stopped talking, as HTCommander
            # does. A reply with an error status is not retried.
            if attempt == CONNECT_ATTEMPTS or 'then no reply' not in str(
                    error) and 'No response from radio' not in str(error):
                raise
            LOG.warning('UV-PRO connect attempt %i failed (%s); retrying',
                        attempt, error)
            _discard_input(self.pipe)


def _check_writable(self, number):
    """CHIRP's check, with WRITABLE_SOFT_VERS instead of one version."""
    soft_ver = self.dev_info.get('soft_ver') if self.dev_info else None
    if soft_ver not in WRITABLE_SOFT_VERS:
        raise errors.RadioError(
            'Writes refused: firmware soft_ver %s is not one NewChirp '
            'writes (%s)' % (soft_ver, ', '.join(
                str(v) for v in sorted(WRITABLE_SOFT_VERS))))
    if not isinstance(number, int) or \
            not FIRST_CHANNEL <= number <= LAST_CHANNEL:
        raise errors.RadioError(
            'Writes refused: memory %r outside %i-%i'
            % (number, FIRST_CHANNEL, LAST_CHANNEL))


def radio_index(number):
    """Radio channel index (0-29) for NewChirp memory @number (1-30)."""
    if not isinstance(number, int) or \
            not FIRST_CHANNEL <= number <= LAST_CHANNEL:
        raise errors.RadioError(
            'Memory %r is outside %i-%i' % (number, FIRST_CHANNEL,
                                            LAST_CHANNEL))
    return number - FIRST_CHANNEL


def _get_features(self):
    rf = _original_get_features(self)
    rf.memory_bounds = (FIRST_CHANNEL, LAST_CHANNEL)
    return rf


def _read_raw(self, number):
    return _original_read_raw(self, radio_index(number))


def _write_raw(self, number, rec):
    # The radio acknowledges with the record's index, so CHIRP's check
    # compares it with the index, not the number shown.
    return _original_write_raw(self, radio_index(number), rec)


def _apply(self, ch, mem):
    ch = _original_apply(self, ch, mem)
    ch.id = radio_index(mem.number)
    return ch


def _erase_memory_locked(self, number):
    """Leave a slot alone when the radio already holds it as empty."""
    self._check_writable(number)
    status, before = self._read_raw(number)
    if (status == btech_uvpro.STATUS_SUCCESS
            and len(before) == btech_uvpro.RFCH_LEN
            and int(btech_uvpro.parse_rf_ch(before).rx_hz) == 0):
        self._memcache.pop(number, None)
        LOG.info('Memory %i already empty on radio; erase skipped (%s)',
                 number, _hex(before))
        return None
    if status != btech_uvpro.STATUS_SUCCESS:
        raise errors.RadioError('Refused: could not read memory %i '
                                '(status %i)' % (number, status))
    # Empty = channel index byte then 24 zero bytes (CHIRP's erase, with
    # the radio index instead of the number shown).
    self._write_verify(number, before,
                       bytes([radio_index(number)]) + bytes(24))


def _same_record(sent, got):
    """True when @got matches @sent apart from the radio-set flag."""
    if sent is None or got is None or len(sent) != len(got):
        return False
    if len(sent) <= RADIO_SET_FLAG_BYTE:
        return bytes(sent) == bytes(got)
    keep = 0xFF & ~RADIO_SET_FLAG_MASK
    return (bytes(sent[:RADIO_SET_FLAG_BYTE])
            == bytes(got[:RADIO_SET_FLAG_BYTE])
            and sent[RADIO_SET_FLAG_BYTE] & keep
            == got[RADIO_SET_FLAG_BYTE] & keep
            and bytes(sent[RADIO_SET_FLAG_BYTE + 1:])
            == bytes(got[RADIO_SET_FLAG_BYTE + 1:]))


def _write_verify(self, number, before, rec):
    """CHIRP's write, read-back and restore, comparing with _same_record."""
    self._memcache.pop(number, None)
    if _same_record(rec, before):
        LOG.info('Memory %i unchanged on radio; write skipped', number)
        return
    try:
        self._write_raw(number, rec)
        status, after = self._read_raw(number)
        if status != btech_uvpro.STATUS_SUCCESS or not _same_record(
                rec, after):
            raise errors.RadioError(
                'Read-back mismatch on memory %i: sent %s got %s'
                % (number, rec.hex(' '),
                   after.hex(' ') if after else 'status %i' % status))
    except errors.RadioError as e:
        msg = str(e)
        try:
            self._write_raw(number, before)
            status, again = self._read_raw(number)
            if _same_record(before, again):
                msg += '; original record restored and verified'
            else:
                msg += ('; RESTORE NOT VERIFIED; read the channel '
                        'before another edit')
        except errors.RadioError as e2:
            msg += ('; restore failed (%s); read the channel before '
                    'another edit' % e2)
        LOG.error(msg)
        raise errors.RadioError(msg)
    LOG.info('Memory %i written and verified', number)


class _WritableFirmwareWarningFilter(logging.Filter):
    """Drop CHIRP's "writes are blocked" warning for firmware NewChirp
    writes; it appeared in 0.9.6 error reports as if writes were blocked
    (mailbox UIDs 1390-1392)."""

    def filter(self, record):
        if (isinstance(record.msg, str)
                and record.msg.startswith('UV-PRO firmware soft_ver=')
                and record.args
                and record.args[0] in WRITABLE_SOFT_VERS):
            return False
        return True


btech_uvpro.BTECHUVPRORadio.NEWCHIRP_LEGACY_SNAPSHOT_OFFSET = FIRST_CHANNEL
btech_uvpro.BTECHUVPRORadio.get_features = _get_features
btech_uvpro.BTECHUVPRORadio._read_raw = _read_raw
btech_uvpro.BTECHUVPRORadio._write_raw = _write_raw
btech_uvpro.BTECHUVPRORadio._apply = _apply
btech_uvpro.BTECHUVPRORadio._check_writable = _check_writable
btech_uvpro.BTECHUVPRORadio._erase_memory_locked = _erase_memory_locked
btech_uvpro.BTECHUVPRORadio._write_verify = _write_verify
btech_uvpro.LOG.addFilter(_WritableFirmwareWarningFilter())
btech_uvpro.BTECHUVPRORadio._read_frame = _read_frame_resyncing
btech_uvpro.BTECHUVPRORadio._connect = _connect_with_retries
