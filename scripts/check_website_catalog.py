#!/usr/bin/env python3
"""Check that every radio a NewChirp driver registers is on the website list.

The website's supported-radio catalog (lib/supported-radios.ts in the
newchirpweb checkout) is generated from the pinned CHIRP catalog plus the
NewChirp overlay in scripts/sync-chirp-radios.mjs. A new driver is easy to
forget there, so this script loads the drivers the app ships, lists every
radio class (and alias) that a NewChirp module registers, and reports any
that the generated catalog does not show.

Usage:
    python3 scripts/check_website_catalog.py [--web PATH] [--json]

Exit status 0 means every radio is listed; 1 lists what is missing and how to
add it.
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
            })
    return radios


def website_catalog(web_root):
    """Return {vendor_lower: set(model names)} from lib/supported-radios.ts."""
    text = (Path(web_root) / "lib/supported-radios.ts").read_text(
        encoding="utf-8")
    marker = "export const vendors: Vendor[] = "
    start = text.index(marker) + len(marker)
    end = text.index("\n]\n", start) + 2
    catalog = {}
    for vendor in json.loads(text[start:end]):
        names = {
            model[:-len(EXPERIMENTAL_SUFFIX)]
            if model.endswith(EXPERIMENTAL_SUFFIX) else model
            for model in vendor["models"]
        }
        catalog.setdefault(vendor["name"].lower(), set()).update(names)
    return catalog


def _candidates(radio):
    model, variant = radio["model"], radio["variant"]
    names = {model}
    if variant:
        names |= {"%s %s" % (model, variant), "%s (%s)" % (model, variant)}
    return names


def missing_radios(radios, catalog):
    missing = []
    for radio in radios:
        if (radio["id"] in NOT_LISTED
                or "%s::%s" % (radio["id"], radio["model"]) in NOT_LISTED):
            continue
        listed = catalog.get(radio["vendor"].lower(), set())
        if not _candidates(radio) & listed:
            # CHIRP marks some catalog names with " *"; accept those too.
            if not {name + " *" for name in _candidates(radio)} & listed:
                missing.append(radio)
    return missing


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--web", default=str(DEFAULT_WEB),
                        help="newchirpweb checkout (default: %(default)s)")
    parser.add_argument("--json", action="store_true",
                        help="print the result as JSON")
    args = parser.parse_args(argv)

    radios = newchirp_radios()
    missing = missing_radios(radios, website_catalog(args.web))
    if args.json:
        print(json.dumps({"ok": not missing, "checked": len(radios),
                          "missing": missing}, indent=1))
    elif missing:
        print("Missing from the website's supported-radio list:")
        for radio in missing:
            print("  %s %s%s  (%s, %s)" % (
                radio["vendor"], radio["model"],
                " " + radio["variant"] if radio["variant"] else "",
                radio["id"], radio["module"]))
        print("\nAdd each one to newChirpExperimentalModels (or "
              "newChirpSupportedModels) in scripts/sync-chirp-radios.mjs, "
              "run `npm run sync:radios` in the website checkout, and deploy.")
    else:
        print("All %i NewChirp radios are on the website list." % len(radios))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
