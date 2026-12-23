---
okf_version: "0.2"
type: Function
title: windowsSandboxArguments
description: "Arguments for scripts/newchirp_win_sandbox.py: what to grant the"
resource: services/module_sandbox.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:module_sandbox.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:52:40Z"
concept_id: services/module_sandbox/windowsSandboxArguments
language: dart
---

# windowsSandboxArguments

Arguments for scripts/newchirp_win_sandbox.py: what to grant the

## Signature

```dart
ListwindowsSandboxArgumentswindowsSandboxArguments
```

## Docstring

Arguments for scripts/newchirp_win_sandbox.py: what to grant the
AppContainer, the serial port to open for it, then the helper command.
Unlike macOS and Linux, an AppContainer starts with no file access at all,
so only the listed folders and files become visible.

## Source
Lines 229–239 in `services/module_sandbox.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [module_sandbox](/services/module_sandbox.md) |
