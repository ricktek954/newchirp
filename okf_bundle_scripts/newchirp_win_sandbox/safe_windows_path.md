---
okf_version: "0.2"
type: Function
title: safe_windows_path
description: "True for an absolute drive path (C:\\...) without tricks."
resource: newchirp_win_sandbox.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_win_sandbox.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:58:02Z"
concept_id: newchirp_win_sandbox/safe_windows_path
language: python
---

# safe_windows_path

True for an absolute drive path (C:\...) without tricks.

## Signature

```python
def safe_windows_path(path)
```

## Docstring

True for an absolute drive path (C:\...) without tricks.

Rejects relative paths, UNC and \\?\ prefixes, drive roots, "." or ".."
parts, forward slashes and characters icacls or CreateProcess would
interpret.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `path` | `—` | `—` |

## Source
Lines 58–74 in `newchirp_win_sandbox.py`

## Relationships

| Type | Target |
|------|--------|
| related | [newchirp_win_sandbox](/newchirp_win_sandbox.md) |
| called_by | [parse_arguments](/newchirp_win_sandbox/parse_arguments.md) |
| called_by | [run_sandboxed](/newchirp_win_sandbox/run_sandboxed.md) |
