---
okf_version: "0.2"
type: Function
title: website_entry
description: "Return (name, experimental) for the radio's website entry, or None."
resource: check_website_catalog.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:check_website_catalog.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-17T12:35:38Z"
concept_id: check_website_catalog/website_entry
language: python
---

# website_entry

Return (name, experimental) for the radio's website entry, or None.

## Signature

```python
def website_entry(radio, catalog)
```

## Docstring

Return (name, experimental) for the radio's website entry, or None.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `radio` | `—` | `—` |

| `catalog` | `—` | `—` |

## Source
Lines 163–171 in `check_website_catalog.py`

## Relationships

| Type | Target |
|------|--------|
| related | [check_website_catalog](/check_website_catalog.md) |
| calls | [_candidates](/check_website_catalog/candidates.md) |
| called_by | [mislabeled_radios](/check_website_catalog/mislabeled_radios.md) |
| called_by | [missing_radios](/check_website_catalog/missing_radios.md) |
