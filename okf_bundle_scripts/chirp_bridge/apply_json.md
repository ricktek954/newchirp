---
okf_version: "0.2"
type: Function
title: apply_json
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-09T19:59:56Z"
concept_id: chirp_bridge/apply_json
language: python
---

# apply_json

## Signature

```python
def apply_json(radio, mem, item)
```

## Parameters

| Name | Type | Default |
|------|------|---------|
| `radio` | `—` | `—` |

| `mem` | `—` | `—` |

| `item` | `—` | `—` |

## Source
Lines 1997–2057 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [coerce_setting_value](/chirp_bridge/coerce_setting_value.md) |
| calls | [_valid_ctcss](/chirp_bridge/valid_ctcss.md) |
| calls | [_tone_in_use](/chirp_bridge/tone_in_use.md) |
| called_by | [memory_with_new_extras](/chirp_bridge/memory_with_new_extras.md) |
| called_by | [prepare_upload_channels](/chirp_bridge/prepare_upload_channels.md) |
