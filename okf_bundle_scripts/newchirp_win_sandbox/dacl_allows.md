---
okf_version: "0.2"
type: Function
title: _dacl_allows
description: "True when the path's DACL has an allow entry for any of the SIDs."
resource: newchirp_win_sandbox.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_win_sandbox.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:58:02Z"
concept_id: newchirp_win_sandbox/dacl_allows
language: python
---

# _dacl_allows

True when the path's DACL has an allow entry for any of the SIDs.

## Signature

```python
def _dacl_allows(w, path, sid_strings)
```

## Docstring

True when the path's DACL has an allow entry for any of the SIDs.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `w` | `—` | `—` |

| `path` | `—` | `—` |

| `sid_strings` | `—` | `—` |

## Source
Lines 382–419 in `newchirp_win_sandbox.py`

## Relationships

| Type | Target |
|------|--------|
| related | [newchirp_win_sandbox](/newchirp_win_sandbox.md) |
| called_by | [grant](/newchirp_win_sandbox/grant.md) |
