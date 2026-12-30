# Windows: what to do next

Read this first when you pull the latest code on the Windows machine. It
lists only the open Windows work. When something is finished, delete it here
and record it in the driver ledger.

Last updated: 2026-12-30 (from the Mac)

## Start

```powershell
git status --short --branch
git pull --ff-only origin main
python scripts/driver_work.py show w-20261225-79d2
```

Do not lose local changes to make the pull work. If `git status` lists any,
look at them first.

## 1. Fix loading CHIRP modules (ledger `w-20261225-79d2`)

**Problem.** On every Windows version since 1.0.101, "Load driver" stops with
`Radio bridge failed with exit code -1073741502`. That is `0xC0000142`
(`STATUS_DLL_INIT_FAILED`): the sandboxed Python dies before it runs any
code. An owner hit it on 1.0.113 with the F4HWN 8.0.0 module (mailbox UID
1885). The module, radio and cable are not the cause.

**Code.** `scripts/newchirp_win_sandbox.py` (`run_sandboxed`), called from
`lib/services/module_sandbox.dart`.

**Most likely cause (from reading the code, not tested).** `python.exe` is a
console program and is started with `CREATE_NO_WINDOW` (`0x08000000`).
Windows then has to start `conhost.exe` for its hidden console. The sandbox
forbids child processes twice: the child-process policy (`0x0002000E`) and
the job's one-process limit. If the console can't start, Windows ends Python
with exactly this error.

**Steps**

1. Reproduce it:
   `python scripts\newchirp_win_sandbox.py --self-test`.
   The self-test currently hides the exit code behind "result.json not
   found". Make it print the exit code in hex.
2. Replace `CREATE_NO_WINDOW` with `DETACHED_PROCESS` (`0x00000008`) in the
   `CreateProcessW` flags, so no console is needed. The bridge talks through
   the inherited standard handles, so it should not need one. Run the
   self-test again.
3. If it still fails, try `pythonw.exe`, then turn off one limit at a time to
   find the cause: the job's UI limits, the job, the child-process policy.
   Process Monitor filtered on `python.exe` and `ACCESS DENIED` shows a
   missing file permission.
4. Turning a limit off is only for finding the cause. **Do not ship a version
   that allows network access, child processes or reading the user's files.**

**Done when all of these pass on Windows**

- `--self-test` prints `"ok": true` with the build Python and with the Python
  inside the installed app.
- `python test\windows_module_sandbox_test.py` and
  `flutter test test/module_sandbox_test.dart` pass.
- The installed app loads a CHIRP module and shows its radio in the list.
- A real radio can be read through that module.

Then record the result on `w-20261225-79d2` and `w-20261223-3931`. Two people
are waiting to hear: the owner in mailbox UID 1885 and forum topic 111. Draft
those replies, but send them only after Rick approves.

## 2. Next Windows version (only when Rick asks for a build)

Windows is at 1.0.113, so the next one is 1.0.114. The version in
`pubspec.yaml` and `lib/main.dart` is already 1.0.114 (macOS used it), so it
needs no bump. Follow "Release artifact
requirements" in `AGENTS.md`. New since 1.0.113:

- Icom IC-91/92AD: reading works again (every read used to fail).
- New experimental radios: Icom IC-V3500, KSUN UV125D.
- Wouxun KG-Q10G, confirmed on a radio; KG-Q10H settings (experimental).
- Zastone D500: channel writing, confirmed on a radio.
- UV-K1 F4HWN profile: factory firmware 7.00.x is now sent to the UV-K5
  model instead of the UV-K1.
- CHIRP module loading, if item 1 is finished.

Windows 1.0.114 is live (checked 2026-12-29), so the next one is 1.0.115. The
version in `pubspec.yaml` and `lib/main.dart` is already 1.0.115 (macOS used
it, live 2026-12-30), so it needs no bump. It also gets:

- Yaesu FTX-1, FT-991 and FT-991A: the read no longer gives up when the radio
  answers `?;` at the right speed (`w-20261229-b7f3`).
- Icom IC-41S: writing no longer hides the names of simplex channels.
- Retevis H777D: the write accepts `00` as well as `06`, as Retevis's does.
- KSUN UV125D: radios without their last channel pages can be read.
- Yaesu FT2D, FT3D, FT5D: a channel with an unknown squelch type now reads.
- Baofeng UV-9R Pro V2: waits for a late second reply (unproven on a radio).
- Radioddity TRIVOX is no longer experimental.

After publishing, run the live-version check and look at the download cards.
René (D500) and the KG-Q10G and IC-92AD owners were told the desktop app would
get these; `docs/ROADMAP.md` lists every promise. Emails need Rick's approval.

## 3. Installer signing (waiting, ledger `w-20261228-9188`)

The installer is unsigned, so Windows shows "Publisher: Unknown". The website
says the certificate is awaiting approval. Nothing to do until Rick has it;
`scripts/build_windows_installer.ps1` can already sign once it exists.
