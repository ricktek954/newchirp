---
okf_version: "0.2"
type: Function
title: run_sandboxed
description: Start the command in the AppContainer and return its exit code.
resource: newchirp_win_sandbox.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_win_sandbox.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:58:02Z"
concept_id: newchirp_win_sandbox/run_sandboxed
language: python
---

# run_sandboxed

Start the command in the AppContainer and return its exit code.

## Signature

```python
def run_sandboxed(args)
```

## Docstring

Start the command in the AppContainer and return its exit code.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `args` | `—` | `—` |

## Source
Lines 502–616 in `newchirp_win_sandbox.py`

## Relationships

| Type | Target |
|------|--------|
| related | [newchirp_win_sandbox](/newchirp_win_sandbox.md) |
| calls | [_win32](/newchirp_win_sandbox/win32.md) |
| calls | [_container_sid](/newchirp_win_sandbox/container_sid.md) |
| calls | [_sid_string](/newchirp_win_sandbox/sid_string.md) |
| calls | [grant](/newchirp_win_sandbox/grant.md) |
| calls | [_job](/newchirp_win_sandbox/job.md) |
| calls | [_open_port](/newchirp_win_sandbox/open_port.md) |
| calls | [_inheritable](/newchirp_win_sandbox/inheritable.md) |
| calls | [SandboxError](/newchirp_win_sandbox/SandboxError.md) |
| calls | [child_environment](/newchirp_win_sandbox/child_environment.md) |
| calls | [revoke](/newchirp_win_sandbox/revoke.md) |
| calls | [exposes_profile](/newchirp_win_sandbox/exposes_profile.md) |
| calls | [environment_block](/newchirp_win_sandbox/environment_block.md) |
| calls | [safe_windows_path](/newchirp_win_sandbox/safe_windows_path.md) |
| called_by | [main](/newchirp_win_sandbox/main.md) |
| called_by | [self_test](/newchirp_win_sandbox/self_test.md) |
