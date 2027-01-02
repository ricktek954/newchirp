---
okf_version: "0.2"
type: Function
title: _recreate_empty_zones_before
description: "Bring back the empty zones a growing list lost ahead of zone ``key``."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2027-01-02T08:42:30Z"
concept_id: chirp_bridge/recreate_empty_zones_before
language: python
---

# _recreate_empty_zones_before

Bring back the empty zones a growing list lost ahead of zone ``key``.

## Signature

```python
def _recreate_empty_zones_before(radio, model, key, requested, location)
```

## Docstring

Bring back the empty zones a growing list lost ahead of zone ``key``.

Clearing unused slots empties zones, and the radio drops empty zones from
the end. A zone with channels can then not be made while an empty zone
before it is gone (DM-32UV, mailbox UID 1993). Each lost zone is made with
a channel in it, which the caller takes out once the zones after it exist.
Returns the ``(mapping, location)`` pairs to take out.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `radio` | `—` | `—` |

| `model` | `—` | `—` |

| `key` | `—` | `—` |

| `requested` | `—` | `—` |

| `location` | `—` | `—` |

## Source
Lines 3731–3759 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [_mapping_index_key](/chirp_bridge/mapping_index_key.md) |
| called_by | [apply_mapping_payload](/chirp_bridge/apply_mapping_payload.md) |
