---
okf_version: "0.2"
type: Function
title: channelLibraryWriteReady
description: "True when Write may be enabled: not busy, a port, a radio model and an"
resource: models/channel_image_baseline.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:models"
  - "domain:channel_image_baseline.dart"
  - "git:branch:pr28-finish"
  - "git:repo:newchirp"
timestamp: "2026-12-10T14:26:01Z"
concept_id: models/channel_image_baseline/channelLibraryWriteReady
language: dart
---

# channelLibraryWriteReady

True when Write may be enabled: not busy, a port, a radio model and an

## Signature

```dart
boolchannelLibraryWriteReady({
  required ChannelImageMatch match,
  required bool busy,
  required int invalidCount,
  bool allowIncompatibleReview = false,
  required bool hasPort,
  required bool hasRadioModel,
  required bool hasRadioImage,
})
```

## Docstring

True when Write may be enabled: not busy, a port, a radio model and an
image that was loaded this session, and no invalid channels unless
[allowIncompatibleReview] is set because the caller offers a review/skip
step for them.

## Source
Lines 148–156 in `models/channel_image_baseline.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [channel_image_baseline](/models/channel_image_baseline.md) |
