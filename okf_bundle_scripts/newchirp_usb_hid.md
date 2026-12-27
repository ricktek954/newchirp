---
okf_version: "0.2"
type: Module
title: newchirp_usb_hid
description: Minimal raw-report USB HID transport for HID-programmed radios.
resource: newchirp_usb_hid.py
tags:
  - "lang:python"
  - "type:Module"
  - "module:newchirp_usb_hid.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-17T14:13:08Z"
concept_id: newchirp_usb_hid
language: python
---

# newchirp_usb_hid

Minimal raw-report USB HID transport for HID-programmed radios.

## Docstring

Minimal raw-report USB HID transport for HID-programmed radios.

The desktop bridge normally hands CHIRP a pyserial object. The Abbree
AR-8118 (and the Hiroyasu IC-980Pro, which uses the same software) is
programmed over a USB-C cable that enumerates as a vendor HID device
(product "ASER-471", manufacturer "ASER _HID"). Abbree's SF-8118 CPS sends
each command as one output report (report ID 0, payload zero padded) and
treats each input report as one complete reply (`Agr_HidWrite`,
`ShowRead`; see docs/ABBREE_AR8118_PROTOCOL.md).

No third-party package is needed: the operating system's own HID API is
used through ctypes (Linux hidraw, Windows hid.dll/setupapi, macOS
IOKit).

## Relationships

| Type | Target |
|------|--------|
| related | [HidError](/newchirp_usb_hid/HidError.md) |
| related | [port_for](/newchirp_usb_hid/port_for.md) |
| related | [product_for](/newchirp_usb_hid/product_for.md) |
| related | [output_report_length](/newchirp_usb_hid/output_report_length.md) |
| related | [_linux_devices](/newchirp_usb_hid/linux_devices.md) |
| related | [_LinuxHid](/newchirp_usb_hid/LinuxHid.md) |
| related | [_platform_devices](/newchirp_usb_hid/platform_devices.md) |
| related | [_matches](/newchirp_usb_hid/matches.md) |
| related | [list_devices](/newchirp_usb_hid/list_devices.md) |
| related | [HidTransport](/newchirp_usb_hid/HidTransport.md) |
