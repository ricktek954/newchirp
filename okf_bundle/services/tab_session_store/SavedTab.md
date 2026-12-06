---
okf_version: "0.2"
type: Class
title: SavedTab
description: "One open tab, as remembered between launches."
resource: services/tab_session_store.dart
tags:
  - "lang:dart"
  - "type:Class"
  - "module:services"
  - "domain:tab_session_store.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-06T16:31:06Z"
concept_id: services/tab_session_store/SavedTab
language: dart
---

# SavedTab

One open tab, as remembered between launches.

## Signature

```dart
class SavedTab
```

## Docstring

One open tab, as remembered between launches.

A tab is reopened from its channel file ([libraryPath], CSV or MOTOTRBO
XML) when it has one, otherwise from the radio image NewChirp keeps for
it ([radioImage], written by the last read or image import). Unsaved
edits are never stored: a reopened tab shows the file or the last read.

## Methods

- `toJson`
- `fromJson`
- `text`

## Source
Lines 10–58 in `services/tab_session_store.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [tab_session_store](/services/tab_session_store.md) |
