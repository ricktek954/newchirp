"""Offline checks for the FT2D/FT3D/FT5D squelch-type override."""

import importlib.util
from pathlib import Path
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
IMAGES = SOURCE / "tests/images"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_ft5d", ROOT / "scripts/chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class FT5DSquelchTypeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = _load_bridge().load_chirp(
            str(SOURCE), str(VENDOR), str(ROOT / "drivers"))

    def _radio(self, model="FT5D_R"):
        return self.directory.get_radio("Yaesu_%s" % model)(
            str(IMAGES / ("Yaesu_%s.img" % model)))

    def test_unknown_type_reads_and_is_kept(self):
        """Mailbox UID 1927: channel 1 held type 8."""
        for model in ("FT2D_R", "FT3D_R", "FT5D_R"):
            radio = self._radio(model)
            stored = radio._memobj.memory[0]
            for raw in range(4, 16):
                stored.tone_mode = raw
                mem = radio.get_memory(1)
                self.assertFalse(mem.empty)
                self.assertEqual(mem.tmode, "", (model, raw))
                mem.name = "EDIT"
                radio.set_memory(mem)
                self.assertEqual(int(stored.tone_mode), raw, (model, raw))
            mem.tmode = "TSQL"
            radio.set_memory(mem)
            self.assertEqual(int(stored.tone_mode), 2)

    def test_known_types_and_features(self):
        radio = self._radio()
        self.assertEqual(radio.get_features().valid_tmodes,
                         ["", "Tone", "TSQL", "DTCS"])
        for raw, tmode in enumerate(("", "Tone", "TSQL", "DTCS")):
            radio._memobj.memory[0].tone_mode = raw
            mem = radio.get_memory(1)
            self.assertEqual(mem.tmode, tmode)
            radio.set_memory(mem)
            self.assertEqual(int(radio._memobj.memory[0].tone_mode), raw)

    def test_a_new_channel_does_not_inherit_a_deleted_one(self):
        radio = self._radio()
        mem = radio.get_memory(1)
        radio._memobj.memory[0].tone_mode = 8
        radio._memobj.flag[0].used = 0
        mem.tmode = ""
        radio.set_memory(mem)
        self.assertEqual(int(radio._memobj.memory[0].tone_mode), 0)


if __name__ == "__main__":
    unittest.main()
