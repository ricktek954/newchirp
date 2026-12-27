---
okf_version: "0.2"
type: Function
title: reset_input_buffer
resource: newchirp_usb_hid.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_usb_hid.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-27T18:43:03Z"
concept_id: newchirp_usb_hid/reset_input_buffer
language: python
---

# reset_input_buffer

## Signature

```python
def reset_input_buffer(self)
```

## Parameters

| Name | Type | Default |
|------|------|---------|
| `self` | `—` | `—` |

## Source
Lines 665–666 in `newchirp_usb_hid.py`

## Relationships

| Type | Target |
|------|--------|
| related | [HidTransport](/newchirp_usb_hid/HidTransport.md) |
| calls | [discard_input](/newchirp_usb_hid/discard_input.md) |
| called_by | [radio_for](/chirp_bridge/radio_for.md) |
