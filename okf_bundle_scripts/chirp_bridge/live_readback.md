---
okf_version: "0.2"
type: Function
title: _live_readback
description: "Read a written channel back, retrying a mismatch or a failed read."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-06T11:39:34Z"
concept_id: chirp_bridge/live_readback
language: python
---

# _live_readback

Read a written channel back, retrying a mismatch or a failed read.

## Signature

```python
def _live_readback(live_radio, number, matches)
```

## Docstring

Read a written channel back, retrying a mismatch or a failed read.

Returns "ok", "different" (every readback came back but differed) or
"unreadable" (at least one readback failed and none matched).
Kenwood live commands give up after one second and return a partial
reply; a channel name cut short that way used to be reported as a
channel the radio "did not retain" (2026-12-05 TM-V71 report, mailbox
UID 1282: five timeouts, five such channels after a 410-channel write).

## Parameters

| Name | Type | Default |
|------|------|---------|
| `live_radio` | `—` | `—` |

| `number` | `—` | `—` |

| `matches` | `—` | `—` |

## Source
Lines 2563–2587 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [_live_reread](/chirp_bridge/live_reread.md) |
| called_by | [verify_live_write](/chirp_bridge/verify_live_write.md) |
