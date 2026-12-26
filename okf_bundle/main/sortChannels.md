---
okf_version: "0.2"
type: Function
title: _sortChannels
description: "Reorders channels by [key] within the slots they already use. Only the"
resource: main.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:main.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-26T11:02:16Z"
concept_id: main/sortChannels
language: dart
---

# _sortChannels

Reorders channels by [key] within the slots they already use. Only the

## Signature

```dart
void_sortChannels(
    ChannelSortKey key, {
    bool descending = false,
    Set<int>? locations,
  })
```

## Docstring

Reorders channels by [key] within the slots they already use. Only the
channels at [locations] are sorted when given; otherwise all of them.
Banks and zones follow their channels, and one Undo restores the list.

## Source
Lines 1179–1183 in `main.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [lib](/main.md) |
