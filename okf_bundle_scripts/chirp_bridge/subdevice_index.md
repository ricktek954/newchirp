---
okf_version: "0.2"
type: Function
title: _subdevice_index
description: "Position of [radio] among [parent]'s subdevices (0 if not found)."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-09T19:59:56Z"
concept_id: chirp_bridge/subdevice_index
language: python
---

# _subdevice_index

Position of [radio] among [parent]'s subdevices (0 if not found).

## Signature

```python
def _subdevice_index(parent, radio)
```

## Docstring

Position of [radio] among [parent]'s subdevices (0 if not found).

## Parameters

| Name | Type | Default |
|------|------|---------|
| `parent` | `—` | `—` |

| `radio` | `—` | `—` |

## Source
Lines 1398–1418 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| called_by | [external_memory_owner](/chirp_bridge/external_memory_owner.md) |
