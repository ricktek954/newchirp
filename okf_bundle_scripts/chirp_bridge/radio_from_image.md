---
okf_version: "0.2"
type: Function
title: radio_from_image
description: Build a driver instance backed only by a saved radio image.
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2027-01-02T08:42:30Z"
concept_id: chirp_bridge/radio_from_image
language: python
---

# radio_from_image

Build a driver instance backed only by a saved radio image.

## Signature

```python
def radio_from_image(directory, model, image)
```

## Docstring

Build a driver instance backed only by a saved radio image.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `directory` | `—` | `—` |

| `model` | `—` | `—` |

| `image` | `—` | `—` |

## Source
Lines 3477–3481 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [get_radio_class](/chirp_bridge/get_radio_class.md) |
| called_by | [main](/chirp_bridge/main.md) |
| called_by | [save_image_copy](/chirp_bridge/save_image_copy.md) |
