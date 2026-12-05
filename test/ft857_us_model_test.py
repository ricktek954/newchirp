"""FT-857/897 (US) read of a non-US radio names the right model."""

import importlib.util
from pathlib import Path
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_ft857_us", ROOT / "scripts/chirp_bridge.py"
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class _CloneRadioSerial:
    """Sends a Yaesu clone image block by block, one block per ACK."""

    def __init__(self, block_lengths):
        self.blocks = []
        number = 0
        for length in block_lengths:
            for _ in range(40 if number == 8 else 1):
                payload = bytes(length)
                checksum = sum(payload) & 0xFF
                self.blocks.append(bytes([number & 0xFF]) + payload
                                   + bytes([checksum]))
                number += 1
        self.timeout = 2

    def read(self, size=1):
        if not self.blocks:
            return b""
        return self.blocks.pop(0)

    def write(self, data):
        return len(data)


class FT857USModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = _load_bridge().load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers")
        )

    def test_non_us_radio_read_as_us_names_the_non_us_model(self):
        from chirp import errors
        from chirp.drivers import ft817

        us = self.directory.get_radio("Yaesu_FT-857_897_US")
        non_us = self.directory.get_radio("Yaesu_FT-857_897")
        radio = us(None)
        radio.pipe = _CloneRadioSerial(non_us._block_lengths)
        radio.status_fn = lambda _status: None

        sleep = ft817.time.sleep
        ft817.time.sleep = lambda _seconds: None
        try:
            with self.assertRaises(errors.RadioError) as caught:
                radio._clone_in()
        finally:
            ft817.time.sleep = sleep
        message = str(caught.exception)
        self.assertIn("non-US", message)
        self.assertIn("Yaesu FT-857/897 model", message)

    def test_matching_non_us_read_still_completes(self):
        from chirp.drivers import ft817

        non_us = self.directory.get_radio("Yaesu_FT-857_897")
        radio = non_us(None)
        radio.pipe = _CloneRadioSerial(non_us._block_lengths)
        radio.status_fn = lambda _status: None
        sleep = ft817.time.sleep
        ft817.time.sleep = lambda _seconds: None
        try:
            image = radio._clone_in()
        finally:
            ft817.time.sleep = sleep
        self.assertEqual(len(image), non_us._memsize)


if __name__ == "__main__":
    unittest.main()
