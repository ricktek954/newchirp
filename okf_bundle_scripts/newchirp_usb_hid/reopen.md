---
okf_version: "0.2"
type: Function
title: reopen
description: Close and open the interface again after a USB failure.
resource: newchirp_usb_hid.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_usb_hid.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-27T18:43:03Z"
concept_id: newchirp_usb_hid/reopen
language: python
---

# reopen

Close and open the interface again after a USB failure.

## Signature

```python
def reopen(self)
```

## Docstring

Close and open the interface again after a USB failure.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `self` | `—` | `—` |

## Source
Lines 668–675 in `newchirp_usb_hid.py`

## Relationships

| Type | Target |
|------|--------|
| related | [HidTransport](/newchirp_usb_hid/HidTransport.md) |
| calls | [_open](/newchirp_usb_hid/open.md) |
| calls | [close](/newchirp_usb_hid/close.md) |
