---
okf_version: "0.2"
type: Function
title: upload
description: "Writes [channels] (and cleared slots and zone changes) into the image and"
resource: services/radio_bridge.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:radio_bridge.dart"
  - "git:branch:pr28-finish"
  - "git:repo:newchirp"
timestamp: "2026-12-10T14:18:14Z"
concept_id: services/radio_bridge/upload
language: dart
---

# upload

Writes [channels] (and cleared slots and zone changes) into the image and

## Signature

```dart
Futureuploadupload
```

## Docstring

Writes [channels] (and cleared slots and zone changes) into the image and
uploads it to the radio. The channel list goes to the bridge in a temp JSON file.

## Source
Lines 912–928 in `services/radio_bridge.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [radio_bridge](/services/radio_bridge.md) |
