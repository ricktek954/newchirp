---
okf_version: "0.2"
type: Function
title: isOpenableChannelFile
description: "Whether [path] can be handed to the channel-file importers."
resource: services/channel_file_types.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:channel_file_types.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-19T10:13:29Z"
concept_id: services/channel_file_types/isOpenableChannelFile
language: dart
---

# isOpenableChannelFile

Whether [path] can be handed to the channel-file importers.

## Signature

```dart
FutureisOpenableChannelFileisOpenableChannelFile
```

## Docstring

Whether [path] can be handed to the channel-file importers.

macOS documents such as Pages, Numbers and Keynote files are folders
(packages), and the open dialog can still return one. Passed on, the
CHIRP bridge failed with "[Errno 21] Is a directory" (2026-12-17,
mailbox UID 1553). Folders and unlisted extensions are refused before
anything is read.

## Source
Lines 23–23 in `services/channel_file_types.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [channel_file_types](/services/channel_file_types.md) |
