---
okf_version: "0.2"
type: Function
title: windowsSeparators
description: "[path] with forward slashes turned into backslashes. NewChirp builds some"
resource: services/module_sandbox.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:module_sandbox.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:52:40Z"
concept_id: services/module_sandbox/windowsSeparators
language: dart
---

# windowsSeparators

[path] with forward slashes turned into backslashes. NewChirp builds some

## Signature

```dart
StringwindowsSeparators(String path)
```

## Docstring

[path] with forward slashes turned into backslashes. NewChirp builds some
Windows paths as '${folder.path}/name', which Windows accepts but the
strict sandbox path check does not.

## Source
Lines 214–214 in `services/module_sandbox.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [module_sandbox](/services/module_sandbox.md) |
