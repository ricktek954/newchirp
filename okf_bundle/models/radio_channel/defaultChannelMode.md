---
okf_version: "0.2"
type: Function
title: defaultChannelMode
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
concept_id: models/radio_channel/defaultChannelMode
language: dart
---

# defaultChannelMode

Mode for a newly added channel: FM when the radio offers it, otherwise

## Signature

```dart
StringdefaultChannelMode(List<String> validModes)
```

## Docstring

Mode for a newly added channel: FM when the radio offers it, otherwise
the radio's first mode. 2026-12-21 IC-41S report (mailbox UID 1624): the
radio is NFM only, so a new channel's FM was flagged until the owner
picked NFM by hand.

## Source
Lines 1068–1068 in `models/radio_channel.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [radio_channel](/models/radio_channel.md) |
