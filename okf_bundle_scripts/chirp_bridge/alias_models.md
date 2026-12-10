---
okf_version: "0.2"
type: Function
title: alias_models
description: "Rebadged radios CHIRP lists as aliases, mapped to their driver ID."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-10T11:21:18Z"
concept_id: chirp_bridge/alias_models
language: python
---

# alias_models

Rebadged radios CHIRP lists as aliases, mapped to their driver ID.

## Signature

```python
def alias_models(directory)
```

## Docstring

Rebadged radios CHIRP lists as aliases, mapped to their driver ID.

CHIRP's own model picker shows a driver's ALIASES (Radioddity QB25 for
the QYT KT7900D, Baofeng UV-82III for the BF-A58S, and others), but they
are not registered drivers. NewChirp listed only DRV_TO_RADIO, so owners
of these radios could not find them (2026-11-30 report, mailbox UID
1139: a Radioddity QB25 owner chose the DB25-G instead).
Returns {alias ID: (alias vendor, driver ID)}.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `directory` | `—` | `—` |

## Source
Lines 1292–1311 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [_selectable_radio](/chirp_bridge/selectable_radio.md) |
| called_by | [get_radio_class](/chirp_bridge/get_radio_class.md) |
| called_by | [live_models_by_vendor](/chirp_bridge/live_models_by_vendor.md) |
