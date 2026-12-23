---
okf_version: "0.2"
type: Function
title: grant
description: "Give the container [rights] (RX or M) on [path]."
resource: newchirp_win_sandbox.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_win_sandbox.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:58:02Z"
concept_id: newchirp_win_sandbox/grant
language: python
---

# grant

Give the container [rights] (RX or M) on [path].

## Signature

```python
def grant(w, sid_text, path, rights, folder, required)
```

## Docstring

Give the container [rights] (RX or M) on [path].

Read folders that already allow ALL APPLICATION PACKAGES or this
container are left alone, so a Program Files install needs no change and
a per-user install is only granted once.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `w` | `—` | `—` |

| `sid_text` | `—` | `—` |

| `path` | `—` | `—` |

| `rights` | `—` | `—` |

| `folder` | `—` | `—` |

| `required` | `—` | `—` |

## Source
Lines 430–445 in `newchirp_win_sandbox.py`

## Relationships

| Type | Target |
|------|--------|
| related | [newchirp_win_sandbox](/newchirp_win_sandbox.md) |
| calls | [_icacls](/newchirp_win_sandbox/icacls.md) |
| calls | [_dacl_allows](/newchirp_win_sandbox/dacl_allows.md) |
| calls | [SandboxError](/newchirp_win_sandbox/SandboxError.md) |
| called_by | [run_sandboxed](/newchirp_win_sandbox/run_sandboxed.md) |
