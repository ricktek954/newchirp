# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Experimental driver for the Radtel RT-950 Pro, from the Pro's own CPS.

Source: Radtel ``RT-950PRO_CPS_Setup_v1.3.3`` (``BT-RT950PRO_CPS.exe``,
``KDH.RWDataOperation``). See docs/RT950PRO_PROTOCOL.md. The Pro shares the
RT-950/BT-9000 handshake and channel encoding but reports model code
``RT-950`` (the base radio reports ``BT-9000``), stores 990 channels, and
keeps zone names at 0xC000.

Writes follow ``WriteRadioData`` exactly: the same blocks the CPS reads,
sent with ``0x57`` (APRS with ``0x58``), one ``0x06`` ACK per block, up to
three resends after a one-second timeout, then ``E``. Blocks NewChirp does
not edit are written back byte-for-byte as they were read.
"""

from __future__ import annotations

import importlib
import logging
import sys
import time

from chirp import chirp_common, directory, errors, memmap


LOG = logging.getLogger(__name__)

try:
    _BASE = sys.modules["newchirp.drivers.newchirp_rt950"]
except KeyError:
    try:
        _BASE = importlib.import_module("newchirp.drivers.newchirp_rt950")
    except ModuleNotFoundError:
        # Packaged overrides are colocated inside CHIRP's driver package.
        _BASE = importlib.import_module(".newchirp_rt950", __package__)


PRO_CHANNEL_COUNT = 990        # ChannelData: new Channel[990]
PRO_MODEL_CODE = b"RT-950"     # RWDataOperation.strModelCode
PRO_MODEL_PREFIXES = (b"RT-950", b"RT950", b"BT-9000")
PRO_INITIAL_ACK_TIMEOUT = 3.0
WRITE_ACK_TIMEOUT = 1.0        # TimerInit: 1000 ms
WRITE_RETRIES = 3              # timesRetry

BLE_NO_REPLY_MESSAGE = (
    "The RT-950 Pro did not answer over Bluetooth. Turn on Bluetooth and "
    "BT Write in the radio's function-settings menu, then try the read again. "
    "For the radio's stock firmware, choose \"Radtel RT-950 Pro\". If the "
    "startup screen shows nicFW and a version, choose the RT-950 Pro "
    "nicFW950 profile instead. Keep Radtel's phone app and other Bluetooth "
    "programmers disconnected while NewChirp is using the radio."
)

BLE_WRITE_MESSAGE = (
    "Bluetooth upload is disabled for the Radtel RT-950 Pro. A dropped "
    "Bluetooth link could leave a radio write incomplete. Read over "
    "Bluetooth if needed, then use a USB programming cable to write. The "
    "radio was not changed."
)


def _is_zero_byte_timeout(exc):
    message = str(exc)
    return "(0 of " in message or "received 0" in message


# Image layout. The radio's 0x52/0x57 address space is mirrored 1:1; the
# APRS block read with 0x54 (written with 0x58) is kept after it at 0xD300.
PRO_MEM_SIZE = 0xD380
APRS_IMAGE_OFFSET = 0xD300
# Images saved before CPS 1.3.3 analysis: 960 channels, no zone names, and
# APRS stored at 0xC000. They still open, but cannot be written back.
LEGACY_PRO_MEM_SIZE = 0xD300

# (read command, write command, radio address, length, image address), in
# the order the CPS reads and writes them.
PRO_SEGMENTS = (
    (0x52, 0x57, 0x0000, 0x8000, 0x0000),   # channels (990 x 32) + tail
    (0x52, 0x57, 0x8000, 0x0080, 0x8000),   # VFO A/B/C
    (0x52, 0x57, 0x9000, 0x0080, 0x9000),   # function settings parts 1-3
    (0x52, 0x57, 0xA000, 0x0180, 0xA000),   # DTMF
    (0x52, 0x57, 0xB000, 0x0100, 0xB000),   # modulation parameters
    (0x52, 0x57, 0xC000, 0x0100, 0xC000),   # zone names
    (0x52, 0x57, 0xD000, 0x0300, 0xD000),   # modulation channel names
    (0x54, 0x58, 0x0000, 0x0080, APRS_IMAGE_OFFSET),  # APRS
)

PRO_PTT_ID_OPTIONS = _BASE.PTT_ID_OPTIONS
PRO_SIGNALLING_GROUPS = _BASE.SIGNALLING_GROUPS
FHSS_DIGITS = _BASE.FHSS_DIGITS


def _pro_blocks():
    for read_cmd, write_cmd, source, length, target in PRO_SEGMENTS:
        for offset in range(0, length, _BASE.BLOCK_SIZE):
            yield read_cmd, write_cmd, source + offset, target + offset


def encode_channel(memory):
    """KDH.RWDataOperation.SetCHInfo_Parameter (Pro CPS 1.3.3).

    Same record rules as the base RT-950 CPS, except that the Pro encoder
    leaves byte 15 bit 1 clear.
    """
    return _BASE.encode_channel(memory, cps_tx_bit=False)


@directory.register
class RT950ProRadio(_BASE.RT950Radio):
    """Radtel RT-950 Pro, using the Pro CPS read/write map."""

    VENDOR = "Radtel"
    MODEL = "RT-950 Pro"
    # Writes follow the Pro CPS; the base RT-950 stays read-only. A write
    # pause (2026-11-20, ledger w-20261120-9877) was lifted once the owner's
    # "no transmit" turned out to be channels with TX off, not the write.
    NEWCHIRP_WRITE_DISABLED = False
    BAUD_RATE = 115200
    INITIAL_ACK_TIMEOUT = PRO_INITIAL_ACK_TIMEOUT
    _memsize = PRO_MEM_SIZE
    _channel_count = PRO_CHANNEL_COUNT
    # Name used in progress and error messages; rebrands override it.
    _LABEL = "RT-950 Pro"
    _BLE_NO_REPLY_MESSAGE = BLE_NO_REPLY_MESSAGE
    _BLE_WRITE_MESSAGE = BLE_WRITE_MESSAGE

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "NewChirp RT-950 Pro support follows Radtel's RT-950 Pro CPS "
            "1.3.3 for reading and writing. Writing has been tested against "
            "the CPS protocol but not yet confirmed on a physical radio. "
            "Read the radio and save the image as a backup before your "
            "first write. Channels with Duplex set to \"off\" (TX off) are "
            "receive-only: the radio beeps and will not transmit on them. "
            "Bluetooth is experimental and read-only; uploads over Bluetooth "
            "are disabled."
        )
        prompts.info = (
            "Power the radio on normally and close Radtel CPS or its phone "
            "app before connecting. USB uses the RT-950 Pro programming cable "
            "at 115200 baud, 8N1, with RTS and DTR asserted and no hardware "
            "or XON/XOFF flow control. For Bluetooth, first turn on BT Write "
            "in the radio's function-settings menu."
        )
        prompts.pre_download = (
            "1. Close Radtel CPS and any other serial software.\n"
            "2. Connect the cable directly and start the read while the "
            "radio is powered on.\n"
            "3. For Bluetooth, turn on BT Write in the radio's "
            "function-settings menu and use the RT-950 Pro stock profile.\n"
            "4. Save the image after the first successful read as a backup."
        )
        prompts.pre_upload = (
            "Write only an image that NewChirp read from this radio, and "
            "keep a saved backup.\n"
            "1. Close Radtel CPS and any other serial software.\n"
            "2. Keep the radio powered on and the cable connected until the "
            "write finishes.\n"
            "3. Read the radio again afterwards to confirm the channels."
        )
        return prompts

    def get_features(self):
        rf = super().get_features()
        rf.valid_bands = [
            (18_000_000, 64_000_000),
            (70_000_000, 137_000_000),
            (136_000_000, 174_000_000),
            (174_000_000, 400_000_000),
            (400_000_000, 480_000_000),
            (480_000_000, 580_000_000),
        ]
        rf.has_settings = False
        # The CPS stores frequencies to 10 Hz (SetFreq_StrToHex), so any
        # usual channel step is valid, including 6.25/12.5 kHz GMRS ones.
        rf.valid_tuning_steps = [2.5, 5.0, 6.25, 10.0, 12.5, 20.0, 25.0,
                                 50.0, 100.0]
        return rf

    # -- image layout -----------------------------------------------------

    @property
    def _writable_image(self):
        return (self._mmap is not None
                and len(self._mmap.get_packed()) == PRO_MEM_SIZE)

    def _not_writable_message(self):
        if len(self._mmap.get_packed()) == LEGACY_PRO_MEM_SIZE:
            return (
                "This %s image was saved by an older NewChirp that did not "
                "read channels 961-990 or the zone names. Read the radio "
                "again before editing or writing." % self._LABEL
            )
        return (
            "This file was not saved by NewChirp from a stock %s. NewChirp "
            "can show its channels, but can't write the file to a radio. "
            "Save the channels as CSV, choose the model that matches the "
            "radio's firmware (stock, Ferrite or nicFW950), read the radio, "
            "then open the CSV, choose to replace the channels, and write."
            % self._LABEL
        )

    def get_memory(self, number):
        if (number > _BASE.CHANNEL_COUNT and self._mmap is not None
                and not self._writable_image):
            # Legacy images never read channels 961-990, and other programs'
            # files keep settings there (2026-12-28, mailbox UID 1851).
            mem = chirp_common.Memory()
            mem.number = number
            mem.empty = True
            mem.immutable = ["empty"]
            return mem
        # The base decoder already uses the CPS labels for PTT ID and
        # signalling group, omits the TX-enable bit the CPS ignores, and
        # lets the FHSS code be edited as the CPS allows.
        return super().get_memory(number)

    def set_memory(self, memory):
        if not 1 <= memory.number <= self._channel_count:
            raise errors.InvalidMemoryLocation(
                "Channel number must be between 1 and %i"
                % self._channel_count)
        if not self._writable_image:
            raise errors.RadioError(self._not_writable_message())
        self._mmap.set((memory.number - 1) * 32, encode_channel(memory))

    # -- transport --------------------------------------------------------

    def _is_ble(self):
        return bool(getattr(self.pipe, "ble_transport", False))

    def _handshake_once(self):
        if hasattr(self.pipe, "reset_input_buffer"):
            self.pipe.reset_input_buffer()

        self.pipe.write(_BASE.HANDSHAKE)
        if self._read_exact(
            1, timeout=self.INITIAL_ACK_TIMEOUT
        ) != _BASE.ACK:
            raise errors.RadioNoResponse(
                "The %s did not acknowledge programming mode "
                "within %.1f seconds." % (self._LABEL,
                                          self.INITIAL_ACK_TIMEOUT)
            )

        self.pipe.write(b"F")
        self._read_exact(16)

        self.pipe.write(b"M")
        model = self._read_exact(12).replace(b"\x00", b"").strip()
        if not model:
            raise errors.RadioError(
                "The %s returned an empty model identifier." % self._LABEL
            )
        if not any(model.startswith(prefix) for prefix in PRO_MODEL_PREFIXES):
            raise errors.RadioError(
                "%s driver received unrecognized model code %r"
                % (self._LABEL, model)
            )
        self._pro_model = model
        LOG.debug("%s model code: %s", self._LABEL,
                  model.decode("ascii", "replace"))

        send_packet, self._encryption_symbol = _BASE._send_packet_and_symbol()
        self.pipe.write(send_packet)
        if self._read_exact(1) != _BASE.ACK:
            raise errors.RadioNoResponse(
                "The %s did not acknowledge data encryption." % self._LABEL
            )

    def _handshake(self):
        last_error = None
        for _attempt in range(3):
            try:
                self._handshake_once()
                return
            except errors.RadioNoResponse as exc:
                last_error = exc
        if (
            self._is_ble()
            and last_error is not None
            and _is_zero_byte_timeout(last_error)
        ):
            raise errors.RadioNoResponse(
                self._BLE_NO_REPLY_MESSAGE) from last_error
        raise last_error

    def _read_pro_block(self, command, address):
        request = bytes(
            (command, address >> 8, address & 0xFF, _BASE.BLOCK_SIZE)
        )
        self.pipe.write(request)
        reply = self._read_exact(4 + _BASE.BLOCK_SIZE)
        if reply[1:3] != request[1:3]:
            raise errors.RadioError(
                "%s returned the wrong block address for 0x%04x: %r"
                % (self._LABEL, address, reply[1:3])
            )
        return _BASE._decode_payload(reply[4:], self._encryption_symbol)

    def _read_first_pro_block(self, command, address):
        """Read the first block, explaining a silent Bluetooth session."""
        try:
            return self._read_pro_block(command, address)
        except errors.RadioNoResponse as exc:
            if self._is_ble() and _is_zero_byte_timeout(exc):
                raise errors.RadioNoResponse(
                    self._BLE_NO_REPLY_MESSAGE) from exc
            raise

    def _write_pro_block(self, command, address, data):
        # The symbol substitution is its own inverse (WriteStep1 applies the
        # same rule to plaintext that ReadStep2 applies to ciphertext).
        frame = bytes(
            (command, address >> 8, address & 0xFF, _BASE.BLOCK_SIZE)
        ) + _BASE._decode_payload(data, self._encryption_symbol)
        for attempt in range(WRITE_RETRIES + 1):
            self.pipe.write(frame)
            deadline = time.monotonic() + WRITE_ACK_TIMEOUT
            while time.monotonic() < deadline:
                reply = self.pipe.read(1)
                if reply == _BASE.ACK:
                    return
                # WriteStep2 ignores any byte other than ACK.
            LOG.warning("%s block 0x%02X %04X not acknowledged "
                        "(attempt %i)", self._LABEL, command, address,
                        attempt + 1)
        raise errors.RadioNoResponse(
            "The %s stopped acknowledging the write at block "
            "0x%04X. The radio may be partly written: keep it powered on "
            "and write again, or restore your saved backup."
            % (self._LABEL, address)
        )

    def sync_in(self):
        session_started = False
        try:
            self._handshake()
            session_started = True

            memory = memmap.MemoryMapBytes(b"\xff" * PRO_MEM_SIZE)
            blocks = tuple(_pro_blocks())
            for current, (command, _write, address, target) in enumerate(
                    blocks, 1):
                status = chirp_common.Status()
                status.cur = current
                status.max = len(blocks)
                status.msg = (
                    "Reading %s channels" % self._LABEL
                    if command == 0x52 and address < 0x8000
                    else "Reading %s settings" % self._LABEL
                )
                self.status_fn(status)
                read = self._read_first_pro_block if current == 1 else (
                    self._read_pro_block)
                memory.set(target, read(command, address))
        except errors.RadioError:
            raise
        except Exception as exc:
            raise errors.RadioError(
                "Failed to communicate with the %s: %s" % (self._LABEL, exc)
            ) from exc
        finally:
            if session_started:
                try:
                    self.pipe.write(b"E")
                except Exception:
                    pass

        self._mmap = memory
        self.process_mmap()

    def sync_out(self):
        if self._is_ble():
            raise errors.RadioError(self._BLE_WRITE_MESSAGE)
        if not self._writable_image:
            raise errors.RadioError(
                self._not_writable_message() + " The radio was not changed.")
        image = self._mmap.get_packed()
        session_started = False
        try:
            self._handshake()
            session_started = True
            if self._pro_model != PRO_MODEL_CODE:
                # The Pro CPS refuses any other model code; a base RT-950
                # (BT-9000) has a different memory layout.
                raise errors.RadioError(
                    "The connected radio reports %r, not the %s's "
                    "%r. The radio was not changed."
                    % (self._pro_model.decode("ascii", "replace"),
                       self._LABEL, PRO_MODEL_CODE.decode())
                )
            blocks = tuple(_pro_blocks())
            for current, (_read, command, address, target) in enumerate(
                    blocks, 1):
                status = chirp_common.Status()
                status.cur = current
                status.max = len(blocks)
                status.msg = "Writing %s" % self._LABEL
                self.status_fn(status)
                self._write_pro_block(
                    command, address,
                    image[target:target + _BASE.BLOCK_SIZE])
        except errors.RadioError:
            raise
        except Exception as exc:
            raise errors.RadioError(
                "Failed to write the %s: %s" % (self._LABEL, exc)
            ) from exc
        finally:
            if session_started:
                try:
                    self.pipe.write(b"E")
                except Exception:
                    pass
        self._verify_pro_channels(image)

    def _verify_pro_channels(self, image):
        """Read the 990 channel records back in a new session and compare.

        An ACK per block only says the radio received it. 2026-12-18 report
        (mailbox UIDs 1573/1579): two writes showed "completed" but the
        owner saw none of the channels on the radio, and nothing checked.
        The base RT-950 has verified its channels since 2026-12-17.
        """
        time.sleep(_BASE.POST_WRITE_SETTLE)
        end = PRO_CHANNEL_COUNT * _BASE.CHANNEL_RECORD_SIZE
        blocks = [
            (command, address, target)
            for command, _write, address, target in _pro_blocks()
            if command == 0x52 and address < end
        ]
        mismatched = []
        session_started = False
        try:
            self._handshake()
            session_started = True
            for current, (command, address, target) in enumerate(blocks, 1):
                status = chirp_common.Status()
                status.cur = current
                status.max = len(blocks)
                status.msg = "Reading %s channels back" % self._LABEL
                self.status_fn(status)
                read = self._read_first_pro_block if current == 1 else (
                    self._read_pro_block)
                got = read(command, address)
                for offset in range(0, _BASE.BLOCK_SIZE,
                                    _BASE.CHANNEL_RECORD_SIZE):
                    if target + offset >= end:
                        break
                    want = image[target + offset:
                                 target + offset + _BASE.CHANNEL_RECORD_SIZE]
                    if got[offset:offset + _BASE.CHANNEL_RECORD_SIZE] != want:
                        mismatched.append(
                            (target + offset) // _BASE.CHANNEL_RECORD_SIZE + 1)
        except errors.RadioError as exc:
            raise errors.RadioError(
                "The radio acknowledged every block of the write, but "
                "NewChirp could not read the channels back to check them "
                "(%s). Turn the radio off and on, read it, and compare the "
                "channels with your image." % exc
            ) from exc
        finally:
            if session_started:
                try:
                    self.pipe.write(b"E")
                except Exception:
                    pass
        if mismatched:
            shown = ", ".join(str(n) for n in mismatched[:10])
            more = (" and %i more" % (len(mismatched) - 10)
                    if len(mismatched) > 10 else "")
            raise errors.RadioError(
                "The radio acknowledged the write, but reading it back shows "
                "channel%s %s%s unchanged or different. The radio did not "
                "keep the write. Check that the selected model matches the "
                "radio's firmware (stock Radtel, Ferrite or nicFW950), turn "
                "the radio off and on, read it again, and report this with "
                "the image." % ("s" if len(mismatched) > 1 else "", shown,
                                more)
            )
        LOG.info("%s write verified: %i channel blocks match",
                 self._LABEL, len(blocks))


# Radioddity TRIVOX ------------------------------------------------------
#
# Radioddity's "Radioddity Trivox_EnCPS_Setup_v1.3.3" is the Radtel RT-950
# Pro CPS 1.3.3 built with a different branding index: KDH.RWDataOperation,
# ChannelData, FreqHelper and every other data class decompile identically
# (build_support/trivox/REA_TRIVOX.md). Only four forms differ, and they only
# hide UI columns (FHSS learn/code, encryption, RX modulation) and two key
# assignments. The handshake, model code "RT-950", block map, channel
# encoder and write sequence are byte-for-byte the Pro's, so the TRIVOX
# shares the Pro transport and write policy. The radio's own band plan
# (TRIVOX user manual 2026-08-22, "Frequency Ranges") adds 760-999 MHz.

TRIVOX_BANDS = (
    (18_000_000, 64_000_000),      # 18-64 MHz work band (27 MHz TX/RX)
    (64_000_000, 136_000_000),     # 64-136 MHz, receive only on the radio
    (136_000_000, 580_000_000),    # 136-580 MHz TX/RX
    (760_000_000, 1_000_000_000),  # 760-999 MHz TX/RX; CPS limit < 1000
)

TRIVOX_BLE_NO_REPLY_MESSAGE = (
    "The TRIVOX did not answer over Bluetooth. Turn on Bluetooth and BT "
    "Write in the radio's menu, then try the read again. Keep Radioddity's "
    "phone app and other Bluetooth programmers disconnected while NewChirp "
    "is using the radio."
)

TRIVOX_BLE_WRITE_MESSAGE = (
    "Bluetooth upload is disabled for the Radioddity TRIVOX. A dropped "
    "Bluetooth link could leave a radio write incomplete. Read over "
    "Bluetooth if needed, then use a USB programming cable to write. The "
    "radio was not changed."
)


@directory.register
class RadioddityTrivoxRadio(RT950ProRadio):
    """Radioddity TRIVOX: the RT-950 Pro CPS map with the TRIVOX bands."""

    VENDOR = "Radioddity"
    MODEL = "TRIVOX"
    _LABEL = "TRIVOX"
    _BLE_NO_REPLY_MESSAGE = TRIVOX_BLE_NO_REPLY_MESSAGE
    _BLE_WRITE_MESSAGE = TRIVOX_BLE_WRITE_MESSAGE

    @classmethod
    def get_prompts(cls):
        prompts = chirp_common.RadioPrompts()
        prompts.experimental = (
            "NewChirp TRIVOX support follows Radioddity's TRIVOX CPS 1.3.3, "
            "which uses the same programming protocol as the Radtel RT-950 "
            "Pro. Reading has been confirmed on a TRIVOX; writing has been "
            "tested against the CPS protocol but not yet on a TRIVOX. Read "
            "the radio and save the image as a backup before your first "
            "write. Channel numbers are the CPS \"All CH Mode\" numbers: "
            "zone 1 is channels 1-99, zone 2 is 100-198, and so on. "
            "Bluetooth is experimental and read-only."
        )
        prompts.info = (
            "Power the radio on normally and close the TRIVOX CPS or phone "
            "app before connecting. USB uses the TRIVOX programming cable "
            "at 115200 baud, 8N1, with RTS and DTR asserted and no hardware "
            "or XON/XOFF flow control."
        )
        prompts.pre_download = (
            "1. Close the TRIVOX CPS and any other serial software.\n"
            "2. Connect the cable directly and start the read while the "
            "radio is powered on.\n"
            "3. Save the image after the first successful read as a backup."
        )
        prompts.pre_upload = (
            "Write only an image that NewChirp read from this radio, and "
            "keep a saved backup.\n"
            "1. Close the TRIVOX CPS and any other serial software.\n"
            "2. Keep the radio powered on and the cable connected until the "
            "write finishes.\n"
            "3. Read the radio again afterwards to confirm the channels."
        )
        return prompts

    def get_features(self):
        rf = super().get_features()
        rf.valid_bands = list(TRIVOX_BANDS)
        return rf
