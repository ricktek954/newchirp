---
okf_version: "0.2"
type: Function
title: drop_skipped_from_mappings
description: Leave channels the radio could not take out of its banks and zones.
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-28T10:06:49Z"
concept_id: chirp_bridge/drop_skipped_from_mappings
language: python
---

# drop_skipped_from_mappings

Leave channels the radio could not take out of its banks and zones.

## Signature

```python
def drop_skipped_from_mappings(radio, requested_models, skipped)
```

## Docstring

Leave channels the radio could not take out of its banks and zones.

The client sends bank members before it knows which channels the driver
refuses. A refused channel's slot stays empty, and placing it in a bank
then stopped the whole write with "Channel 64 is empty and cannot be
placed in a bank", hiding the real reason (mailbox UIDs 1757/1774).
A slot that still holds an older channel keeps its place.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `radio` | `—` | `—` |

| `requested_models` | `—` | `—` |

| `skipped` | `—` | `—` |

## Source
Lines 3709–3748 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| called_by | [apply_channel_edits](/chirp_bridge/apply_channel_edits.md) |
