---
okf_version: "0.2"
type: Function
title: web_backup_class
description: The driver for a Web Programmer backup whose label no driver has.
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2027-01-02T08:42:30Z"
concept_id: chirp_bridge/web_backup_class
language: python
---

# web_backup_class

The driver for a Web Programmer backup whose label no driver has.

## Signature

```python
def web_backup_class(directory, metadata, filedata, filename)
```

## Docstring

The driver for a Web Programmer backup whose label no driver has.

Until 2026-12-27 the Web Programmer labelled backups with its catalog
name. For a rebadged radio that is "GT-3, GT-3 MK II (use UV-5R)", and
for a model with a variant it is "FT5D" or "UV-32 WaveX". No driver has
those names, so the desktop refused the file with "Unsupported model"
(mailbox UID 1754). Returns None unless exactly one driver fits.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `directory` | `—` | `—` |

| `metadata` | `—` | `—` |

| `filedata` | `—` | `—` |

| `filename` | `—` | `—` |

## Source
Lines 1355–1412 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [_web_backup_key](/chirp_bridge/web_backup_key.md) |
| called_by | [_accept_web_backups](/chirp_bridge/accept_web_backups.md) |
