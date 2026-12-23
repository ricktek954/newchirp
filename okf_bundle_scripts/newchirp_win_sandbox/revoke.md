---
okf_version: "0.2"
type: Function
title: revoke
resource: newchirp_win_sandbox.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_win_sandbox.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:58:02Z"
concept_id: newchirp_win_sandbox/revoke
language: python
---

# revoke

## Signature

```python
def revoke(sid_text, path)
```

## Parameters

| Name | Type | Default |
|------|------|---------|
| `sid_text` | `—` | `—` |

| `path` | `—` | `—` |

## Source
Lines 448–449 in `newchirp_win_sandbox.py`

## Relationships

| Type | Target |
|------|--------|
| related | [newchirp_win_sandbox](/newchirp_win_sandbox.md) |
| calls | [_icacls](/newchirp_win_sandbox/icacls.md) |
| called_by | [run_sandboxed](/newchirp_win_sandbox/run_sandboxed.md) |
