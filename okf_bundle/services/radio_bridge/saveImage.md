---
okf_version: "0.2"
type: Function
title: saveImage
description: "Saves [imagePath] with the given edits as a new radio file, [outputPath]."
resource: services/radio_bridge.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:radio_bridge.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-28T01:13:32Z"
concept_id: services/radio_bridge/saveImage
language: dart
---

# saveImage

Saves [imagePath] with the given edits as a new radio file, [outputPath].

## Signature

```dart
FuturesaveImagesaveImage
```

## Docstring

Saves [imagePath] with the given edits as a new radio file, [outputPath].
Holds channels, banks/zones and settings. No radio is contacted and
[imagePath] is not changed. Returns the channels skipped or adjusted.

## Source
Lines 990–998 in `services/radio_bridge.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [radio_bridge](/services/radio_bridge.md) |
