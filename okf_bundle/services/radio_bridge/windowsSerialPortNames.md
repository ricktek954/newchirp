---
okf_version: "0.2"
type: Function
title: _windowsSerialPortNames
description: "Windows: read the live COM ports from the SERIALCOMM registry key, then"
resource: services/radio_bridge.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:radio_bridge.dart"
  - "git:branch:pr28-finish"
  - "git:repo:newchirp"
timestamp: "2026-12-10T14:18:14Z"
concept_id: services/radio_bridge/windowsSerialPortNames
language: dart
---

# _windowsSerialPortNames

Windows: read the live COM ports from the SERIALCOMM registry key, then

## Signature

```dart
Future_windowsSerialPortNames_windowsSerialPortNames
```

## Docstring

Windows: read the live COM ports from the SERIALCOMM registry key, then
fall back to .NET's SerialPort.GetPortNames() so only real ports show up.

## Source
Lines 612–612 in `services/radio_bridge.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [radio_bridge](/services/radio_bridge.md) |
