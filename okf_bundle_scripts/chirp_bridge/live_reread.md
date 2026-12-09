---
okf_version: "0.2"
type: Function
title: _live_reread
description: "Read one live channel again, from the radio and not the cache."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-09T03:33:35Z"
concept_id: chirp_bridge/live_reread
language: python
---

# _live_reread

Read one live channel again, from the radio and not the cache.

## Signature

```python
def _live_reread(live_radio, number)
```

## Docstring

Read one live channel again, from the radio and not the cache.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `live_radio` | `—` | `—` |

| `number` | `—` | `—` |

## Source
Lines 2584–2598 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| called_by | [_live_readback](/chirp_bridge/live_readback.md) |
