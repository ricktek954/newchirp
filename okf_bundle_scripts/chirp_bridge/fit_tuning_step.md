---
okf_version: "0.2"
type: Function
title: fit_tuning_step
description: "Give a channel a tuning step the radio accepts, when one fits."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-05T09:13:31Z"
concept_id: chirp_bridge/fit_tuning_step
language: python
---

# fit_tuning_step

Give a channel a tuning step the radio accepts, when one fits.

## Signature

```python
def fit_tuning_step(radio, memory)
```

## Docstring

Give a channel a tuning step the radio accepts, when one fits.

2026-11-28 MD-UV380 report (mailbox UID 1105): the GMRS starter's 2.5 kHz
step was refused ("Tuning step 2.50 not supported") although the radio
stores no step at all. Radios without a step field get any valid step
silently; radios with one get the first valid step that fits the
frequency and the change is reported.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `radio` | `—` | `—` |

| `memory` | `—` | `—` |

## Source
Lines 1981–2015 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| called_by | [normalize_upload_memory](/chirp_bridge/normalize_upload_memory.md) |
