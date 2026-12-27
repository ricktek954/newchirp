---
okf_version: "0.2"
type: Function
title: write
resource: newchirp_usb_hid.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_usb_hid.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-17T14:13:08Z"
concept_id: newchirp_usb_hid/write
language: python
---

# write

## Signature

```python
def write(self, payload)
```

## Parameters

| Name | Type | Default |
|------|------|---------|
| `self` | `—` | `—` |

| `payload` | `—` | `—` |

## Source
Lines 643–650 in `newchirp_usb_hid.py`

## Relationships

| Type | Target |
|------|--------|
| related | [HidTransport](/newchirp_usb_hid/HidTransport.md) |
| calls | [write_report](/newchirp_usb_hid/write_report.md) |
| calls | [HidError](/newchirp_usb_hid/HidError.md) |
| called_by | [write_report](/newchirp_usb_hid/write_report.md) |
