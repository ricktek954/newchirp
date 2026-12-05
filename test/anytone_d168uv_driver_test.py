"""Offline tests for the read-only AnyTone AT-D168UV driver."""

import importlib.util
from pathlib import Path
import sys
import unittest

from chirp_test_source import chirp_source

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anytone_d578uviii_driver_test as d578  # noqa: E402
from anytone_d878uvii_driver_test import CHANNEL_129, FakeD878Serial  # noqa: E402,E501


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


class FakeD168Serial(FakeD878Serial):
    """The D878 fake (channels in banks 0 and 1) with a D168UV identity."""

    def __init__(self, model=b"D168UV"):
        super().__init__(model=model)


class AnyToneD168UVTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_chirp_bridge_d168", ROOT / "scripts/chirp_bridge.py")
        bridge = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = bridge
        spec.loader.exec_module(bridge)
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.d168 = cls.directory.get_radio("AnyTone_AT-D168UV")
        cls.d878 = cls.directory.get_radio("AnyTone_AT-D878UVII_Plus")

    def _read(self, radio_class, serial):
        radio = radio_class(serial)
        radio.status_fn = None
        radio.sync_in()
        return radio

    def test_registered_read_only_with_the_manual_power_levels(self):
        self.assertEqual(self.d168.VENDOR, "AnyTone")
        self.assertEqual(self.d168.MODEL, "AT-D168UV")
        self.assertTrue(self.d168.NEWCHIRP_WRITE_DISABLED)
        self.assertEqual(self.d168.BAUD_RATE, 115200)
        features = self.d168(None).get_features()
        self.assertEqual(
            [str(level) for level in features.valid_power_levels],
            ["Low", "Mid", "High", "Super High"],
        )
        self.assertEqual(features.memory_bounds[1], 4000)

    def test_session_and_channel_map_follow_the_d878_layout(self):
        serial = FakeD168Serial()
        radio = self._read(self.d168, serial)
        first = radio.get_memory(1)
        self.assertEqual((first.freq, first.name, first.mode),
                         (438_800_000, "Alabama", "DMR"))
        bank_two = radio.get_memory(129)
        self.assertEqual(radio._channel_address(129), CHANNEL_129)
        self.assertEqual((bank_two.freq, bank_two.name),
                         (145_500_000, "BANK TWO"))
        self.assertEqual(str(bank_two.power), "Super High")
        zones = radio.get_bank_model().get_mappings()
        self.assertEqual(zones[0].get_name(), "Mississippi")
        self.assertEqual(radio._model_name, "D168UV")

    def test_write_is_refused_before_any_radio_io(self):
        serial = FakeD168Serial()
        radio = self._read(self.d168, serial)
        with self.assertRaisesRegex(Exception, "not enabled"):
            radio.sync_out()
        self.assertEqual(serial.writes, [])

    def test_d168_and_d878_refuse_each_other(self):
        with self.assertRaisesRegex(Exception, "D168UV family"):
            self._read(self.d168, FakeD168Serial(model=b"D878UV2"))
        with self.assertRaisesRegex(Exception, "D878UVII family"):
            self._read(self.d878, FakeD168Serial(model=b"D168UV"))

    def test_channel_bank_addresses_match_qdmr(self):
        radio = self.d168(None)
        self.assertEqual(radio._channel_address(1), d578.CHANNEL_BANKS)
        self.assertEqual(radio._channel_address(4000),
                         d578.CHANNEL_BANKS + 31 * 0x40000 + 31 * 0x40)


if __name__ == "__main__":
    unittest.main()
