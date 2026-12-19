---
okf_version: "0.2"
type: Function
title: mislabeled_radios
description: Radios whose website experimental label differs from the driver.
resource: check_website_catalog.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:check_website_catalog.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-17T12:35:38Z"
concept_id: check_website_catalog/mislabeled_radios
language: python
---

# mislabeled_radios

Radios whose website experimental label differs from the driver.

## Signature

```python
def mislabeled_radios(radios, catalog)
```

## Docstring

Radios whose website experimental label differs from the driver.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `radios` | `—` | `—` |

| `catalog` | `—` | `—` |

## Source
Lines 183–191 in `check_website_catalog.py`

## Relationships

| Type | Target |
|------|--------|
| related | [check_website_catalog](/check_website_catalog.md) |
| calls | [_skipped](/check_website_catalog/skipped.md) |
| calls | [website_entry](/check_website_catalog/website_entry.md) |
| called_by | [main](/check_website_catalog/main.md) |
