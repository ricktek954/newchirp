---
okf_version: "0.2"
type: Function
title: readImage
description: "Channels, capabilities and zones/banks from a saved radio image (optionally"
resource: services/radio_bridge.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:radio_bridge.dart"
  - "git:branch:pr28-finish"
  - "git:repo:newchirp"
timestamp: "2026-12-10T14:18:14Z"
concept_id: services/radio_bridge/readImage
language: dart
---

# readImage

Channels, capabilities and zones/banks from a saved radio image (optionally

## Signature

```dart
FuturereadImagereadImage
```

## Docstring

Channels, capabilities and zones/banks from a saved radio image (optionally
one [zone]). Slots that can't be decoded go to [lastUndecodedChannels].

## Source
Lines 768–780 in `services/radio_bridge.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [radio_bridge](/services/radio_bridge.md) |
