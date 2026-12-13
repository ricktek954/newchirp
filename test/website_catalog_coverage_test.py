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


def _radio(radio_id, vendor, model, variant="", experimental=True,
           alias=False):
    return {"id": radio_id, "vendor": vendor, "model": model,
            "variant": variant, "experimental": experimental, "alias": alias}


class MatchingTest(unittest.TestCase):
    def test_variant_and_suffix_forms_match(self):
        catalog = {"bajeton": {"BJ-9000 nicFW950": True},
                   "yaesu": {"FTM-7250D *": False},
                   "retevis": {"RA89R": True}}
        radios = [
            _radio("a", "Bajeton", "BJ-9000", "nicFW950"),
            _radio("c", "Retevis", "RA89R"),
            _radio("d", "Retevis", "RA99"),
            _radio("Binqi_BQ-889_Analog_Probe", "Binqi",
                   "BQ-889 Analog Probe"),
        ]
        self.assertEqual(
            [radio["id"] for radio in checker.missing_radios(radios, catalog)],
            ["d"])
        self.assertEqual(
            checker.website_entry(
                _radio("Yaesu_FTM-7250D_R", "Yaesu", "FTM-7250D", "R"),
                catalog),
            ("FTM-7250D *", False))

    def test_variant_radio_is_not_matched_by_plain_model(self):
        # CHIRP's plain GA-510 is a different generation from the V2.
        catalog = {"radioddity": {"GA-510": False}}
        radios = [_radio("v2", "Radioddity", "GA-510", "V2")]
        self.assertEqual(
            [radio["id"] for radio in checker.missing_radios(radios, catalog)],
            ["v2"])

    def test_experimental_suffix_is_parsed(self):
        catalog = checker.website_catalog_from_models({"Icom": [
            "IC-7100 (experimental)", "IC-7000"]})
        self.assertEqual(catalog, {"icom": {"IC-7100": True,
                                            "IC-7000": False}})

    def test_label_must_match_driver_prompt(self):
        catalog = {"icom": {"IC-7100": False, "IC-E90": True,
                            "IC-746PRO": True}}
        radios = [
            _radio("x", "Icom", "IC-7100", experimental=True),
            _radio("y", "Icom", "IC-E90", experimental=False),
            _radio("z", "Icom", "IC-746PRO", experimental=True),
        ]
        self.assertEqual(
            [radio["id"]
             for radio in checker.mislabeled_radios(radios, catalog)],
            ["x", "y"])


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

    def test_experimental_labels_match_drivers(self):
        radios = checker.newchirp_radios()
        mislabeled = checker.mislabeled_radios(
            radios, checker.website_catalog(checker.DEFAULT_WEB))
        self.assertEqual(
            [(radio["id"], radio["website_name"]) for radio in mislabeled],
            [], "Run python3 scripts/check_website_catalog.py for details")


if __name__ == "__main__":
    unittest.main()
