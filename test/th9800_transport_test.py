"""Offline tests for the TH-9800 clone transport override.

TYT's programming software (v2.0.8) re-sends the block acknowledgement up
to four times and retries the handshake; CHIRP stopped with "Radio NAKed
block" (2026-12-06 report, mailbox UID 1302).
"""

import importlib.util
from pathlib import Path
import struct
import sys
import unittest
from unittest import mock

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
IDENT = b"TH9800\xff\xffV14x\xff\xff\xff\xff"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_th9800_transport",
        ROOT / "scripts/chirp_bridge.py",
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class FakeTH9800:
    """Answers like a TH-9800; can refuse chosen block ACKs a few times."""

    def __init__(self, refuse=None, silent_handshakes=0, memory=None):
        self.memory = memory or bytes(i & 0xFF for i in range(0x10000))
        self.refuse = dict(refuse or {})  # block address -> refusals left
        self.silent_handshakes = silent_handshakes
        self.rx = bytearray()
        self.written = []
        self.pending = b""
        self.last_block = None
        self.timeout = 0.25

    def write(self, data):
        data = bytes(data)
        self.written.append(data)
        self.pending += data
        if self.pending.endswith(b"\x02PROGRA"):
            self.pending = b""
            if self.silent_handshakes:
                self.silent_handshakes -= 1
            else:
                self.rx += b"A"
        elif self.pending == b"M\x02":
            self.pending = b""
            self.rx += IDENT
        elif self.pending == b"A":
            self.pending = b""
            left = self.refuse.get(self.last_block, 0)
            if left:
                self.refuse[self.last_block] = left - 1
                self.rx += b"\x15"
            else:
                self.rx += b"A"
        elif len(self.pending) == 4 and self.pending[:1] == b"R":
            _, addr, size = struct.unpack(">cHB", self.pending)
            self.pending = b""
            self.last_block = addr
            self.rx += b"W" + struct.pack(">HB", addr, size)
            self.rx += self.memory[addr:addr + size]
        elif self.pending == b"ENDR":
            self.pending = b""
        elif len(self.pending) > 8:
            self.pending = self.pending[-8:]

    def read(self, count):
        data = bytes(self.rx[:count])
        del self.rx[:count]
        return data

    def reset_input_buffer(self):
        self.rx.clear()


class TH9800TransportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(SOURCE), str(VENDOR), str(ROOT / "drivers"))
        from chirp.drivers import th9800
        from chirp import errors

        cls.th9800 = th9800
        cls.errors = errors
        cls.radio_class = cls.directory.get_radio("TYT_TH-9800")

    def setUp(self):
        patcher = mock.patch("time.sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def _download(self, link):
        radio = self.radio_class(None)
        radio.pipe = link
        radio.status_fn = None
        return self.th9800._download(radio)

    def test_override_is_installed(self):
        self.assertTrue(self.th9800._download.__module__.endswith(
            "newchirp_th9800_compat"))

    def test_full_read_matches_the_radio(self):
        link = FakeTH9800()
        image = self._download(link)

        data = image.get_packed()
        self.assertEqual(data[:16], IDENT)
        self.assertEqual(data[16:], link.memory[0x100:0x10000])
        self.assertEqual(link.written[-1], b"ENDR")

    def test_refused_ack_is_sent_again(self):
        link = FakeTH9800(refuse={0x0580: 2})
        image = self._download(link)

        self.assertEqual(image.get_packed()[16:], link.memory[0x100:0x10000])
        self.sleep.assert_any_call(0.01)

    def test_gives_up_after_four_refusals(self):
        link = FakeTH9800(refuse={0x0580: 4})
        with self.assertRaises(self.errors.RadioError) as caught:
            self._download(link)

        self.assertIn("0x0580", str(caught.exception))
        self.assertIn("4 tries", str(caught.exception))

    def test_handshake_bytes_are_paced_and_retried(self):
        link = FakeTH9800(silent_handshakes=2)
        with mock.patch.object(sys.modules[self.th9800._identify.__module__],
                               "HANDSHAKE_WAIT", 0.01):
            self._download(link)

        handshake = link.written[:link.written.index(b"M\x02")]
        self.assertTrue(all(len(w) == 1 for w in handshake))
        self.assertEqual(b"".join(handshake), b"\x02PROGRA" * 3)
        self.sleep.assert_any_call(0.002)

    def test_silent_radio_reports_no_response(self):
        link = FakeTH9800(silent_handshakes=99)
        with mock.patch.object(sys.modules[self.th9800._identify.__module__],
                               "HANDSHAKE_WAIT", 0.01):
            with self.assertRaises(self.errors.RadioNoResponse):
                self._download(link)


if __name__ == "__main__":
    unittest.main()
