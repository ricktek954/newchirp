---
okf_version: "0.2"
type: Function
title: _sandbox_port_name
description: "COM3 for \"COM3\", \"com3\" or \"\\\\.\\COM3\"; None for anything else."
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-26T14:27:59Z"
concept_id: chirp_bridge/sandbox_port_name
language: python
---

# _sandbox_port_name

COM3 for "COM3", "com3" or "\\.\COM3"; None for anything else.

## Signature

```python
def _sandbox_port_name(name)
```

## Docstring

COM3 for "COM3", "com3" or "\\.\COM3"; None for anything else.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `name` | `—` | `—` |

## Source
Lines 1277–1282 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| called_by | [adopt_sandbox_serial_handle](/chirp_bridge/adopt_sandbox_serial_handle.md) |
