# newchirp_win_sandbox

## Classs

- [SandboxError](SandboxError.md) — A readable reason the sandbox could not start.

## Functions

- [_container_sid](container_sid.md) — The AppContainer SID (created once per user, then derived).
- [_dacl_allows](dacl_allows.md) — True when the path's DACL has an allow entry for any of the SIDs.
- [_icacls](icacls.md)
- [_inheritable](inheritable.md)
- [_job](job.md)
- [_open_port](open_port.md)
- [_sid_string](sid_string.md)
- [_win32](win32.md)
- [child_environment](child_environment.md) — Environment for the sandboxed helper; nothing from the user's own.
- [environment_block](environment_block.md) — CREATE_UNICODE_ENVIRONMENT block: sorted NAME=value, NUL-separated.
- [exposes_profile](exposes_profile.md) — True when root is the user's profile folder or one of its parents.
- [grant](grant.md) — Give the container [rights] (RX or M) on [path].
- [main](main.md)
- [parse_arguments](parse_arguments.md)
- [revoke](revoke.md)
- [run_sandboxed](run_sandboxed.md) — Start the command in the AppContainer and return its exit code.
- [safe_serial_port](safe_serial_port.md) — True for COM1..COM999.
- [safe_windows_path](safe_windows_path.md) — True for an absolute drive path (C:\...) without tricks.
- [self_test](self_test.md) — Run a probe inside the sandbox; exit 0 only if every limit holds.
