---
okf_version: "0.2"
type: Function
title: erase_memory_extra
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-06T11:39:34Z"
concept_id: chirp_bridge/erase_memory_extra
language: python
---

# erase_memory_extra

## Signature

```python
def erase_memory_extra(self, number)
```

## Parameters

| Name | Type | Default |
|------|------|---------|
| `self` | `—` | `—` |

| `number` | `—` | `—` |

## Source
Lines 1455–1458 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [_SubdeviceExtras](/chirp_bridge/SubdeviceExtras.md) |
| calls | [_key](/chirp_bridge/key.md) |
| calls | [_extras](/chirp_bridge/extras.md) |
| called_by | [erase_memory_with_extras](/chirp_bridge/erase_memory_with_extras.md) |
