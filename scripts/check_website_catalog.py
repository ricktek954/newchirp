#!/usr/bin/env python3
"""Check that every radio a NewChirp driver registers is on the website list.

The website's supported-radio catalog (lib/supported-radios.ts in the
newchirpweb checkout) is generated from the pinned CHIRP catalog plus the
NewChirp overlay in scripts/sync-chirp-radios.mjs. A new driver is easy to
forget there, so this script loads the drivers the app ships, lists every
radio class (and alias) that a NewChirp module registers, and reports any
that the generated catalog does not show. It also checks the label: a radio
whose driver shows an experimental warning must carry the website's
" (experimental)" suffix, and one without the warning must not.

Usage:
    python3 scripts/check_website_catalog.py [--web PATH] [--json]

Exit status 0 means every radio is listed with the right label; 1 lists what
is missing or mislabeled and how to fix it.
"""

import argparse
import importlib.util
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WEB = ROOT.parent.parent / "web" / "newchirpweb"
VENDOR_WHEEL = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
EXPERIMENTAL_SUFFIX = " (experimental)"

# Registered classes or aliases that are not radios a user would look for, so
# they are deliberately kept off the public list. Key by radio ID, or by
# "<radio ID>::<alias model>" for one alias. Give the reason.
NOT_LISTED = {
    "Binqi_BQ-889_Analog_Probe": (
        "diagnostic transport probe; no channel decoder and no write"
    ),
    "Quansheng_UV-K1_F4HWN_6.3::UV-K1 & UV-K5 V3 (F4HWN)": (
        "only opens images saved by F4HWN's own CHIRP module; the radio is "
        "listed as UV-K1 (F4HWN 6.3)"
    ),
    "Quansheng_UV-K5_F4HWN_4.x::UV-K5 (egzumer + f4hwn)": (
        "only opens images saved by F4HWN's own 4.x CHIRP module; the radio "
        "is listed as UV-K5 (F4HWN 4.x)"
    ),
}

# Radios the website lists under a name that is not MODEL, "MODEL VARIANT" or
# "MODEL (VARIANT)". Key by radio ID ("<radio ID>::<alias model>" for an
# alias).
WEBSITE_NAMES = {
    "Quansheng_UV-K5_IJV_N3": "UV-K5 (IJV N3)",
    # The fourth-generation TD-H8 replaces CHIRP's TD-H8 entries outright.
    "TIDRADIO_TD-H8_G4": "TD-H8",
    "TIDRADIO_TD-H8-HAM_G4": "TD-H8-HAM",
    "TIDRADIO_TD-H8-GMRS_G4": "TD-H8-GMRS",
    # The alias opens images saved by IJV's own CHIRP module.
    "Quansheng_UV-K5_IJV_N3::UV-K5": "UV-K5 (IJV N3)",
    # VARIANT records the CPS the layout came from, not a radio generation.
    "Baofeng_K67_Pro_CPS_V1.1.2": "K67 Pro",
    # CHIRP's "R" variant is the FTM-7250D radio (as opposed to its images).
    "Yaesu_FTM-7250D_R": "FTM-7250D",
}


def _chirp_source():
    sys.path.insert(0, str(ROOT / "test"))
    try:
        from chirp_test_source import chirp_source
    finally:
        sys.path.pop(0)
    return chirp_source()


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_catalog_check_bridge", ROOT / "scripts/chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def newchirp_radios(chirp_source=None):
    """Return the radios registered by NewChirp driver modules."""
    bridge = _load_bridge()
    directory = bridge.load_chirp(
        str(chirp_source or _chirp_source()),
        str(VENDOR_WHEEL),
        str(ROOT / "drivers"),
    )
    radios = []
    for radio_id, cls in sorted(directory.DRV_TO_RADIO.items()):
        module = cls.__module__
        if "newchirp" not in module.split(".")[-1]:
            continue
        try:
            experimental = bool(cls.get_prompts().experimental)
        except Exception:  # pragma: no cover - report, do not hide, below
            experimental = None
        entries = [(cls.VENDOR, cls.MODEL, getattr(cls, "VARIANT", ""))]
        for alias in getattr(cls, "ALIASES", []) or []:
            entries.append((alias.VENDOR, alias.MODEL,
                            getattr(alias, "VARIANT", "")))
        for index, (vendor, model, variant) in enumerate(entries):
            radios.append({
                "id": radio_id,
                "alias": index > 0,
                "vendor": vendor,
                "model": model,
                "variant": variant or "",
                "module": module.split(".")[-1],
                "experimental": experimental,
            })
    return radios


def website_catalog(web_root):
    """Return {vendor_lower: {model name: experimental}} from the website."""
    text = (Path(web_root) / "lib/supported-radios.ts").read_text(
        encoding="utf-8")
    marker = "export const vendors: Vendor[] = "
    start = text.index(marker) + len(marker)
    end = text.index("\n]\n", start) + 2
    return website_catalog_from_models(
        {vendor["name"]: vendor["models"]
         for vendor in json.loads(text[start:end])})


def website_catalog_from_models(models_by_vendor):
    """Index {vendor: [website model names]} by name and experimental flag."""
    catalog = {}
    for vendor, models in models_by_vendor.items():
        listed = catalog.setdefault(vendor.lower(), {})
        for model in models:
            if model.endswith(EXPERIMENTAL_SUFFIX):
                listed[model[:-len(EXPERIMENTAL_SUFFIX)]] = True
            else:
                listed.setdefault(model, False)
    return catalog


def _key(radio):
    return ("%s::%s" % (radio["id"], radio["model"]) if radio["alias"]
            else radio["id"])


def _candidates(radio):
    """Website names that stand for this radio, most specific first.

    A radio with a VARIANT must be listed under its variant: the plain model
    name is usually CHIRP's other generation of the same radio.
    """
    if _key(radio) in WEBSITE_NAMES:
        return [WEBSITE_NAMES[_key(radio)]]
    model, variant = radio["model"], radio["variant"]
    if variant:
        return ["%s %s" % (model, variant), "%s (%s)" % (model, variant)]
    return [model]


def website_entry(radio, catalog):
    """Return (name, experimental) for the radio's website entry, or None."""
    listed = catalog.get(radio["vendor"].lower(), {})
    for name in _candidates(radio):
        # CHIRP marks some catalog names with " *"; accept those too.
        for shown in (name, name + " *"):
            if shown in listed:
                return shown, listed[shown]
    return None


def _skipped(radio):
    return _key(radio) in NOT_LISTED or radio["id"] in NOT_LISTED


def missing_radios(radios, catalog):
    return [radio for radio in radios
            if not _skipped(radio) and website_entry(radio, catalog) is None]


def mislabeled_radios(radios, catalog):
    """Radios whose website experimental label differs from the driver."""
    wrong = []
    for radio in radios:
        entry = None if _skipped(radio) else website_entry(radio, catalog)
        if entry is not None and entry[1] != radio["experimental"]:
            wrong.append(dict(radio, website_name=entry[0],
                              website_experimental=entry[1]))
    return wrong


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--web", default=str(DEFAULT_WEB),
                        help="newchirpweb checkout (default: %(default)s)")
    parser.add_argument("--json", action="store_true",
                        help="print the result as JSON")
    args = parser.parse_args(argv)

    radios = newchirp_radios()
    catalog = website_catalog(args.web)
    missing = missing_radios(radios, catalog)
    mislabeled = mislabeled_radios(radios, catalog)
    ok = not missing and not mislabeled
    if args.json:
        print(json.dumps({"ok": ok, "checked": len(radios),
                          "missing": missing, "mislabeled": mislabeled},
                         indent=1))
        return 0 if ok else 1
    if missing:
        print("Missing from the website's supported-radio list:")
        for radio in missing:
            print("  %s %s%s  (%s, %s)" % (
                radio["vendor"], radio["model"],
                " " + radio["variant"] if radio["variant"] else "",
                radio["id"], radio["module"]))
        print("\nAdd each one to newChirpExperimentalModels (or "
              "newChirpSupportedModels) in scripts/sync-chirp-radios.mjs, "
              "run `npm run sync:radios` in the website checkout, and deploy.")
    if mislabeled:
        if missing:
            print()
        print("Experimental label differs between the driver and the website:")
        for radio in mislabeled:
            print("  %s %s  driver %s, website %s  (%s, %s)" % (
                radio["vendor"], radio["website_name"],
                "experimental" if radio["experimental"] else "supported",
                "experimental" if radio["website_experimental"]
                else "supported",
                radio["id"], radio["module"]))
        print("\nIf the radio is still experimental (docs/DRIVER_STATUS.md), "
              "give the driver an experimental prompt or add the model to "
              "newChirpExperimentalModels. If its core read/write is "
              "hardware-confirmed, follow \"Graduating a radio out of "
              "Experimental\" in AGENTS.md.")
    if ok:
        print("All %i NewChirp radios are on the website list with matching "
              "experimental labels." % len(radios))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
