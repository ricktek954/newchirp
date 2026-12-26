---
okf_version: "0.2"
type: Function
title: _fixedBankMessage
description: "Explains a fixed zone/bank, naming its channel range when contiguous."
resource: widgets/radio_mapping_dialog.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:widgets"
  - "domain:radio_mapping_dialog.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-26T09:52:05Z"
concept_id: widgets/radio_mapping_dialog/fixedBankMessage
language: dart
---

# _fixedBankMessage

Explains a fixed zone/bank, naming its channel range when contiguous.

## Signature

```dart
String_fixedBankMessage(BuildContext context)
```

## Docstring

Explains a fixed zone/bank, naming its channel range when contiguous.

A GM-30 Plus owner read "fixed by the radio" as "zones 2-10 cannot be
written" (mailbox UID 1740); those zones are channels 101-1000.

## Source
Lines 80–80 in `widgets/radio_mapping_dialog.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [radio_mapping_dialog](/widgets/radio_mapping_dialog.md) |
