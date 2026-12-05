---
okf_version: "0.2"
type: Function
title: _tone_in_use
description: "Whether a channel's tone mode uses rtone or ctone (CHIRP rules)."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-05T09:13:31Z"
concept_id: chirp_bridge/tone_in_use
language: python
---

# _tone_in_use

Whether a channel's tone mode uses rtone or ctone (CHIRP rules).

## Signature

```python
def _tone_in_use(target, item)
```

## Docstring

Whether a channel's tone mode uses rtone or ctone (CHIRP rules).

## Parameters

| Name | Type | Default |
|------|------|---------|
| `target` | `—` | `—` |

| `item` | `—` | `—` |

## Source
Lines 1873–1884 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| called_by | [apply_json](/chirp_bridge/apply_json.md) |
