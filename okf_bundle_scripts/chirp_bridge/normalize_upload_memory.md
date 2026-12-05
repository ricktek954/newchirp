---
okf_version: "0.2"
type: Function
title: normalize_upload_memory
description: Apply safe coercions advertised by CHIRP validation warnings.
resource: chirp_bridge.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:chirp_bridge.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-05T09:13:31Z"
concept_id: chirp_bridge/normalize_upload_memory
language: python
---

# normalize_upload_memory

Apply safe coercions advertised by CHIRP validation warnings.

## Signature

```python
def normalize_upload_memory(radio, memory)
```

## Docstring

Apply safe coercions advertised by CHIRP validation warnings.

CHIRP distinguishes fatal errors from warnings that describe values the
driver will coerce. NewChirp used to abort on both, which made custom
receive-only GMRS and MURS channels impossible to upload.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `radio` | `—` | `—` |

| `memory` | `—` | `—` |

## Source
Lines 2018–2062 in `chirp_bridge.py`

## Relationships

| Type | Target |
|------|--------|
| related | [chirp_bridge](/chirp_bridge.md) |
| calls | [fit_tuning_step](/chirp_bridge/fit_tuning_step.md) |
| called_by | [prepare_upload_channels](/chirp_bridge/prepare_upload_channels.md) |
