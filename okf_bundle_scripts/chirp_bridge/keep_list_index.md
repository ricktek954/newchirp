---
okf_version: "0.2"
type: Function
title: _keep_list_index
description: Make a list setting hold an index its option list does not cover.
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-06T11:39:34Z"
concept_id: chirp_bridge/keep_list_index
language: python
---

# _keep_list_index

Make a list setting hold an index its option list does not cover.

## Signature

```python
def _keep_list_index(value, raw)
```

## Docstring

Make a list setting hold an index its option list does not cover.

Drivers store a list setting with int(value), which looks the current
option up in the list. A raw index such as 13 against a 12-entry key list
then fails with "13 is not in list" and blocks every settings write
(2026-11-29 KG-1000G Key C, mailbox UID 1131). Give this one value its
own option list, padded with placeholders, so int(value) is the radio's
own index. The shared module-level list stays unchanged.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `value` | `—` | `—` |

| `raw` | `—` | `—` |

## Source
Lines 1872–1893 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| called_by | [preserve_unloadable_settings](/chirp_bridge/preserve_unloadable_settings.md) |
