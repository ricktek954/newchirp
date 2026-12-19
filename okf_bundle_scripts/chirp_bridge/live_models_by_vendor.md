---
okf_version: "0.2"
type: Function
title: live_models_by_vendor
description: "Return selectable serial/transport radios, excluding file-only models."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-19T10:13:29Z"
concept_id: chirp_bridge/live_models_by_vendor
language: python
---

# live_models_by_vendor

Return selectable serial/transport radios, excluding file-only models.

## Signature

```python
def live_models_by_vendor(directory)
```

## Docstring

Return selectable serial/transport radios, excluding file-only models.

CHIRP alias models are listed under their own vendor and program with
their driver's class.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `directory` | `—` | `—` |

## Source
Lines 1400–1415 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [_selectable_radio](/chirp_bridge/selectable_radio.md) |
| calls | [alias_models](/chirp_bridge/alias_models.md) |
| called_by | [main](/check_bundle_drivers/main.md) |
| called_by | [main](/chirp_bridge/main.md) |
