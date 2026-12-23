---
okf_version: "0.2"
type: Function
title: windowsRootExposesProfile
description: "True when [root] is the user's profile folder or one of its parents, so"
resource: services/module_sandbox.dart
tags:
  - "lang:dart"
  - "type:Function"
  - "module:services"
  - "domain:module_sandbox.dart"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:52:40Z"
concept_id: services/module_sandbox/windowsRootExposesProfile
language: dart
---

# windowsRootExposesProfile

True when [root] is the user's profile folder or one of its parents, so

## Signature

```dart
boolwindowsRootExposesProfile(String root, String? profile)
```

## Docstring

True when [root] is the user's profile folder or one of its parents, so
granting it to the sandbox would expose the user's own files.

## Source
Lines 218–218 in `services/module_sandbox.dart`

## Relationships

| Type | Target |
|------|--------|
| related | [module_sandbox](/services/module_sandbox.md) |
