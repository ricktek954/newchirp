# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""QYT KT-780 Plus (VHF 256 channels, UHF 200 channels), read-only.

Transport recovered from QYT's own CPS (docs/QYT_KT780PLUS_PROTOCOL.md):
KT-780Plus_TFT_CPS(256ch Version) V18.6.18 (VHF) and TK780Plus_UHF_CPS
(UHF), both Wouxun-built VB6 programs of the BTECH/QYT family that CHIRP's
btech driver talks to:

- 9600 8N1, eight-byte date-coded handshake (VHF 55 20 18 04 08 FF DC 02,
  UHF 55 20 17 05 19 FF DC 02)
- 50-byte identification: ACK 06 + 49 bytes ending in 0x55
- reads 06 53 AH AL 40 -> 06 58 AH AL 40 + 64 bytes (the CPS waits for
  more than 0x44 bytes, i.e. these 69)

The channel layout is the btech GMRS-50X1 one (16-byte BCD records at
0x0000, names at 0x1000), which matches the CPS's fields (power
High/Mid/Low, wide/narrow, BCL, scan add, PTT-ID, signalling code,
speaker mute, scrambler) and its 6-character names. It has not been
checked against a real radio yet, so the driver stays read-only and hides
radio settings until an owner's read confirms the layout.

The Moonraker Metis (UK mini mobile, 200 channels) uses the same transport.
Moonraker's "MOONRAKER_Metis_PC_Software" is QYT's KT5500_CPS V22.08.12
(Wouxun-built VB6); its handshake 55 20 21 01 23 FF DC 02 is CHIRP's
MSTRING_KT5000, so the Metis reads with the QYT KT-5000 layout. The CPS
does not check CHIRP's KT-5000 fingerprint (WP9114), so this profile
accepts any identification the CPS would and records it
(docs/MOONRAKER_METIS_PROTOCOL.md).
"""

import struct
import time

from chirp import chirp_common, directory, errors, memmap
from chirp.drivers import btech
from chirp.settings import RadioSettings


IDENT_SIZE = 50
IDENT_ATTEMPTS = 3
IDENT_TIMEOUT = 3.0
READ_TIMEOUT = 2.0
RETRY_DELAY = 0.75


def _send(radio, payload):
    try:
        radio.pipe.write(bytes(payload))
    except Exception as exc:
        raise errors.RadioError(
            "Could not send the %s programming command." % radio.MODEL
        ) from exc


def _read_exact(radio, size, timeout):
    deadline = time.monotonic() + timeout
    response = bytearray()
    while len(response) < size:
        if time.monotonic() >= deadline:
            break
        chunk = radio.pipe.read(size - len(response))
        if not chunk:
            break
        response.extend(chunk)
    return bytes(response)


def _identify(radio):
    """CPS handshake; returns the 49 identification bytes after the ACK."""
    radio.pipe.baudrate = 9600
    radio.pipe.parity = "N"
    radio.pipe.timeout = IDENT_TIMEOUT
    last = b""
    for attempt in range(IDENT_ATTEMPTS):
        if attempt:
            time.sleep(RETRY_DELAY)
        reset = getattr(radio.pipe, "reset_input_buffer", None)
        if reset is not None:
            reset()
        _send(radio, radio._magic)
        reply = _read_exact(radio, IDENT_SIZE, IDENT_TIMEOUT)
        last = reply
        # VHF CPS: byte 0 = 06 and byte 0x31 = 0x55 (or, without the ACK,
        # byte 0 = 01 and byte 0x30 = 0x55).
        if (len(reply) == IDENT_SIZE and reply[0] == btech.ACK_CMD
                and reply[0x31] == 0x55):
            return reply[1:]
        if reply and reply[0] != btech.ACK_CMD:
            raise errors.RadioError(
                "The %s answered the programming handshake with %s, which "
                "is not the QYT identification. Check that the selected "
                "radio model matches the radio." % (
                    radio.MODEL, reply[:8].hex(" ")))
    detail = ("%i bytes, ending %s" % (len(last), last[-4:].hex(" "))
              if last else "no bytes")
    raise errors.RadioNoResponse(
        "The %s did not answer the programming handshake after %i attempts "
        "(%s). Turn the radio off and on, close the QYT CPS and any other "
        "program using the port, check that the programming cable is pushed "
        "fully into the microphone jack, and try again.%s" % (
            radio.MODEL, IDENT_ATTEMPTS, detail,
            getattr(radio, "IDENT_HINT", "")))


def _read_block(radio, address, length):
    _send(radio, btech._make_frame("S", address, length))
    response = _read_exact(radio, length + 5, READ_TIMEOUT)
    if len(response) != length + 5:
        raise errors.RadioError(
            "Short reply from the %s reading block 0x%04x: expected %i "
            "bytes, received %i." % (
                radio.MODEL, address, length + 5, len(response)))
    if response[0] not in b"\x06\x05":
        raise errors.RadioError(
            "The %s did not acknowledge read block 0x%04x (%s)." % (
                radio.MODEL, address, response[:1].hex()))
    command, got_address, got_length = struct.unpack(">BHB", response[1:5])
    if command != ord("X") or got_address != address or got_length != length:
        raise errors.RadioError(
            "The %s returned a mismatched header for block 0x%04x "
            "(command %02x, address 0x%04x, length %i)." % (
                radio.MODEL, address, command, got_address, got_length))
    return response[5:]


def _download(radio, ident_key):
    status = chirp_common.Status()
    status.msg = "Connecting to %s..." % radio.MODEL
    status.cur, status.max = 0, btech.MEM_SIZE // btech.BLOCK_SIZE
    radio.status_fn(status)
    ident = _identify(radio)
    radio.metadata = dict(radio.metadata or {}, **{ident_key: ident.hex()})
    time.sleep(0.1)
    data = bytearray()
    for index, address in enumerate(
            range(0, btech.MEM_SIZE, btech.BLOCK_SIZE), start=1):
        data.extend(_read_block(radio, address, btech.BLOCK_SIZE))
        status.cur = index
        status.msg = "Cloning from %s..." % radio.MODEL
        radio.status_fn(status)
    _send(radio, b"\x06")
    radio._mmap = memmap.MemoryMapBytes(bytes(data))
    radio.process_mmap()


class _KT780PlusBase(btech.BTechGMRS):
    VENDOR = "QYT"
    NEWCHIRP_WRITE_DISABLED = True
    NAME_LENGTH = 6
    BANDS = 1
    LIST_TMR = btech.LIST_TMR16
    _power_levels = [chirp_common.PowerLevel("High", watts=75),
                     chirp_common.PowerLevel("Mid", watts=25),
                     chirp_common.PowerLevel("Low", watts=10)]
    _fileid = []
    _timeout = 1.5
    IDENT_HINT = (" The VHF and UHF KT-780 Plus use different handshakes, "
                  "so choose the matching model.")
    # The CPS leaves MSComm DTREnable and RTSEnable at their defaults.
    WANTS_DTR = False
    WANTS_RTS = False
    XON_XOFF = False

    @classmethod
    def get_prompts(cls):
        prompts = super().get_prompts()
        prompts.experimental = (
            "NewChirp's %s support is new and read-only. The connection "
            "sequence comes from QYT's own programming software; the channel "
            "layout follows the closely related BTECH GMRS-50X1 and has not "
            "been checked on a real radio yet. Please compare a few channels "
            "with the radio after reading and send a report." % cls.MODEL)
        prompts.pre_download = (
            "Connect the programming cable to the microphone jack, turn the "
            "radio on, close the QYT CPS and any other program using the "
            "port, then click OK.")
        return prompts

    @classmethod
    def match_model(cls, filedata, filename):
        # Images are recognised by NewChirp's metadata, not by fingerprint.
        return False

    def get_features(self):
        rf = super().get_features()
        rf.has_settings = False
        rf.valid_bands = [self._band]
        return rf

    def get_settings(self):
        return RadioSettings()

    def get_memory(self, number):
        # btech decodes power through a module-level list that only
        # get_features() sets; set it here so another model's list is never
        # used.
        btech.POWER_LEVELS = self._power_levels
        return super().get_memory(number)

    def set_options(self):
        # The radio's band-limit table is not confirmed for this model yet;
        # keep the published band.
        self._vhf_range = self._uhf_range = self._band

    def sync_in(self):
        _download(self, "kt780plus_ident")

    def sync_out(self):
        raise errors.RadioError(
            "%s support is read-only until a read has been checked against "
            "a real radio." % self.MODEL)

    def set_memory(self, memory):
        raise errors.RadioError("%s support is read-only." % self.MODEL)


@directory.register
class QYTKT780PlusVHF(_KT780PlusBase):
    """QYT KT-780 Plus, VHF, 256 channels (CPS V18.6.18)."""
    MODEL = "KT-780 Plus VHF"
    _magic = b"\x55\x20\x18\x04\x08\xFF\xDC\x02"
    _upper = 255
    _band = (136000000, 174000000)


@directory.register
class QYTKT780PlusUHF(_KT780PlusBase):
    """QYT KT-780 Plus, UHF, 200 channels (TK780Plus_UHF_CPS)."""
    MODEL = "KT-780 Plus UHF"
    _magic = b"\x55\x20\x17\x05\x19\xFF\xDC\x02"
    _upper = 199
    _band = (400000000, 480000000)


@directory.register
class MoonrakerMetis(btech.KT5000):
    """Moonraker Metis, UK VHF/UHF mini mobile (QYT KT5500 CPS V22.08.12).

    Same handshake and 200-channel color-mobile layout as CHIRP's QYT
    KT-5000; read-only until an owner's read is compared with the radio.
    """
    VENDOR = "Moonraker"
    MODEL = "Metis"
    NEWCHIRP_WRITE_DISABLED = True
    # The KT5500 CPS accepts any identification ending in 0x55; the
    # Metis's fingerprint is unknown, so do not require KT-5000's WP9114.
    _fileid = []
    _timeout = 1.5
    WANTS_DTR = False
    WANTS_RTS = False
    XON_XOFF = False
    _power_levels = [chirp_common.PowerLevel("High", watts=25),
                     chirp_common.PowerLevel("Low", watts=5)]

    @classmethod
    def get_prompts(cls):
        prompts = super().get_prompts()
        prompts.experimental = (
            "NewChirp's Moonraker Metis support is new and read-only. The "
            "connection sequence comes from Moonraker's own programming "
            "software (QYT KT5500), and the channel layout follows the QYT "
            "KT-5000 it matches. Please compare a few channels with the "
            "radio after reading and send a report.")
        prompts.pre_download = (
            "Connect the programming cable to the radio, turn it on, close "
            "the Moonraker/QYT software and any other program using the "
            "port, then click OK.")
        return prompts

    @classmethod
    def match_model(cls, filedata, filename):
        return False

    def get_memory(self, number):
        btech.POWER_LEVELS = self._power_levels
        return super().get_memory(number)

    def sync_in(self):
        _download(self, "metis_ident")

    def sync_out(self):
        raise errors.RadioError(
            "Moonraker Metis support is read-only until a read has been "
            "checked against a real radio.")

    def set_memory(self, memory):
        raise errors.RadioError("Moonraker Metis support is read-only.")
