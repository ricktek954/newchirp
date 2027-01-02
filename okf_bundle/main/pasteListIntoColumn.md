---
okf_version: "0.2"
type: Function
title: _pasteListIntoColumn
description: "Pastes a list copied from a text file or spreadsheet down [columnId], one"
resource: main.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:main.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2027-01-02T09:14:16Z"
concept_id: main/pasteListIntoColumn
language: dart
---

# _pasteListIntoColumn

Pastes a list copied from a text file or spreadsheet down [columnId], one

## Signature

```dart
Future_pasteListIntoColumn_pasteListIntoColumn
```

## Docstring

Pastes a list copied from a text file or spreadsheet down [columnId], one
line per channel from [location], after showing what will change. Empty
slots become new channels; lines with a problem are left out. The whole
paste is one undo step.

## Source
Lines 1069–1069 in `main.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [lib](/main.md) |
