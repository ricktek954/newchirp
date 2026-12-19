---
okf_version: "0.2"
type: Module
title: check_website_catalog
description: Check that every radio a NewChirp driver registers is on the website list.
resource: check_website_catalog.py
tags:
  - "lang:python"
  - "type:Module"
  - "module:check_website_catalog.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-17T12:35:38Z"
concept_id: check_website_catalog
language: python
---

# check_website_catalog

Check that every radio a NewChirp driver registers is on the website list.

## Docstring

Check that every radio a NewChirp driver registers is on the website list.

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

## Relationships

| Type | Target |
|------|--------|
| related | [_chirp_source](/check_website_catalog/chirp_source.md) |
| related | [_load_bridge](/check_website_catalog/load_bridge.md) |
| related | [newchirp_radios](/check_website_catalog/newchirp_radios.md) |
| related | [website_catalog](/check_website_catalog/website_catalog.md) |
| related | [website_catalog_from_models](/check_website_catalog/website_catalog_from_models.md) |
| related | [_key](/check_website_catalog/key.md) |
| related | [_candidates](/check_website_catalog/candidates.md) |
| related | [website_entry](/check_website_catalog/website_entry.md) |
| related | [_skipped](/check_website_catalog/skipped.md) |
| related | [missing_radios](/check_website_catalog/missing_radios.md) |
| related | [mislabeled_radios](/check_website_catalog/mislabeled_radios.md) |
| related | [main](/check_website_catalog/main.md) |
