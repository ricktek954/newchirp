---
okf_version: "0.2"
type: Function
title: _cancelTransfer
description: "Cancels a transfer. During a write it asks first, since stopping mid-write can"
resource: main.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:main.dart"
  - "git:branch:pr28-finish"
  - "git:repo:newchirp"
timestamp: "2026-12-10T14:26:01Z"
concept_id: main/cancelTransfer
language: dart
---

# _cancelTransfer

Cancels a transfer. During a write it asks first, since stopping mid-write can

## Signature

```dart
Future_cancelTransfer_cancelTransfer
```

## Docstring

Cancels a transfer. During a write it asks first, since stopping mid-write can
leave the radio's memory half-written.

## Source
Lines 5278–5278 in `main.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [lib](/main.md) |
