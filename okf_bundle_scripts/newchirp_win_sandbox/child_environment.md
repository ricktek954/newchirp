---
okf_version: "0.2"
type: Function
title: child_environment
description: "Environment for the sandboxed helper; nothing from the user's own."
resource: newchirp_win_sandbox.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_win_sandbox.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:58:02Z"
concept_id: newchirp_win_sandbox/child_environment
language: python
---

# child_environment

Environment for the sandboxed helper; nothing from the user's own.

## Signature

```python
def child_environment(work, python, system_root, port = None, handle = None)
```

## Docstring

Environment for the sandboxed helper; nothing from the user's own.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `work` | `—` | `—` |

| `python` | `—` | `—` |

| `system_root` | `—` | `—` |

| `port` | `—` | `None` |

| `handle` | `—` | `None` |

## Source
Lines 91–112 in `newchirp_win_sandbox.py`

## Relationships

| Type | Target |
|------|--------|
| related | [newchirp_win_sandbox](/newchirp_win_sandbox.md) |
| called_by | [run_sandboxed](/newchirp_win_sandbox/run_sandboxed.md) |
