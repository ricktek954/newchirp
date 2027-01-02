---
okf_version: "0.2"
type: Function
title: save_image_copy
description: "Save the loaded image plus the app's edits as a new radio file."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2027-01-02T08:42:30Z"
concept_id: chirp_bridge/save_image_copy
language: python
---

# save_image_copy

Save the loaded image plus the app's edits as a new radio file.

## Signature

```python
def save_image_copy(directory, args)
```

## Docstring

Save the loaded image plus the app's edits as a new radio file.

No radio is contacted and ``args.image`` stays as it was: it records
what the radio held after its last read or write.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `directory` | `—` | `—` |

| `args` | `—` | `—` |

## Source
Lines 3576–3596 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [radio_from_image](/chirp_bridge/radio_from_image.md) |
| calls | [channel_context](/chirp_bridge/channel_context.md) |
| calls | [apply_channel_edits](/chirp_bridge/apply_channel_edits.md) |
| calls | [get_radio_class](/chirp_bridge/get_radio_class.md) |
| called_by | [main](/chirp_bridge/main.md) |
