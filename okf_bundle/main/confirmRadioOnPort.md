---
okf_version: "0.2"
type: Function
title: _confirmRadioOnPort
description: "Asks before writing [model] to a [port] where a different radio last"
resource: main.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:main.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-31T21:31:31Z"
concept_id: main/confirmRadioOnPort
language: dart
---

# _confirmRadioOnPort

Asks before writing [model] to a [port] where a different radio last

## Signature

```dart
Future_confirmRadioOnPort_confirmRadioOnPort
```

## Docstring

Asks before writing [model] to a [port] where a different radio last
answered: most likely that radio is still connected, and a file made for
one radio cannot be written to another (UV-50X3 file sent to a 5RH Pro,
mailbox UID 1800). Quick write does not skip this. Returns true when the
write may continue.

## Source
Lines 4453–4453 in `main.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [lib](/main.md) |
