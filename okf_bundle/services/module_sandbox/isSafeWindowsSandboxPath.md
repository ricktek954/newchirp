---
okf_version: "0.2"
type: Function
title: isSafeWindowsSandboxPath
description: "True for an absolute Windows drive path (C:\\...) that is safe to hand to"
resource: services/module_sandbox.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:module_sandbox.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:52:40Z"
concept_id: services/module_sandbox/isSafeWindowsSandboxPath
language: dart
---

# isSafeWindowsSandboxPath

True for an absolute Windows drive path (C:\...) that is safe to hand to

## Signature

```dart
boolisSafeWindowsSandboxPath(String path)
```

## Docstring

True for an absolute Windows drive path (C:\...) that is safe to hand to
the AppContainer launcher: backslashes only, no drive root, UNC or \\?\
prefix, no "." or ".." parts, and none of " * ? < > | or line breaks.
Must match safe_windows_path() in scripts/newchirp_win_sandbox.py.

## Source
Lines 199–199 in `services/module_sandbox.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [module_sandbox](/services/module_sandbox.md) |
