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
"""

import logging
import time

from chirp import errors
from chirp.drivers import btech_uvpro


LOG = logging.getLogger(__name__)

# Bytes to discard while looking for a frame before giving up.
MAX_SKIPPED_BYTES = 256
CONNECT_SETTLE_SECONDS = 0.2
CONNECT_ATTEMPTS = 3

_original_connect = btech_uvpro.BTECHUVPRORadio._connect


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


btech_uvpro.BTECHUVPRORadio._read_frame = _read_frame_resyncing
btech_uvpro.BTECHUVPRORadio._connect = _connect_with_retries
