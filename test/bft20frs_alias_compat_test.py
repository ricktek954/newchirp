"""The Pxton PX-999S is listed and programs as the Baofeng BF-T20FRS."""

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
        "newchirp_chirp_bridge_px999s", ROOT / "scripts/chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class PX999SAliasTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))

    def test_px999s_is_listed_under_pxton(self):
        models = self.bridge.live_models_by_vendor(self.directory)
        self.assertIn("Pxton_PX-999S", models.get("Pxton", []))
        aliases = self.bridge.alias_models(self.directory)
        self.assertEqual(aliases["Pxton_PX-999S"], ("Pxton", "Baofeng_BF-T20FRS"))

    def test_px999s_programs_with_the_bf_t20frs_driver(self):
        cls = self.bridge.get_radio_class(self.directory, "Pxton_PX-999S")
        self.assertEqual(cls.MODEL, "BF-T20FRS")
        self.assertEqual(cls._fingerprint, [b"P3107\xf7\x00\x00"])


if __name__ == "__main__":
    unittest.main()
