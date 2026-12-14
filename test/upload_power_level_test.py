"""CSV power text maps to the radio's own levels (mailbox UID 1471).

A KG-935G Plus CSV gave power in watts. Only exact level labels used to
match, so new channels took the driver's default Low and existing ones kept
their old power, and nothing told the user.
"""

import importlib.util
from pathlib import Path
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = Path(chirp_source())
VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_power_level", ROOT / "scripts/chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class UploadPowerLevelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(SOURCE), str(VENDOR), str(ROOT / "drivers"))

    def _radio(self):
        radio = self.directory.get_radio("Wouxun_KG-935G_Plus")(None)
        radio.load_mmap(
            str(SOURCE / "tests/images/Wouxun_KG-935G_Plus.img"))
        return radio

    @staticmethod
    def _item(location, power):
        return dict(
            location=location, name="RPT%i" % location,
            frequency=146.52, offset=0, duplex="", tone="", txTone=88.5,
            rxTone=88.5, dtcs=23, dtcsPolarity="NN", rxDtcs=23,
            crossMode="Tone->Tone", mode="FM", step=5.0, skip="",
            comment="", power=power, extras=[],
        )

    def _empty_slots(self, radio, count):
        lo, hi = radio.get_features().memory_bounds
        slots = [n for n in range(max(lo, 1), hi + 1)
                 if radio.get_memory(n).empty]
        self.assertGreaterEqual(len(slots), count)
        return slots[:count]

    def test_matcher_accepts_labels_words_and_watts(self):
        levels = self._radio().get_features().valid_power_levels
        match = self.bridge.match_power_level
        self.assertEqual([str(x) for x in levels], ["L", "M", "H"])
        for text, want in (
            ("H", "H"), ("h", "H"), ("High", "H"), ("low", "L"),
            ("Med", "M"), ("5.5", "H"), ("5", "H"), ("5.0W", "H"),
            ("4.5 W", "M"), ("0.5W", "L"), ("1", "L"), ("50W", "H"),
        ):
            self.assertEqual(str(match(levels, text)), want, text)
        for text in ("", "Turbo", "-", "5 dBm"):
            self.assertIsNone(match(levels, text), text)

    def test_csv_in_watts_sets_each_channels_power(self):
        radio = self._radio()
        slots = self._empty_slots(radio, 5)
        powers = ["5.5", "5.5", "0.5", "5.5", "4.5"]
        items = [self._item(n, p) for n, p in zip(slots, powers)]

        skipped, adjusted, written = self.bridge.prepare_upload_channels(
            radio, items)

        self.assertEqual((skipped, written), ([], 5))
        self.assertEqual(
            [str(radio.get_memory(n).power) for n in slots],
            ["H", "H", "L", "H", "M"],
        )
        self.assertFalse(
            [a for a in adjusted if "power" in (a.get("fields") or [])])

    def test_unknown_power_is_reported_not_silent(self):
        radio = self._radio()
        slot = self._empty_slots(radio, 1)[0]

        skipped, adjusted, written = self.bridge.prepare_upload_channels(
            radio, [self._item(slot, "Turbo")])

        self.assertEqual((skipped, written), ([], 1))
        self.assertEqual(len(adjusted), 1)
        self.assertIn("power", adjusted[0]["fields"])
        self.assertIn("'Turbo' is not one of this radio's levels",
                      adjusted[0]["reason"])
        self.assertIn("L, M, H", adjusted[0]["reason"])


if __name__ == "__main__":
    unittest.main()
