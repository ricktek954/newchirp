---
okf_version: "0.2"
type: Function
title: live_snapshot_radio
description: "Open a live radio's saved snapshot, or None if it is not one."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-09T19:59:56Z"
concept_id: chirp_bridge/live_snapshot_radio
language: python
---

# live_snapshot_radio

Open a live radio's saved snapshot, or None if it is not one.

## Signature

```python
def live_snapshot_radio(directory, model, image_path)
```

## Docstring

Open a live radio's saved snapshot, or None if it is not one.

A live radio keeps no clone image; NewChirp saves what it read as CSV
text in the radio's .img file. CHIRP recognises CSV only by a .csv name,
so reopening the tab, Discard changes and Undo last write all stopped
with "Unknown file format" (BTECH UV-PRO report, mailbox UID 1376).

## Parameters

| Name | Type | Default |
|------|------|---------|
| `directory` | `—` | `—` |

| `model` | `—` | `—` |

| `image_path` | `—` | `—` |

## Source
Lines 2543–2568 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [headless_live_adapter](/chirp_bridge/headless_live_adapter.md) |
| calls | [get_radio_class](/chirp_bridge/get_radio_class.md) |
| calls | [read](/chirp_bridge/read.md) |
| called_by | [main](/chirp_bridge/main.md) |
