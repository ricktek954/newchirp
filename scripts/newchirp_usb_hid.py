# Copyright 2026 NewChirp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Minimal raw-report USB HID transport for HID-programmed radios.

The desktop bridge normally hands CHIRP a pyserial object. The Abbree
AR-8118 (and the Hiroyasu IC-980Pro, which uses the same software) is
programmed over a USB-C cable that enumerates as a vendor HID device
(product "ASER-471", manufacturer "ASER _HID"). Abbree's SF-8118 CPS sends
each command as one output report (report ID 0, payload zero padded) and
treats each input report as one complete reply (`Agr_HidWrite`,
`ShowRead`; see docs/ABBREE_AR8118_PROTOCOL.md).

No third-party package is needed: the operating system's own HID API is
used through ctypes (Linux hidraw, Windows hid.dll/setupapi, macOS
IOKit).
"""

import ctypes
import ctypes.util
import os
import select
import sys
import time


PORT_PREFIX = "usb-hid:"
DEFAULT_REPORT_LENGTH = 64
# These radios are not serial ports, so the dialout group does not help. The
# DEB, RPM and Pacman packages install linux/70-newchirp-radios.rules; the
# AppImage cannot.
LINUX_ACCESS_HELP = "https://newchirp.net/faq#linux-usb-radio"

# Product strings NewChirp may open, with the name shown in the port list.
KNOWN_PRODUCTS = {
    "ASER-471": "Abbree AR-8118 / Hiroyasu IC-980Pro USB programming "
                "interface (ASER-471)",
}


class HidError(Exception):
    pass


def port_for(product):
    return PORT_PREFIX + product


def product_for(port):
    text = str(port or "")
    if not text.startswith(PORT_PREFIX):
        raise HidError("%r is not a NewChirp USB HID port" % text)
    return text[len(PORT_PREFIX):]


# ---------------------------------------------------------------------------
# Report descriptor parsing (Linux exposes only the raw descriptor).


def output_report_length(descriptor):
    """Byte length of the report-ID-0 output report in a HID descriptor.

    Returns 0 when the descriptor has no unnumbered output report.
    """
    size = count = 0
    report_id = 0
    bits = {}
    index = 0
    data = bytes(descriptor)
    while index < len(data):
        prefix = data[index]
        if prefix == 0xFE:  # long item
            if index + 1 >= len(data):
                break
            index += 3 + data[index + 1]
            continue
        length = (0, 1, 2, 4)[prefix & 3]
        value = int.from_bytes(data[index + 1:index + 1 + length], "little")
        tag = prefix & 0xFC
        if tag == 0x74:
            size = value
        elif tag == 0x94:
            count = value
        elif tag == 0x84:
            report_id = value
        elif tag == 0x90:  # Output main item
            bits[report_id] = bits.get(report_id, 0) + size * count
        index += 1 + length
    return (bits.get(0, 0) + 7) // 8


# ---------------------------------------------------------------------------
# Linux: /dev/hidraw*


def _linux_devices():
    root = "/sys/class/hidraw"
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return []
    found = []
    for name in names:
        try:
            with open(os.path.join(root, name, "device", "uevent")) as handle:
                uevent = handle.read()
        except OSError:
            continue
        hid_name = ""
        for line in uevent.splitlines():
            if line.startswith("HID_NAME="):
                hid_name = line[len("HID_NAME="):]
        try:
            with open(os.path.join(root, name, "device",
                                   "report_descriptor"), "rb") as handle:
                descriptor = handle.read()
        except OSError:
            descriptor = b""
        found.append({
            "path": "/dev/" + name,
            "name": hid_name,
            "outputLength": output_report_length(descriptor),
        })
    return found


class _LinuxHid(object):
    def __init__(self, info):
        try:
            self._fd = os.open(info["path"], os.O_RDWR)
        except PermissionError:
            raise HidError(
                "Linux did not give NewChirp access to the radio's USB "
                "interface (%s). Unplug the radio's USB cable and plug it "
                "back in. If this message returns, follow the one-time "
                "steps at %s" % (info["path"], LINUX_ACCESS_HELP))
        self.output_length = info["outputLength"] or DEFAULT_REPORT_LENGTH

    def write_report(self, payload):
        os.write(self._fd, b"\x00" + payload)

    def read_report(self, timeout):
        ready, _, _ = select.select([self._fd], [], [], max(0.0, timeout))
        if not ready:
            return None
        return os.read(self._fd, 1024)

    def close(self):
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None


# ---------------------------------------------------------------------------
# Windows: setupapi + hid.dll


if sys.platform == "win32":  # pragma: no cover - exercised on Windows only
    from ctypes import wintypes

    class _GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                    ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

    class _SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD),
                    ("InterfaceClassGuid", _GUID),
                    ("Flags", wintypes.DWORD),
                    ("Reserved", ctypes.c_size_t)]

    class _HIDP_CAPS(ctypes.Structure):
        _fields_ = [("Usage", wintypes.USHORT),
                    ("UsagePage", wintypes.USHORT),
                    ("InputReportByteLength", wintypes.USHORT),
                    ("OutputReportByteLength", wintypes.USHORT),
                    ("FeatureReportByteLength", wintypes.USHORT),
                    ("Reserved", wintypes.USHORT * 17),
                    ("Rest", wintypes.USHORT * 10)]

    class _OVERLAPPED(ctypes.Structure):
        _fields_ = [("Internal", ctypes.c_size_t),
                    ("InternalHigh", ctypes.c_size_t),
                    ("Offset", wintypes.DWORD),
                    ("OffsetHigh", wintypes.DWORD),
                    ("hEvent", wintypes.HANDLE)]

    _GENERIC_READ = 0x80000000
    _GENERIC_WRITE = 0x40000000
    _FILE_SHARE_RW = 0x3
    _OPEN_EXISTING = 3
    _FILE_FLAG_OVERLAPPED = 0x40000000
    _INVALID_HANDLE = ctypes.c_void_p(-1).value
    _ERROR_IO_PENDING = 997
    _WAIT_OBJECT_0 = 0
    _DIGCF_PRESENT = 0x2
    _DIGCF_DEVICEINTERFACE = 0x10

    def _win_libs():
        hid = ctypes.WinDLL("hid")
        setup = ctypes.WinDLL("setupapi")
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        setup.SetupDiGetClassDevsW.restype = ctypes.c_void_p
        setup.SetupDiGetClassDevsW.argtypes = [
            ctypes.POINTER(_GUID), wintypes.LPCWSTR, wintypes.HWND,
            wintypes.DWORD]
        setup.SetupDiEnumDeviceInterfaces.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_GUID),
            wintypes.DWORD, ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA)]
        setup.SetupDiGetDeviceInterfaceDetailW.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
            ctypes.c_void_p, wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        setup.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CreateFileW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CreateEventW.restype = wintypes.HANDLE
        kernel.CreateEventW.argtypes = [
            ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.ReadFile.argtypes = [
            wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(_OVERLAPPED)]
        kernel.WriteFile.argtypes = kernel.ReadFile.argtypes
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.GetOverlappedResult.argtypes = [
            wintypes.HANDLE, ctypes.POINTER(_OVERLAPPED),
            ctypes.POINTER(wintypes.DWORD), wintypes.BOOL]
        kernel.CancelIo.argtypes = [wintypes.HANDLE]
        kernel.ResetEvent.argtypes = [wintypes.HANDLE]
        hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(_GUID)]
        hid.HidD_GetProductString.argtypes = [
            wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
        hid.HidD_GetPreparsedData.argtypes = [
            wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
        hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
        hid.HidP_GetCaps.argtypes = [ctypes.c_void_p,
                                     ctypes.POINTER(_HIDP_CAPS)]
        return hid, setup, kernel

    def _win_open(kernel, path, access):
        return kernel.CreateFileW(path, access, _FILE_SHARE_RW, None,
                                  _OPEN_EXISTING, _FILE_FLAG_OVERLAPPED, None)

    def _windows_devices():
        hid, setup, kernel = _win_libs()
        guid = _GUID()
        hid.HidD_GetHidGuid(ctypes.byref(guid))
        info = setup.SetupDiGetClassDevsW(
            ctypes.byref(guid), None, None,
            _DIGCF_PRESENT | _DIGCF_DEVICEINTERFACE)
        if not info or info == _INVALID_HANDLE:
            return []
        found = []
        try:
            index = 0
            while True:
                data = _SP_DEVICE_INTERFACE_DATA()
                data.cbSize = ctypes.sizeof(data)
                if not setup.SetupDiEnumDeviceInterfaces(
                        info, None, ctypes.byref(guid), index,
                        ctypes.byref(data)):
                    break
                index += 1
                needed = wintypes.DWORD()
                setup.SetupDiGetDeviceInterfaceDetailW(
                    info, ctypes.byref(data), None, 0, ctypes.byref(needed),
                    None)
                buffer = ctypes.create_string_buffer(needed.value + 8)
                # cbSize of SP_DEVICE_INTERFACE_DETAIL_DATA_W
                ctypes.cast(buffer, ctypes.POINTER(wintypes.DWORD))[0] = (
                    8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6)
                if not setup.SetupDiGetDeviceInterfaceDetailW(
                        info, ctypes.byref(data), buffer, needed, None, None):
                    continue
                path = ctypes.wstring_at(ctypes.addressof(buffer) + 4)
                handle = _win_open(kernel, path, 0)
                if handle in (None, _INVALID_HANDLE):
                    continue
                try:
                    text = ctypes.create_unicode_buffer(128)
                    name = ""
                    if hid.HidD_GetProductString(
                            handle, text, ctypes.sizeof(text)):
                        name = text.value
                    caps = _HIDP_CAPS()
                    preparsed = ctypes.c_void_p()
                    output_length = 0
                    if hid.HidD_GetPreparsedData(handle,
                                                 ctypes.byref(preparsed)):
                        hid.HidP_GetCaps(preparsed, ctypes.byref(caps))
                        hid.HidD_FreePreparsedData(preparsed)
                        # Windows lengths include the report ID byte.
                        output_length = max(
                            0, caps.OutputReportByteLength - 1)
                        input_length = caps.InputReportByteLength
                    else:
                        input_length = DEFAULT_REPORT_LENGTH + 1
                finally:
                    kernel.CloseHandle(handle)
                found.append({
                    "path": path,
                    "name": name,
                    "outputLength": output_length,
                    "inputLength": input_length,
                })
        finally:
            setup.SetupDiDestroyDeviceInfoList(info)
        return found

    class _WindowsHid(object):
        def __init__(self, info):
            self._hid, _setup, self._kernel = _win_libs()
            self._handle = _win_open(self._kernel, info["path"],
                                     _GENERIC_READ | _GENERIC_WRITE)
            if self._handle in (None, _INVALID_HANDLE):
                raise HidError(
                    "Windows could not open the radio's USB HID interface "
                    "(error %i). Close the Abbree software and try again."
                    % ctypes.get_last_error())
            self.output_length = (info["outputLength"]
                                  or DEFAULT_REPORT_LENGTH)
            self._input_length = max(2, info.get("inputLength") or 65)
            # Separate events: a read can stay pending while a command is
            # written (discard_input leaves one queued for the next reply).
            self._read_event = self._kernel.CreateEventW(
                None, True, False, None)
            self._write_event = self._kernel.CreateEventW(
                None, True, False, None)
            self._pending = None

        def _overlapped(self, event):
            self._kernel.ResetEvent(event)
            overlapped = _OVERLAPPED()
            overlapped.hEvent = event
            return overlapped

        def write_report(self, payload):
            data = ctypes.create_string_buffer(b"\x00" + payload,
                                               len(payload) + 1)
            overlapped = self._overlapped(self._write_event)
            done = wintypes.DWORD()
            if not self._kernel.WriteFile(self._handle, data, len(payload) + 1,
                                          ctypes.byref(done),
                                          ctypes.byref(overlapped)):
                if ctypes.get_last_error() != _ERROR_IO_PENDING:
                    raise HidError("USB HID write failed (error %i)"
                                   % ctypes.get_last_error())
                if self._kernel.WaitForSingleObject(
                        self._write_event, 5000) != _WAIT_OBJECT_0:
                    self._kernel.CancelIo(self._handle)
                    raise HidError("USB HID write timed out")
                self._kernel.GetOverlappedResult(
                    self._handle, ctypes.byref(overlapped),
                    ctypes.byref(done), False)

        def read_report(self, timeout):
            if self._pending is None:
                buffer = ctypes.create_string_buffer(self._input_length)
                overlapped = self._overlapped(self._read_event)
                done = wintypes.DWORD()
                if self._kernel.ReadFile(self._handle, buffer,
                                         self._input_length,
                                         ctypes.byref(done),
                                         ctypes.byref(overlapped)):
                    return buffer.raw[1:done.value]
                if ctypes.get_last_error() != _ERROR_IO_PENDING:
                    raise HidError("USB HID read failed (error %i)"
                                   % ctypes.get_last_error())
                self._pending = (buffer, overlapped)
            buffer, overlapped = self._pending
            wait = int(max(0.0, timeout) * 1000)
            if self._kernel.WaitForSingleObject(self._read_event,
                                                wait) != _WAIT_OBJECT_0:
                return None
            done = wintypes.DWORD()
            self._kernel.GetOverlappedResult(
                self._handle, ctypes.byref(overlapped), ctypes.byref(done),
                False)
            self._pending = None
            return buffer.raw[1:done.value]

        def close(self):
            if self._handle not in (None, _INVALID_HANDLE):
                if self._pending is not None:
                    self._kernel.CancelIo(self._handle)
                    self._pending = None
                self._kernel.CloseHandle(self._handle)
                self._kernel.CloseHandle(self._read_event)
                self._kernel.CloseHandle(self._write_event)
                self._handle = None


# ---------------------------------------------------------------------------
# macOS: IOKit IOHIDDevice


if sys.platform == "darwin":  # pragma: no cover - exercised on macOS only
    _REPORT_CALLBACK = ctypes.CFUNCTYPE(
        None, ctypes.c_void_p, ctypes.c_int32, ctypes.c_void_p,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_ubyte),
        ctypes.c_long)

    def _mac_libs():
        iokit = ctypes.CDLL(ctypes.util.find_library("IOKit"))
        cf = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
        vp = ctypes.c_void_p
        cf.CFStringCreateWithCString.restype = vp
        cf.CFStringCreateWithCString.argtypes = [vp, ctypes.c_char_p,
                                                 ctypes.c_uint32]
        cf.CFStringGetCString.argtypes = [vp, ctypes.c_char_p, ctypes.c_long,
                                          ctypes.c_uint32]
        cf.CFGetTypeID.argtypes = [vp]
        cf.CFGetTypeID.restype = ctypes.c_ulong
        cf.CFStringGetTypeID.restype = ctypes.c_ulong
        cf.CFNumberGetTypeID.restype = ctypes.c_ulong
        cf.CFNumberGetValue.argtypes = [vp, ctypes.c_int, vp]
        cf.CFSetGetCount.argtypes = [vp]
        cf.CFSetGetCount.restype = ctypes.c_long
        cf.CFSetGetValues.argtypes = [vp, ctypes.POINTER(vp)]
        cf.CFRelease.argtypes = [vp]
        cf.CFRetain.argtypes = [vp]
        cf.CFRetain.restype = vp
        cf.CFRunLoopGetCurrent.restype = vp
        cf.CFRunLoopRunInMode.argtypes = [vp, ctypes.c_double, ctypes.c_bool]
        cf.CFRunLoopRunInMode.restype = ctypes.c_int32
        iokit.IOHIDManagerCreate.restype = vp
        iokit.IOHIDManagerCreate.argtypes = [vp, ctypes.c_uint32]
        iokit.IOHIDManagerSetDeviceMatching.argtypes = [vp, vp]
        iokit.IOHIDManagerCopyDevices.restype = vp
        iokit.IOHIDManagerCopyDevices.argtypes = [vp]
        iokit.IOHIDDeviceGetProperty.restype = vp
        iokit.IOHIDDeviceGetProperty.argtypes = [vp, vp]
        iokit.IOHIDDeviceOpen.argtypes = [vp, ctypes.c_uint32]
        iokit.IOHIDDeviceOpen.restype = ctypes.c_int32
        iokit.IOHIDDeviceClose.argtypes = [vp, ctypes.c_uint32]
        iokit.IOHIDDeviceSetReport.argtypes = [
            vp, ctypes.c_int, ctypes.c_long, vp, ctypes.c_long]
        iokit.IOHIDDeviceSetReport.restype = ctypes.c_int32
        iokit.IOHIDDeviceRegisterInputReportCallback.argtypes = [
            vp, vp, ctypes.c_long, _REPORT_CALLBACK, vp]
        iokit.IOHIDDeviceScheduleWithRunLoop.argtypes = [vp, vp, vp]
        iokit.IOHIDDeviceUnscheduleFromRunLoop.argtypes = [vp, vp, vp]
        mode = ctypes.c_void_p.in_dll(cf, "kCFRunLoopDefaultMode")
        return iokit, cf, mode

    def _cfstr(cf, text):
        return cf.CFStringCreateWithCString(None, text.encode(), 0x08000100)

    def _mac_property(iokit, cf, device, key):
        name = _cfstr(cf, key)
        try:
            value = iokit.IOHIDDeviceGetProperty(device, name)
        finally:
            cf.CFRelease(name)
        if not value:
            return None
        kind = cf.CFGetTypeID(value)
        if kind == cf.CFStringGetTypeID():
            buffer = ctypes.create_string_buffer(256)
            if cf.CFStringGetCString(value, buffer, 256, 0x08000100):
                return buffer.value.decode("utf-8", errors="replace")
            return None
        if kind == cf.CFNumberGetTypeID():
            number = ctypes.c_int64()
            cf.CFNumberGetValue(value, 4, ctypes.byref(number))  # SInt64
            return number.value
        return None

    def _mac_scan():
        iokit, cf, _mode = _mac_libs()
        manager = iokit.IOHIDManagerCreate(None, 0)
        iokit.IOHIDManagerSetDeviceMatching(manager, None)
        devices = iokit.IOHIDManagerCopyDevices(manager)
        found = []
        if devices:
            count = cf.CFSetGetCount(devices)
            values = (ctypes.c_void_p * count)()
            cf.CFSetGetValues(devices, values)
            for device in values:
                found.append((device, {
                    "path": "",
                    "name": _mac_property(iokit, cf, device, "Product") or "",
                    "outputLength": _mac_property(
                        iokit, cf, device, "MaxOutputReportSize") or 0,
                    "inputLength": _mac_property(
                        iokit, cf, device, "MaxInputReportSize") or 0,
                }))
        return manager, devices, found

    def _mac_devices():
        iokit, cf, _mode = _mac_libs()
        manager, devices, found = _mac_scan()
        try:
            return [info for _device, info in found]
        finally:
            if devices:
                cf.CFRelease(devices)
            cf.CFRelease(manager)

    class _MacHid(object):
        def __init__(self, product):
            self._iokit, self._cf, self._mode = _mac_libs()
            self._manager, self._devices, found = _mac_scan()
            matches = [(device, info) for device, info in found
                       if info["name"] == product]
            if not matches:
                self._release()
                raise HidError("The %s USB HID interface is not connected"
                               % product)
            self._device, info = matches[0]
            self._cf.CFRetain(self._device)
            result = self._iokit.IOHIDDeviceOpen(self._device, 0)
            if result != 0:
                self._release()
                raise HidError(
                    "macOS could not open the %s USB HID interface "
                    "(IOReturn 0x%08x)" % (product, result & 0xFFFFFFFF))
            self.output_length = info["outputLength"] or DEFAULT_REPORT_LENGTH
            size = max(info["inputLength"] or 0, DEFAULT_REPORT_LENGTH)
            self._buffer = (ctypes.c_ubyte * size)()
            self._reports = []

            def received(_context, _result, _sender, _type, _report_id,
                         report, length):
                self._reports.append(bytes(report[:length]))

            self._callback = _REPORT_CALLBACK(received)
            self._loop = self._cf.CFRunLoopGetCurrent()
            self._iokit.IOHIDDeviceRegisterInputReportCallback(
                self._device, self._buffer, size, self._callback, None)
            self._iokit.IOHIDDeviceScheduleWithRunLoop(
                self._device, self._loop, self._mode)

        def _release(self):
            if self._devices:
                self._cf.CFRelease(self._devices)
                self._devices = None
            if self._manager:
                self._cf.CFRelease(self._manager)
                self._manager = None

        def write_report(self, payload):
            data = ctypes.create_string_buffer(payload, len(payload))
            result = self._iokit.IOHIDDeviceSetReport(
                self._device, 1, 0, data, len(payload))  # Output, ID 0
            if result != 0:
                raise HidError("USB HID write failed (IOReturn 0x%08x)"
                               % (result & 0xFFFFFFFF))

        def read_report(self, timeout):
            deadline = time.monotonic() + max(0.0, timeout)
            while not self._reports:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self._cf.CFRunLoopRunInMode(self._mode,
                                            min(remaining, 0.05), True)
            return self._reports.pop(0)

        def close(self):
            if self._device:
                self._iokit.IOHIDDeviceUnscheduleFromRunLoop(
                    self._device, self._loop, self._mode)
                self._iokit.IOHIDDeviceClose(self._device, 0)
                self._cf.CFRelease(self._device)
                self._device = None
            self._release()


# ---------------------------------------------------------------------------


def _platform_devices():
    if sys.platform.startswith("linux"):
        return _linux_devices()
    if sys.platform == "win32":
        return _windows_devices()
    if sys.platform == "darwin":
        return _mac_devices()
    return []


def _matches(info, product):
    name = info.get("name") or ""
    # Linux HID_NAME is "<manufacturer> <product>"; the others give the
    # product string alone.
    return name == product or name.endswith(" " + product)


def list_devices():
    """Known radio HID interfaces as bridge pseudo-port records."""
    try:
        devices = _platform_devices()
    except Exception:
        return []
    found = []
    for product, label in sorted(KNOWN_PRODUCTS.items()):
        if any(_matches(info, product) for info in devices):
            found.append({"port": port_for(product), "deviceName": label})
    return found


class HidTransport(object):
    """One radio HID interface: whole output reports, whole input reports.

    `write(payload)` sends one output report (report ID 0) with the payload
    zero padded to the report length. `read_report(timeout)` returns the
    next input report (without a report ID byte), or None on timeout.
    """

    def __init__(self, port, backend=None):
        self.port = port
        self.product = product_for(port)
        if backend is not None:
            self._backend = backend
        else:
            self._backend = self._open(self.product)
        self.output_length = self._backend.output_length
        self.timeout = 5.0

    @staticmethod
    def _open(product):
        if sys.platform == "darwin":
            return _MacHid(product)
        matches = [info for info in _platform_devices()
                   if _matches(info, product)]
        if not matches:
            raise HidError(
                "The %s USB HID programming interface is not connected. "
                "Turn the radio on, connect its USB-C data cable, and "
                "close the manufacturer's software." % product)
        if len(matches) > 1 and sys.platform.startswith("linux"):
            # One radio can expose more than one hidraw node only if it has
            # several HID interfaces; prefer one with an output report.
            with_output = [info for info in matches if info["outputLength"]]
            matches = with_output or matches
        if sys.platform == "win32":
            return _WindowsHid(matches[0])
        return _LinuxHid(matches[0])

    def write(self, payload):
        payload = bytes(payload)
        if len(payload) > self.output_length:
            raise HidError(
                "The USB HID frame is %i bytes; this interface accepts %i"
                % (len(payload), self.output_length))
        self._backend.write_report(
            payload + b"\x00" * (self.output_length - len(payload)))

    def read_report(self, timeout=None):
        return self._backend.read_report(
            self.timeout if timeout is None else timeout)

    def discard_input(self):
        while self._backend.read_report(0) is not None:
            pass

    def reset_input_buffer(self):
        self.discard_input()

    def reopen(self):
        """Close and open the interface again after a USB failure."""
        try:
            self._backend.close()
        except Exception:
            pass
        self._backend = self._open(self.product)
        self.output_length = self._backend.output_length

    def close(self):
        self._backend.close()
