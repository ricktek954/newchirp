"""Backups saved by the Web Programmer under its catalog labels still open."""

import base64
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

from chirp_test_source import chirp_source

ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
spec = importlib.util.spec_from_file_location(
    "newchirp_chirp_bridge_web_backup", ROOT / "scripts/chirp_bridge.py")
bridge = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = bridge
spec.loader.exec_module(bridge)


class WebBackupLabelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = bridge.load_chirp(
            str(SOURCE),
            str(ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"),
            str(ROOT / "drivers"),
        )

    def _open(self, data, vendor, model, rclass="DynamicRadioAlias"):
        from chirp import chirp_common

        clean, _metadata = chirp_common.CloneModeRadio._strip_metadata(data)
        label = base64.b64encode(json.dumps({
            "mem_extra": {}, "rclass": rclass, "vendor": vendor,
            "model": model, "variant": "", "chirp_version": "py3dev",
        }).encode())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "backup.img"
            path.write_bytes(
                clean + chirp_common.CloneModeRadio.MAGIC + label)
            return self.directory.get_radio_by_image(str(path))

    def _image(self, name):
        return (SOURCE / "tests/images" / name).read_bytes()

    def test_gt3_backup_opens_as_the_uv5r(self):
        # Mailbox UID 1754.
        data = self._image("Baofeng_UV-5R.img")
        radio = self._open(
            data, "Baofeng/Pofung", "GT-3, GT-3 MK II (use UV-5R)")
        self.assertEqual((radio.VENDOR, radio.MODEL), ("Baofeng", "UV-5R"))
        channels, _undecoded = bridge.list_channels(radio)
        self.assertTrue(channels)
        self.assertEqual(
            self.directory.get_driver(radio.__class__), "Baofeng_UV-5R")

    def test_labels_find_their_driver(self):
        cases = {
            ("Baofeng/Pofung", "GT-3TP (use BF-F8HP)"): "Baofeng_BF-F8HP",
            ("Radtel", "RT-590 (use Quansheng UV-K5)"): "Quansheng_UV-K5",
            ("Baofeng/Pofung", "P10UV (use Radioddity GA-510)"):
                "Radioddity_GA-510",
            ("Yaesu", "FT5D"): "Yaesu_FT5D_R",
            ("Baofeng", "UV-32 WaveX"): "Baofeng_UV-32_WaveX",
            ("TYT", "TH-350 (US)"): "TYT_TH-350_US",
            ("Radioddity", "UV-5G Pro"): "Baofeng_UV-5G_Pro",
        }
        for (vendor, model), driver in cases.items():
            with self.subTest(model=model):
                found = bridge.web_backup_class(
                    self.directory, {"vendor": vendor, "model": model},
                    b"", "backup.img")
                self.assertIs(found, self.directory.DRV_TO_RADIO[driver])

    def test_ft2d_versions_are_told_apart_by_the_image(self):
        for ident, driver in (
            (b"AH60M", "Yaesu_FT2D_R"), (b"AH60G", "Yaesu_FT2D_Rv2"),
        ):
            found = bridge.web_backup_class(
                self.directory, {"vendor": "Yaesu", "model": "FT2D"},
                ident.ljust(130507, b"\x00"), "backup.img")
            self.assertIs(found, self.directory.DRV_TO_RADIO[driver])
        self.assertIsNone(bridge.web_backup_class(
            self.directory, {"vendor": "Yaesu", "model": "FT2D"},
            b"", "backup.img"))

    def test_unknown_models_are_still_refused(self):
        from chirp import errors

        data = self._image("Baofeng_UV-5R.img")
        for vendor, model, rclass in (
            ("Baofeng", "UV-9999", "DynamicRadioAlias"),
            ("Baofeng", "X (use UV-9999)", "DynamicRadioAlias"),
            ("Baofeng", "GT-3 (use UV-5R)", "SomeOtherRadio"),
        ):
            with self.subTest(model=model, rclass=rclass):
                with self.assertRaises(errors.ImageMetadataInvalidModel):
                    self._open(data, vendor, model, rclass)


if __name__ == "__main__":
    unittest.main()
