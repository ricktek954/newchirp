---
okf_version: "0.2"
type: Function
title: exposes_profile
description: "True when root is the user's profile folder or one of its parents."
resource: newchirp_win_sandbox.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_win_sandbox.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:58:02Z"
concept_id: newchirp_win_sandbox/exposes_profile
language: python
---

# exposes_profile

True when root is the user's profile folder or one of its parents.

## Signature

```python
def exposes_profile(root, profile)
```

## Docstring

True when root is the user's profile folder or one of its parents.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `root` | `—` | `—` |

| `profile` | `—` | `—` |

## Source
Lines 82–88 in `newchirp_win_sandbox.py`

## Relationships

| Type | Target |
|------|--------|
| related | [newchirp_win_sandbox](/newchirp_win_sandbox.md) |
| called_by | [parse_arguments](/newchirp_win_sandbox/parse_arguments.md) |
| called_by | [run_sandboxed](/newchirp_win_sandbox/run_sandboxed.md) |
