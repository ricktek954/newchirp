"""Windows CHIRP module sandbox (ledger w-20261223-3931).

The AppContainer launch itself only runs on Windows: there this file also
runs the launcher's --self-test, which starts a probe inside the sandbox and
fails unless the network, the user profile, writes outside the work folder
and child processes are all blocked. On other systems the pure helpers and
the bridge's serial-handle shim are checked with fake Win32 calls.
"""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parent.parent


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


launcher = _load("newchirp_win_sandbox_test_launcher",
                 "scripts/newchirp_win_sandbox.py")
bridge = _load("newchirp_win_sandbox_test_bridge", "scripts/chirp_bridge.py")


class LauncherHelpersTest(unittest.TestCase):
    def test_paths_match_the_dart_check(self):
        good = [r"C:\Program Files\NewChirp\python",
                r"C:\Users\r\AppData\Local\Temp\newchirp-module-1"]
        bad = [r"C:", "C:\\", "relative\\x", r"\\server\share\x",
               r"\\?\C:\x", r"C:\a\..\b", r"C:\a\.\b", r"C:\a\\b",
               r"C:\a/b", 'C:\\a"b', "C:\\a\nb", r"C:\a|b", r"C:\a*b",
               "C:\\a\0b"]
        for path in good:
            self.assertTrue(launcher.safe_windows_path(path), path)
        for path in bad:
            self.assertFalse(launcher.safe_windows_path(path), path)

    def test_ports(self):
        self.assertTrue(launcher.safe_serial_port("COM1"))
        self.assertTrue(launcher.safe_serial_port("com12"))
        for port in ("COM0", "COM1000", r"\\.\COM3", "LPT1", "COM3:", ""):
            self.assertFalse(launcher.safe_serial_port(port), port)

    def test_profile_and_its_parents_are_never_shared(self):
        profile = r"C:\Users\Randy"
        self.assertTrue(launcher.exposes_profile(r"C:\Users", profile))
        self.assertTrue(launcher.exposes_profile(r"c:\users\randy\\", profile))
        self.assertFalse(launcher.exposes_profile(r"C:\Users\RandyX", profile))
        self.assertFalse(launcher.exposes_profile(
            r"C:\Users\Randy\AppData\Local\Temp\run", profile))

    def test_arguments_refuse_unsafe_input(self):
        base = ["--work", r"C:\Temp\w"]
        command = ["--", r"C:\py\python.exe", "bridge.py"]
        args = launcher.parse_arguments(
            base + ["--port", "COM4"] + command)
        self.assertEqual(args.command[0], r"C:\py\python.exe")
        self.assertEqual(args.port, "COM4")
        with self.assertRaises(launcher.SandboxError):
            launcher.parse_arguments(
                base + ["--port", r"\\.\PhysicalDrive0"] + command)
        with self.assertRaises(launcher.SandboxError):
            launcher.parse_arguments(
                base + ["--read-root", r"C:\Temp\..\Users"] + command)
        old = os.environ.get("USERPROFILE")
        os.environ["USERPROFILE"] = r"C:\Users\Randy"
        try:
            with self.assertRaises(launcher.SandboxError):
                launcher.parse_arguments(
                    base + ["--read-root", r"C:\Users"] + command)
        finally:
            if old is None:
                os.environ.pop("USERPROFILE")
            else:
                os.environ["USERPROFILE"] = old

    def test_child_environment_is_private(self):
        env = launcher.child_environment(
            r"C:\Temp\w", r"C:\py\python.exe", r"C:\Windows", "com4", 0x1A4)
        for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
                    "TEMP", "TMP"):
            self.assertEqual(env[key], r"C:\Temp\w")
        self.assertEqual(env["PATH"], r"C:\py;C:\Windows\System32")
        self.assertEqual(env[launcher.SERIAL_PORT_ENV], "COM4")
        self.assertEqual(env[launcher.SERIAL_HANDLE_ENV], "420")
        self.assertNotIn("PYTHONPATH", env)
        block = launcher.environment_block({"b": "2", "A": "1"})
        self.assertEqual(block, "A=1\0b=2\0\0")


class _FakeWin32:
    INVALID_HANDLE_VALUE = -1

    def __init__(self):
        self.opened = []

    def CreateFile(self, name, *args):
        self.opened.append(name)
        return 77


class _FakeKernel32:
    def __init__(self, succeed=True):
        self.duplicated = []
        self.succeed = succeed

    def GetCurrentProcess(self):
        return -1

    def DuplicateHandle(self, source_process, handle, target_process,
                        target, access, inherit, options):
        self.duplicated.append((handle, inherit, options))
        if not self.succeed:
            return 0
        target._obj.value = 500 + len(self.duplicated)
        return 1


class BridgeSerialShimTest(unittest.TestCase):
    def test_not_installed_without_the_sandbox(self):
        self.assertFalse(bridge.adopt_sandbox_serial_handle(
            environ={}, win32=_FakeWin32(), kernel32=_FakeKernel32()))
        self.assertFalse(bridge.adopt_sandbox_serial_handle(
            environ={bridge.SANDBOX_SERIAL_HANDLE_ENV: "12",
                     bridge.SANDBOX_SERIAL_PORT_ENV: "LPT1"},
            win32=_FakeWin32(), kernel32=_FakeKernel32()))

    def test_named_port_gets_a_fresh_duplicate_each_open(self):
        win32 = _FakeWin32()
        kernel32 = _FakeKernel32()
        self.assertTrue(bridge.adopt_sandbox_serial_handle(
            environ={bridge.SANDBOX_SERIAL_HANDLE_ENV: "420",
                     bridge.SANDBOX_SERIAL_PORT_ENV: "COM4"},
            win32=win32, kernel32=kernel32))
        first = win32.CreateFile("COM4", 0, 0, None, 3, 0, 0)
        second = win32.CreateFile("\\\\.\\com4", 0, 0, None, 3, 0, 0)
        self.assertEqual((first, second), (501, 502))
        self.assertEqual(kernel32.duplicated,
                         [(420, False, 2), (420, False, 2)])
        # Any other name goes to the real CreateFile (which the container
        # then refuses).
        self.assertEqual(win32.CreateFile("COM5", 0), 77)
        self.assertEqual(win32.opened, ["COM5"])

    def test_failed_duplicate_reads_as_invalid_handle(self):
        win32 = _FakeWin32()
        bridge.adopt_sandbox_serial_handle(
            environ={bridge.SANDBOX_SERIAL_HANDLE_ENV: "420",
                     bridge.SANDBOX_SERIAL_PORT_ENV: "COM4"},
            win32=win32, kernel32=_FakeKernel32(succeed=False))
        self.assertEqual(win32.CreateFile("COM4"), -1)


@unittest.skipUnless(os.name == "nt", "AppContainer exists only on Windows")
class WindowsSandboxSelfTest(unittest.TestCase):
    def test_sandbox_blocks_network_profile_and_processes(self):
        result = subprocess.run(
            [sys.executable, "-I", "-B",
             str(ROOT / "scripts/newchirp_win_sandbox.py"), "--self-test"],
            capture_output=True, text=True, timeout=120)
        report = json.loads(result.stdout)
        self.assertTrue(report["ok"], json.dumps(report, indent=2))


if __name__ == "__main__":
    unittest.main()
