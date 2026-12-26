---
okf_version: "0.2"
type: Function
title: apply_json
description: "Apply a channel's JSON fields to a memory; return the locked fields."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-26T14:27:59Z"
concept_id: chirp_bridge/apply_json
language: python
---

# apply_json

Apply a channel's JSON fields to a memory; return the locked fields.

## Signature

```python
def apply_json(radio, mem, item, dropped_extras = None, notes = None)
```

## Docstring

Apply a channel's JSON fields to a memory; return the locked fields.

With a dropped_extras list, an extra value the slot does not accept is
left as the radio has it and recorded as (label, value) instead of
stopping the write. Notes about values NewChirp could not use go in
notes when given.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `radio` | `—` | `—` |

| `mem` | `—` | `—` |

| `item` | `—` | `—` |

| `dropped_extras` | `—` | `None` |

| `notes` | `—` | `None` |

## Source
Lines 2195–2288 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [match_power_level](/chirp_bridge/match_power_level.md) |
| calls | [coerce_setting_value](/chirp_bridge/coerce_setting_value.md) |
| calls | [_valid_ctcss](/chirp_bridge/valid_ctcss.md) |
| calls | [_tone_in_use](/chirp_bridge/tone_in_use.md) |
| called_by | [memory_with_new_extras](/chirp_bridge/memory_with_new_extras.md) |
| called_by | [prepare_upload_channels](/chirp_bridge/prepare_upload_channels.md) |
