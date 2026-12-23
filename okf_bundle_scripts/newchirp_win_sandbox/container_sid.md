---
okf_version: "0.2"
type: Function
title: _container_sid
description: "The AppContainer SID (created once per user, then derived)."
resource: newchirp_win_sandbox.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_win_sandbox.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:58:02Z"
concept_id: newchirp_win_sandbox/container_sid
language: python
---

# _container_sid

The AppContainer SID (created once per user, then derived).

## Signature

```python
def _container_sid(w)
```

## Docstring

The AppContainer SID (created once per user, then derived).

## Parameters

| Name | Type | Default |
|------|------|---------|
| `w` | `—` | `—` |

## Source
Lines 356–369 in `newchirp_win_sandbox.py`

## Relationships

| Type | Target |
|------|--------|
| related | [newchirp_win_sandbox](/newchirp_win_sandbox.md) |
| calls | [SandboxError](/newchirp_win_sandbox/SandboxError.md) |
| called_by | [run_sandboxed](/newchirp_win_sandbox/run_sandboxed.md) |
