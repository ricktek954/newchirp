---
okf_version: "0.2"
type: Function
title: parsePastedMegahertz
description: "A frequency in MHz as people write it: `146.52`, `146,520`, `146.520 MHz`."
resource: services/channel_list_paste.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:channel_list_paste.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-31T21:31:29Z"
concept_id: services/channel_list_paste/parsePastedMegahertz
language: dart
---

# parsePastedMegahertz

A frequency in MHz as people write it: `146.52`, `146,520`, `146.520 MHz`.

## Signature

```dart
doubleparsePastedMegahertzparsePastedMegahertz
```

## Docstring

A frequency in MHz as people write it: `146.52`, `146,520`, `146.520 MHz`.
Null when it is not one plain number, such as `1,146.520`.

## Source
Lines 43–43 in `services/channel_list_paste.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [channel_list_paste](/services/channel_list_paste.md) |
