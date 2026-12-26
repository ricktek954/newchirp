---
okf_version: "0.2"
type: Function
title: adopt_sandbox_serial_handle
description: "Inside the Windows module sandbox, open the port from an inherited handle."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-26T17:59:30Z"
concept_id: chirp_bridge/adopt_sandbox_serial_handle
language: python
---

# adopt_sandbox_serial_handle

Inside the Windows module sandbox, open the port from an inherited handle.

## Signature

```python
def adopt_sandbox_serial_handle(environ = None, win32 = None, kernel32 = None)
```

## Docstring

Inside the Windows module sandbox, open the port from an inherited handle.

An AppContainer can't open \\.\COMn itself, so newchirp_win_sandbox.py
opens it and passes the handle. pyserial (and any driver that calls it)
still asks for the port by name; this answers that one name with a fresh
duplicate of the inherited handle, so close and reopen keep working.
Returns True when the patch was installed.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `environ` | `—` | `None` |

| `win32` | `—` | `None` |

| `kernel32` | `—` | `None` |

## Source
Lines 1285–1337 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [_sandbox_port_name](/chirp_bridge/sandbox_port_name.md) |
| called_by | [load_chirp](/chirp_bridge/load_chirp.md) |
