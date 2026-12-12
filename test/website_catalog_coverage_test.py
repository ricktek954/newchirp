"""Every radio a NewChirp driver registers must be on the website's list."""

import importlib.util
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parent.parent


def _load_checker():
    spec = importlib.util.spec_from_file_location(
        "newchirp_check_website_catalog",
        ROOT / "scripts/check_website_catalog.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


checker = _load_checker()


class MatchingTest(unittest.TestCase):
    def test_variant_and_suffix_forms_match(self):
        catalog = {"bajeton": {"BJ-9000 nicFW950"}, "yaesu": {"FTM-7250D *"},
                   "retevis": {"RA89R"}}
        radios = [
            {"id": "a", "vendor": "Bajeton", "model": "BJ-9000",
             "variant": "nicFW950"},
            {"id": "b", "vendor": "Yaesu", "model": "FTM-7250D",
             "variant": "R"},
            {"id": "c", "vendor": "Retevis", "model": "RA89R", "variant": ""},
            {"id": "d", "vendor": "Retevis", "model": "RA99", "variant": ""},
            {"id": "Binqi_BQ-889_Analog_Probe", "vendor": "Binqi",
             "model": "BQ-889 Analog Probe", "variant": ""},
        ]
        self.assertEqual(
            [radio["id"] for radio in checker.missing_radios(radios, catalog)],
            ["d"])


@unittest.skipUnless(
    (checker.DEFAULT_WEB / "lib/supported-radios.ts").is_file(),
    "website checkout not present on this machine")
class WebsiteCoverageTest(unittest.TestCase):
    def test_every_newchirp_radio_is_listed(self):
        radios = checker.newchirp_radios()
        self.assertGreater(len(radios), 50)
        missing = checker.missing_radios(
            radios, checker.website_catalog(checker.DEFAULT_WEB))
        self.assertEqual(
            missing, [],
            "Add these to scripts/sync-chirp-radios.mjs in the website and "
            "run npm run sync:radios")


if __name__ == "__main__":
    unittest.main()
