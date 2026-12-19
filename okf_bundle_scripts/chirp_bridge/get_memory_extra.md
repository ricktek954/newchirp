---
okf_version: "0.2"
type: Function
title: get_memory_extra
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-19T08:53:26Z"
concept_id: chirp_bridge/get_memory_extra
language: python
---

# get_memory_extra

## Signature

```python
def get_memory_extra(self, memory)
```

## Parameters

| Name | Type | Default |
|------|------|---------|
| `self` | `—` | `—` |

| `memory` | `—` | `—` |

## Source
Lines 1523–1530 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [_SubdeviceExtras](/chirp_bridge/SubdeviceExtras.md) |
| calls | [_key](/chirp_bridge/key.md) |
| calls | [_extras](/chirp_bridge/extras.md) |
| called_by | [memory_with_extras](/chirp_bridge/memory_with_extras.md) |
