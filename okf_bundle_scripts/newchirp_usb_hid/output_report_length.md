---
okf_version: "0.2"
type: Function
title: output_report_length
description: Byte length of the report-ID-0 output report in a HID descriptor.
resource: newchirp_usb_hid.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_usb_hid.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-17T14:13:08Z"
concept_id: newchirp_usb_hid/output_report_length
language: python
---

# output_report_length

Byte length of the report-ID-0 output report in a HID descriptor.

## Signature

```python
def output_report_length(descriptor)
```

## Docstring

Byte length of the report-ID-0 output report in a HID descriptor.

Returns 0 when the descriptor has no unnumbered output report.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `descriptor` | `—` | `—` |

## Source
Lines 60–89 in `newchirp_usb_hid.py`

## Relationships

| Type | Target |
|------|--------|
| related | [newchirp_usb_hid](/newchirp_usb_hid.md) |
| called_by | [_linux_devices](/newchirp_usb_hid/linux_devices.md) |
