---
okf_version: "0.2"
type: Function
title: apply_channel_edits
description: "Put the app's channels, deletions, banks and zones into the image."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-28T01:13:32Z"
concept_id: chirp_bridge/apply_channel_edits
language: python
---

# apply_channel_edits

Put the app's channels, deletions, banks and zones into the image.

## Signature

```python
def apply_channel_edits(radio, channel_radio, args)
```

## Docstring

Put the app's channels, deletions, banks and zones into the image.

Shared by a radio write and by saving a radio file, so both hold the
same data. Returns (skipped, adjusted, mappings).

## Parameters

| Name | Type | Default |
|------|------|---------|
| `radio` | `—` | `—` |

| `channel_radio` | `—` | `—` |

| `args` | `—` | `—` |

## Source
Lines 3454–3543 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [prepare_upload_channels](/chirp_bridge/prepare_upload_channels.md) |
| calls | [drop_skipped_from_mappings](/chirp_bridge/drop_skipped_from_mappings.md) |
| calls | [emit_progress](/chirp_bridge/emit_progress.md) |
| calls | [apply_mapping_payload](/chirp_bridge/apply_mapping_payload.md) |
| calls | [erase_memory_with_extras](/chirp_bridge/erase_memory_with_extras.md) |
| called_by | [main](/chirp_bridge/main.md) |
| called_by | [save_image_copy](/chirp_bridge/save_image_copy.md) |
