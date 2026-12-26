---
okf_version: "0.2"
type: Function
title: sortChannelsByLocation
description: "Sorts [channels] by slot, dropping cleared placeholders that share a slot"
resource: models/radio_channel.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:models"
  - "domain:radio_channel.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-26T09:54:26Z"
concept_id: models/radio_channel/sortChannelsByLocation
language: dart
---

# sortChannelsByLocation

Sorts [channels] by slot, dropping cleared placeholders that share a slot

## Signature

```dart
voidsortChannelsByLocation(List<RadioChannel> channels)
```

## Docstring

Sorts [channels] by slot, dropping cleared placeholders that share a slot
with a real channel.

Deleting a channel leaves a cleared placeholder in its slot. Saving a new
channel there used to add a second entry for the slot, and because
`List.sort` is not stable the table showed either the placeholder (a blank
row) or the channel at random (UV-82 report, mailbox UIDs 1729 and 1739).

## Source
Lines 223–223 in `models/radio_channel.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [radio_channel](/models/radio_channel.md) |
