---
okf_version: "0.2"
type: Class
title: _SubdeviceExtras
description: "Comments of one subdevice, stored in its parent's image metadata."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Class"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-09T03:33:35Z"
concept_id: chirp_bridge/SubdeviceExtras
language: python
---

# _SubdeviceExtras

Comments of one subdevice, stored in its parent's image metadata.

## Docstring

Comments of one subdevice, stored in its parent's image metadata.

The first subdevice keeps CHIRP's plain "0001_comment" keys, so images
saved before this change keep their comments there; the others use
"sub2/0001_comment" and so on.

## Methods

- `__init__`
- `_key`
- `_extras`
- `get_memory_extra`
- `set_memory_extra`
- `erase_memory_extra`

## Source
Lines 1421–1464 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| related | [__init__](/chirp_bridge/init.md) |
| related | [_key](/chirp_bridge/key.md) |
| related | [_extras](/chirp_bridge/extras.md) |
| related | [get_memory_extra](/chirp_bridge/get_memory_extra.md) |
| related | [set_memory_extra](/chirp_bridge/set_memory_extra.md) |
| related | [erase_memory_extra](/chirp_bridge/erase_memory_extra.md) |
| called_by | [external_memory_owner](/chirp_bridge/external_memory_owner.md) |
