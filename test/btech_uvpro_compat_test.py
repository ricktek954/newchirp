"""Offline tests for the BTECH UV-PRO Bluetooth link override."""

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


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_btech_uvpro",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _frame(cmd, body):
    return (bytes([0xFF, 0x01, 0x00, len(body)]) +
            struct.pack(">HH", 2, 0x8000 | cmd) + bytes(body))


# Status 0, vendor 1, product 2, hw 3, soft_ver 147, 30 channels.
DEV_INFO_REPLY = _frame(4, bytes([0, 1, 0, 2, 3, 0, 147, 0x04, 0x01, 30]))


class FakeLink:
    """Plays one scripted reply per request, like an SPP port."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.buffer = bytearray()
        self.written = []
        self.timeout = None

    def write(self, data):
        self.written.append(bytes(data))
        if self.replies:
            self.buffer += self.replies.pop(0)

    def read(self, count):
        data = bytes(self.buffer[:count])
        del self.buffer[:count]
        return data

    def reset_input_buffer(self):
        self.buffer.clear()

    def log(self, _message):
        pass


class BTECHUVPROCompatTest(unittest.TestCase):
    """2026-12-06 report (mailbox UID 1281): firmware 0.9.6 answered the
    first GET_DEV_INFO with "fe 00 00 00" and CHIRP's driver stopped with
    "Unexpected data from radio (cmd 4): fe 00"."""

    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.bridge.load_chirp(str(SOURCE), str(VENDOR), str(ROOT / "drivers"))
        from chirp.drivers import btech_uvpro
        from chirp import errors

        cls.driver = btech_uvpro
        cls.errors = errors

    def setUp(self):
        patcher = mock.patch("time.sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def _open(self, replies):
        link = FakeLink(replies)
        radio = self.driver.BTECHUVPRORadio(link)
        return radio, link

    def test_stray_bytes_before_the_reply_are_skipped(self):
        radio, link = self._open([b"\xfe\x00\x00\x00" + DEV_INFO_REPLY])

        self.assertEqual(radio.dev_info["soft_ver"], 147)
        self.assertEqual(radio.dev_info["channel_count"], 30)
        self.assertEqual(link.written[0], bytes.fromhex("ff01000100020004 03"
                                                        .replace(" ", "")))

    def test_a_lone_ff_in_the_noise_does_not_break_framing(self):
        radio, _ = self._open([b"\xfe\xff\x00\xff" + DEV_INFO_REPLY])

        self.assertEqual(radio.dev_info["soft_ver"], 147)

    def test_get_dev_info_is_resent_when_only_noise_arrives(self):
        radio, link = self._open([b"\xfe\x00\x00\x00", DEV_INFO_REPLY])

        self.assertEqual(radio.dev_info["soft_ver"], 147)
        dev_info_requests = [w for w in link.written if w[6:8] == b"\x00\x04"]
        self.assertEqual(len(dev_info_requests), 2)

    def test_waits_before_the_first_command(self):
        self._open([DEV_INFO_REPLY])

        self.sleep.assert_any_call(0.2)

    def test_gives_up_after_three_silent_attempts(self):
        with self.assertRaises(self.errors.RadioError) as caught:
            self._open([b"\xfe\x00\x00\x00"] * 3)

        self.assertIn("fe 00 00 00", str(caught.exception))
        self.assertIn("no reply", str(caught.exception))

    def test_an_error_status_is_not_retried(self):
        link_reply = _frame(4, bytes([1]))
        with self.assertRaises(self.errors.RadioError) as caught:
            self._open([link_reply, DEV_INFO_REPLY])

        self.assertIn("GET_DEV_INFO failed", str(caught.exception))

    def test_endless_noise_is_reported(self):
        with self.assertRaises(self.errors.RadioError) as caught:
            self._open([b"\xfe\x00" * 400] * 3)

        self.assertIn("Unexpected data from radio (cmd 4)",
                      str(caught.exception))


if __name__ == "__main__":
    unittest.main()
