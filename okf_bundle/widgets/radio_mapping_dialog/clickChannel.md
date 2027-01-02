---
okf_version: "0.2"
type: Function
title: _clickChannel
description: "Handles a click on channel [location] in the [shown] list."
resource: widgets/radio_mapping_dialog.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:widgets"
  - "domain:radio_mapping_dialog.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2027-01-02T09:41:03Z"
concept_id: widgets/radio_mapping_dialog/clickChannel
language: dart
---

# _clickChannel

Handles a click on channel [location] in the [shown] list.

## Signature

```dart
void_clickChannel(List<RadioChannel> shown, int location, bool selected)
```

## Docstring

Handles a click on channel [location] in the [shown] list.

With Shift held, every shown channel from the last clicked one to this one
gets the last clicked one's state. Channels hidden by the search are left
alone.

## Source
Lines 150–150 in `widgets/radio_mapping_dialog.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [radio_mapping_dialog](/widgets/radio_mapping_dialog.md) |
