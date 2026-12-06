---
okf_version: "0.2"
type: Function
title: _reopenTab
description: "Rebuilds one tab from its channel file, else from its saved radio"
resource: main.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:main.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-06T19:48:00Z"
concept_id: main/reopenTab
language: dart
---

# _reopenTab

Rebuilds one tab from its channel file, else from its saved radio

## Signature

```dart
Future_reopenTab_reopenTab
```

## Docstring

Rebuilds one tab from its channel file, else from its saved radio
image. Returns null when neither is there any more.

A reopened tab has no unsaved changes and no write baseline: like a
CSV opened in a new session, the radio is read again before writing,
because it may have changed since NewChirp quit.

## Source
Lines 2041–2041 in `main.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [lib](/main.md) |
