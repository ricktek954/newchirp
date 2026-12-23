---
okf_version: "0.2"
type: Function
title: self_test
description: Run a probe inside the sandbox; exit 0 only if every limit holds.
resource: newchirp_win_sandbox.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:newchirp_win_sandbox.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:58:02Z"
concept_id: newchirp_win_sandbox/self_test
language: python
---

# self_test

Run a probe inside the sandbox; exit 0 only if every limit holds.

## Signature

```python
def self_test()
```

## Docstring

Run a probe inside the sandbox; exit 0 only if every limit holds.

## Source
Lines 660–711 in `newchirp_win_sandbox.py`

## Relationships

| Type | Target |
|------|--------|
| related | [newchirp_win_sandbox](/newchirp_win_sandbox.md) |
| calls | [run_sandboxed](/newchirp_win_sandbox/run_sandboxed.md) |
| called_by | [main](/newchirp_win_sandbox/main.md) |
