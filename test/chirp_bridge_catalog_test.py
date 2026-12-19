"""Regression tests for packaged CHIRP/NewChirp driver catalog loading."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


class ColocatedDriverCatalogTest(unittest.TestCase):
    def test_packaged_overrides_do_not_duplicate_tdh3_registration(self):
        with tempfile.TemporaryDirectory() as temp:
            packaged_source = Path(temp) / "Resources"
            packaged_source.mkdir()
            shutil.copytree(
                SOURCE / "chirp",
                packaged_source / "chirp",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            packaged_drivers = packaged_source / "chirp" / "drivers"
            for driver in (ROOT / "drivers").glob("*.py"):
                shutil.copy2(driver, packaged_drivers / driver.name)

            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/chirp_bridge.py"),
                    "--source",
                    str(packaged_source),
                    "--vendor",
                    str(VENDOR),
                    "list-models",
                ],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
                timeout=60,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(
                "Replacing existing driver id",
                result.stderr,
            )
            models = json.loads(result.stdout)["models"]
            self.assertIn("TIDRADIO_TD-H3", models)
            self.assertIn("Icom_ID-50", models)
            self.assertIn("Icom_ID-52", models)
            self.assertIn("Baofeng_UV-5R_Mini", models)
            self.assertIn("Baofeng_UV-5G_Mini", models)



class ModelInfoTest(unittest.TestCase):
    def _info(self, model):
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts/chirp_bridge.py"),
                "--source", str(SOURCE),
                "--vendor", str(VENDOR),
                "--newchirp-driver-dir", str(ROOT / "drivers"),
                "model-info", "--model", model,
            ],
            cwd=ROOT, check=False, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_live_radios_are_flagged_for_band_switching(self):
        # The IC-9700 snapshot holds one band; the app must re-read the
        # radio to switch bands (2026-11-19 report).
        self.assertTrue(self._info("Icom_IC-9700")["liveRadio"])
        self.assertFalse(self._info("Baofeng_UV-5R")["liveRadio"])

class LiveSnapshotReadImageTest(unittest.TestCase):
    """A live radio's saved snapshot is CSV text in a .img file. Reopening
    the tab or Discard changes read it back with read-image, which stopped
    with "Unknown file format" (BTECH UV-PRO report, mailbox UID 1376)."""

    SNAPSHOT = (
        "Location,Name,Frequency,Duplex,Offset,Tone,rToneFreq,cToneFreq,"
        "DtcsCode,DtcsPolarity,RxDtcsCode,CrossMode,Mode,TStep,Skip,Power,"
        "Comment,URCALL,RPT1CALL,RPT2CALL,DVCODE\n"
        "0,GMRS 15R,462.550000,+,5.000000,Tone,141.3,88.5,023,NN,023,"
        "Tone->Tone,FM,5.00,,5.0W,,,,,\n"
    )

    def _read(self, image, *extra):
        return subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts/chirp_bridge.py"),
                "--source", str(SOURCE),
                "--vendor", str(VENDOR),
                "--newchirp-driver-dir", str(ROOT / "drivers"),
                "read-image", "--image", str(image), *extra,
            ],
            cwd=ROOT, check=False, capture_output=True, text=True, timeout=60,
        )

    def test_live_snapshot_opens_with_its_model(self):
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / "BTECH_UV-PRO.img"
            image.write_text(self.SNAPSHOT)
            result = self._read(image, "--model", "BTECH_UV-PRO")
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            self.assertEqual(data["model"], "BTECH_UV-PRO")
            self.assertEqual(
                [(c["location"], c["name"]) for c in data["channels"]],
                # A snapshot saved while the UV-PRO was numbered 0-29
                # opens in the same radio slot, now numbered 1-30 like the
                # BTECH app (ledger w-20261217-9a3f).
                [(1, "GMRS 15R")],
            )
            # The live radio's own limits, not the generic CSV ones.
            self.assertEqual(data["features"]["memoryStart"], 1)
            self.assertEqual(data["features"]["memoryEnd"], 30)
            self.assertEqual(data["features"]["nameLength"], 10)

    def test_ft991_snapshot_reopens_without_a_port(self):
        """The FT-991 driver talks to the radio when it is created, so its
        tab stopped reopening with "'NoneType' object has no attribute
        'timeout'" (mailbox UID 1395)."""
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / "Yaesu_FT-991.img"
            image.write_text(self.SNAPSHOT.replace(
                "\n0,", "\n2,", 1))
            result = self._read(image, "--model", "Yaesu_FT-991")
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            self.assertEqual(data["model"], "Yaesu_FT-991")
            self.assertEqual(
                [(c["location"], c["name"]) for c in data["channels"]],
                [(2, "GMRS 15R")],
            )
            self.assertEqual(data["features"]["memoryStart"], 1)

    def test_ftx1_snapshot_reopens_without_a_port(self):
        """The FTX-1 refuses to be created without a port, so its tab did
        not reopen and a write that skipped a channel ended with "Unknown
        file format" after the radio was written (mailbox UID 1529)."""
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / "Yaesu_FTX-1.img"
            image.write_text(self.SNAPSHOT.replace("\n0,", "\n148,", 1))
            result = self._read(image, "--model", "Yaesu_FTX-1")
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            self.assertEqual(data["model"], "Yaesu_FTX-1")
            self.assertEqual(
                [(c["location"], c["name"]) for c in data["channels"]],
                [(148, "GMRS 15R")],
            )
            self.assertEqual(data["features"]["memoryEnd"], 999)
            self.assertEqual(data["features"]["nameLength"], 12)

    def test_model_is_only_a_fallback_for_live_radios(self):
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / "snapshot.img"
            image.write_text(self.SNAPSHOT)
            for extra in ((), ("--model", "Baofeng_UV-5R")):
                result = self._read(image, *extra)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Unknown file format", result.stderr)


if __name__ == "__main__":
    unittest.main()
