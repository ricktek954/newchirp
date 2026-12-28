# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Match the UV-17-family CPS handshake retry policy.

The official T6UV CPS retries ``PROGRAMBFNORMALU`` once per second, up to
five times, when the radio returns a stray byte instead of the required 0x06.
Upstream CHIRP aborts immediately after the first unexpected byte. Keep the
protocol unchanged while matching the OEM recovery behavior for models that
have shown the same startup mismatch.
"""

import time

from chirp import errors
from chirp.drivers import baofeng_common as bfc
from chirp.drivers import baofeng_uv17Pro


HANDSHAKE_RETRIES = 5
RETRY_DELAY = 1.0
UNEXPECTED_RESPONSE = "Unexpected response from radio"
# UV-32: Baofeng "BF-UVs Pro" CPS v1.4.7 (UV-17/18/19/21/25/28/29/32 Pro,
# 5RH Pro, AR-152) uses the same PROGRAMCOLORPROU handshake: a reply byte
# other than 0x06 is discarded and the code is resent on a 1 s timer, up to
# five times (Communication.HandShake). 2026-11-22 UV-32 report: first
# reply 0x40, and stock CHIRP stopped with "Unexpected response".
#
# UV-5R Mini: CPS v1.0.7 (KDH.Communication.HandShake, STEP_HANDSHAKE_2)
# reads one byte at a time and simply ignores anything that is not 0x06,
# so a stray byte, or the start of an echoed command, is skipped and a later
# ACK is still accepted; the 1 s timer resends the code up to five times.
# Stock CHIRP reads exactly one byte. 2026-11-24 reports INBOX:948/950 (and
# INBOX:885 earlier): PROGRAMCOLORPROU answered 0x50 ("P", the first byte
# of the command itself) and the read stopped as "Unexpected response".
#
# GM-30 Pro / GM-30 Plus: the same PROGRAMCOLORPROU handshake as the UV-32
# (upstream UV17ProGPS). First replies 0x50, the echoed "P" (GM-30 Pro,
# mailbox UID 1833), and 0x25 (GM-30 Plus, UID 1428) stopped the read as
# "Unexpected response". Radioddity's own CPS was not checked for this.
RETRY_MODELS = {
    "UV-5RH", "UV-5RM Plus", "UV-32", "UV-5R Mini", "GM-30 Pro", "GM-30 Plus",
}
# After a non-ACK first byte, keep reading this many more bytes (enough for
# a full echo of the 16-byte code plus the radio's ACK), as the CPS does.
SCAN_LIMIT = 24
ECHO_PREFIX = 4
_ORIGINAL_DO_IDENT = baofeng_uv17Pro._do_ident
_ORIGINAL_GET_MEMORY = baofeng_uv17Pro.BaofengUV5RMPlus.get_memory


V2_ANNOUNCE = 0x41   # "A": how v2 firmware answers (BAOFENG_5RH_PRO_PROTOCOL)
V2_MODELS = {
    "UV-5RM Plus": "Baofeng UV-5RM Plus v2",
    "UV-5RH": "Baofeng UV-5RH Pro or UV-5RH Plus",
}


# Models with exactly one v2 counterpart. A read that hears the v2 reply is
# retried with this driver ID by the bridge, and the app switches to it
# (2026-12-02: a UV-5RM Plus on v2 firmware read fine as v2 straight after
# the stock handshake failed, without a power cycle). The UV-5RH could be
# a UV-5RH Pro or Plus, so it keeps the message only.
V2_DRIVER_IDS = {"UV-5RM Plus": "Baofeng_UV-5RM_Plus_v2"}


class V2FirmwareDetected(errors.RadioError):
    """The radio answered with the v2 firmware reply."""

    def __init__(self, message, switch_model=None):
        super().__init__(message)
        self.newchirp_switch_model = switch_model


def _v2_firmware_error(radio):
    return V2FirmwareDetected(
        "The radio answered the programming request with \"A\" (0x41), "
        "which is how Baofeng's v2 firmware replies. This radio needs the "
        "\"%s\" model. Turn the radio off and on, select that model, and "
        "read again; the radio was not changed." %
        V2_MODELS.get(radio.MODEL, "v2"),
        V2_DRIVER_IDS.get(radio.MODEL))


def _noise_error(radio):
    return errors.RadioError(
        "NewChirp hears only a few stray bytes on the cable, not an answer "
        "from the %s. Check that the radio on this port is a %s (another "
        "model, such as a DM-32UV, ignores this command), that it is "
        "switched on, and that the cable's plug is pushed fully into the "
        "radio. Then turn the radio off and on and read again. The radio "
        "was not changed." % (radio.MODEL, radio.MODEL))


def _echo_error(radio, garbled=False):
    return errors.RadioError(
        "NewChirp is hearing %s instead of an "
        "answer from the %s. That happens when the cable's plug is not all "
        "the way into the radio, or the radio is off. Turn the radio off, "
        "push the plug in firmly until it clicks (the radio's case is "
        "tight, so it takes more force than expected), turn the radio on, "
        "and read again. The radio was not changed." % (
            "a garbled copy of its own programming command" if garbled
            else "its own programming command back", radio.MODEL))


def _looks_like_garbled_echo(data, magic):
    """A burst about as long as the command, mostly 0x00 with stray bits.

    2026-12-16 UV-5RH reports, mailbox UIDs 1528/1535 (CH340 on COM3):
    every PROGRAMBFNORMALU drew the same burst at once, e.g. 20 00 48 00
    00 00 08 08 00 02 00 10 02 00, across reads, writes and six hours. A
    receive line held low that only twitches while NewChirp transmits is
    the cable hearing its own command, not the radio (which never sent
    0x06).
    """
    data = bytes(data or b"")
    if not len(magic) // 2 <= len(data) <= len(magic) + 2:
        return False
    return (data.count(0) * 2 >= len(data)
            and all(bin(byte).count("1") <= 2 for byte in data))


def _looks_like_held_low_echo(data, magic):
    """A command-sized burst, then nothing but 0x00 on the line.

    2026-12-18 UV-5R Mini report, mailbox UID 1563 (FTDI cable, macOS
    1.0.97): each PROGRAMCOLORPROU drew the same 16-byte fragment, e.g.
    25 15 2a 4a 55 54 54 80 28 41 50 09 a8 02 41 55, followed by an
    unbroken run of 00 bytes, and never 0x06. A receive line held low reads
    as 00 (break); the fragment is the cable hearing its own command over
    it. Baofeng's Mini CPS v1.0.7 (unchanged on Baofeng's site) uses the
    same handshake, so this is the connection, not the protocol.
    """
    data = bytes(data or b"")
    size = len(magic)
    head, tail = data[:size], data[size:]
    return (len(tail) >= 4 and not any(tail)
            and sum(1 for byte in head if byte) * 2 >= size)


def _looks_like_line_noise(data, fingerprint):
    """A few stray bytes and no ACK.

    2026-12-17 UV-32 report, mailbox UID 1558 (macOS, right after reading a
    DM-32UV on the same port): each PROGRAMCOLORPROU drew 3 varying bytes
    over 2-3 s (00 ff 02, 00 fe 12, 00 ff 9a) and never 0x06.
    """
    data = bytes(data or b"")
    return 0 < len(data) <= 4 and fingerprint not in data


def _looks_like_text(data):
    """A run of printable ASCII, such as a firmware status line."""
    data = bytes(data or b"")
    if len(data) < 8:
        return False
    printable = sum(32 <= byte < 127 or byte in (10, 13) for byte in data)
    return printable >= len(data) * 0.9


def _status_text_error(radio, text):
    shown = bytes(text).decode("ascii", "replace").strip()[:40]
    if b"#st " in bytes(text) and radio.MODEL == "UV-32":
        # WaveX firmware prints "#st m=... f=... rssi=..." once a second on
        # the cable (wavex-uv32 src/main.c). Mailbox UIDs 1481, 1498, 1507.
        return errors.RadioError(
            "The radio is sending WaveX status text (\"%s\") instead of "
            "answering the UV-32 programming command. It runs WaveX "
            "firmware, not Baofeng's. Choose the \"Baofeng UV-32 (WaveX)\" "
            "model to program it, and leave the radio on its home screen. "
            "The radio was not changed." % shown)
    return errors.RadioError(
        "The device on this port is sending text (\"%s\") instead of "
        "answering the %s programming command. A stock %s does not do that: "
        "the port may belong to another device, or the radio may be running "
        "modified firmware that prints its status on the cable. Check that "
        "this is the programming cable's port, turn the radio off and on, "
        "and read again. The radio was not changed." % (
            shown, radio.MODEL, radio.MODEL))


def _scan_for_ack(radio, first, fingerprint):
    """Discard non-ACK bytes after ``first`` like the CPS handshake."""
    seen = bytearray(first)
    deadline = time.monotonic() + RETRY_DELAY
    while len(seen) < SCAN_LIMIT and time.monotonic() < deadline:
        byte = radio.pipe.read(1)
        if not byte:
            break
        seen += byte
        if byte == fingerprint:
            return bytes(seen)
    return bytes(seen)


# UV-5R Mini, ledger w-20261227-2eb5 (mailbox UIDs 1782, 1787, 1788, macOS):
# after several good writes the code was answered 00 00 0e 06 and F with 13
# of 16 bytes, on every attempt for nine minutes and on both port names. Each
# attempt adds up to the normal 1 + 16 bytes, so the end of one F reply seems
# to arrive with the next command. NewChirp stopped at the short reply, which
# left the same three bytes waiting for the next attempt. CPS v1.0.7
# (Communication.HandShake) keeps the bytes it has, sends the command again
# after 1 s up to five times, and skips anything before an ACK.
def _drain(radio):
    """Discard bytes until the line has been quiet for 50 ms."""
    radio.pipe.timeout = 0.05
    try:
        for _ in range(20):
            if not radio.pipe.read(256):
                break
    finally:
        radio.pipe.timeout = bfc.STIMEOUT


def _slipped_error():
    return errors.RadioError(
        "The UV-5R Mini answers, but parts of its replies arrive late or are "
        "missing, so NewChirp stopped before reading or writing any channel. "
        "Turn the radio off, unplug the cable from the computer and from the "
        "radio, wait a few seconds, then connect both again, turn the radio "
        "on and retry. The radio was not changed.")


def _mini_query(radio, magic, length, slipped):
    """Send a handshake command and collect its reply like the Mini CPS."""
    fingerprint = bytes(radio._fingerprint)
    data = b""
    for attempt in range(1 + HANDSHAKE_RETRIES):
        bfc._rawsend(radio, magic)
        if length == 1:
            data += radio.pipe.read(1)
            if data and not slipped:
                return data  # an ordinary session, as stock CHIRP reads it
            if data and not data.endswith(fingerprint):
                data = _scan_for_ack(radio, data, fingerprint)
            done = data.endswith(fingerprint)
        else:
            data += radio.pipe.read(length - len(data))
            done = len(data) >= length
        if done:
            if attempt or len(data) > length:
                slipped.append(data)
            if slipped:
                _drain(radio)
            return data[-length:]
    if not data:
        raise errors.RadioNoContactLikelyK1()
    raise _slipped_error()


def _check_block_alignment(radio):
    """After a slipped handshake, prove one block arrives whole and alone.

    Reading changes nothing. A write goes ahead only when this passes.
    """
    size = radio.BLOCK_SIZE + 4
    bfc._rawsend(radio, radio._make_read_frame(0, radio.BLOCK_SIZE))
    block = radio.pipe.read(size)
    radio.pipe.timeout = 0.05
    try:
        extra = radio.pipe.read(256)
    finally:
        radio.pipe.timeout = bfc.STIMEOUT
    if len(block) != size or block[:1] != b"R" or extra:
        raise _slipped_error()


def _do_ident(radio):
    if getattr(radio, "MODEL", "") not in RETRY_MODELS:
        return _ORIGINAL_DO_IDENT(radio)

    # Record the radio's replies so a v2-firmware radio can be recognised.
    # 2026-11-19 Linux report: PROGRAMBFNORMALU answered 41, 03, 41, 03 and
    # the user only saw "No response from radio".
    replies = []
    echoed = []
    garbled = []
    noise = []
    texts = []
    slipped = []
    original_sendmagic = baofeng_uv17Pro._sendmagic
    fingerprint = bytes(radio._fingerprint)

    def recording_sendmagic(radio_, magic, response_len):
        if radio_.MODEL == "UV-5R Mini" and magic not in radio_._idents:
            return _mini_query(radio_, magic, response_len, slipped)
        reply = original_sendmagic(radio_, magic, response_len)
        replies.append(bytes(reply or b""))
        if (magic in radio_._idents and reply
                and not reply.startswith(fingerprint)
                and len(fingerprint) == 1):
            seen = _scan_for_ack(radio_, reply, fingerprint)
            if seen.endswith(fingerprint):
                slipped.append(seen)
                return fingerprint
            if len(seen) >= ECHO_PREFIX and seen[:ECHO_PREFIX] == bytes(
                    magic[:ECHO_PREFIX]):
                echoed.append(seen)
            elif (_looks_like_garbled_echo(seen, magic)
                  or _looks_like_held_low_echo(seen, magic)):
                garbled.append(seen)
            elif _looks_like_text(seen):
                # 2026-12-15 UV-32 report, mailbox UID 1481: the port sent
                # "#st m=0 f=00dda248 rssi=" (145.250 MHz status) five times.
                texts.append(seen)
            elif _looks_like_line_noise(seen, fingerprint):
                noise.append(seen)
        return reply

    baofeng_uv17Pro._sendmagic = recording_sendmagic
    last_error = None
    try:
        for attempt in range(HANDSHAKE_RETRIES):
            try:
                result = _ORIGINAL_DO_IDENT(radio)
                if slipped and radio.MODEL == "UV-5R Mini":
                    _check_block_alignment(radio)
                return result
            except errors.RadioNoResponse as exc:
                last_error = exc
                if radio.MODEL not in V2_MODELS or not any(
                        reply[:1] == bytes((V2_ANNOUNCE,))
                        for reply in replies):
                    raise
                break
            except errors.RadioError as exc:
                if str(exc) != UNEXPECTED_RESPONSE:
                    raise
                last_error = exc
                if attempt < HANDSHAKE_RETRIES - 1:
                    time.sleep(RETRY_DELAY)
    finally:
        baofeng_uv17Pro._sendmagic = original_sendmagic
    if radio.MODEL in V2_MODELS and any(
            reply[:1] == bytes((V2_ANNOUNCE,)) for reply in replies):
        raise _v2_firmware_error(radio)
    if echoed:
        raise _echo_error(radio) from last_error
    # An attempt that heard nothing at all does not count against the
    # pattern (mailbox UID 1563: one of five attempts was silent).
    if garbled and len(garbled) == sum(1 for reply in replies if reply):
        raise _echo_error(radio, garbled=True) from last_error
    if texts:
        raise _status_text_error(radio, texts[-1]) from last_error
    answered = sum(1 for reply in replies if reply)
    if len(noise) >= 3 and len(noise) + len(garbled) == answered:
        raise _noise_error(radio) from last_error
    raise last_error


_do_ident.newchirp_uv5rm_plus_retry = True
if not getattr(
    baofeng_uv17Pro._do_ident,
    "newchirp_uv5rm_plus_retry",
    False,
):
    baofeng_uv17Pro._do_ident = _do_ident


def _get_memory(self, number):
    """Expose an unprogrammed PTT-ID byte as a valid Off setting."""
    _mem = self._get_raw_memory(number)
    pttid = int(_mem.pttid)
    if pttid < len(self.PTTID_LIST):
        return _ORIGINAL_GET_MEMORY(self, number)

    # 0xFF is an unprogrammed channel byte, not a selectable PTT-ID mode.
    # Normalize it while decoding so upload can replace it with a valid value.
    _mem.pttid = 0
    return _ORIGINAL_GET_MEMORY(self, number)


_get_memory.newchirp_uv5rm_plus_invalid_pttid = True
if not getattr(
    baofeng_uv17Pro.BaofengUV5RMPlus.get_memory,
    "newchirp_uv5rm_plus_invalid_pttid",
    False,
):
    baofeng_uv17Pro.BaofengUV5RMPlus.get_memory = _get_memory
