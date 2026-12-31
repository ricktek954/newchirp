---
okf_version: "0.2"
type: Function
title: _pastedChannel
description: "The channel at [location] after [text] is pasted into [columnId], or null"
resource: main.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:main.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-31T21:47:27Z"
concept_id: main/pastedChannel
language: dart
---

# _pastedChannel

The channel at [location] after [text] is pasted into [columnId], or null

## Signature

```dart
(RadioChannel?, String)_pastedChannel(
    int location,
    RadioChannel? before,
    String columnId,
    String text,
  )
```

## Docstring

The channel at [location] after [text] is pasted into [columnId], or null
and the reason it can't be. [before] is null for an empty slot.

## Source
Lines 1191–1196 in `main.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [lib](/main.md) |
