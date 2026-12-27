---
okf_version: "0.2"
type: Function
title: discard_input
resource: newchirp_usb_hid.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_usb_hid.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-17T14:13:08Z"
concept_id: newchirp_usb_hid/discard_input
language: python
---

# discard_input

## Signature

```python
def discard_input(self)
```

## Parameters

| Name | Type | Default |
|------|------|---------|
| `self` | `—` | `—` |

## Source
Lines 656–658 in `newchirp_usb_hid.py`

## Relationships

| Type | Target |
|------|--------|
| related | [HidTransport](/newchirp_usb_hid/HidTransport.md) |
| calls | [read_report](/newchirp_usb_hid/read_report.md) |
| called_by | [reset_input_buffer](/newchirp_usb_hid/reset_input_buffer.md) |
