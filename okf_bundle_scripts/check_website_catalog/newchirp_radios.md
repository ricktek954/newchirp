---
okf_version: "0.2"
type: Function
title: newchirp_radios
description: Return the radios registered by NewChirp driver modules.
resource: check_website_catalog.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:check_website_catalog.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-17T12:35:38Z"
concept_id: check_website_catalog/newchirp_radios
language: python
---

# newchirp_radios

Return the radios registered by NewChirp driver modules.

## Signature

```python
def newchirp_radios(chirp_source = None)
```

## Docstring

Return the radios registered by NewChirp driver modules.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `chirp_source` | `—` | `None` |

## Source
Lines 85–116 in `check_website_catalog.py`

## Relationships

| Type | Target |
|------|--------|
| related | [check_website_catalog](/check_website_catalog.md) |
| calls | [_load_bridge](/check_website_catalog/load_bridge.md) |
| calls | [load_chirp](/chirp_bridge/load_chirp.md) |
| calls | [_chirp_source](/check_website_catalog/chirp_source.md) |
| called_by | [main](/check_website_catalog/main.md) |
