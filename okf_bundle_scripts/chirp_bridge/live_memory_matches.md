---
okf_version: "0.2"
type: Function
title: live_memory_matches
description: Compare fields that every live radio must retain after a write.
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-16T14:51:44Z"
concept_id: chirp_bridge/live_memory_matches
language: python
---

# live_memory_matches

Compare fields that every live radio must retain after a write.

## Signature

```python
def live_memory_matches(expected, actual, features = None)
```

## Docstring

Compare fields that every live radio must retain after a write.

With the radio's features, a field the radio cannot store (a name on a
radio without names, a tone or duplex on one without them) is not
compared. 2026-12-13 IC-7200 report (mailbox UIDs 1463, 1472): four
named channels were stored correctly but reported as "did not retain"
because the IC-7200 has no names and reads them back blank.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `expected` | `—` | `—` |

| `actual` | `—` | `—` |

| `features` | `—` | `None` |

## Source
Lines 2770–2815 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| called_by | [verify_live_write](/chirp_bridge/verify_live_write.md) |
