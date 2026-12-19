---
okf_version: "0.2"
type: Function
title: _candidates
description: "Website names that stand for this radio, most specific first."
resource: check_website_catalog.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:check_website_catalog.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-17T12:35:38Z"
concept_id: check_website_catalog/candidates
language: python
---

# _candidates

Website names that stand for this radio, most specific first.

## Signature

```python
def _candidates(radio)
```

## Docstring

Website names that stand for this radio, most specific first.

A radio with a VARIANT must be listed under its variant: the plain model
name is usually CHIRP's other generation of the same radio.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `radio` | `—` | `—` |

## Source
Lines 149–160 in `check_website_catalog.py`

## Relationships

| Type | Target |
|------|--------|
| related | [check_website_catalog](/check_website_catalog.md) |
| calls | [_key](/check_website_catalog/key.md) |
| called_by | [website_entry](/check_website_catalog/website_entry.md) |
