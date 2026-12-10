---
okf_version: "0.2"
type: Function
title: _findNewChirpDrivers
description: "NewChirp's own drivers folder: the settings or NEWCHIRP_DRIVERS, else"
resource: services/radio_bridge.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:radio_bridge.dart"
  - "git:branch:pr28-finish"
  - "git:repo:newchirp"
timestamp: "2026-12-10T14:18:14Z"
concept_id: services/radio_bridge/findNewChirpDrivers
language: dart
---

# _findNewChirpDrivers

NewChirp's own drivers folder: the settings or NEWCHIRP_DRIVERS, else

## Signature

```dart
String_findNewChirpDrivers_findNewChirpDrivers
```

## Docstring

NewChirp's own drivers folder: the settings or NEWCHIRP_DRIVERS, else
the `newchirp_drivers` folder installed beside CHIRP's package. The
bridge loads it after CHIRP's drivers so a NewChirp driver always takes
precedence over an upstream driver with the same ID.

## Source
Lines 1349–1349 in `services/radio_bridge.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [radio_bridge](/services/radio_bridge.md) |
