# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Serial support for the fourth-generation TIDRADIO TD-H8 family."""

import logging
import struct

from chirp import directory, errors
from chirp.drivers import tdh8

LOG = logging.getLogger(__name__)


# ODMaster 2.6.4 writes these 32-byte pages for all three G4 regional
# profiles. Pages outside this map are read but never written. The first
# interval spans channel memory; the remaining intervals contain settings,
# startup data, VFO state, and the final configuration page.
TDH8_G4_WRITE_RANGES = (
    (0x0000, 0x1380),
    (0x1800, 0x18E0),
    (0x1900, 0x1980),
    (0x1C00, 0x1C40),
    (0x1F20, 0x1F40),
)

TDH8_G4_BLOCK_SIZE = 0x20
# CHIRP images begin with the eight-byte radio identity. Memory address zero
# is therefore stored at image offset eight.
TDH8_G4_IMAGE_PREFIX = 8
TDH8_G4_IMAGE_SIZE = 0x1FEF

# The official G4 protocol enters programming mode with the TD-H3 magic.
# G4 identities are new and are returned by the subsequent ``02`` query.
TDH8_G4_WRITE_MAGIC = tdh8.TD_H3


def _validate_write_image(radio):
    image = radio.get_mmap()
    if len(image) < TDH8_G4_IMAGE_SIZE:
        raise errors.RadioError(
            "TD-H8 fourth-generation image is incomplete; refusing to write"
        )

    last_address = TDH8_G4_WRITE_RANGES[-1][1]
    if len(image) < TDH8_G4_IMAGE_PREFIX + last_address:
        raise errors.RadioError(
            "TD-H8 fourth-generation image does not contain every official "
            "write page; refusing to write"
        )


def _write_page(radio, address):
    start = TDH8_G4_IMAGE_PREFIX + address
    stop = start + TDH8_G4_BLOCK_SIZE
    payload = radio.get_mmap()[start:stop]
    if len(payload) != TDH8_G4_BLOCK_SIZE:
        raise errors.RadioError(
            "TD-H8 fourth-generation page 0x%04X is incomplete" % address
        )

    header = struct.pack(">cHB", b"W", address, TDH8_G4_BLOCK_SIZE)
    checksum = bytes([sum(payload) & 0xFF])
    radio.pipe.write(header + payload + checksum)

    ack = radio.pipe.read(1)
    if ack != b"\x06":
        raise errors.RadioError(
            "Radio refused TD-H8 fourth-generation page 0x%04X" % address
        )


def _do_g4_upload(radio):
    _validate_write_image(radio)

    radio_ident = tdh8._do_ident(radio.pipe, TDH8_G4_WRITE_MAGIC)
    if radio_ident != radio.ident_mode:
        raise errors.RadioError(_model_mismatch_message(radio, radio_ident))

    for start_address, end_address in TDH8_G4_WRITE_RANGES:
        for address in range(
            start_address, end_address, TDH8_G4_BLOCK_SIZE
        ):
            _write_page(radio, address)
            tdh8._do_status(radio, address)


def _model_mismatch_message(radio, radio_ident, reading=False):
    """Name the model the radio reported, not only its identity bytes.

    A TD-H9 GMRS radio read as the plain TD-H9 (the read does not check
    the variant) and the write then stopped with only the raw identities
    (2026-12-10 report, mailbox UID 1389). A plain TD-H9 read as the
    TD-H9-HAM stopped with CHIRP's bare "Unsupported model" (2026-12-17,
    mailbox UID 1556). Nothing has been written when this is raised.
    """
    selected = getattr(radio, "MODEL", "selected model")
    if reading:
        then, result = "then read again", "The radio was not changed."
    else:
        then, result = "read the radio again, then write", "Nothing was written."
    for profile in _TDH8FourthGenMixin.__subclasses__():
        if profile.ident_mode == radio_ident:
            return (
                "TD-H8 fourth-generation model mismatch: this radio "
                "identifies as the %s %s, not the %s. Select %s %s, %s. "
                "%s" % (
                    profile.VENDOR, profile.MODEL, selected,
                    profile.VENDOR, profile.MODEL, then, result,
                )
            )
    return (
        "TD-H8 fourth-generation model mismatch: expected %r, received %r. "
        "%s" % (radio.ident_mode, radio_ident, result)
    )


class _TDH8FourthGenMixin:
    """Common discovery and write behavior for all G4 regional profiles."""

    VARIANT = "G4"
    _memsize = TDH8_G4_IMAGE_SIZE
    _ranges_main = [(0x0000, TDH8_G4_IMAGE_SIZE)]
    # Read detection remains on the magic observed by NewChirp reporters.
    # Upload uses the G4 magic recovered from ODMaster.
    _idents = [tdh8.TD_H8]

    @classmethod
    def get_prompts(cls):
        prompts = super().get_prompts()
        prompts.experimental = (
            "The fourth-generation TD-H8 and TD-H9 write path follows "
            "TIDRADIO's ODMaster page map and has not yet been confirmed "
            "on a physical radio. Keep an unedited read as a backup before "
            "writing."
        )
        return prompts

    @classmethod
    def detect_from_serial(cls, pipe):
        """Confirm the selected G4 profile, naming a sibling if it differs.

        CHIRP's TDH8.detect_from_serial only compares the profiles this
        class detects (itself), so a radio of another G4 variant stopped
        with a bare "Unsupported model".
        """
        try:
            radio_ident = tdh8._do_ident(pipe, cls._idents[0])
        except errors.RadioError:
            raise errors.RadioNoResponse()
        if radio_ident == cls.ident_mode:
            return cls
        LOG.error(
            "G4 ident mismatch: selected %r, radio %r",
            cls.ident_mode, radio_ident,
        )
        raise errors.RadioError(
            _model_mismatch_message(cls, radio_ident, reading=True)
        )

    def sync_out(self):
        try:
            _do_g4_upload(self)
        except errors.RadioError:
            raise
        except Exception as exc:
            raise errors.RadioError(
                "Failed to communicate with radio: %s" % exc
            )


class _TDH9RxModulationMixin:
    """Per-channel receive modulation (FM/AM) of the TD-H9.

    TIDRADIO's TD-H9 CPS (``TIDRadioCPS__20260123.zip``, SHA-256
    ``7fc35af4...6a03``, ``DMR/ChannelForm.ChannelOne.RxModel``) stores the
    channel's "Rx Model" in bits 0-1 of the last byte of the 16-byte channel
    record (``reserved & 3``; options ``FM,AM``), for any frequency. Stock
    CHIRP calls that byte ``unused10``: it shows every 108-136 MHz channel as
    AM regardless of the byte, and writes AM as the narrow-bandwidth bit with
    the byte cleared, so the radio received FM (2026-12-17, mailbox UID 1533).
    """

    RX_MODULATION_AM = 1

    def get_memory(self, number):
        mem = super().get_memory(number)
        if mem.empty or "mode" in mem.immutable:
            return mem
        _mem = self._get_mem(number)
        if int(_mem.unused10) & 0x03 == self.RX_MODULATION_AM:
            mem.mode = "AM"
        else:
            mem.mode = "NFM" if _mem.wide else "FM"
        return mem

    def set_memory(self, mem):
        _mem = self._get_mem(mem.number)
        was_empty = _mem.get_raw()[0] == 0xFF
        old_flags = 0 if was_empty else int(_mem.unused10)
        old_narrow = 0 if was_empty else int(_mem.wide)
        super().set_memory(mem)
        if mem.empty:
            return
        modulation = self.RX_MODULATION_AM if mem.mode == "AM" else 0
        _mem.unused10 = (old_flags & 0xFC) | modulation
        if mem.mode == "AM":
            # AM has no FM/NFM choice in CHIRP; keep the stored bandwidth.
            _mem.wide = old_narrow


@directory.register
@directory.detected_by(tdh8.TDH8)
class TIDRadioTDH8FourthGenHAM(
    _TDH8FourthGenMixin, tdh8.TDH8_3rd_Gen_HAM
):
    """TIDRADIO TD-H8 fourth-generation HAM serial profile."""

    ident_mode = b"TDH84GEH"


@directory.register
@directory.detected_by(tdh8.TDH8)
class TIDRadioTDH8FourthGen(_TDH8FourthGenMixin, tdh8.TDH8_3rd_Gen):
    """TIDRADIO TD-H8 fourth-generation generic serial profile."""

    ident_mode = b"TDH84GEN"


@directory.register
@directory.detected_by(tdh8.TDH8)
class TIDRadioTDH8FourthGenGMRS(
    _TDH8FourthGenMixin, tdh8.TDH8_3rd_Gen_GMRS
):
    """TIDRADIO TD-H8 fourth-generation GMRS serial profile."""

    ident_mode = b"TDH84GEG"


@directory.register
@directory.detected_by(tdh8.TDH8)
class TIDRadioTDH9(
    _TDH9RxModulationMixin, _TDH8FourthGenMixin, tdh8.TDH8_3rd_Gen):
    """TIDRADIO TD-H9: a fourth-generation TD-H8 layout with its own ID.

    Evidence (2026-11-24, ledger ``w-20261124-dfcb``): ODMaster 2.6.4 reads
    the TD-H9 through ``H8ReadUtil`` like the TD-H8 and TD-H3. TIDRADIO's
    public ``protocol/readProtocol`` template for ``TD-H9`` is identical to
    ``TD-H8 4rd`` (same entry codes and 225 block requests) except for the
    identity ``TDH9\\xff\\xff\\xffN``; its ``protocol/wfDirect`` template
    writes exactly the same 170 pages as ``TDH8_G4_WRITE_RANGES``; and the
    server's ``protocol/translateRead`` decodes one image identically for
    both models (all 2,493 G4 fields), the TD-H9 adding only DTMF speed and
    backlight brightness settings, which are preserved but not shown.
    """

    MODEL = "TD-H9"
    VARIANT = ""
    ident_mode = b"TDH9\xff\xff\xffN"


@directory.register
@directory.detected_by(tdh8.TDH8)
class TIDRadioTDH9HAM(
    _TDH9RxModulationMixin, _TDH8FourthGenMixin, tdh8.TDH8_3rd_Gen_HAM):
    """TIDRADIO TD-H9 HAM; ``TD-H9 Ham`` template matches ``TD-H8 4rd Ham``."""

    MODEL = "TD-H9-HAM"
    VARIANT = ""
    ident_mode = b"TDH9\xff\xff\xffH"


@directory.register
@directory.detected_by(tdh8.TDH8)
class TIDRadioTDH9GMRS(
    _TDH9RxModulationMixin, _TDH8FourthGenMixin, tdh8.TDH8_3rd_Gen_GMRS):
    """TIDRADIO TD-H9 GMRS; ``TD-H9 GMRS`` template matches ``TD-H8 4rd GMRS``."""

    MODEL = "TD-H9-GMRS"
    VARIANT = ""
    ident_mode = b"TDH9\xff\xff\xffG"

    @classmethod
    def get_prompts(cls):
        # Core read/write hardware-confirmed 2026-12-12: an owner wrote the
        # radio, power-cycled it and read the channel back (mailbox UIDs
        # 1409 and 1433).
        prompts = super().get_prompts()
        prompts.experimental = None
        return prompts
