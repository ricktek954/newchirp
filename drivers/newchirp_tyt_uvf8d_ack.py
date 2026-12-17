# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Say what a TYT TH-UVF8D sent when its handshake is not acknowledged.

Stock CHIRP ``th_uvf8d.uvf8d_identify`` (pinned f28d9202, unchanged on
kk7ds/chirp master 2026-12-17) sends 02 "PROGRAM", expects "PG", sends 02,
reads a 32-byte identity, sends "A" and expects "A". Anything else stops
with a bare "Ack failed". A 2026-12-16 report (NewChirp 1.0.94, mailbox UID
1519) got "PG" and 32 identity bytes, then one byte that was not "A", and
neither the message nor the trace showed that byte or the identity.

The exchange is unchanged. On failure the message now names the byte (or
says nothing came back) and the start of the identity, which a TH-UVF8D
begins with "TYT-F10", so the next report can tell a different model or
firmware from a noisy cable.
"""

from chirp import errors
from chirp.drivers import th_uvf8d


EXPECTED_IDENT_PREFIX = b"TYT-F10"

_current = th_uvf8d.uvf8d_identify
_original_identify = getattr(_current, "newchirp_original", _current)


def _describe_ident(ident):
    printable = bytes(ident[:8]).split(b"\x00", 1)[0]
    if len(printable) >= 4 and all(32 <= b < 127 for b in printable):
        return '"%s"' % printable.decode("ascii")
    return " ".join("%02x" % b for b in bytes(ident[:8])) or "nothing"


def uvf8d_identify(radio):
    """Stock handshake with a precise error when the final ACK is wrong."""
    try:
        radio.pipe.write(b"\x02PROGRAM")
        ack = radio.pipe.read(2)
    except Exception as exc:
        raise errors.RadioError("Unable to communicate with the radio") \
            from exc
    if ack != b"PG":
        raise errors.RadioError("Unable to communicate with the radio")

    radio.pipe.write(b"\x02")
    ident = radio.pipe.read(32)
    radio.pipe.write(b"A")
    reply = radio.pipe.read(1)
    if reply != b"A":
        got = ("byte %02x" % reply[0]) if reply else "no reply"
        note = ""
        if not bytes(ident).startswith(EXPECTED_IDENT_PREFIX):
            note = (" The radio did not identify as a TH-UVF8D; check the "
                    "selected model.")
        raise errors.RadioError(
            "Ack failed: the radio answered the programming request and "
            "sent its %i-byte identity (starting %s), then %s instead of "
            "the acknowledgement 41 (\"A\").%s"
            % (len(ident), _describe_ident(ident), got, note))
    return ident


uvf8d_identify.newchirp_original = _original_identify
th_uvf8d.uvf8d_identify = uvf8d_identify
