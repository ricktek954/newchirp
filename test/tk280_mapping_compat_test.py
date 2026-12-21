"""A TK-x80 channel table that is not valid must stop a write clearly.

TK-880 report (mailbox UID 1607, Windows 1.0.99): the image's table at
0x0300 held other data, two entries shared memory slot 68, and every write
stopped with "Could not prepare channel 1 (GMRS/FRS 1): 68".
"""

import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
TK880_IMAGE = "tests/images/Kenwood_TK-880.img"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_tk280_mapping", ROOT / "scripts/chirp_bridge.py"
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _item(location, name, frequency):
    return {
        "location": location, "name": name, "frequency": frequency,
        "offset": "0", "duplex": "", "tone": "", "txTone": 88.5,
        "rxTone": 88.5, "dtcs": 23, "dtcsPolarity": "NN", "rxDtcs": 23,
        "crossMode": "Tone->Tone", "mode": "NFM", "step": 5.0, "skip": "",
        "comment": "", "power": "Low",
    }


class TK280MappingCompatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(chirp_source()), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        from chirp import errors
        cls.errors = errors
        cls.compat = sys.modules["newchirp.drivers.newchirp_tk280_mapping_compat"]

    def _radio(self, image):
        with tempfile.NamedTemporaryFile(suffix=".img", delete=False) as out:
            out.write(image)
        self.addCleanup(Path(out.name).unlink)
        radio = self.bridge.radio_from_image(
            self.directory, "Kenwood_TK-880", out.name)
        owner, _zones, _selected = self.bridge.channel_context(radio)
        return radio, owner

    def _clean_image(self):
        return (chirp_source() / TK880_IMAGE).read_bytes()

    def test_valid_table_still_writes(self):
        radio, owner = self._radio(self._clean_image())
        self.assertIsNone(self.compat.mapping_table_problem(radio._memobj))
        skipped, _adjusted, written = self.bridge.prepare_upload_channels(
            owner, [_item(1, "GMRS 1", "462.562500")])
        self.assertEqual(skipped, [])
        self.assertEqual(written, 1)
        self.assertEqual(owner.get_memory(1).freq, 462562500)

    def test_shared_memory_slot_stops_with_clear_message(self):
        image = bytearray(self._clean_image())
        # Entry 1 takes entry 0's memory slot, as in the reported image.
        image[0x0304 + 3] = image[0x0300 + 3]
        radio, owner = self._radio(bytes(image))
        problem = self.compat.mapping_table_problem(radio._memobj)
        self.assertEqual(problem, "entries 0 and 1 share memory slot 0")
        with self.assertRaises(RuntimeError) as caught:
            self.bridge.prepare_upload_channels(
                owner, [_item(3, "GMRS 3", "462.612500")])
        message = str(caught.exception)
        self.assertIn("channel table does not match", message)
        self.assertIn("Nothing was written to the radio", message)
        self.assertIsInstance(caught.exception.__cause__,
                              self.errors.RadioError)

    def test_channel_number_zero_is_reported(self):
        image = bytearray(self._clean_image())
        image[0x0300 + 1] = 0
        radio, _owner = self._radio(bytes(image))
        self.assertEqual(self.compat.mapping_table_problem(radio._memobj),
                         "entry 0 has channel number 0")


if __name__ == "__main__":
    unittest.main()
