---
okf_version: "0.2"
type: Function
title: _handleNewTabKey
description: Cmd+T (Ctrl+T off macOS) opens a new tab wherever keyboard focus is.
resource: main.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:main.dart"
  - "git:branch:pr28-finish"
  - "git:repo:newchirp"
timestamp: "2026-12-10T14:26:01Z"
concept_id: main/handleNewTabKey
language: dart
---

# _handleNewTabKey

Cmd+T (Ctrl+T off macOS) opens a new tab wherever keyboard focus is.

## Signature

```dart
bool_handleNewTabKey(KeyEvent event)
```

## Docstring

Cmd+T (Ctrl+T off macOS) opens a new tab wherever keyboard focus is.
A focus-scoped shortcut missed it after clicking empty space (seen
when driving the macOS app, 2026-12-03).

## Source
Lines 1580–1580 in `main.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [lib](/main.md) |
