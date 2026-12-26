---
okf_version: "0.2"
type: Function
title: _canEditInRow
description: "Whether [columnId] of [channel] can be typed into directly in the table."
resource: main.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:main.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-26T14:43:03Z"
concept_id: main/canEditInRow
language: dart
---

# _canEditInRow

Whether [columnId] of [channel] can be typed into directly in the table.

## Signature

```dart
bool_canEditInRow(String? radioModel, RadioChannel channel, String columnId)
```

## Docstring

Whether [columnId] of [channel] can be typed into directly in the table.
Midland and GM-32 radios derive frequencies from channel numbers, so only
their names are edited in the row; the offset needs an active duplex.

## Source
Lines 13966–13966 in `main.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [lib](/main.md) |
