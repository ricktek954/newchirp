---
okf_version: "0.2"
type: Function
title: sortedChannelLocations
description: "New slot for each sorted channel, keyed by its current slot."
resource: models/channel_sort.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:models"
  - "domain:channel_sort.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T15:03:14Z"
concept_id: models/channel_sort/sortedChannelLocations
language: dart
---

# sortedChannelLocations

New slot for each sorted channel, keyed by its current slot.

## Signature

```dart
MapsortedChannelLocationssortedChannelLocations
```

## Docstring

New slot for each sorted channel, keyed by its current slot.

The channels keep the set of slots they already use; only their order
within those slots changes. Empty slots, and channels that are not being
sorted, stay where they are. Cleared rows are ignored. The sort is stable,
so channels that compare equal keep their current order.

2026-12-21 request (mailbox UID 1625): sort the Channel Library by name.

## Source
Lines 14–18 in `models/channel_sort.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [channel_sort](/models/channel_sort.md) |
