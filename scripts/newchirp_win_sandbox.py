# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Run the CHIRP bridge inside a Windows AppContainer for a user module.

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
"""

import argparse
import ntpath
import os
import re
import shutil
import subprocess
import sys
import tempfile

CONTAINER_NAME = "NewChirp.ModuleSandbox"
CONTAINER_DISPLAY = "NewChirp CHIRP module sandbox"
ALL_APPLICATION_PACKAGES = "S-1-15-2-1"
SERIAL_HANDLE_ENV = "NEWCHIRP_SANDBOX_SERIAL_HANDLE"
SERIAL_PORT_ENV = "NEWCHIRP_SANDBOX_SERIAL_PORT"

_PORT_PATTERN = re.compile(r"^COM[1-9][0-9]{0,2}$", re.IGNORECASE)
_BAD_PATH_CHARS = set('"*?<>|\r\n\0')


class SandboxError(Exception):
    """A readable reason the sandbox could not start."""


def safe_windows_path(path):
    r"""True for an absolute drive path (C:\...) without tricks.

    Rejects relative paths, UNC and \\?\ prefixes, drive roots, "." or ".."
    parts, forward slashes and characters icacls or CreateProcess would
    interpret.
    """
    if not isinstance(path, str) or len(path) < 4:
        return False
    if not re.match(r"^[A-Za-z]:\\", path):
        return False
    if "/" in path or any(char in _BAD_PATH_CHARS for char in path):
        return False
    parts = path[3:].split("\\")
    if any(part in ("", ".", "..") for part in parts):
        return False
    return True


def safe_serial_port(port):
    """True for COM1..COM999."""
    return bool(_PORT_PATTERN.match(port or ""))


def exposes_profile(root, profile):
    """True when root is the user's profile folder or one of its parents."""
    if not profile:
        return False
    root = root.rstrip("\\").lower()
    profile = profile.rstrip("\\").lower()
    return profile == root or profile.startswith(root + "\\")


def child_environment(work, python, system_root, port=None, handle=None):
    """Environment for the sandboxed helper; nothing from the user's own."""
    python_dir = ntpath.dirname(python)
    env = {
        "SystemRoot": system_root,
        "windir": system_root,
        "HOME": work,
        "USERPROFILE": work,
        "APPDATA": work,
        "LOCALAPPDATA": work,
        "TEMP": work,
        "TMP": work,
        "PATH": ";".join([python_dir, system_root + "\\System32"]),
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
    }
    if port is not None and handle is not None:
        env[SERIAL_PORT_ENV] = port.upper()
        env[SERIAL_HANDLE_ENV] = str(int(handle))
    return env


def environment_block(env):
    """CREATE_UNICODE_ENVIRONMENT block: sorted NAME=value, NUL-separated."""
    items = sorted(env.items(), key=lambda item: item[0].upper())
    return "".join("%s=%s\0" % (key, value) for key, value in items) + "\0"


def parse_arguments(argv):
    parser = argparse.ArgumentParser(prog="newchirp_win_sandbox")
    parser.add_argument("--work")
    parser.add_argument("--read-root", action="append", default=[])
    parser.add_argument("--read-file", action="append", default=[])
    parser.add_argument("--write-file", action="append", default=[])
    parser.add_argument("--port")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if args.command and args.command[0] == "--":
        args.command = args.command[1:]
    if args.self_test:
        return args
    if not args.work or not args.command:
        parser.error("--work and a command after -- are required")
    for path in [
        args.work,
        *args.read_root,
        *args.read_file,
        *args.write_file,
        args.command[0],
    ]:
        if not safe_windows_path(path):
            raise SandboxError(
                "NewChirp cannot load a CHIRP module because a file path is "
                "not safe to place in the sandbox."
            )
    profile = os.environ.get("USERPROFILE", "")
    for root in args.read_root:
        if exposes_profile(root, profile):
            raise SandboxError(
                "NewChirp cannot load a CHIRP module because a folder it "
                "would share with the sandbox contains your user folder."
            )
    if args.port is not None and not safe_serial_port(args.port):
        raise SandboxError(
            "NewChirp cannot load a CHIRP module because the selected port "
            "is not a single radio serial device."
        )
    return args


# ---------------------------------------------------------------------------
# Win32 (only imported on Windows)


def _win32():
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    userenv = ctypes.WinDLL("userenv", use_last_error=True)

    class SID_AND_ATTRIBUTES(ctypes.Structure):
        _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wintypes.DWORD)]

    class SECURITY_CAPABILITIES(ctypes.Structure):
        _fields_ = [
            ("AppContainerSid", ctypes.c_void_p),
            ("Capabilities", ctypes.POINTER(SID_AND_ATTRIBUTES)),
            ("CapabilityCount", wintypes.DWORD),
            ("Reserved", wintypes.DWORD),
        ]

    class STARTUPINFOW(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("lpReserved", wintypes.LPWSTR),
            ("lpDesktop", wintypes.LPWSTR),
            ("lpTitle", wintypes.LPWSTR),
            ("dwX", wintypes.DWORD),
            ("dwY", wintypes.DWORD),
            ("dwXSize", wintypes.DWORD),
            ("dwYSize", wintypes.DWORD),
            ("dwXCountChars", wintypes.DWORD),
            ("dwYCountChars", wintypes.DWORD),
            ("dwFillAttribute", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("wShowWindow", wintypes.WORD),
            ("cbReserved2", wintypes.WORD),
            ("lpReserved2", ctypes.c_void_p),
            ("hStdInput", wintypes.HANDLE),
            ("hStdOutput", wintypes.HANDLE),
            ("hStdError", wintypes.HANDLE),
        ]

    class STARTUPINFOEXW(ctypes.Structure):
        _fields_ = [
            ("StartupInfo", STARTUPINFOW),
            ("lpAttributeList", ctypes.c_void_p),
        ]

    class PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("hProcess", wintypes.HANDLE),
            ("hThread", wintypes.HANDLE),
            ("dwProcessId", wintypes.DWORD),
            ("dwThreadId", wintypes.DWORD),
        ]

    class SECURITY_ATTRIBUTES(ctypes.Structure):
        _fields_ = [
            ("nLength", wintypes.DWORD),
            ("lpSecurityDescriptor", ctypes.c_void_p),
            ("bInheritHandle", wintypes.BOOL),
        ]

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(name, ctypes.c_ulonglong) for name in (
            "ReadOperationCount", "WriteOperationCount",
            "OtherOperationCount", "ReadTransferCount",
            "WriteTransferCount", "OtherTransferCount")]

    class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_longlong),
            ("PerJobUserTimeLimit", ctypes.c_longlong),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    class ACL_SIZE_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("AceCount", wintypes.DWORD),
            ("AclBytesInUse", wintypes.DWORD),
            ("AclBytesFree", wintypes.DWORD),
        ]

    class ACE_HEADER(ctypes.Structure):
        _fields_ = [
            ("AceType", ctypes.c_ubyte),
            ("AceFlags", ctypes.c_ubyte),
            ("AceSize", wintypes.WORD),
        ]

    class ACCESS_ALLOWED_ACE(ctypes.Structure):
        _fields_ = [
            ("Header", ACE_HEADER),
            ("Mask", wintypes.DWORD),
            ("SidStart", wintypes.DWORD),
        ]

    userenv.CreateAppContainerProfile.argtypes = [
        wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)]
    userenv.CreateAppContainerProfile.restype = ctypes.c_long
    userenv.DeriveAppContainerSidFromAppContainerName.argtypes = [
        wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]
    userenv.DeriveAppContainerSidFromAppContainerName.restype = ctypes.c_long
    advapi32.ConvertSidToStringSidW.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
    advapi32.ConvertStringSidToSidW.argtypes = [
        wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]
    advapi32.EqualSid.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    advapi32.FreeSid.argtypes = [ctypes.c_void_p]
    advapi32.GetNamedSecurityInfoW.argtypes = [
        wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD,
        ctypes.c_void_p, ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p)]
    advapi32.GetNamedSecurityInfoW.restype = wintypes.DWORD
    advapi32.GetAclInformation.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_int]
    advapi32.GetAce.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)]
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
    kernel32.GetStdHandle.restype = wintypes.HANDLE
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.DuplicateHandle.argtypes = [
        wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE,
        ctypes.POINTER(wintypes.HANDLE), wintypes.DWORD, wintypes.BOOL,
        wintypes.DWORD]
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.InitializeProcThreadAttributeList.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(ctypes.c_size_t)]
    kernel32.UpdateProcThreadAttribute.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, ctypes.c_size_t, ctypes.c_void_p,
        ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
    kernel32.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
    kernel32.CreateProcessW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
        wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
        ctypes.c_void_p, ctypes.POINTER(PROCESS_INFORMATION)]
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.AssignProcessToJobObject.argtypes = [
        wintypes.HANDLE, wintypes.HANDLE]
    kernel32.ResumeThread.argtypes = [wintypes.HANDLE]
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.GetExitCodeProcess.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]

    return type("Win32", (), dict(
        ctypes=ctypes, wintypes=wintypes, kernel32=kernel32,
        advapi32=advapi32, userenv=userenv,
        SECURITY_CAPABILITIES=SECURITY_CAPABILITIES,
        STARTUPINFOEXW=STARTUPINFOEXW, STARTUPINFOW=STARTUPINFOW,
        PROCESS_INFORMATION=PROCESS_INFORMATION,
        SECURITY_ATTRIBUTES=SECURITY_ATTRIBUTES,
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION=(
            JOBOBJECT_EXTENDED_LIMIT_INFORMATION),
        ACL_SIZE_INFORMATION=ACL_SIZE_INFORMATION,
        ACCESS_ALLOWED_ACE=ACCESS_ALLOWED_ACE,
    ))


_HRESULT_ALREADY_EXISTS = -2147024713  # HRESULT_FROM_WIN32(ERROR_ALREADY_EXISTS)


def _container_sid(w):
    """The AppContainer SID (created once per user, then derived)."""
    sid = w.ctypes.c_void_p()
    result = w.userenv.CreateAppContainerProfile(
        CONTAINER_NAME, CONTAINER_DISPLAY, CONTAINER_DISPLAY, None, 0,
        w.ctypes.byref(sid))
    if result == _HRESULT_ALREADY_EXISTS:
        result = w.userenv.DeriveAppContainerSidFromAppContainerName(
            CONTAINER_NAME, w.ctypes.byref(sid))
    if result != 0 or not sid.value:
        raise SandboxError(
            "NewChirp cannot load a CHIRP module because Windows could not "
            "create its AppContainer sandbox (0x%08X)." % (result & 0xFFFFFFFF))
    return sid


def _sid_string(w, sid):
    text = w.wintypes.LPWSTR()
    if not w.advapi32.ConvertSidToStringSidW(sid, w.ctypes.byref(text)):
        raise SandboxError("NewChirp could not read its sandbox identity.")
    try:
        return text.value
    finally:
        w.kernel32.LocalFree(w.ctypes.cast(text, w.ctypes.c_void_p))


def _dacl_allows(w, path, sid_strings):
    """True when the path's DACL has an allow entry for any of the SIDs."""
    wanted = []
    for value in sid_strings:
        sid = w.ctypes.c_void_p()
        if w.advapi32.ConvertStringSidToSidW(value, w.ctypes.byref(sid)):
            wanted.append(sid)
    dacl = w.ctypes.c_void_p()
    descriptor = w.ctypes.c_void_p()
    try:
        # SE_FILE_OBJECT = 1, DACL_SECURITY_INFORMATION = 4
        if w.advapi32.GetNamedSecurityInfoW(
                path, 1, 4, None, None, w.ctypes.byref(dacl), None,
                w.ctypes.byref(descriptor)) != 0 or not dacl.value:
            return False
        info = w.ACL_SIZE_INFORMATION()
        # AclSizeInformation = 2
        if not w.advapi32.GetAclInformation(
                dacl, w.ctypes.byref(info), w.ctypes.sizeof(info), 2):
            return False
        for index in range(info.AceCount):
            ace = w.ctypes.c_void_p()
            if not w.advapi32.GetAce(dacl, index, w.ctypes.byref(ace)):
                continue
            allowed = w.ctypes.cast(
                ace, w.ctypes.POINTER(w.ACCESS_ALLOWED_ACE)).contents
            if allowed.Header.AceType != 0:  # ACCESS_ALLOWED_ACE_TYPE
                continue
            ace_sid = ace.value + w.ACCESS_ALLOWED_ACE.SidStart.offset
            for sid in wanted:
                if w.advapi32.EqualSid(ace_sid, sid):
                    return True
        return False
    finally:
        if descriptor.value:
            w.kernel32.LocalFree(descriptor)
        for sid in wanted:
            w.kernel32.LocalFree(sid)


def _icacls(arguments):
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    return subprocess.run(
        [system_root + r"\System32\icacls.exe", *arguments, "/Q"],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        creationflags=0x08000000)  # CREATE_NO_WINDOW


def grant(w, sid_text, path, rights, folder, required):
    """Give the container [rights] (RX or M) on [path].

    Read folders that already allow ALL APPLICATION PACKAGES or this
    container are left alone, so a Program Files install needs no change and
    a per-user install is only granted once.
    """
    if rights == "RX" and _dacl_allows(
            w, path, [sid_text, ALL_APPLICATION_PACKAGES]):
        return
    spec = "(OI)(CI)(%s)" % rights if folder else "(%s)" % rights
    result = _icacls([path, "/grant", "*%s:%s" % (sid_text, spec)])
    if result.returncode != 0 and required:
        raise SandboxError(
            "NewChirp cannot load a CHIRP module because it could not give "
            "the sandbox access to %s." % path)


def revoke(sid_text, path):
    _icacls([path, "/remove:g", "*%s" % sid_text])


def _open_port(w, port):
    attributes = w.SECURITY_ATTRIBUTES(
        w.ctypes.sizeof(w.SECURITY_ATTRIBUTES), None, True)
    handle = w.kernel32.CreateFileW(
        "\\\\.\\" + port.upper(),
        0x80000000 | 0x40000000,  # GENERIC_READ | GENERIC_WRITE
        0, w.ctypes.byref(attributes), 3,  # OPEN_EXISTING
        0x80 | 0x40000000,  # FILE_ATTRIBUTE_NORMAL | FILE_FLAG_OVERLAPPED
        None)
    if handle in (None, w.wintypes.HANDLE(-1).value):
        error = w.ctypes.get_last_error()
        raise SandboxError(
            "could not open port %r: %s" % (
                port, w.ctypes.FormatError(error).strip()))
    return handle


def _inheritable(w, handle):
    if not handle or handle == w.wintypes.HANDLE(-1).value:
        return None
    process = w.kernel32.GetCurrentProcess()
    copy = w.wintypes.HANDLE()
    # DUPLICATE_SAME_ACCESS = 2
    if not w.kernel32.DuplicateHandle(
            process, handle, process, w.ctypes.byref(copy), 0, True, 2):
        return None
    return copy.value


def _job(w):
    job = w.kernel32.CreateJobObjectW(None, None)
    if not job:
        raise SandboxError("NewChirp could not create the sandbox job.")
    limits = w.JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    basic = limits.BasicLimitInformation
    # ACTIVE_PROCESS | DIE_ON_UNHANDLED_EXCEPTION | KILL_ON_JOB_CLOSE
    basic.LimitFlags = 0x8 | 0x400 | 0x2000
    basic.ActiveProcessLimit = 1
    # JobObjectExtendedLimitInformation = 9
    if not w.kernel32.SetInformationJobObject(
            job, 9, w.ctypes.byref(limits), w.ctypes.sizeof(limits)):
        raise SandboxError("NewChirp could not limit the sandbox job.")
    # JobObjectBasicUIRestrictions = 4: no clipboard, desktop, global atoms,
    # display settings, exit-windows, handles or system parameters.
    ui = w.wintypes.DWORD(0xFF)
    w.kernel32.SetInformationJobObject(
        job, 4, w.ctypes.byref(ui), w.ctypes.sizeof(ui))
    return job


def run_sandboxed(args):
    """Start the command in the AppContainer and return its exit code."""
    w = _win32()
    ctypes = w.ctypes
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    sid = _container_sid(w)
    sid_text = _sid_string(w, sid)
    temporary = []
    handles = []
    try:
        grant(w, sid_text, args.work, "M", folder=True, required=True)
        python = args.command[0]
        profile = os.environ.get("USERPROFILE", "")
        for root in [ntpath.dirname(python), *args.read_root]:
            if exposes_profile(root, profile) or not safe_windows_path(root):
                continue
            grant(w, sid_text, root, "RX", folder=True, required=False)
        for path in args.read_file:
            grant(w, sid_text, path, "RX", folder=False, required=True)
            temporary.append(path)
        for path in args.write_file:
            grant(w, sid_text, path, "M", folder=False, required=True)
            temporary.append(path)

        port_handle = None
        if args.port:
            port_handle = _open_port(w, args.port)
            handles.append(port_handle)
        std = []
        for number in (-10, -11, -12):  # STD_INPUT/OUTPUT/ERROR_HANDLE
            copy = _inheritable(w, w.kernel32.GetStdHandle(number))
            std.append(copy)
            if copy:
                handles.append(copy)

        inherit = [handle for handle in [*std, port_handle] if handle]
        inherit = list(dict.fromkeys(inherit))
        handle_array = (w.wintypes.HANDLE * len(inherit))(*inherit)

        size = ctypes.c_size_t()
        w.kernel32.InitializeProcThreadAttributeList(
            None, 3, 0, ctypes.byref(size))
        attribute_buffer = ctypes.create_string_buffer(size.value)
        if not w.kernel32.InitializeProcThreadAttributeList(
                attribute_buffer, 3, 0, ctypes.byref(size)):
            raise SandboxError("NewChirp could not prepare the sandbox.")
        try:
            capabilities = w.SECURITY_CAPABILITIES(sid.value, None, 0, 0)
            # PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES
            if not w.kernel32.UpdateProcThreadAttribute(
                    attribute_buffer, 0, 0x00020009,
                    ctypes.byref(capabilities), ctypes.sizeof(capabilities),
                    None, None):
                raise SandboxError("NewChirp could not prepare the sandbox.")
            # PROC_THREAD_ATTRIBUTE_HANDLE_LIST: only these handles inherit.
            if inherit and not w.kernel32.UpdateProcThreadAttribute(
                    attribute_buffer, 0, 0x00020002, handle_array,
                    ctypes.sizeof(handle_array), None, None):
                raise SandboxError("NewChirp could not prepare the sandbox.")
            # PROC_THREAD_ATTRIBUTE_CHILD_PROCESS_POLICY: no child processes
            # (Windows 10 1607+; the job's one-process limit also holds).
            restricted = w.wintypes.DWORD(1)
            w.kernel32.UpdateProcThreadAttribute(
                attribute_buffer, 0, 0x0002000E, ctypes.byref(restricted),
                ctypes.sizeof(restricted), None, None)

            startup = w.STARTUPINFOEXW()
            startup.StartupInfo.cb = ctypes.sizeof(startup)
            startup.StartupInfo.dwFlags = 0x100  # STARTF_USESTDHANDLES
            startup.StartupInfo.hStdInput = std[0]
            startup.StartupInfo.hStdOutput = std[1]
            startup.StartupInfo.hStdError = std[2]
            startup.lpAttributeList = ctypes.cast(
                attribute_buffer, ctypes.c_void_p)

            env = child_environment(
                args.work, python, system_root, args.port, port_handle)
            env_buffer = ctypes.create_unicode_buffer(environment_block(env))
            command_line = ctypes.create_unicode_buffer(
                subprocess.list2cmdline(args.command))
            info = w.PROCESS_INFORMATION()
            # EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT |
            # CREATE_SUSPENDED | CREATE_NO_WINDOW
            flags = 0x00080000 | 0x400 | 0x4 | 0x08000000
            if not w.kernel32.CreateProcessW(
                    python, command_line, None, None, True, flags,
                    env_buffer, args.work, ctypes.byref(startup),
                    ctypes.byref(info)):
                error = ctypes.get_last_error()
                raise SandboxError(
                    "NewChirp could not start the CHIRP module sandbox (%s)."
                    % ctypes.FormatError(error).strip())
        finally:
            w.kernel32.DeleteProcThreadAttributeList(attribute_buffer)

        handles.extend([info.hProcess, info.hThread])
        job = _job(w)
        handles.append(job)
        if not w.kernel32.AssignProcessToJobObject(job, info.hProcess):
            w.kernel32.TerminateProcess(info.hProcess, 1)
            raise SandboxError("NewChirp could not confine the sandbox.")
        # Our copies of the port and std handles stay open until the helper
        # exits; the job closes with us, which kills the helper.
        w.kernel32.ResumeThread(info.hThread)
        w.kernel32.WaitForSingleObject(info.hProcess, 0xFFFFFFFF)
        code = w.wintypes.DWORD()
        w.kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        return code.value
    finally:
        for handle in handles:
            if handle:
                w.kernel32.CloseHandle(handle)
        for path in temporary:
            revoke(sid_text, path)
        w.advapi32.FreeSid(sid)


# ---------------------------------------------------------------------------
# Self-test: proves the sandbox's limits on this Windows machine.

_PROBE = r'''
import json, os, socket, subprocess, sys
results = {}
def attempt(name, action):
    try:
        action()
        results[name] = "allowed"
    except Exception as exc:
        results[name] = "blocked: %s" % exc.__class__.__name__
work = os.environ["TEMP"]
def write_work():
    with open(os.path.join(work, "probe.txt"), "w") as handle:
        handle.write("ok")
attempt("write_work_folder", write_work)
attempt("read_user_profile", lambda: os.listdir(sys.argv[1]))
attempt("read_user_file", lambda: open(sys.argv[2], "rb").read())
attempt("write_outside", lambda: open(sys.argv[3], "w").write("x"))
attempt("network", lambda: socket.create_connection(("1.1.1.1", 443), 3))
attempt("loopback", lambda: socket.create_connection(("127.0.0.1", 135), 3))
attempt("dns", lambda: socket.getaddrinfo("newchirp.net", 443))
attempt("child_process", lambda: subprocess.run(
    [os.path.join(os.environ["SystemRoot"], "System32", "cmd.exe"),
     "/c", "exit 0"], check=True, timeout=10))
print(json.dumps(results))
'''

_SELF_TEST_EXPECTED = {
    "write_work_folder": "allowed",
    "read_user_profile": "blocked",
    "read_user_file": "blocked",
    "write_outside": "blocked",
    "network": "blocked",
    "loopback": "blocked",
    "dns": "blocked",
    "child_process": "blocked",
}


def self_test():
    """Run a probe inside the sandbox; exit 0 only if every limit holds."""
    import json

    profile = os.environ.get("USERPROFILE", "")
    secret_dir = tempfile.mkdtemp(prefix="newchirp-sandbox-secret-",
                                  dir=profile or None)
    secret = os.path.join(secret_dir, "secret.txt")
    with open(secret, "w") as handle:
        handle.write("private")
    outside = os.path.join(secret_dir, "written.txt")
    work = tempfile.mkdtemp(prefix="newchirp-module-")
    probe = os.path.join(work, "probe.py")
    with open(probe, "w") as handle:
        handle.write(_PROBE)
    output = os.path.join(work, "result.json")
    python = os.path.realpath(sys.executable)
    runner = os.path.join(work, "runner.py")
    with open(runner, "w") as handle:
        handle.write(
            "import runpy, sys, io, contextlib\n"
            "buffer = io.StringIO()\n"
            "with contextlib.redirect_stdout(buffer):\n"
            "    sys.argv = sys.argv[1:]\n"
            "    runpy.run_path(sys.argv[0], run_name='__main__')\n"
            "open(%r, 'w').write(buffer.getvalue())\n" % output)
    args = argparse.Namespace(
        work=work, read_root=[ntpath.dirname(python)], read_file=[],
        write_file=[], port=None,
        command=[python, "-I", runner, probe, profile, secret, outside])
    try:
        code = run_sandboxed(args)
        with open(output) as handle:
            results = json.loads(handle.read())
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1
    finally:
        shutil.rmtree(secret_dir, ignore_errors=True)
        shutil.rmtree(work, ignore_errors=True)
    failures = {
        name: results.get(name)
        for name, expected in _SELF_TEST_EXPECTED.items()
        if not str(results.get(name, "")).startswith(expected)
    }
    print(json.dumps({
        "ok": not failures and code == 0,
        "exitCode": code,
        "results": results,
        "failures": failures,
    }, indent=2))
    return 0 if not failures and code == 0 else 1


def main(argv=None):
    if os.name != "nt":
        sys.stderr.write("newchirp_win_sandbox only runs on Windows.\n")
        return 2
    try:
        args = parse_arguments(sys.argv[1:] if argv is None else argv)
        if args.self_test:
            return self_test()
        return run_sandboxed(args)
    except SandboxError as exc:
        sys.stderr.write("%s\n" % exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
