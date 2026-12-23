---
okf_version: "0.2"
type: Class
title: DfuTransport
description: ST DfuSe control-transfer transport for the MD-UV380 family.
resource: newchirp_usb_dfu.py
tags:
  - "lang:python"
  - "type:Class"
  - "module:newchirp_usb_dfu.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T15:03:14Z"
concept_id: newchirp_usb_dfu/DfuTransport
language: python
---

# DfuTransport

ST DfuSe control-transfer transport for the MD-UV380 family.

## Docstring

ST DfuSe control-transfer transport for the MD-UV380 family.

## Methods

- `__init__`
- `libusb_exit`
- `_transfer`
- `_status`
- `_wait_idle`
- `_download`
- `_upload`
- `command`
- `program_mode`
- `identity`
- `set_address`
- `erase`
- `_erase_page`
- `read`
- `write`
- `reboot`
- `close`

## Source
Lines 275–541 in `newchirp_usb_dfu.py`

## Relationships

| Type | Target |
|------|--------|
| related | [newchirp_usb_dfu](/newchirp_usb_dfu.md) |
| related | [__init__](/newchirp_usb_dfu/init.md) |
| related | [libusb_exit](/newchirp_usb_dfu/libusb_exit.md) |
| related | [_transfer](/newchirp_usb_dfu/transfer.md) |
| related | [_status](/newchirp_usb_dfu/status.md) |
| related | [_wait_idle](/newchirp_usb_dfu/wait_idle.md) |
| related | [_download](/newchirp_usb_dfu/download.md) |
| related | [_upload](/newchirp_usb_dfu/upload.md) |
| related | [command](/newchirp_usb_dfu/command.md) |
| related | [program_mode](/newchirp_usb_dfu/program_mode.md) |
| related | [identity](/newchirp_usb_dfu/identity.md) |
| related | [set_address](/newchirp_usb_dfu/set_address.md) |
| related | [erase](/newchirp_usb_dfu/erase.md) |
| related | [_erase_page](/newchirp_usb_dfu/erase_page.md) |
| related | [read](/newchirp_usb_dfu/read.md) |
| related | [write](/newchirp_usb_dfu/write.md) |
| related | [reboot](/newchirp_usb_dfu/reboot.md) |
| related | [close](/newchirp_usb_dfu/close.md) |
| called_by | [radio_for](/chirp_bridge/radio_for.md) |
