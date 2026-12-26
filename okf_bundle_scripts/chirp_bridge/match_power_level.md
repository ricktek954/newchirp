---
okf_version: "0.2"
type: Function
title: match_power_level
description: "The radio's power level for a channel's power text, or None."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-26T10:48:49Z"
concept_id: chirp_bridge/match_power_level
language: python
---

# match_power_level

The radio's power level for a channel's power text, or None.

## Signature

```python
def match_power_level(levels, text)
```

## Docstring

The radio's power level for a channel's power text, or None.

CSV files name power in many ways: the driver's own label ("H"), a word
("High" for a radio labelled "H"), or watts ("5", "5.0W"; upstream
CHIRP's CSV export). Only exact labels used to match, so a KG-935G Plus
CSV with watts left every new channel at the driver's default Low
(2026-12-14 report, mailbox UID 1471).

## Parameters

| Name | Type | Default |
|------|------|---------|
| `levels` | `—` | `—` |

| `text` | `—` | `—` |

## Source
Lines 2149–2192 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| called_by | [apply_json](/chirp_bridge/apply_json.md) |
