"""Offline checks for the Baofeng UV-25 Plus profile (mailbox UID 1564).

Expected values come from Baofeng's UV-25 Plus CPS
(Baofeng_UV_25_Plus_CPS_20250227.zip, BF-UVs CPS.exe), not from CHIRP.
"""

import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
UV28_IMAGE = SOURCE / "tests/images/Baofeng_UV-28Plus.img"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_uv25plus",
        ROOT / "scripts/chirp_bridge.py",
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class BaofengUV25PlusTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio("Baofeng_UV-25Plus")
        cls.uv25_class = cls.directory.get_radio("Baofeng_UV-25")

    def _radio(self, model="Baofeng_UV-25Plus"):
        return self.bridge.radio_from_image(
            self.directory, model, str(UV28_IMAGE))

    def test_registered_separately_from_chirp_uv25(self):
        self.assertIsNot(self.radio_class, self.uv25_class)
        self.assertEqual(self.radio_class.__module__,
                         "newchirp.drivers.newchirp_baofeng_uv25plus")
        self.assertIn("not yet been confirmed",
                      self.radio_class.get_prompts().experimental)

    def test_handshake_matches_the_cps(self):
        # CPS: PROGRAMCOLORPROU, then F (16 bytes), M (model), SEND (25).
        self.assertEqual(self.radio_class._idents, [b"PROGRAMCOLORPROU"])
        self.assertEqual([m[:1] for m, _ in self.radio_class._magics],
                         [b"F", b"M", b"S"])
        self.assertEqual(self.radio_class._magics[0][1], 16)
        self.assertEqual(len(self.radio_class._magics[2][0]), 25)
        self.assertEqual(self.radio_class.BAUD_RATE, 115200)
        # The UV-25's magic is what the UV-25 Plus answered with 00.
        self.assertEqual(self.uv25_class._idents, [b"PROGRAMBFNORMALU"])

    def test_memory_ranges_match_the_cps_write_loop(self):
        # CPS writes 0x0000-0x803F, 0x9000, 0xA000-0xA2BF, 0xD000 in
        # 64-byte blocks.
        self.assertEqual(self.radio_class.MEM_STARTS,
                         [0x0000, 0x9000, 0xA000, 0xD000])
        self.assertEqual(self.radio_class.MEM_SIZES,
                         [0x8040, 0x0040, 0x02C0, 0x0040])
        self.assertEqual(self.radio_class.BLOCK_SIZE, 0x40)

    def test_three_power_levels_in_cps_byte_order(self):
        # CPS stores 0 = High, 1 = Low, 2 = Medium.
        radio = self._radio()
        self.assertEqual([str(level) for level in radio.POWER_LEVELS],
                         ["High", "Low", "Medium"])
        for index, level in enumerate(radio.POWER_LEVELS):
            with self.subTest(power=str(level)):
                memory = radio.get_memory(1)
                memory.empty = False
                memory.freq = 146520000
                memory.power = level
                radio.set_memory(memory)
                self.assertEqual(int(radio._memobj.channels[0].lowpower)
                                 if hasattr(radio._memobj, "channels")
                                 else int(radio._memobj.memory[0].lowpower),
                                 index)
                self.assertEqual(str(radio.get_memory(1).power), str(level))

    def test_no_bluetooth_setting(self):
        radio = self._radio()
        names = []

        def walk(group):
            for element in group:
                if hasattr(element, "get_name") and not hasattr(element,
                                                                "value"):
                    try:
                        walk(element)
                        continue
                    except TypeError:
                        pass
                names.append(element.get_name())

        walk(radio.get_settings())
        self.assertNotIn("settings.bluetooth", names)

    def test_channels_decode_like_the_gps_family(self):
        plus = self._radio()
        uv28 = self._radio("Baofeng_UV-28Plus")
        for number in (1, 500, plus.get_features().memory_bounds[1]):
            with self.subTest(channel=number):
                self.assertEqual(
                    self.bridge.memory_json(plus.get_memory(number)),
                    self.bridge.memory_json(uv28.get_memory(number)),
                )

    def test_saved_image_reopens_as_uv25plus(self):
        radio = self._radio()
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / "Baofeng_UV-25Plus.img"
            radio.save(str(image))
            reopened = self.directory.get_radio_by_image(str(image))
        self.assertIsInstance(reopened, self.radio_class)


if __name__ == "__main__":
    unittest.main()
