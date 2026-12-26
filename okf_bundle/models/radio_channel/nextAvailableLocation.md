---
okf_version: "0.2"
type: Function
title: nextAvailableLocation
description: "Mode for a newly added channel: FM when the radio offers it, otherwise"
resource: models/radio_channel.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:models"
  - "domain:radio_channel.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-26T09:54:26Z"
concept_id: models/radio_channel/nextAvailableLocation
language: dart
---

# nextAvailableLocation

Mode for a newly added channel: FM when the radio offers it, otherwise

## Signature

```dart
intnextAvailableLocationnextAvailableLocation
```

## Docstring

Mode for a newly added channel: FM when the radio offers it, otherwise
the radio's first mode. 2026-12-21 IC-41S report (mailbox UID 1624): the
radio is NFM only, so a new channel's FM was flagged until the owner
picked NFM by hand.

## Source
Lines 798–802 in `models/radio_channel.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [radio_channel](/models/radio_channel.md) |
