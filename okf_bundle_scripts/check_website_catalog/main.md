---
okf_version: "0.2"
type: Function
title: main
resource: check_website_catalog.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:check_website_catalog.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-12T12:56:22Z"
concept_id: check_website_catalog/main
language: python
---

# main

## Signature

```python
def main(argv = None)
```

## Parameters

| Name | Type | Default |
|------|------|---------|
| `argv` | `—` | `None` |

## Source
Lines 190–237 in `check_website_catalog.py`

## Relationships

| Type | Target |
|------|--------|
| related | [check_website_catalog](/check_website_catalog.md) |
| calls | [parse_args](/check_linux_release_abi/parse_args.md) |
| calls | [newchirp_radios](/check_website_catalog/newchirp_radios.md) |
| calls | [website_catalog](/check_website_catalog/website_catalog.md) |
| calls | [missing_radios](/check_website_catalog/missing_radios.md) |
| calls | [mislabeled_radios](/check_website_catalog/mislabeled_radios.md) |
