---
okf_version: "0.2"
type: Function
title: website_catalog
description: "Return {vendor_lower: {model name: experimental}} from the website."
resource: check_website_catalog.py
tags:
  - "lang:python"
  - "type:Function"
  - "module:check_website_catalog.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-17T12:35:38Z"
concept_id: check_website_catalog/website_catalog
language: python
---

# website_catalog

Return {vendor_lower: {model name: experimental}} from the website.

## Signature

```python
def website_catalog(web_root)
```

## Docstring

Return {vendor_lower: {model name: experimental}} from the website.

## Parameters

| Name | Type | Default |
|------|------|---------|
| `web_root` | `—` | `—` |

## Source
Lines 119–128 in `check_website_catalog.py`

## Relationships

| Type | Target |
|------|--------|
| related | [check_website_catalog](/check_website_catalog.md) |
| calls | [website_catalog_from_models](/check_website_catalog/website_catalog_from_models.md) |
| called_by | [main](/check_website_catalog/main.md) |
