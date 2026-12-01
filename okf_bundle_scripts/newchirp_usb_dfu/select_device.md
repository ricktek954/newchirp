---
okf_version: "0.2"
type: Function
title: _select_device
description: "Pick the DFU radio for a saved \"usb-dfu:<bus>:<address>\" port."
resource: newchirp_usb_dfu.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_usb_dfu.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-01T10:40:38Z"
concept_id: newchirp_usb_dfu/select_device
language: python
---

# _select_device

Pick the DFU radio for a saved "usb-dfu:<bus>:<address>" port.

## Signature

```python
def _select_device(lib, devices, wanted)
```

## Docstring

Pick the DFU radio for a saved "usb-dfu:<bus>:<address>" port.

The USB address changes whenever the radio re-enumerates (power cycle,
replug, or the reboot after a transfer), so a port picked before that no
longer matches. 2026-11-29 macOS 1.0.80 report (mailbox UID 1122): read
on usb-dfu:2:21 worked, the write minutes later failed with "interface
was not found" while the radio was still connected. Use the exact match
when present; otherwise the only DFU radio connected. Returns a
referenced device, None when there is none, or _AMBIGUOUS when several
radios are connected and none is the saved one.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `lib` | `—` | `—` |

| `devices` | `—` | `—` |

| `wanted` | `—` | `—` |

## Source
Lines 238–265 in `newchirp_usb_dfu.py`

## Relationships

| Type | Target |
|------|--------|
| related | [newchirp_usb_dfu](/newchirp_usb_dfu.md) |
| called_by | [__init__](/newchirp_usb_dfu/init.md) |
