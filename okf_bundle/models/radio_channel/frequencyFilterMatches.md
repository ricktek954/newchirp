---
okf_version: "0.2"
type: Function
title: frequencyFilterMatches
description: Channel number shown in the list.
resource: models/radio_channel.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:models"
  - "domain:radio_channel.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-01T12:39:29Z"
concept_id: models/radio_channel/frequencyFilterMatches
language: dart
---

# frequencyFilterMatches

Channel number shown in the list.

## Signature

```dart
boolfrequencyFilterMatchesfrequencyFilterMatches
```

## Docstring

Channel number shown in the list.

For the MXT295, [location] is still the radio's memory slot. The label
matches the Midland screen: channels 1-99, with RPTR 15-22 between them.
Other radios show the slot number unchanged.
Whether a frequency in MHz matches what someone typed into a frequency
filter. A decimal ("146.52") must match exactly, so it does not also match
146.525. A whole number ("146", or "146." while typing) matches every
frequency in that MHz.
Returns null when [typed] is not a frequency.

## Source
Lines 269–269 in `models/radio_channel.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [radio_channel](/models/radio_channel.md) |
