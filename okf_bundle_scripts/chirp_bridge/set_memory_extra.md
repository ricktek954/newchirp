---
okf_version: "0.2"
type: Function
title: set_memory_extra
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-10T11:21:18Z"
concept_id: chirp_bridge/set_memory_extra
language: python
---

# set_memory_extra

## Signature

```python
def set_memory_extra(self, memory)
```

## Parameters

| Name | Type | Default |
|------|------|---------|
| `self` | `—` | `—` |

| `memory` | `—` | `—` |

## Source
Lines 1452–1459 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [_SubdeviceExtras](/chirp_bridge/SubdeviceExtras.md) |
| calls | [_key](/chirp_bridge/key.md) |
| calls | [_extras](/chirp_bridge/extras.md) |
| called_by | [set_memory_with_extras](/chirp_bridge/set_memory_with_extras.md) |
