---
okf_version: "0.2"
type: Function
title: _simulateWrite
description: "Debug aid: `NEWCHIRP_SIMULATE_WRITE=<seconds>` runs the write progress"
resource: main.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:main.dart"
  - "git:branch:pr28-finish"
  - "git:repo:newchirp"
timestamp: "2026-12-10T14:26:01Z"
concept_id: main/simulateWrite
language: dart
---

# _simulateWrite

Debug aid: `NEWCHIRP_SIMULATE_WRITE=<seconds>` runs the write progress

## Signature

```dart
Future_simulateWrite_simulateWrite
```

## Docstring

Debug aid: `NEWCHIRP_SIMULATE_WRITE=<seconds>` runs the write progress
window with the DM-32UV's real progress messages and no radio, so a
display freeze can be reproduced on any desktop session. See
docs/LINUX_WAYLAND_FREEZE_TEST.md.

## Source
Lines 1339–1339 in `main.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [lib](/main.md) |
