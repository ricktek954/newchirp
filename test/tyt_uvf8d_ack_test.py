"""TH-UVF8D "Ack failed" names what the radio sent (mailbox UID 1519)."""

import importlib.util
from pathlib import Path
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"

IDENT = (b"TYT-F10\x00\x03\x00\x02\xff\xff\xff\xff\x01\x00\x00\x60\x13"
         b"\x00\x00\x40\x17\x00\x00\x00\x40\x00\x00\x00\x52")


class FakePipe:
    def __init__(self, replies):
        self.replies = list(replies)
        self.written = []

    def write(self, data):
        self.written.append(bytes(data))

    def read(self, size):
        return self.replies.pop(0) if self.replies else b""


class FakeRadio:
    def __init__(self, replies):
        self.pipe = FakePipe(replies)


class TytUvf8dAckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_chirp_bridge_uvf8d", ROOT / "scripts/chirp_bridge.py")
        bridge = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = bridge
        spec.loader.exec_module(bridge)
        bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        from chirp import errors
        from chirp.drivers import th_uvf8d
        cls.errors = errors
        cls.driver = th_uvf8d

    def test_good_handshake_is_unchanged(self):
        radio = FakeRadio([b"PG", IDENT, b"A"])
        self.assertEqual(self.driver.uvf8d_identify(radio), IDENT)
        self.assertEqual(radio.pipe.written, [b"\x02PROGRAM", b"\x02", b"A"])

    def test_wrong_ack_names_the_byte_and_identity(self):
        radio = FakeRadio([b"PG", IDENT, b"\x06"])
        with self.assertRaises(self.errors.RadioError) as ctx:
            self.driver.uvf8d_identify(radio)
        message = str(ctx.exception)
        self.assertIn("Ack failed", message)
        self.assertIn("byte 06", message)
        self.assertIn('"TYT-F10"', message)
        self.assertNotIn("check the selected model", message)

    def test_missing_ack_and_other_identity(self):
        radio = FakeRadio([b"PG", b"\x30\x00" + IDENT[2:], b""])
        with self.assertRaises(self.errors.RadioError) as ctx:
            self.driver.uvf8d_identify(radio)
        message = str(ctx.exception)
        self.assertIn("no reply", message)
        self.assertIn("30 00", message)
        self.assertIn("check the selected model", message)

    def test_no_pg_is_still_unable_to_communicate(self):
        radio = FakeRadio([b"\x30\x00"])
        with self.assertRaises(self.errors.RadioError) as ctx:
            self.driver.uvf8d_identify(radio)
        self.assertEqual(str(ctx.exception),
                         "Unable to communicate with the radio")


if __name__ == "__main__":
    unittest.main()
