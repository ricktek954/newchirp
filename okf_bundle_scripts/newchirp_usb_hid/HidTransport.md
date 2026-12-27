---
okf_version: "0.2"
type: Class
title: HidTransport
description: "One radio HID interface: whole output reports, whole input reports."
resource: newchirp_usb_hid.py
tags:
  - "lang:python"
  - "type:Class"
  - "module:newchirp_usb_hid.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-27T18:43:03Z"
concept_id: newchirp_usb_hid/HidTransport
language: python
---

# HidTransport

One radio HID interface: whole output reports, whole input reports.

## Inheritance

- `object`

## Docstring

One radio HID interface: whole output reports, whole input reports.

`write(payload)` sends one output report (report ID 0) with the payload
zero padded to the report length. `read_report(timeout)` returns the
next input report (without a report ID byte), or None on timeout.

## Methods

- `__init__`
- `_open`
- `write`
- `read_report`
- `discard_input`
- `reset_input_buffer`
- `reopen`
- `close`

## Source
Lines 610–678 in `newchirp_usb_hid.py`

## Relationships

| Type | Target |
|------|--------|
| related | [newchirp_usb_hid](/newchirp_usb_hid.md) |
| related | [__init__](/newchirp_usb_hid/init.md) |
| related | [_open](/newchirp_usb_hid/open.md) |
| related | [write](/newchirp_usb_hid/write.md) |
| related | [read_report](/newchirp_usb_hid/read_report.md) |
| related | [discard_input](/newchirp_usb_hid/discard_input.md) |
| related | [reset_input_buffer](/newchirp_usb_hid/reset_input_buffer.md) |
| related | [reopen](/newchirp_usb_hid/reopen.md) |
| related | [close](/newchirp_usb_hid/close.md) |
