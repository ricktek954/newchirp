---
okf_version: "0.2"
type: Function
title: _accept_web_backups
description: Let every image lookup open backups with the old web labels.
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-28T01:13:32Z"
concept_id: chirp_bridge/accept_web_backups
language: python
---

# _accept_web_backups

Let every image lookup open backups with the old web labels.

## Signature

```python
def _accept_web_backups(directory)
```

## Docstring

Let every image lookup open backups with the old web labels.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `directory` | `—` | `—` |

## Source
Lines 1385–1412 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [web_backup_class](/chirp_bridge/web_backup_class.md) |
| calls | [read](/chirp_bridge/read.md) |
| called_by | [_finish_loading](/chirp_bridge/finish_loading.md) |
