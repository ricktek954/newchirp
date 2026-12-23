---
okf_version: "0.2"
type: Module
title: newchirp_win_sandbox
description: Run the CHIRP bridge inside a Windows AppContainer for a user module.
resource: newchirp_win_sandbox.py
tags:
  - "lang:python"
  - "type:Module"
  - "module:newchirp_win_sandbox.py"
  - "git:branch:main"
  - "git:repo:newchirp"
timestamp: "2026-12-23T18:58:02Z"
concept_id: newchirp_win_sandbox
language: python
---

# newchirp_win_sandbox

Run the CHIRP bridge inside a Windows AppContainer for a user module.

## Docstring

Run the CHIRP bridge inside a Windows AppContainer for a user module.

macOS (sandbox-exec) and Linux (bubblewrap) ship a sandbox launcher. Windows
has the isolation (AppContainer) but no launcher, so this trusted script,
run with NewChirp's own Python outside the sandbox, starts the sandboxed
helper itself:

* AppContainer with no capabilities: no network (internet, private network
  or loopback) and no access to files unless the container's SID is granted
  them. The user's profile, documents and other drives stay unreadable.
* Grants: read on Python, CHIRP, NewChirp drivers and this run's bridge
  folder; read on the channels and settings files; read/write on the private
  work folder and the image file. Folders that already allow ALL APPLICATION
  PACKAGES (Program Files) need no grant.
* The serial port is opened here and only its handle is inherited
  (PROC_THREAD_ATTRIBUTE_HANDLE_LIST). The bridge adopts it through
  NEWCHIRP_SANDBOX_SERIAL_HANDLE; the container can't open devices itself.
* Job object: one process only, no child processes, no clipboard or desktop
  access, and the helper dies when this launcher exits or is killed.

Usage:
  python newchirp_win_sandbox.py --work DIR [--read-root DIR]...
      [--read-file FILE]... [--write-file FILE]... [--port COMn]
      -- PYTHON BRIDGE ARGS...
  python newchirp_win_sandbox.py --self-test

## Relationships

| Type | Target |
|------|--------|
| related | [SandboxError](/newchirp_win_sandbox/SandboxError.md) |
| related | [safe_windows_path](/newchirp_win_sandbox/safe_windows_path.md) |
| related | [safe_serial_port](/newchirp_win_sandbox/safe_serial_port.md) |
| related | [exposes_profile](/newchirp_win_sandbox/exposes_profile.md) |
| related | [child_environment](/newchirp_win_sandbox/child_environment.md) |
| related | [environment_block](/newchirp_win_sandbox/environment_block.md) |
| related | [parse_arguments](/newchirp_win_sandbox/parse_arguments.md) |
| related | [_win32](/newchirp_win_sandbox/win32.md) |
| related | [_container_sid](/newchirp_win_sandbox/container_sid.md) |
| related | [_sid_string](/newchirp_win_sandbox/sid_string.md) |
| related | [_dacl_allows](/newchirp_win_sandbox/dacl_allows.md) |
| related | [_icacls](/newchirp_win_sandbox/icacls.md) |
| related | [grant](/newchirp_win_sandbox/grant.md) |
| related | [revoke](/newchirp_win_sandbox/revoke.md) |
| related | [_open_port](/newchirp_win_sandbox/open_port.md) |
| related | [_inheritable](/newchirp_win_sandbox/inheritable.md) |
| related | [_job](/newchirp_win_sandbox/job.md) |
| related | [run_sandboxed](/newchirp_win_sandbox/run_sandboxed.md) |
| related | [self_test](/newchirp_win_sandbox/self_test.md) |
| related | [main](/newchirp_win_sandbox/main.md) |
