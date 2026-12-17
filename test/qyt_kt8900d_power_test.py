"""Newer QYT KT-8900D radios store Low power as 2 (mailbox UID 1524)."""

import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
IMAGE = Path(SOURCE) / "tests/images/QYT_KT8900D.img"


class QytKt8900dPowerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_chirp_bridge_kt8900d", ROOT / "scripts/chirp_bridge.py")
        bridge = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = bridge
        spec.loader.exec_module(bridge)
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _radio(self, powers=None):
        """Stock image with the given raw power values on used channels."""
        radio = self.directory.get_radio_by_image(str(IMAGE))
        self.assertEqual(radio.MODEL, "KT8900D")
        used = self._used(radio)
        for number, raw in zip(used, powers or []):
            radio._memobj.memory[number].power = raw
        path = Path(self.tmp.name) / ("kt%i.img" % len(list(
            Path(self.tmp.name).iterdir())))
        radio.save_mmap(str(path))
        reloaded = self.directory.get_radio_by_image(str(path))
        return reloaded, used

    @staticmethod
    def _used(radio):
        memory = radio._memobj.memory
        used = [number for number in range(0, radio._upper + 1)
                if memory[number].get_raw()[:1] != b"\xFF"]
        return used

    def _names(self, radio):
        return [str(level) for level in
                radio.get_features().valid_power_levels]

    def test_two_level_image_keeps_stock_levels(self):
        radio, used = self._radio([0, 1])
        self.assertGreaterEqual(len(used), 2)
        self.assertEqual(self._names(radio), ["High", "Low"])
        self.assertEqual(str(radio.get_memory(used[0]).power), "High")
        self.assertEqual(str(radio.get_memory(used[1]).power), "Low")
        mem = radio.get_memory(used[0])
        mem.power = radio.get_features().valid_power_levels[1]
        radio.set_memory(mem)
        self.assertEqual(int(radio._memobj.memory[used[0]].power), 1)

    def test_power_two_reads_as_low_on_a_three_level_radio(self):
        # UID 1524: channels 2 and 4-7 had byte 15 = 0x02; stock CHIRP
        # failed each with "list index out of range".
        radio, used = self._radio([0, 1, 2])
        self.assertEqual(self._names(radio), ["High", "Mid", "Low"])
        shown = [str(radio.get_memory(n).power) for n in used[:3]]
        self.assertEqual(shown, ["High", "Mid", "Low"])

        levels = radio.get_features().valid_power_levels
        for index, number in enumerate(used[:3]):
            mem = radio.get_memory(number)
            mem.name = "EDIT%i" % index        # power untouched
            radio.set_memory(mem)
            self.assertEqual(int(radio._memobj.memory[number].power), index)
        mem = radio.get_memory(used[0])
        mem.power = levels[2]
        radio.set_memory(mem)
        self.assertEqual(int(radio._memobj.memory[used[0]].power), 2)
        self.assertEqual(str(radio.get_memory(used[0]).power), "Low")

    def test_unknown_power_three_reads_and_is_kept(self):
        radio, used = self._radio([3])
        mem = radio.get_memory(used[0])
        self.assertEqual(str(mem.power), "High")
        mem.name = "EDITED"
        radio.set_memory(mem)
        self.assertEqual(int(radio._memobj.memory[used[0]].power), 3)
        mem = radio.get_memory(used[0])
        mem.power = radio.get_features().valid_power_levels[-1]
        radio.set_memory(mem)
        self.assertEqual(int(radio._memobj.memory[used[0]].power), 1)

    def test_another_btech_radio_cannot_swap_the_levels(self):
        radio, used = self._radio([2])
        radio.get_features()
        other = self.directory.get_radio_by_image(
            str(Path(SOURCE) / "tests/images/QYT_KT7900D.img"))
        other.get_features()               # stock sets btech.POWER_LEVELS
        self.assertEqual(str(radio.get_memory(used[0]).power), "Low")


if __name__ == "__main__":
    unittest.main()
