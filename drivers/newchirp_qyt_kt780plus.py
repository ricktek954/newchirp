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

Metis writes (experimental) follow the KT5500 CPS write dialog
(FUN_0054c6b0 starts it, FUN_0054da00 runs it): after the handshake the
CPS writes 0x0000-0x30FF in 16-byte blocks, the first as
58 00 00 10 + 16 bytes and every later one as 06 58 AH AL 10 + 16 bytes,
each only after the radio answers 06, and stops at block 0x310. Nothing
above 0x30FF (band limits, fingerprint, calibration) is written.
NewChirp sends the leading 06 on the first block too, as CHIRP's KT-5000
upload does: a Metis answered 05 to the bare first block (UID 1583).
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
# KT5500 CPS write dialog: blocks 0..0x30F of 16 bytes (end 0x310 set in
# FUN_0054c6b0), one ACK (06) per block.
METIS_WRITE_END = 0x3100
METIS_WRITE_BLOCK = 0x10
WRITE_ACK_TIMEOUT = 2.0
METIS_FINGERPRINT_OFFSET = 0x3F70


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


def _metis_upload(radio):
    """Write 0x0000-0x30FF exactly as the KT5500 CPS does."""
    data = radio.get_mmap().get_packed()
    if len(data) < 0x4000:
        raise errors.RadioError(
            "This %s %s image is incomplete (%i bytes). Read the radio "
            "again before writing." % (radio.VENDOR, radio.MODEL, len(data)))
    fingerprint = data[METIS_FINGERPRINT_OFFSET:METIS_FINGERPRINT_OFFSET + 6]
    if fingerprint != radio._fingerprint:
        raise errors.RadioError(
            "This image does not look like a %s %s read (model code %r at "
            "0x%04X). Read the radio with NewChirp, edit that image and "
            "write it back." % (
                radio.VENDOR, radio.MODEL, bytes(fingerprint),
                METIS_FINGERPRINT_OFFSET))
    status = chirp_common.Status()
    status.msg = "Connecting to %s..." % radio.MODEL
    status.cur, status.max = 0, METIS_WRITE_END // METIS_WRITE_BLOCK
    radio.status_fn(status)
    ident = _identify(radio)
    if radio._ident_fingerprint and radio._fingerprint not in ident:
        raise errors.RadioError(
            "The connected radio does not identify as a %s %s (model code "
            "%s), so nothing was written. Check that the selected model "
            "matches the radio." % (
                radio.VENDOR, radio.MODEL, radio._fingerprint.decode()))
    saved = (radio.metadata or {}).get(radio._ident_key)
    if saved and saved != ident.hex():
        raise errors.RadioError(
            "The radio identified itself differently from the radio this "
            "image was read from, so nothing was written. Read this radio "
            "first, then make the changes in that image and write it.")
    time.sleep(0.1)
    radio.pipe.timeout = WRITE_ACK_TIMEOUT
    for index, address in enumerate(
            range(0, METIS_WRITE_END, METIS_WRITE_BLOCK)):
        block = data[address:address + METIS_WRITE_BLOCK]
        frame = struct.pack(">BHB", ord("X"), address, METIS_WRITE_BLOCK)
        # Every block, the first included, carries the leading ACK, as in
        # CHIRP's KT-5000 upload and NewChirp's own Metis read. Without it a
        # Metis answered the first block with 05 (mailbox UID 1583).
        _send(radio, b"\x06" + frame + block)
        ack = _read_exact(radio, 1, WRITE_ACK_TIMEOUT)
        if ack and ack != b"\x06":
            # The radio may answer 05 before its 06 (CHIRP's btech upload and
            # read accept that); the CPS also skips a non-06 byte and waits.
            second = _read_exact(radio, 1, WRITE_ACK_TIMEOUT)
            if second == b"\x06":
                ack = second
            else:
                ack += second
        if ack != b"\x06":
            raise errors.RadioError(
                "The %s did not acknowledge block 0x%04X (%s). The write "
                "stopped there: channels after that point were not "
                "changed. Turn the radio off and on, then read it and "
                "write again." % (
                    radio.MODEL, address,
                    "no reply" if not ack else "reply %s" % ack.hex(" ")))
        status.cur = index + 1
        status.msg = "Cloning to %s..." % radio.MODEL
        radio.status_fn(status)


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
    KT-5000. An owner's read matched the radio (mailbox UID 1279); channel
    writes follow the KT5500 CPS and are experimental until an owner
    confirms one on the radio.
    """
    VENDOR = "Moonraker"
    MODEL = "Metis"
    NEWCHIRP_WRITE_DISABLED = False
    # The KT5500 CPS accepts any identification ending in 0x55, so the
    # handshake does not look for KT-5000's WP9114. Writes check it in the
    # image instead (0x3F70, never written).
    _fileid = []
    # The owner's read (mailbox UID 1253) carries KT-5000's WP9114 at 0x3F70.
    _fingerprint = btech.KT5000_fp
    # Whether the identification is known to hold the fingerprint too.
    _ident_fingerprint = False
    _ident_key = "metis_ident"
    _timeout = 1.5
    WANTS_DTR = False
    WANTS_RTS = False
    XON_XOFF = False
    # Raw power value = list index. The KT5500 CPS offers HIGH (0) and LOW
    # (1) and shows any other value as HIGH (0x476b2b: byte 14 & 7, LOW
    # only when 1). The radio's own menu has HIGH/MID/LOW, and an owner's
    # read (UID 1253) holds a 2, so 2 is shown as Mid (unconfirmed).
    _power_levels = [chirp_common.PowerLevel("High", watts=25),
                     chirp_common.PowerLevel("Low", watts=5),
                     chirp_common.PowerLevel("Mid", watts=10)]

    @classmethod
    def get_prompts(cls):
        prompts = super().get_prompts()
        prompts.experimental = (
            "NewChirp's Moonraker Metis support is new. Reading has been "
            "confirmed on a real radio; writing channels is experimental. "
            "The connection sequence and the write follow Moonraker's own "
            "programming software (QYT KT5500), and the channel layout "
            "follows the QYT KT-5000 it matches. Radio settings are not "
            "editable yet. Please report how a write goes.")
        prompts.pre_download = (
            "Connect the programming cable to the radio, turn it on, close "
            "the Moonraker/QYT software and any other program using the "
            "port, then click OK.")
        prompts.pre_upload = (
            "Before writing, save a copy of the image you read from this "
            "radio, so you can write it back if needed. Write only an image "
            "that NewChirp read from this Metis. Connect the programming "
            "cable, turn the radio on, close the Moonraker/QYT software and "
            "any other program using the port, then click OK. Do not "
            "disconnect the cable or turn off the radio until the write "
            "finishes.")
        return prompts

    @classmethod
    def match_model(cls, filedata, filename):
        return False

    def get_memory(self, number):
        # The 2-bit field can also hold 3, which the CPS shows as HIGH.
        btech.POWER_LEVELS = self._power_levels + [self._power_levels[0]]
        return super().get_memory(number)

    def set_memory(self, memory):
        btech.POWER_LEVELS = self._power_levels
        return super().set_memory(memory)

    def sync_in(self):
        _download(self, self._ident_key)

    def sync_out(self):
        _metis_upload(self)


@directory.register
class ZastoneD500(MoonrakerMetis):
    """Zastone D500 VHF/UHF mini mobile (Zastone D500 CPS V1).

    Zastone's "D500 Software V1" (D500_EVIP_CPS.exe, SHA-256
    55ad0926c7eef77ff9378fdfe4535d1e1800ca27a0792d325e1299b223c1b820) is a
    rebuilt QYT KT5500_CPS V22.08.12, the Metis software: the same KT-5000
    magic, 9600 8N1, 64-byte reads, and the same rule that accepts any
    50-byte identification whose last byte is 0x55 (0x482b95).

    Its write dialog (0x54fb70 starts it, 0x550ec0 runs it) and its channel
    decoder (0x475450) are the Metis software's, instruction for instruction
    (compared 2026-12-28 with addresses masked), so the Metis write applies.
    An owner's reads matched a photo of the CPS (mailbox UIDs 1836/1837) and
    hold WP4214 at 0x3F70 and in the identification; both are required
    before a write. The "V2 all-band" D500 software uses another magic
    (55 20 25 07 06 FF DC 02) and is not covered.
    """
    VENDOR = "Zastone"
    MODEL = "D500"
    _fingerprint = b"WP4214"
    _ident_fingerprint = True
    _ident_key = "d500_ident"

    @classmethod
    def get_prompts(cls):
        prompts = super().get_prompts()
        prompts.experimental = (
            "NewChirp's Zastone D500 support is new. Reading has been "
            "confirmed on a real radio; writing channels is experimental. "
            "The connection and the write follow Zastone's own D500 "
            "software (V1, two-band). Radio settings are not editable yet. "
            "Please report how a write goes.")
        prompts.pre_download = (
            "Connect the programming cable to the radio, turn it on, close "
            "the Zastone software and any other program using the port, "
            "then click OK. The radio restarts when the read is done.")
        prompts.pre_upload = (
            "Before writing, save a copy of the image you read from this "
            "radio, so you can write it back if needed. Write only an image "
            "that NewChirp read from this D500. Connect the programming "
            "cable, turn the radio on, close the Zastone software and any "
            "other program using the port, then click OK. Do not disconnect "
            "the cable or turn off the radio until the write finishes. The "
            "radio may restart afterwards.")
        return prompts
