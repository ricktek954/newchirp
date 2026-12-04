# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Skip a programming cable's echo in the UV-K5 protocol.

Some cables send every command straight back (a plug not fully seated in a
K-type jack often does). A UV-K5 command and a UV-K5 reply share the same
framing (AB CD len 00, XOR body, CRC, DC BA), so stock CHIRP
``uvk5._receive_reply`` decodes the echo as the radio's answer: the hello
"succeeds" with firmware "j9Wd" and the read then takes each echoed read
command as data, ending in "Memory download incomplete" (Retevis RA79,
mailbox UID 1204: both hellos and the first read came back as 16- and
20-byte echoes, the radio never answered).

The last command sent is remembered per port. A reply that starts with
exactly that packet is dropped and the real reply read after it; if the
radio sends nothing more, the read fails as "no response", which the bridge
explains as an echo-only cable.
"""

import struct
import weakref

from chirp.drivers import uvk5

_stock_send_command = uvk5._send_command
_stock_receive_reply = uvk5._receive_reply
_last_sent = weakref.WeakKeyDictionary()


def _packet(data):
    crc = uvk5.checksum.crc16_xmodem(data)
    return (struct.pack(">HBB", 0xABCD, len(data), 0)
            + uvk5.xorarr(data + struct.pack("<H", crc))
            + struct.pack(">H", 0xDCBA))


class _Prefixed:
    """A port whose next reads return ``prefix`` before the port's bytes."""

    def __init__(self, port, prefix):
        self._port = port
        self._prefix = bytes(prefix)

    def read(self, size=1):
        head, self._prefix = self._prefix[:size], self._prefix[size:]
        if len(head) < size:
            head += self._port.read(size - len(head))
        return head

    def __getattr__(self, name):
        return getattr(self._port, name)


def _send_command(serport, data):
    try:
        _last_sent[serport] = _packet(bytes(data))
    except TypeError:
        pass
    return _stock_send_command(serport, data)


def _receive_reply(serport):
    try:
        sent = _last_sent.pop(serport, None)
    except TypeError:
        sent = None
    if not sent:
        return _stock_receive_reply(serport)
    header = serport.read(4)
    if bytes(header) != sent[:4]:
        return _stock_receive_reply(_Prefixed(serport, header))
    rest = serport.read(len(sent) - 4)
    if bytes(header) + bytes(rest) != sent:
        return _stock_receive_reply(_Prefixed(serport, header + rest))
    # The cable echoed the command; the radio's reply, if any, follows.
    return _stock_receive_reply(serport)


uvk5._send_command = _send_command
uvk5._receive_reply = _receive_reply
