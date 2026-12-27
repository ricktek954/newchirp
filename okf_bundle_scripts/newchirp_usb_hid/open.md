---
okf_version: "0.2"
type: Function
title: _open
resource: newchirp_usb_hid.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_usb_hid.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-27T18:43:03Z"
concept_id: newchirp_usb_hid/open
language: python
---

# _open

## Signature

```python
def _open(product)
```

## Decorators

- `staticmethod`

## Parameters

| Name | Type | Default |
|------|------|---------|
| `product` | `—` | `—` |

## Source
Lines 629–646 in `newchirp_usb_hid.py`

## Relationships

| Type | Target |
|------|--------|
| related | [HidTransport](/newchirp_usb_hid/HidTransport.md) |
| calls | [_LinuxHid](/newchirp_usb_hid/LinuxHid.md) |
| calls | [HidError](/newchirp_usb_hid/HidError.md) |
| calls | [_platform_devices](/newchirp_usb_hid/platform_devices.md) |
| calls | [_matches](/newchirp_usb_hid/matches.md) |
| called_by | [__init__](/newchirp_usb_hid/init.md) |
| called_by | [reopen](/newchirp_usb_hid/reopen.md) |
