---
okf_version: "0.2"
type: Function
title: isSlow
description: "Records [receivedBytes] at [elapsed] and returns true when less than"
resource: services/update_installer.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:update_installer.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-31T20:49:54Z"
concept_id: services/update_installer/isSlow
language: dart
---

# isSlow

Records [receivedBytes] at [elapsed] and returns true when less than

## Signature

```dart
boolisSlow(Duration elapsed, int receivedBytes)
```

## Docstring

Records [receivedBytes] at [elapsed] and returns true when less than
[minimumBytesPerSecond] arrived over the last [window].

## Source
Lines 82–82 in `services/update_installer.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [update_installer](/services/update_installer.md) |
