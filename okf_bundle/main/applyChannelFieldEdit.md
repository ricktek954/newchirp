---
okf_version: "0.2"
type: Function
title: _applyChannelFieldEdit
description: Applies one field change made in the channel table (row menu or a cell
resource: main.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:main.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-21T15:32:57Z"
concept_id: main/applyChannelFieldEdit
language: dart
---

# _applyChannelFieldEdit

Applies one field change made in the channel table (row menu or a cell

## Signature

```dart
List_applyChannelFieldEdit_applyChannelFieldEdit
```

## Docstring

Applies one field change made in the channel table (row menu or a cell
edited in place) to the channels at [locations].

Uses the editors' save path: the GM-32 rules, one undo step for all
channels, the dirty flag and the library statistics. A change that would
add a new problem to any channel is refused and nothing changes; the
problems are returned. Problems a channel already had do not block the
edit (they stay flagged in the table, as after the full editor).

## Source
Lines 958–961 in `main.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [lib](/main.md) |
