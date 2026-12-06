---
okf_version: "0.2"
type: Function
title: external_memory_owner
description: "Return the object that loads and stores a channel's metadata fields."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-06T11:39:34Z"
concept_id: chirp_bridge/external_memory_owner
language: python
---

# external_memory_owner

Return the object that loads and stores a channel's metadata fields.

## Signature

```python
def external_memory_owner(radio)
```

## Docstring

Return the object that loads and stores a channel's metadata fields.

A whole radio keeps comments in its own image metadata. A channel
subdevice (a zone or band) has none, and its channel numbers restart at
1, so storing its comments on the parent by its own numbers made channel
n of every zone share one comment (2026-12-06 Baofeng 5RH Pro report,
mailbox UID 1290). A subdevice that maps its numbers to the parent's
(it overrides get_memory_extra) handles them itself; any other gets its
own keys in the parent's metadata.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `radio` | `—` | `—` |

## Source
Lines 1359–1389 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [_SubdeviceExtras](/chirp_bridge/SubdeviceExtras.md) |
| calls | [_subdevice_index](/chirp_bridge/subdevice_index.md) |
| called_by | [erase_memory_with_extras](/chirp_bridge/erase_memory_with_extras.md) |
| called_by | [memory_with_extras](/chirp_bridge/memory_with_extras.md) |
| called_by | [set_memory_with_extras](/chirp_bridge/set_memory_with_extras.md) |
