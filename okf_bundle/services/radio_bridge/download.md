---
okf_version: "0.2"
type: Function
title: download
description: "Reads the radio on [port] and saves its image; returns the channels and the"
resource: services/radio_bridge.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:radio_bridge.dart"
  - "git:branch:pr28-finish"
  - "git:repo:newchirp"
timestamp: "2026-12-10T14:18:14Z"
concept_id: services/radio_bridge/download
language: dart
---

# download

Reads the radio on [port] and saves its image; returns the channels and the

## Signature

```dart
Futuredownloaddownload
```

## Docstring

Reads the radio on [port] and saves its image; returns the channels and the
image path. Progress comes through [onProgress].

## Source
Lines 857–874 in `services/radio_bridge.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [radio_bridge](/services/radio_bridge.md) |
