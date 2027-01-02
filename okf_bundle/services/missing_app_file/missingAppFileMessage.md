---
okf_version: "0.2"
type: Function
title: missingAppFileMessage
description: "Explains an error caused by one of NewChirp's own files being gone."
resource: services/missing_app_file.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:missing_app_file.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2027-01-02T08:42:30Z"
concept_id: services/missing_app_file/missingAppFileMessage
language: dart
---

# missingAppFileMessage

Explains an error caused by one of NewChirp's own files being gone.

## Signature

```dart
StringmissingAppFileMessagemissingAppFileMessage
```

## Docstring

Explains an error caused by one of NewChirp's own files being gone.

Returns null for any other error. Both reports behind this came from macOS
(mailbox UIDs 1976 and 2002): NewChirp was open while an update replaced
it, so files it had already listed, or expected to find, were missing.

## Source
Lines 6–6 in `services/missing_app_file.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [missing_app_file](/services/missing_app_file.md) |
