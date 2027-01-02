---
okf_version: "0.2"
type: Function
title: get_radio_class
description: "The driver class for a model ID, including CHIRP alias models."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2027-01-02T08:42:30Z"
concept_id: chirp_bridge/get_radio_class
language: python
---

# get_radio_class

The driver class for a model ID, including CHIRP alias models.

## Signature

```python
def get_radio_class(directory, model)
```

## Docstring

The driver class for a model ID, including CHIRP alias models.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `directory` | `—` | `—` |

| `model` | `—` | `—` |

## Source
Lines 1638–1645 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [alias_models](/chirp_bridge/alias_models.md) |
| called_by | [live_snapshot_radio](/chirp_bridge/live_snapshot_radio.md) |
| called_by | [main](/chirp_bridge/main.md) |
| called_by | [manual_send_key_for_model](/chirp_bridge/manual_send_key_for_model.md) |
| called_by | [radio_for](/chirp_bridge/radio_for.md) |
| called_by | [radio_from_image](/chirp_bridge/radio_from_image.md) |
| called_by | [save_image_copy](/chirp_bridge/save_image_copy.md) |
