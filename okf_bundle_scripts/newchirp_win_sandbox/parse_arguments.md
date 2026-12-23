---
okf_version: "0.2"
type: Function
title: parse_arguments
resource: newchirp_win_sandbox.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_win_sandbox.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:58:02Z"
concept_id: newchirp_win_sandbox/parse_arguments
language: python
---

# parse_arguments

## Signature

```python
def parse_arguments(argv)
```

## Parameters

| Name | Type | Default |
|------|------|---------|
| `argv` | `—` | `—` |

## Source
Lines 121–161 in `newchirp_win_sandbox.py`

## Relationships

| Type | Target |
|------|--------|
| related | [newchirp_win_sandbox](/newchirp_win_sandbox.md) |
| calls | [parse_args](/check_linux_release_abi/parse_args.md) |
| calls | [exposes_profile](/newchirp_win_sandbox/exposes_profile.md) |
| calls | [SandboxError](/newchirp_win_sandbox/SandboxError.md) |
| calls | [safe_windows_path](/newchirp_win_sandbox/safe_windows_path.md) |
| calls | [safe_serial_port](/newchirp_win_sandbox/safe_serial_port.md) |
| called_by | [main](/newchirp_win_sandbox/main.md) |
