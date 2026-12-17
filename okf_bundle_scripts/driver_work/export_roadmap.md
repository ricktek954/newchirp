---
okf_version: "0.2"
type: Function
title: export_roadmap
resource: driver_work.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:driver_work.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-17T12:11:09Z"
concept_id: driver_work/export_roadmap
language: python
---

# export_roadmap

## Signature

```python
def export_roadmap(database, output = DEFAULT_ROADMAP)
```

## Parameters

| Name | Type | Default |
|------|------|---------|
| `database` | `—` | `—` |

| `output` | `—` | `DEFAULT_ROADMAP` |

## Source
Lines 735–739 in `driver_work.py`

## Relationships

| Type | Target |
|------|--------|
| related | [driver_work](/driver_work.md) |
| calls | [roadmap_markdown](/driver_work/roadmap_markdown.md) |
| called_by | [_execute](/driver_work/execute.md) |
| called_by | [main](/driver_work/main.md) |
