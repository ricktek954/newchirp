---
okf_version: "0.2"
type: Function
title: backupBeforeWrite
description: "Copies [imagePath] (the radio's contents before a write) to the backup"
resource: services/quick_write_store.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:quick_write_store.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-04T17:29:41Z"
concept_id: services/quick_write_store/backupBeforeWrite
language: dart
---

# backupBeforeWrite

Copies [imagePath] (the radio's contents before a write) to the backup

## Signature

```dart
FuturebackupBeforeWritebackupBeforeWrite
```

## Docstring

Copies [imagePath] (the radio's contents before a write) to the backup
folder and returns the copy's path; keeps the newest [keptBackups].

## Source
Lines 62–62 in `services/quick_write_store.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [quick_write_store](/services/quick_write_store.md) |
