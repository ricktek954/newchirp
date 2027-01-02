#!/usr/bin/env python3
"""Small JSON boundary between NewChirp and the audited CHIRP driver tree."""
import argparse
import builtins
import csv
import glob
import importlib.machinery
import importlib.util
import json
import logging
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
import warnings
PROGRESS_PREFIX = "__NEWCHIRP_PROGRESS__ "
RADIO_TRACE_MARKER = "\n\nRadio communication trace:\n"
_UVK5_HELLO_XOR = bytes.fromhex(
    "16 6c 14 e6 2e 91 0d 40 21 35 d5 40 13 03 e9 80"
)
_FIRMWARE_METADATA_KEYS = (
    "uvk5_firmware",
    "f4hwn_firmware",
    "dm32uv_firmware",
    "tk11_firmware_version",
    "ha1g_firmware",
    "tkx80_ver",
    "firmware",
    "firmware_version",
    "fw_version",
)


def uvk5_firmware_from_hello(reply):
    """Decode the UV-K5 hello reply without trusting non-printable bytes."""
    if (
        not isinstance(reply, (bytes, bytearray))
        or len(reply) < 20
        or bytes(reply[:2]) != b"\xab\xcd"
    ):
        return None
    body_length = int.from_bytes(reply[2:4], "little")
    encoded = bytes(reply[4:4 + body_length])
    if len(encoded) < 12:
        return None
    body = bytes(
        value ^ _UVK5_HELLO_XOR[index % len(_UVK5_HELLO_XOR)]
        for index, value in enumerate(encoded)
    )
    if body[:2] != b"\x15\x05":
        return None
    firmware = body[4:]
    for index, value in enumerate(firmware):
        if value == 0 or value < 0x20 or value > 0x7E:
            firmware = firmware[:index]
            break
    text = firmware.decode("ascii", errors="ignore").strip()
    return text or None


def radio_firmware(radio):
    """Return the best available firmware identity from a radio or image."""
    metadata = getattr(radio, "metadata", None)
    if isinstance(metadata, dict):
        for key in _FIRMWARE_METADATA_KEYS:
            value = metadata.get(key)
            if value is None:
                continue
            if isinstance(value, bytes):
                value = value.decode("ascii", errors="replace")
            elif isinstance(value, int):
                value = "0x%04X" % value
            text = str(value).replace("\x00", "").strip()
            if text:
                return text[:120]

    for name in (
        "_firmware",
        "FIRMWARE_VERSION",
        "F4HWN_FIRMWARE",
    ):
        value = getattr(radio, name, None)
        if value is None:
            continue
        if isinstance(value, bytes):
            value = value.decode("ascii", errors="replace")
        elif isinstance(value, int):
            value = "0x%04X" % value
        text = str(value).replace("\x00", "").strip()
        if text:
            return text[:120]
    return ""
MANUAL_READ_READY_MESSAGE = (
    "Listening for the radio - hold PTT for one second."
)
MANUAL_SEND_READY_MESSAGE = (
    "Radio is ready - press Send on the radio now."
)

# CHIRP normally redirects stdout and stderr to ~/.chirp/debug.log when it is
# launched without a terminal. The bridge owns those streams as its JSON/error
# protocol, so keep them attached to the parent process.
os.environ.setdefault("CHIRP_TESTENV", "1")
warnings.filterwarnings(
    "ignore",
    category=DeprecationWarning,
    module=r"chirp(\.|$)",
)


ECHO_ONLY_RESULT = "echo of the command only, no radio reply"
ECHO_ONLY_GUIDANCE = (
    "The programming cable sent NewChirp's own command back, but the radio "
    "did not answer. Check that the radio is switched on, the cable is "
    "pushed fully into the radio's programming jack, and the selected "
    "model matches the radio."
)


class RadioCommunicationTrace:
    """Keep a bounded, privacy-safe view of recent serial exchanges."""

    def __init__(self, max_entries=80):
        self.max_entries = max_entries
        self._entries = []
        self._pending = None
        self._protocol = "TYT"
        # Set when the computer could not get a command into the cable.
        self.cable_stall = None

    def set_radio_class(self, radio_class):
        self._protocol = (
            "Icom" if getattr(radio_class, "VENDOR", "") == "Icom" else "TYT"
        )

    def _command_summary(self, data):
        try:
            raw = bytes(data)
        except (TypeError, ValueError):
            return "<invalid serial data>"
        if not raw:
            return "<empty write>"
        if len(raw) >= 5 and raw[:4] == b"\xfe\xfe\xee\xef":
            if self._protocol == "Icom":
                commands = {
                    0xE0: "identify",
                    0xE1: "identify response",
                    0xE2: "clone out/read",
                    0xE3: "clone in/write",
                    0xE4: "clone data",
                    0xE5: "clone end",
                    0xE6: "clone result",
                }
                label = commands.get(raw[4], "command %02x" % raw[4])
                if raw[4] == 0xE4 and len(raw) >= 9:
                    try:
                        decoded = bytes.fromhex(
                            raw[5:-1].decode("ascii")
                        )
                        address = int.from_bytes(decoded[:2], "big")
                        length = decoded[2]
                        label += " addr=0x%04x len=%i" % (address, length)
                    except (UnicodeDecodeError, ValueError, IndexError):
                        pass
                return "Icom %s (%i bytes)" % (label, len(raw))

            commands = {
                0xE0: "handshake",
                0xE2: "enter read",
                0xE3: "enter write",
                0xE4: "write block",
                0xE5: "end session",
                0xE6: "baud switch",
                0xE7: "programming code",
                0xEB: "read block",
            }
            label = commands.get(raw[4], "command %02x" % raw[4])
            if raw[4] in (0xE4, 0xEB) and len(raw) >= 11:
                try:
                    address = int(raw[5:9], 16)
                    length = int(raw[9:11], 16)
                except ValueError:
                    address = int.from_bytes(raw[5:9], "big")
                    length = int.from_bytes(raw[9:11], "big")
                label += " addr=0x%04x len=%i" % (address, length)
            return "TYT %s (%i bytes)" % (label, len(raw))
        if len(raw) >= 6 and raw[:2] == b"\xfe\xfe":
            command = raw[4]
            subcommand = raw[5]
            if command == 0xFA:
                return "CI-V echo probe (%i bytes)" % len(raw)
            label = "CI-V %02x->%02x cmd=%02x" % (
                raw[2],
                raw[3],
                command,
            )
            if subcommand != 0xFD:
                label += "/%02x" % subcommand
            return "%s (%i bytes)" % (label, len(raw))
        if len(raw) >= 4 and raw[:4] == b"\xab\xcd\x08\x00":
            return "UV-K5 hello"
        # Block reads/writes such as R <addr> <addr> <len> are short; show
        # their bytes so a report names the address where a radio stopped
        # (2026-11-21 UV-5R Mini report: 75 blocks read, then silence, at
        # an unknown address). Longer frames stay hidden: they can carry
        # radio passwords.
        if len(raw) == 4 and raw[:1] in (b"R", b"W", b"S") and not (
            raw.rstrip(b"\r\n").isalpha()
        ):
            return self._binary_label(raw)
        try:
            text = raw.decode("cp1252").strip("\r\n")
        except UnicodeDecodeError:
            return self._binary_label(raw)
        body = text.split(";", 1)[0].strip()
        if not body or not all(32 <= ord(char) < 127 for char in body):
            return self._binary_label(raw)
        upper = body.upper()
        # Five-digit reads (Yaesu FTX-1 "MR00001") used to show the first
        # three digits, "memory=000" (2026-12-12, mailbox UID 1442).
        # FTX-1 writes ("MW00001" + 9-digit frequency + clarifier sign)
        # showed "memory=000" too (macOS 1.0.93, mailbox UID 1459).
        five = (re.fullmatch(r"(MR)(\d{5})", upper)
                or re.match(r"(MW)(\d{5})\d{9}[+-]", upper))
        if five:
            return "%s memory=%s" % five.groups()
        memory = re.match(r"^(M[WRA])\s*([01]?),?(\d{3})", upper)
        if memory:
            return "%s memory=%s" % (memory.group(1), memory.group(3))
        token = re.match(r"^[A-Z~]+", upper)
        command = token.group(0) if token else ""
        alinco_block = re.match(r"^AL~(EEP[ED]L)([0-9A-F]{4})([RW])", upper)
        if alinco_block:
            # The hex address can start with a letter (C000), so label it
            # explicitly instead of taking the leading letters.
            return "AL~%s %s %s" % alinco_block.groups()
        if command.startswith("AL~EEP"):
            return command[:8]
        return command[:12] or "<text command>"

    @staticmethod
    def _binary_label(raw):
        if len(raw) <= 4:
            return "<binary command, %i bytes: %s>" % (len(raw), raw.hex(" "))
        return "<binary command, %i bytes>" % len(raw)

    def begin(self, data):
        self._finish_pending()
        try:
            raw = bytes(data)
        except (TypeError, ValueError):
            raw = b""
        self._pending = {
            "command": self._command_summary(data),
            "started": time.monotonic(),
            "response": bytearray(),
            "alinco": raw if raw.startswith(b"AL~") else None,
            "raw": raw,
        }

    def received(self, data):
        if self._pending is None or not data:
            return
        self._pending["response"].extend(data)
        alinco = self._pending["alinco"]
        if alinco is not None:
            # The single-wire Alinco ERW-7 echoes each command before the
            # radio's reply line, so the echo alone is not a response.
            response = bytes(self._pending["response"])
            lines = response.count(b"\r\n")
            if lines >= 2 or (lines == 1 and not response.startswith(alinco)):
                self._finish_pending()
            return
        if any(delimiter in data for delimiter in (b";", b"\r", b"\n")):
            self._finish_pending()

    @staticmethod
    def _alinco_result(command_bytes, command, response):
        echo = command_bytes.rstrip(b"\r\n")
        if not response:
            return "no response (no cable echo)"
        if response.startswith(echo + b"\r\n"):
            rest = response[len(echo) + 2:]
            if not rest:
                return "cable echo only; radio did not answer"
        else:
            rest = response
        reply, separator, _ = rest.partition(b"\r\n")
        if not separator:
            return "incomplete reply (%i bytes after echo)" % len(rest)
        text = reply.decode("ascii", errors="replace")
        if command == "AL~WHO":
            return "radio id=%s" % text[:20]
        if text == "OK":
            return "OK"
        if re.fullmatch(r"[0-9A-Fa-f]{128}", text):
            return "block (64 bytes)"
        return "reply=%s" % text[:40]

    def _finish_pending(self):
        pending = self._pending
        if pending is None:
            return
        self._pending = None
        response = bytes(pending["response"])
        raw = pending.get("raw") or b""
        if pending.get("alinco") is not None:
            result = self._alinco_result(
                pending["alinco"], pending["command"], response,
            )
        elif (
            len(raw) >= 2
            and response == raw
            and any(not 32 <= byte < 127 for byte in raw.rstrip(b"\r\n"))
        ):
            # Only our own binary command came back: a cable that echoes,
            # with no radio answering behind it (2026-11-21 KT7900D report:
            # the 8-byte magic returned 8 bytes, read as "Bad ack"). Text
            # commands are excluded: some radios answer "ID" with "ID".
            result = "%s (%i bytes)" % (ECHO_ONLY_RESULT, len(response))
        elif pending["command"] == "ID":
            text = response.decode("ascii", errors="replace").strip()
            identifier = re.search(
                r"ID\s*([A-Z0-9_-]+)",
                text.upper(),
            )
            if identifier:
                result = "radio id=%s" % identifier.group(1)
            elif text and all(32 <= ord(char) < 127 for char in text):
                result = "reply=%s" % text[:40]
            elif response:
                result = "reply=%s (%i bytes)" % (
                    response[:20].hex(" "),
                    len(response),
                )
            else:
                result = "no response"
        elif pending["command"] == "UV-K5 hello":
            preview = response[:32].hex(" ")
            if len(response) > 32:
                preview += " …"
            firmware = uvk5_firmware_from_hello(response)
            result = (
                "firmware=%s | reply=%s (%i bytes)"
                % (firmware, preview, len(response))
                if firmware
                else "reply=%s (%i bytes)" % (preview, len(response))
            )
        elif response.strip() in (
            b"N;",
            b"?;",
            b"N\r",
            b"?\r",
            b"N\n",
            b"?\n",
        ):
            result = "radio refused"
        elif any(delimiter in response for delimiter in (b";", b"\r", b"\n")):
            result = "response complete"
        elif response:
            if pending["command"] in (
                "PSEARCH",
                "PASSSTA",
                "SYSINFO",
                "PROGRAM",
            ) or pending["command"].startswith("PROGRAM"):
                preview = response[:32].hex(" ")
                if len(response) > 32:
                    preview += " …"
                result = "reply=%s (%i bytes)" % (preview, len(response))
            elif (
                pending["command"].startswith("<binary command")
                and len(response) <= 16
            ):
                # Short binary replies are usually identification strings.
                # Showing them lets a report name an unknown model ID
                # (2026-11-21 RT22 report: 8-byte ID rejected, bytes unseen).
                result = "reply=%s (%i bytes)" % (
                    response.hex(" "),
                    len(response),
                )
            elif pending["command"].startswith("<binary command"):
                # A long binary reply is usually a whole data block; the
                # bridge cannot judge its length, so do not call it
                # incomplete (the 778UV reads in mailbox UID 1577 and the
                # DM-32UV 4102-byte pages in UID 1550 were all good blocks).
                if raw and len(response) > len(raw) and response.startswith(raw):
                    result = "reply (%i bytes after the %i-byte echo)" % (
                        len(response) - len(raw),
                        len(raw),
                    )
                else:
                    result = "binary reply (%i bytes)" % len(response)
            else:
                result = "incomplete response (%i bytes)" % len(response)
        else:
            result = "no response"
        self._entries.append({
            "command": pending["command"],
            "result": result,
            "elapsed": max(0.0, time.monotonic() - pending["started"]),
        })
        if len(self._entries) > self.max_entries:
            del self._entries[: len(self._entries) - self.max_entries]

    def last_reply_was_echo_only(self):
        """True when the last exchange returned only the command's echo."""
        self._finish_pending()
        return bool(self._entries) and self._entries[-1]["result"].startswith(
            ECHO_ONLY_RESULT
        )

    def last_reply_was_ack_echo(self):
        """True when a lone clone ACK (06) came straight back.

        A radio does not answer an ACK with an ACK, so this is a one-wire
        cable's echo. One-byte echoes are not labelled as such in general.
        """
        self._finish_pending()
        return bool(self._entries) and (
            self._entries[-1]["command"] == "<binary command, 1 bytes: 06>"
            and self._entries[-1]["result"] == "reply=06 (1 bytes)"
        )

    def format(self):
        self._finish_pending()
        if not self._entries:
            return ""
        first = max(0, len(self._entries) - 30)
        lines = []
        for index, entry in enumerate(self._entries[first:], start=first + 1):
            lines.append(
                "%i. %s | %s | %.2fs"
                % (
                    index,
                    entry["command"],
                    entry["result"],
                    entry["elapsed"],
                )
            )
        return "\n".join(lines)


RADIO_TRACE = RadioCommunicationTrace()


# --- Write stall watchdog ----------------------------------------------------
#
# 2026-11-22 DM-32UV report: a write sat at ~18% "indefinitely" while the
# radio timed out and rebooted; the app had to be killed. Every driver read
# has a deadline, so such a stall is most likely a serial write that never
# completes, but nothing showed where. During radio writes a watchdog now
# ends the bridge after WRITE_STALL_SECONDS without serial activity or
# progress, with a plain explanation, the communication trace and a stack
# dump, so the report shows exactly where it stopped.
WRITE_STALL_SECONDS = 150
# Longest NewChirp lets the operating system take to hand bytes to the cable.
# A healthy port sends any radio command in well under a second; a write that
# never finishes means the cable or its driver stopped accepting data
# (2026-12-12 Windows RT-730 report, mailbox UID 1439: a 7-byte command sat in
# WriteFile until the 150-second watchdog ended the write).
SERIAL_WRITE_TIMEOUT = 20.0
WRITE_STALL_EXIT_CODE = 3
_ACTIVITY = {"time": time.monotonic(), "state": ""}


def _note_serial_activity(state):
    """Bytes moved (or progress was made); record what happens next."""
    _ACTIVITY["time"] = time.monotonic()
    _ACTIVITY["state"] = state


def _note_serial_state(state):
    """Record what the bridge is doing without counting it as activity."""
    _ACTIVITY["state"] = state


def cable_send_message(size, seconds):
    return (
        "The computer could not send data to the programming cable: a "
        "%i-byte command did not leave the computer within %i seconds, so "
        "it never reached the radio. Unplug the cable and plug it back in, "
        "make sure the cable's driver is installed "
        "(https://newchirp.net/faq#cable-driver), turn the radio off and on, "
        "then read the radio before writing again." % (size, seconds)
    )


def write_stall_message(seconds, state):
    if state.startswith("sending a "):
        return (
            "The write stopped: the computer could not send data to the "
            "programming cable for %i seconds, so NewChirp stopped instead "
            "of waiting forever. NewChirp was %s, and the cable or its "
            "driver never accepted it. The write may be incomplete. Unplug "
            "the cable and plug it back in, turn the radio off and on, then "
            "read the radio before writing again, and send a report from "
            "this window so the details below reach the developer."
            % (seconds, state)
        )
    detail = (" NewChirp was %s when it stopped." % state) if state else ""
    return (
        "The radio stopped responding during the write: nothing happened "
        "for %i seconds, so NewChirp stopped instead of waiting forever.%s "
        "The write may be incomplete. Turn the radio off and on, check the "
        "cable, then read the radio before writing again, and send a report "
        "from this window so the details below reach the developer."
        % (seconds, detail)
    )


def start_write_watchdog(seconds=None, exit_fn=None, stream=None):
    """Start a daemon thread that ends a stalled radio write."""
    import faulthandler
    import threading

    limit = WRITE_STALL_SECONDS if seconds is None else seconds
    exit_fn = exit_fn or os._exit
    stream = stream or sys.stderr
    stop = threading.Event()
    _note_serial_activity("")

    def watch():
        while not stop.wait(min(5.0, limit / 4)):
            idle = time.monotonic() - _ACTIVITY["time"]
            if idle < limit:
                continue
            try:
                stream.write(write_stall_message(limit, _ACTIVITY["state"]))
                trace = RADIO_TRACE.format()
                if trace:
                    stream.write(RADIO_TRACE_MARKER + trace)
                stream.write("\n\nStalled threads:\n")
                stream.flush()
                faulthandler.dump_traceback(file=stream, all_threads=True)
                stream.flush()
            finally:
                exit_fn(WRITE_STALL_EXIT_CODE)
            return

    thread = threading.Thread(target=watch, name="write-watchdog",
                              daemon=True)
    thread.start()
    return stop


class TracedSerial:
    """Delegate a serial port while recording sanitized CAT transactions."""

    def __init__(self, serial_port, trace):
        object.__setattr__(self, "_serial_port", serial_port)
        object.__setattr__(self, "_trace", trace)

    def __getattr__(self, name):
        return getattr(self._serial_port, name)

    def __setattr__(self, name, value):
        if name in ("_serial_port", "_trace"):
            object.__setattr__(self, name, value)
        else:
            setattr(self._serial_port, name, value)

    def write(self, data):
        self._trace.begin(data)
        try:
            size = len(data)
        except TypeError:
            size = 0
        _note_serial_state("sending a %i-byte command to the radio" % size)
        try:
            result = self._serial_port.write(data)
        except Exception as exc:
            if exc.__class__.__name__ != "SerialTimeoutException":
                raise
            from chirp import errors as chirp_errors
            message = cable_send_message(
                size, getattr(self._serial_port, "write_timeout", None)
                or SERIAL_WRITE_TIMEOUT)
            self._trace.cable_stall = message
            raise chirp_errors.RadioError(message) from exc
        self._trace.cable_stall = None
        _note_serial_activity("")
        return result

    def read(self, size=1):
        # Only bytes count as activity: an endless retry loop of empty
        # reads must still trip the watchdog.
        _note_serial_state("waiting for the radio's reply")
        data = self._serial_port.read(size)
        self._trace.received(data)
        if data:
            _note_serial_activity("")
        return data

    def readline(self, size=-1):
        data = self._serial_port.readline(size)
        self._trace.received(data)
        return data

    def readlines(self, hint=-1):
        lines = self._serial_port.readlines(hint)
        self._trace.received(b"".join(lines))
        return lines

    def close(self):
        return self._serial_port.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()


def emit_progress(label, fraction=None):
    """Send structured transfer progress without touching the JSON stdout."""
    _ACTIVITY["time"] = time.monotonic()
    message = str(label).replace("\r", " ").replace("\n", " ").strip()
    payload = {"label": message or "Working..."}
    if fraction is not None:
        try:
            payload["fraction"] = max(0.0, min(1.0, float(fraction)))
        except (TypeError, ValueError):
            pass
    sys.stderr.write(
        PROGRESS_PREFIX + json.dumps(payload, separators=(",", ":")) + "\n"
    )
    sys.stderr.flush()


def reported_model_choice(message, model):
    """Return (vendor, model) when a driver's ID check names a sibling model.

    CHIRP drivers raise "Radio reports X (not Y)" when the radio answers with
    another model's ID. Only suggest X when it is a registered driver from the
    same vendor, so an unrecognized or garbled ID keeps the original error.
    """
    match = re.search(r"Radio reports (\S{1,24}) \(not [^)]+\)", message)
    if not match or not model or "_" not in model:
        return None
    vendor = model.split("_", 1)[0]
    reported = match.group(1)
    try:
        from chirp import directory
    except Exception:
        return None
    if "%s_%s" % (vendor, reported) not in directory.DRV_TO_RADIO:
        return None
    return vendor, reported


def bridge_error_message(exc, command=None, model=None, port=None):
    """Add safe, command-specific recovery guidance to bridge failures."""
    message = str(exc).strip() or exc.__class__.__name__
    if re.fullmatch(r"-?\d+|'[^']*'|\"[^\"]*\"", message):
        # KeyError(1) and similar print only their argument ("1"), which
        # tells the reporter and the maintainer nothing.
        message = "%s: %s" % (exc.__class__.__name__, message)
    if RADIO_TRACE.cable_stall and RADIO_TRACE.cable_stall not in message:
        # Stock drivers (btech, baofeng_common, ...) catch the bridge's error
        # and raise their own "Error sending data to radio", which hides what
        # to do (2026-12-28 KT8900D report, mailbox UID 1835).
        message = RADIO_TRACE.cable_stall
    lowered_message = message.lower()
    if (
        "cannot configure port" in lowered_message
        or "a device attached to the system is not functioning"
        in lowered_message
    ):
        port_match = re.search(r"port '([^']+)'", message)
        port = port_match.group(1) if port_match else (
            port or "the selected serial port"
        )
        if sys.platform.startswith("linux") or sys.platform == "darwin":
            message = (
                "Could not configure %s. Unplug and replug the programming "
                "cable, reseat the radio plug, and try a different USB port "
                "before retrying." % port
            )
        else:
            message = (
                "Windows could not configure %s because the USB-serial driver "
                "reported a device failure (Windows error 31). Unplug and "
                "replug the cable, use a USB port on the computer itself "
                "rather than a hub, and reseat the radio programming plug. "
                "If the error continues, reinstall the adapter's CH340, "
                "CP210x, or FTDI driver or try a different cable." % port
            )
    elif "image not supported by radio" in lowered_message:
        # Stock uv5r.py refuses to upload a whole image whose settings area
        # (band limits, squelch calibration) differs from this radio's,
        # because these radios garble that area. 2026-11-25 UV-82 report
        # (INBOX:991/994): read the radio, then wrote an older saved file.
        message = (
            "This file was saved from a different radio, or before a "
            "firmware change, so its settings area doesn't match this %s. "
            "Writing it whole could overwrite this radio's band limits and "
            "calibration, so the write was stopped and nothing was changed. "
            "To copy its channels: open the file and save it as CSV, read "
            "this radio, open the CSV and choose to replace the channels, "
            "then write." % (
            model.split("_", 1)[-1] if model else "radio"
        )
        )
    elif (
        "permissionerror(13" in lowered_message
        or "access is denied" in lowered_message
        or "permission denied" in lowered_message
    ):
        port_match = re.search(r"port '([^']+)'", message)
        port = port_match.group(1) if port_match else "the selected serial port"
        if sys.platform.startswith("linux"):
            message = (
                "Linux could not open %s because the port is denied or "
                "already in use. Close CHIRP, terminal software, ModemManager, "
                "and any vendor programmer before retrying. If this is a "
                "permissions error, add your user to the dialout group with "
                "`sudo usermod -aG dialout $USER`, then log out and back in "
                "before reconnecting the cable."
                % port
            )
        elif sys.platform == "darwin":
            message = (
                "macOS could not open %s because the port is denied or "
                "already in use. Close CHIRP, terminal software, and any "
                "vendor programmer before retrying. If the error continues, "
                "unplug and reconnect the USB cable, refresh the interface "
                "list, and select the serial device that appears for the "
                "programming cable."
                % port
            )
        else:
            message = (
                "Windows could not open %s because another program or driver "
                "has it reserved. Close Baofeng CPS, CHIRP, terminal software, "
                "and any vendor programmer before retrying. If the error "
                "continues, unplug and reconnect the USB cable, refresh the "
                "interface list, and select the COM port that appears for the "
                "programming cable. Do not rely on an old saved port such as "
                "COM100 if it did not newly appear when the cable was connected."
                % port
            )
    elif "[errno 32] broken pipe" in lowered_message and command in (
        "download", "upload", "read-settings", "write-settings"
    ):
        # Linux reports EPIPE when the USB adapter stops taking requests
        # (UV-K5 on /dev/ttyUSB4, mailbox UID 1983).
        message = (
            "The USB programming cable stopped working while NewChirp was "
            "using %s. Unplug the cable from the computer, wait a few "
            "seconds, plug it into a different USB port (not a hub), refresh "
            "the interface list and select the port that appears. If it "
            "happens again, try another cable." % (port or "the serial port")
        )
    elif (
        "filenotfounderror" in lowered_message
        or "could not open port" in lowered_message
    ):
        port_match = re.search(r"port '([^']+)'", message)
        port = port_match.group(1) if port_match else (
            port or "the selected serial port"
        )
        if sys.platform.startswith("linux"):
            message = (
                "Linux could not open %s because no serial device exists at "
                "that path. Reconnect the programming cable, then refresh the "
                "interface list; USB adapters can reappear under a different "
                "ttyUSB name after being unplugged." % port
            )
        elif sys.platform == "darwin":
            message = (
                "macOS could not open %s because no serial device exists at "
                "that path. Reconnect the programming cable, then refresh the "
                "interface list; the adapter can reappear under a different "
                "/dev/cu.usbmodem name after being unplugged." % port
            )
        else:
            message = (
                "Windows could not open %s because that port is not "
                "available. The cable may be unplugged or using a different "
                "COM port, a USB-serial driver may not be loaded, or the "
                "saved entry may be stale. Unplug and reconnect the cable, "
                "check Device Manager to confirm the COM port appears "
                "without a warning icon, then refresh the interface list "
                "and select that port." % port
            )
    if (
        command in ("download", "read-settings")
        and model == "Yaesu_FT-60"
        and "no response from radio" in message.lower()
    ):
        # The FT-60 sends nothing until it is in clone mode: selecting
        # F8 CLONE is not enough, [F/W] must be pressed so the display reads
        # CLONE (2026-11-24 report: five reads, zero bytes each time).
        message = (
            "No response from the FT-60; NewChirp received nothing from the "
            "radio. Turn the radio off, hold [MONI] while turning it on, "
            "select F8 CLONE with the dial, then press [F/W] once so the "
            "display reads CLONE. Start the read and hold PTT only after the "
            'transfer window says "%s" If it still receives nothing, check '
            "that the cable is an FT-60 (Yaesu 4-pole MIC/SP) cable pushed "
            "fully into the jack, and that %s is the port that appears in "
            "Device Manager when the cable is plugged in."
            % (MANUAL_READ_READY_MESSAGE, port or "the selected port")
        )
    ft60_write_hint = (
        command == "upload"
        and model == "Yaesu_FT-60"
        and (
            "no response from radio" in message.lower()
            or RADIO_TRACE.last_reply_was_echo_only()
        )
    )
    if ft60_write_hint:
        # 2026-12-01 report (mailbox UIDs 1176/1179): reads worked, then
        # four writes got only the cable's echo of the 8-byte header. The
        # FT-60 accepts a write only after [MONI] puts it in clone receive.
        message = (
            "The FT-60 did not accept the write; it was not waiting to "
            "receive. Turn the radio off, hold [MONI] while turning it on, "
            "select F8 CLONE with the dial and press [F/W] so the display "
            "reads CLONE. Then press [MONI] once so the display shows "
            "--RX--, and only then start the write in NewChirp. Do this "
            "again before every write: after a read or a failed write the "
            "radio is no longer waiting."
        )
    if (
        command == "download"
        and model == "Yaesu_FT5D_R"
        and "no response from radio" in message.lower()
    ):
        message = (
            "No response from the Yaesu radio. Turn the radio off, connect "
            "the cable to its DATA terminal, then hold [F MENU] while "
            "switching it on so CLONE appears. Start the read again and "
            "press Send on the radio when NewChirp says \"%s\" If it is "
            "already in CLONE mode, select the COM port created by the "
            "Yaesu USB cable and close Yaesu ADMS. COM1 may be a built-in "
            "serial port rather than the programming cable."
            % MANUAL_SEND_READY_MESSAGE
        )
    elif (
        command == "download"
        and model in (
            "Yaesu_FT2D_R",
            "Yaesu_FT2D_Rv2",
            "Yaesu_FT3D_R",
        )
        and "no response from radio" in message.lower()
    ):
        message = (
            "No response from the Yaesu radio. Turn the radio off, connect "
            "the cable to its DATA terminal, then hold DISP while switching "
            "it on so CLONE appears. Start the read again and press Send on "
            "the radio when NewChirp says \"%s\" If it is already in "
            "CLONE mode, select the COM port created by the Yaesu USB cable "
            "and close Yaesu ADMS. COM1 may be a built-in serial port rather "
            "than the programming cable."
            % MANUAL_SEND_READY_MESSAGE
        )
    if (
        command in ("download", "read-settings")
        and model == "AOR_AR8200"
        and "no response from radio" in message.lower()
    ):
        selected_port = str(port or "the selected COM port")
        message = (
            "No response from the AR8200. Use an AOR CC8200-compatible "
            "RS-232 lead fully inserted in the option socket, not a TTL "
            "handheld-radio programming cable. In the radio's CONFIG menu, "
            "set REMOTE BPS to 19200, 9600, or 4800 and set RMT-ID to 00; "
            "NewChirp scans all three baud rates, but nonzero RMT-ID prevents "
            "normal single-radio commands. If command text is merely echoed "
            "back, the radio or adapter is not processing remote commands. "
            "Close other software using %s, power-cycle the radio, and retry."
            % selected_port
        )
    if (
        command in ("download", "read-settings")
        and model == "Retevis_RT1"
        and "no response from radio" in message.lower()
    ):
        message = (
            "No response from the RT1. Confirm that the exact model is "
            "Retevis RT1 and not Retevis RT21: these are different radios "
            "with different protocols. If the label says RT-21, go back and "
            "select Retevis RT21 instead. The RT1 uses 2400 baud and a "
            "PROGRAMa handshake; the RT21 uses 9600 baud and a PRMZUNE "
            "handshake. Close any existing programming software before "
            "retrying."
        )
    if (
        command == "download"
        and model == "Baofeng_BF-F8HP-PRO"
        and "no response from radio" in message.lower()
    ):
        selected_port = str(port or "the selected COM port")
        message = (
            "No response from the BF-F8HP-PRO. Confirm that the radio label "
            "includes PRO. The older BF-F8HP is a different model and uses "
            "the separate Baofeng BF-F8HP entry. For the PRO, fully insert "
            "the two-pin programming cable, turn the radio on to a normal "
            "channel, close the Baofeng CPS, and keep %s selected. "
            "If the Baofeng CPS can read the radio, compare its COM port and "
            "programming-cable driver with NewChirp. NewChirp currently "
            "supports the PRO protocol through firmware v0.52; include the "
            "firmware version shown on the radio in the support report."
            % selected_port
        )
    no_response_names = {
        "Baofeng_UV-5R_Mini": "UV-5R Mini",
        # 2026-11-22 5RM report: PROGRAMBFNOR unanswered three times on a
        # first connection, shown only as "No response from radio".
        "Baofeng_5RM": "5RM",
    }
    if (
        command == "download"
        and model in no_response_names
        and "no response from radio" in message.lower()
    ):
        message = (
            "No response from the %s. Confirm the selected port is "
            "the USB programming cable, not a built-in COM1 port: unplug the "
            "cable, refresh interfaces, reconnect it, and select the COM port "
            "that newly appears. Fully insert the two-pin cable, turn the "
            "radio on to a normal channel, and close Baofeng CPS. If using "
            "the radio through a Bluetooth serial port, select that Bluetooth "
            "port instead of COM1. If COM3 disappears and reappears when the "
            "cable is unplugged and reconnected, test the cable once with "
            "Baofeng CPS. If the stock software also cannot read the radio, "
            "replace the cable or install its CH340, CP210x, or FTDI driver. "
            "If the stock software succeeds, report the cable model, COM-port "
            "device name, and driver provider." % no_response_names[model]
        )
    if (
        command in ("download", "read-settings")
        and model == "Baofeng_UV-5RH"
        and "no response from radio" in message.lower()
    ):
        selected_port = str(port or "the selected COM port")
        message = (
            "The radio did not answer the legacy UV-5RH handshake on %s. "
            "If the label says 5RH Pro, UV-5RH Pro, or UV-5RH Plus, go back "
            "and select the matching v2 model. Those radios use a different "
            "encrypted clone protocol and are tested on firmware v2_0_09. "
            "Close the Baofeng CPS before retrying."
            % selected_port
        )
    if (
        command in ("download", "read-settings")
        and model == "Wouxun_KG-UVD1P"
        and (
            "failed to read full block" in lowered_message
            or "no response from radio" in lowered_message
        )
    ):
        message = (
            "The Wouxun KG-UV2D uses the KG-UVD1P radio entry. Fully insert "
            "the programming cable, close Wouxun CPS or any other program "
            "using the COM port, and power the radio off and on before "
            "retrying. A failed clone can leave this radio family in "
            "programming mode and unresponsive. If Windows assigns a new COM "
            "port after reconnecting the cable, refresh the interface list "
            "and select that new port. If it still fails, report whether the "
            "original Wouxun CPS can read the same radio."
        )
    if (
        command == "read-settings"
        and model == "Icom_IC-2730A"
        and (
            "end-of-clone" in lowered_message
            or "clone_end" in lowered_message
            or "data stream stopped" in lowered_message
        )
    ):
        message = (
            "The IC-2730A stopped before completing the clone connection. "
            "After writing channels, turn the radio off and back on to leave "
            "clone mode, then reconnect the cable to the Speaker-2 jack and "
            "try Read settings again. You can also use Load from stored image "
            "to view the settings saved from the completed channel write."
        )
    if (
        command in ("download", "read-settings")
        and model in ("Kenwood_TK-350", "Kenwood_TK-359")
        and (
            "reading the radio identity" in lowered_message
            or "no response from radio" in lowered_message
        )
    ):
        selected_port = str(port or "the selected COM port")
        radio_name = model.split("_", 1)[1]
        cps = "KPG-32D" if model == "Kenwood_TK-359" else "KPG-23D"
        if model == "Kenwood_TK-359":
            # KPG-32D manual, "Connecting the equipment", step 7.
            pc_mode = (
                "put the radio in PC mode: switch it off, connect the cable, "
                "hold [LMP] and [CALL] while switching it on, and wait until "
                "\"-PC-\" appears"
            )
        else:
            # The KPG-23D files document no PC-mode key combination; the
            # radio enters PC mode when a read starts from normal power-on.
            pc_mode = (
                "switch the radio on normally with the cable connected, "
                "without holding any keys"
            )
        message = (
            "The %s did not answer its identity request on %s. Use a "
            "KPG-8 or KPG-22 compatible programming cable, close %s, CHIRP, "
            "and any terminal program, then %s. If the display shows "
            "\"PROG\" (flashing), the radio is in firmware-loading mode and "
            "will not answer programming software: switch it off and start "
            "again. Then select the COM port created by the cable and read "
            "again. If the OEM %s software can read the radio with the same "
            "cable and port, report that result with the cable model."
            % (radio_name, selected_port, cps, pc_mode, cps)
        )
    if (
        command == "download"
        and model
        and re.search(
            r"block failed checksum|timed out reading from radio",
            message,
            re.IGNORECASE,
        )
    ):
        key = manual_send_key_for_model(model)
        if key and key.lower() != "[send]":
            message = (
                "%s. The radio's data arrived out of step with NewChirp, "
                "usually because %s was pressed before NewChirp was "
                "listening or the radio was still sending from an earlier "
                "attempt. Turn the radio off and on, put it back in CLONE "
                "mode, start the read again, and press %s only after "
                "NewChirp says \"%s\"" % (
                    message.rstrip("."), key, key,
                    manual_send_ready_message(key))
            )
    if (
        command == "download"
        and model
        and message.strip().lower() == "no response from radio"
    ):
        key = manual_send_key_for_model(model)
        if key and key.lower() != "[send]":
            message = (
                "No response from the radio. Leave it in CLONE mode, start "
                "the read again, and press %s on the radio only after "
                "NewChirp says \"%s\" A key pressed earlier sends the image "
                "before NewChirp is listening, and the radio then waits. If "
                "it still fails, select the COM port created by the "
                "programming cable." % (key, manual_send_ready_message(key))
            )
            if model in ("Yaesu_VX-8R", "Yaesu_VX-8DR", "Yaesu_VX-8GE"):
                # 2026-12-27 VX-8R report (mailbox UID 1770): our ACK came
                # straight back and no radio data arrived. The VX-8R/DR need
                # separate TX and RX lines (G4HFQ FTBVX8 help, "Connection
                # to the radio": 2-wire VX-7 cables are not suitable). The
                # displays are from the VX-8R manual, page 135.
                jack = "DATA" if model == "Yaesu_VX-8GE" else "MIC/SP"
                if model == "Yaesu_VX-8GE":
                    cable = ""
                elif RADIO_TRACE.last_reply_was_ack_echo():
                    cable = (
                        "The cable on %s sent NewChirp's own data straight "
                        "back, so it may be the wrong type. The VX-8R and "
                        "VX-8DR need a cable made for the VX-8, with "
                        "separate transmit and receive wires. A 2-wire "
                        "cable, such as one for the VX-7, does not work.\n\n"
                        % (port or "the selected port")
                    )
                else:
                    cable = (
                        "Check that the selected port is the one that "
                        "appears when the cable is plugged in, and that the "
                        "cable is made for the VX-8. A 2-wire cable, such "
                        "as one for the VX-7, does not work.\n\n"
                    )
                message = (
                    "NewChirp received nothing from the radio.\n\n%s"
                    "If the cable is right, turn the radio off, push the "
                    "cable fully into the %s jack, and hold [FW] while "
                    "turning the radio on so CLONE appears. Start the read "
                    "and press %s only after NewChirp says \"%s\" The "
                    "radio should show --TX--. If it then shows ERROR, its "
                    "data is not getting through the cable."
                    % (cable, jack, key, manual_send_ready_message(key))
                )
    if "firmware version is not supported by this driver" in message.lower():
        # 2026-11-22 report: F4HWN v7.0.0 read with the stock egzumer UV-K5
        # profile. F4HWN 5.0 and later exist only for the UV-K1 / UV-K5 V3
        # and use NewChirp's own F4HWN profile and memory map.
        reported = re.search(
            r"firmware=(F4HWN v(\d+)\.[^\s|]*)", RADIO_TRACE.format()
        )
        if reported and int(reported.group(2)) == 4:
            message = (
                "This radio runs %s. Select \"Quansheng UV-K5 (F4HWN "
                "4.x)\" instead of %s; that profile reads and writes "
                "F4HWN v4.x. The egzumer and stock UV-K5 profiles cannot "
                "write it." % (reported.group(1), model or "this model")
            )
        elif reported and int(reported.group(2)) >= 5:
            message = (
                "This radio runs %s, firmware for the UV-K1 / UV-K5 V3 with "
                "its own memory layout. " % reported.group(1)
            )
            if reported.group(1).startswith(("F4HWN v6.3.", "F4HWN v7.0.")):
                message += (
                    "Select \"Quansheng UV-K1 (F4HWN 6.3)\" instead of %s. "
                    "That profile reads and writes F4HWN 6.3 and 7.0; the "
                    "stock UV-K5 profiles cannot read it."
                    % (model or "this model")
                )
            else:
                message += (
                    "NewChirp can read and write F4HWN 6.3 and 7.0, not this "
                    "version. Nothing was changed on the radio."
                )
    if (
        command in ("download", "upload", "read-settings", "write-settings")
        and model
        and model.startswith("Wouxun_KG-")
        and (
            "no response" in message.lower()
            or "failed to read full block" in message.lower()
        )
    ):
        # 2026-11-22 KG-UV9D Plus owner: the radio only answered the cable
        # with the volume at about halfway (FAQ #wouxun-volume). A KG-805G
        # read lost one byte of a block (67!=68, mailbox UID 1361); these
        # cables share the speaker line, so the same advice applies.
        message = (
            "%s\n\nWouxun radios often talk to the programming cable "
            "reliably only when the volume is around halfway and the "
            "channel is quiet. Turn the volume up to the middle of its "
            "range, pick a channel with no activity, and try again. See "
            "https://newchirp.net/faq#wouxun-volume" % message.rstrip()
        )
    if (
        model in ("AnyTone_AT-D578UVIII_Plus", "AnyTone_AT-D878UVII_Plus")
        and "returned 0 of 3 bytes while entering program mode" in message
    ):
        # 2026-11-24 D878UVII Plus report: no answer to PROGRAM on COM9.
        # The radio is its own USB serial device (AnyTone "Virtual Driver
        # Installation" guide: GD virtual COM driver); the port exists only
        # while the radio is on and connected.
        selected_port = str(port or "the selected port")
        message = (
            "The radio did not answer on %s. AnyTone DMR radios are their "
            "own USB serial device, so the port appears only while the radio "
            "is switched on and connected with the AnyTone USB programming "
            "cable pushed fully into the mic/speaker jack. Turn the radio on "
            "to its normal screen, close the AnyTone CPS, then refresh the "
            "port list and pick the port that appears when you plug the "
            "cable in. On Windows, if no new port appears or it shows a "
            "warning icon, install the GD virtual COM port driver that comes "
            "with the AnyTone CPS and restart the computer." % selected_port
        )
    if (
        model == "AnyTone_AT-D168UV"
        and "returned 0 of 3 bytes while entering program mode" in message
    ):
        # The D168UV is its own USB serial device through its USB-C port;
        # the official D168UV 1.07 package ships a VirtualCOM driver
        # ("Driver (not necessary, only install it when CPS can't connect)").
        selected_port = str(port or "the selected port")
        message = (
            "The radio did not answer on %s. The AT-D168UV is its own USB "
            "serial device, so its port appears only while the radio is "
            "switched on and connected to the computer by a USB-C data "
            "cable (a charge-only cable shows no port). Turn the radio on "
            "to its normal screen, close the AnyTone CPS, then refresh the "
            "port list and pick the port that appears when you plug the "
            "cable in. On Windows, if no new port appears, install the "
            "VirtualCOM driver that comes with the AnyTone D168UV CPS and "
            "restart the computer." % selected_port
        )
    other_model = reported_model_choice(message, model)
    if other_model:
        # 2026-11-24 report: a TH-D7G read as TH-D7 stopped at "Radio
        # reports TH-D7G (not TH-D7)" without saying what to choose instead.
        vendor, reported = other_model
        message = (
            "This radio identifies itself as a %s %s, not the %s selected. "
            "Choose %s %s in the radio list and read again."
            % (vendor, reported, model.split("_", 1)[-1], vendor, reported)
        )
    if RADIO_TRACE.last_reply_was_echo_only() and not ft60_write_hint:
        message = "%s\n\n%s" % (ECHO_ONLY_GUIDANCE, message)
    trace = RADIO_TRACE.format()
    if trace:
        message += RADIO_TRACE_MARKER + trace
    return message


def manual_send_key_for_model(model):
    """The send key from a registered driver's read prompt, if loaded."""
    try:
        from chirp import directory

        radio_class = get_radio_class(directory, model)
        pre_download = radio_class.get_prompts().pre_download or ""
    except Exception:
        return None
    if "[PTT]" in pre_download:
        return None
    return manual_send_key(pre_download)


def status_progress(status, start=0.0, end=1.0):
    """Translate a CHIRP Status message into a structured progress event."""
    label = getattr(status, "msg", None) or str(status)
    raw = None
    current = getattr(status, "cur", None)
    maximum = getattr(status, "max", None)
    if isinstance(current, (int, float)) and isinstance(maximum, (int, float)):
        if maximum > 0:
            raw = float(current) / float(maximum)
    if raw is None:
        match = re.search(r"(\d+(?:\.\d+)?)\s*%", str(status))
        if match:
            raw = float(match.group(1)) / 100.0
    if raw is None:
        emit_progress(label)
    else:
        raw = max(0.0, min(1.0, raw))
        emit_progress(label, start + (end - start) * raw)


def _load_module(module_path, directory):
    if not os.path.isfile(module_path):
        raise RuntimeError(
            "CHIRP module file was not found: %s" % module_path
        )
    directory.enable_reregistrations()
    module_name = "newchirp.loaded.%s" % os.path.splitext(
        os.path.basename(module_path)
    )[0]
    loader = importlib.machinery.SourceFileLoader(module_name, module_path)
    spec = importlib.util.spec_from_file_location(
        module_name, module_path, loader=loader
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Invalid or unsupported CHIRP module file")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    old_log_level = directory.LOG.level
    directory.LOG.setLevel(logging.ERROR)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        sys.modules.pop(module_name, None)
        if isinstance(exc, ModuleNotFoundError) and exc.name == "wx":
            try:
                with open(module_path, encoding="utf-8",
                          errors="replace") as handle:
                    text = handle.read()
                    is_f4hwn = "F4HWN" in text
            except OSError:
                text = ""
                is_f4hwn = False
            if is_f4hwn and "egzumer + f4hwn" in text.lower():
                # F4HWN's v4.x module ("UV-K5 (egzumer + f4hwn)").
                raise RuntimeError(
                    "Could not load %s: F4HWN's CHIRP module needs the wx "
                    "GUI toolkit, which NewChirp does not include. You do "
                    "not need it: choose the built-in \"Quansheng UV-K5 "
                    "(F4HWN 4.x)\" radio to read the radio, or open an image "
                    "saved by F4HWN's module directly."
                    % os.path.basename(module_path)
                ) from exc
            if is_f4hwn:
                # F4HWN's module needs wx; NewChirp has the same v6.3 map
                # built in and opens that module's saved images.
                raise RuntimeError(
                    "Could not load %s: F4HWN's CHIRP module needs the wx "
                    "GUI toolkit, which NewChirp does not include. You do "
                    "not need it: choose the built-in \"Quansheng UV-K1 "
                    "(F4HWN 6.3)\" radio to read the radio, or open an image "
                    "saved by F4HWN's module directly."
                    % os.path.basename(module_path)
                ) from exc
            raise RuntimeError(
                "Could not load CHIRP module %s: this module depends on the "
                "wx GUI toolkit, which is not available in NewChirp's "
                "headless driver runtime. Ask the module author for a "
                "driver-only version, or use the built-in radio driver."
                % os.path.basename(module_path)
            ) from exc
        raise RuntimeError(
            "Could not load CHIRP module %s: %s"
            % (os.path.basename(module_path), exc)
        ) from exc
    finally:
        directory.LOG.setLevel(old_log_level)


def _allow_driver_specific_modes():
    """Permit declared radio modes rejected by CHIRP's shared memory map."""
    from chirp import chirp_common

    valid = tuple(chirp_common.Memory._valid_map["mode"])
    extra = tuple(mode for mode in ("DR", "R-CW") if mode not in valid)
    if extra:
        chirp_common.Memory._valid_map["mode"] = valid + extra


def _is_newchirp_driver(radio_class):
    module = getattr(radio_class, "__module__", "") or ""
    return (
        module.startswith("chirp.drivers.newchirp_")
        or module.startswith("newchirp.drivers.")
    )


def _prefer_newchirp_drivers(directory):
    for radio_class, ident in list(directory.RADIO_TO_DRV.items()):
        if not _is_newchirp_driver(radio_class):
            continue
        current = directory.DRV_TO_RADIO.get(ident)
        if current is None or not _is_newchirp_driver(current):
            directory.DRV_TO_RADIO[ident] = radio_class


def _upstream_driver_modules(source, newchirp_driver_dir):
    if not newchirp_driver_dir or not os.path.isdir(newchirp_driver_dir):
        return None
    installed = os.path.join(source, "chirp", "drivers")
    if os.path.realpath(newchirp_driver_dir) == os.path.realpath(installed):
        return None
    return [
        os.path.splitext(os.path.basename(path))[0]
        for path in glob.glob(os.path.join(installed, "*.py"))
        if not os.path.basename(path).startswith("newchirp_")
    ]


# Labels the Web Programmer saved for radios the desktop knows under another
# maker or model name.
WEB_BACKUP_NAMES = {
    ("Radioddity", "UV-5G Pro"): ("Baofeng", "UV-5G Pro"),
    ("LUITON", "LT-898UV"): ("Leixen", "VV-898"),
}


def _web_backup_key(*parts):
    return re.sub(r"[^a-z0-9+]+", "", "".join(parts).lower())


def web_backup_class(directory, metadata, filedata, filename):
    """The driver for a Web Programmer backup whose label no driver has.

    Until 2026-12-27 the Web Programmer labelled backups with its catalog
    name. For a rebadged radio that is "GT-3, GT-3 MK II (use UV-5R)", and
    for a model with a variant it is "FT5D" or "UV-32 WaveX". No driver has
    those names, so the desktop refused the file with "Unsupported model"
    (mailbox UID 1754). Returns None unless exactly one driver fits.
    """
    from chirp import chirp_common

    vendor = str(metadata.get("vendor") or "")
    model = str(metadata.get("model") or "")
    if not model:
        return None
    vendor, model = WEB_BACKUP_NAMES.get((vendor, model), (vendor, model))
    names = []
    for radio_class in directory.DRV_TO_RADIO.values():
        if not issubclass(radio_class, chirp_common.FileBackedRadio):
            continue
        for named in list(radio_class.ALIASES) + [radio_class]:
            names.append((named, radio_class))

    uses = re.findall(r"\([^)]*?\buse ([^)]+)\)", model, re.IGNORECASE)
    if uses:
        target = _web_backup_key(uses[-1])
        full = [
            entry for entry in names
            if _web_backup_key(entry[0].VENDOR, entry[0].MODEL) == target
        ]
        bare = [
            entry for entry in names
            if _web_backup_key(entry[0].MODEL) == target
        ]
        makers = [part for part in vendor.split("/") if part]
        found = full or [
            entry for entry in bare if entry[0].VENDOR in makers
        ] or bare
        # "use UV-K5" means the stock radio, not a custom-firmware variant.
        found = [entry for entry in found if not entry[0].VARIANT] or found
    else:
        target = _web_backup_key(model)
        found = [
            entry for entry in names
            if entry[0].VENDOR == vendor
            and target in (
                _web_backup_key(entry[0].MODEL),
                _web_backup_key(entry[0].MODEL, entry[0].VARIANT),
            )
        ]
    classes = list(dict.fromkeys(entry[1] for entry in found))
    if len(classes) > 1:
        # FT2D and FT2D v2 differ only in the image's own model bytes.
        classes = [
            radio_class for radio_class in classes
            if radio_class.match_model(filedata, filename)
        ]
    return classes[0] if len(classes) == 1 else None


def _accept_web_backups(directory):
    """Let every image lookup open backups with the old web labels."""
    from chirp import chirp_common, errors

    original = directory.get_radio_by_image
    if getattr(original, "_newchirp_web_backups", False):
        return

    def get_radio_by_image(image_file):
        try:
            return original(image_file)
        except errors.ImageMetadataInvalidModel as exc:
            with open(image_file, "rb") as handle:
                filedata = handle.read()
            data, metadata = chirp_common.CloneModeRadio._strip_metadata(
                filedata
            )
            if metadata.get("rclass") != "DynamicRadioAlias":
                raise
            radio_class = web_backup_class(
                directory, metadata, data, image_file
            )
            if radio_class is None:
                raise exc
            return radio_class(image_file)

    get_radio_by_image._newchirp_web_backups = True
    directory.get_radio_by_image = get_radio_by_image


def _finish_loading(directory, module_path):
    _prefer_newchirp_drivers(directory)
    _accept_web_backups(directory)
    if module_path:
        _load_module(os.path.abspath(module_path), directory)
    return directory


SANDBOX_SERIAL_HANDLE_ENV = "NEWCHIRP_SANDBOX_SERIAL_HANDLE"
SANDBOX_SERIAL_PORT_ENV = "NEWCHIRP_SANDBOX_SERIAL_PORT"


def _sandbox_port_name(name):
    """COM3 for "COM3", "com3" or "\\\\.\\COM3"; None for anything else."""
    text = str(name or "").strip().upper()
    if text.startswith("\\\\.\\"):
        text = text[4:]
    return text if re.match(r"^COM[1-9][0-9]{0,2}$", text) else None


def adopt_sandbox_serial_handle(environ=None, win32=None, kernel32=None):
    """Inside the Windows module sandbox, open the port from an inherited handle.

    An AppContainer can't open \\\\.\\COMn itself, so newchirp_win_sandbox.py
    opens it and passes the handle. pyserial (and any driver that calls it)
    still asks for the port by name; this answers that one name with a fresh
    duplicate of the inherited handle, so close and reopen keep working.
    Returns True when the patch was installed.
    """
    environ = os.environ if environ is None else environ
    raw_handle = environ.get(SANDBOX_SERIAL_HANDLE_ENV)
    port = _sandbox_port_name(environ.get(SANDBOX_SERIAL_PORT_ENV))
    if not raw_handle or port is None:
        return False
    try:
        inherited = int(raw_handle)
    except ValueError:
        return False
    if win32 is None:
        if os.name != "nt":
            return False
        from serial import win32
    if kernel32 is None:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.DuplicateHandle.argtypes = [
            wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE,
            ctypes.POINTER(wintypes.HANDLE), wintypes.DWORD, wintypes.BOOL,
            wintypes.DWORD,
        ]

    original = win32.CreateFile

    def create_file(name, *args, **kwargs):
        if _sandbox_port_name(name) != port:
            return original(name, *args, **kwargs)
        import ctypes
        from ctypes import wintypes

        process = kernel32.GetCurrentProcess()
        copy = wintypes.HANDLE()
        # DUPLICATE_SAME_ACCESS = 2; the copy is not inheritable.
        if not kernel32.DuplicateHandle(
            process, inherited, process, ctypes.byref(copy), 0, False, 2
        ):
            return win32.INVALID_HANDLE_VALUE
        return copy.value

    win32.CreateFile = create_file
    return True


def load_chirp(
    source, vendor, newchirp_driver_dir=None, module_path=None
):
    # pyserial is shipped as a pure-Python wheel inside NewChirp. Python can
    # import it directly without pip or a user-level installation.
    sys.path.insert(0, vendor)
    sys.path.insert(0, source)
    # Driver prompt/error strings use CHIRP's process-wide translation hook.
    # The headless bridge keeps the original English strings.
    builtins._ = lambda message: message
    try:
        import serial  # noqa: F401
    except ImportError as exc:
        raise RuntimeError(
            "NewChirp's bundled serial backend could not be loaded. "
            "Reinstall NewChirp so its support files are restored."
        ) from exc
    adopt_sandbox_serial_handle()
    from chirp import directory

    # Some packaged builds install NewChirp overrides beside CHIRP's own
    # drivers. Reregistration must therefore be enabled before the initial
    # directory scan, or an override such as TIDRADIO_TD-H3 collides with the
    # upstream class while it is being imported.
    old_log_level = directory.LOG.level
    directory.LOG.setLevel(logging.ERROR)
    try:
        directory.enable_reregistrations()
        directory.import_drivers(
            limit=_upstream_driver_modules(source, newchirp_driver_dir))
        _prefer_newchirp_drivers(directory)
        _allow_driver_specific_modes()
    finally:
        directory.LOG.setLevel(old_log_level)
    # chirp.drivers resets DeprecationWarning handling while it imports, so
    # apply NewChirp's filter again before loading overrides or image data.
    warnings.filterwarnings(
        "ignore",
        category=DeprecationWarning,
        module=r"chirp(\.|$)",
    )
    if newchirp_driver_dir and os.path.isdir(newchirp_driver_dir):
        # NewChirp drivers may intentionally replace a bundled CHIRP driver
        # while preserving its stable model identifier.
        installed_driver_dir = os.path.realpath(
            os.path.join(source, "chirp", "drivers")
        )
        requested_driver_dir = os.path.realpath(newchirp_driver_dir)
        if requested_driver_dir == installed_driver_dir:
            # The initial directory scan already loaded the overrides.
            return _finish_loading(directory, module_path)
        old_log_level = directory.LOG.level
        directory.LOG.setLevel(logging.ERROR)
        try:
            for driver_path in sorted(
                glob.glob(os.path.join(newchirp_driver_dir, "*.py"))
            ):
                module_name = os.path.splitext(
                    os.path.basename(driver_path)
                )[0]
                if module_name.startswith("_"):
                    continue
                full_name = "newchirp.drivers.%s" % module_name
                existing = sys.modules.get(full_name)
                if existing is not None:
                    existing_path = getattr(existing, "__file__", None)
                    if (
                        existing_path
                        and os.path.realpath(existing_path)
                        == os.path.realpath(driver_path)
                    ):
                        continue
                spec = importlib.util.spec_from_file_location(
                    full_name, driver_path
                )
                if spec is None or spec.loader is None:
                    raise RuntimeError(
                        "Could not load NewChirp driver %s" % driver_path
                    )
                module = importlib.util.module_from_spec(spec)
                sys.modules[full_name] = module
                spec.loader.exec_module(module)
        finally:
            directory.LOG.setLevel(old_log_level)
    return _finish_loading(directory, module_path)


def _selectable_radio(radio_class):
    from chirp import chirp_common

    return not (
        issubclass(radio_class, chirp_common.FileBackedRadio)
        and not issubclass(radio_class, chirp_common.CloneModeRadio)
    )


def alias_models(directory):
    """Rebadged radios CHIRP lists as aliases, mapped to their driver ID.

    CHIRP's own model picker shows a driver's ALIASES (Radioddity QB25 for
    the QYT KT7900D, Baofeng UV-82III for the BF-A58S, and others), but they
    are not registered drivers. NewChirp listed only DRV_TO_RADIO, so owners
    of these radios could not find them (2026-11-30 report, mailbox UID
    1139: a Radioddity QB25 owner chose the DB25-G instead).
    Returns {alias ID: (alias vendor, driver ID)}.
    """
    aliases = {}
    for identifier, radio_class in directory.DRV_TO_RADIO.items():
        if not _selectable_radio(radio_class):
            continue
        for alias in getattr(radio_class, "ALIASES", None) or []:
            alias_id = directory.radio_class_id(alias)
            if alias_id in directory.DRV_TO_RADIO or alias_id in aliases:
                continue
            aliases[alias_id] = (str(alias.VENDOR), identifier)
    return aliases


def get_radio_class(directory, model):
    """The driver class for a model ID, including CHIRP alias models."""
    if model in directory.DRV_TO_RADIO:
        return directory.get_radio(model)
    alias = alias_models(directory).get(model)
    if alias is not None:
        return directory.get_radio(alias[1])
    return directory.get_radio(model)


def live_models_by_vendor(directory):
    """Return selectable serial/transport radios, excluding file-only models.

    CHIRP alias models are listed under their own vendor and program with
    their driver's class.
    """
    models_by_vendor = {}
    for identifier, radio_class in directory.DRV_TO_RADIO.items():
        if not _selectable_radio(radio_class):
            continue
        models_by_vendor.setdefault(
            str(radio_class.VENDOR), []
        ).append(identifier)
    for alias_id, (vendor, _driver) in alias_models(directory).items():
        models_by_vendor.setdefault(vendor, []).append(alias_id)
    return models_by_vendor


def memory_json(mem):
    return {
        "location": mem.number,
        "name": mem.name,
        "frequency": mem.freq / 1_000_000,
        "duplex": mem.duplex,
        "offset": mem.offset / 1_000_000,
        "tone": mem.tmode,
        "txTone": mem.rtone,
        "rxTone": mem.ctone,
        "dtcs": mem.dtcs,
        "dtcsPolarity": mem.dtcs_polarity,
        "rxDtcs": mem.rx_dtcs,
        "crossMode": mem.cross_mode,
        "mode": mem.mode,
        "step": mem.tuning_step,
        "skip": mem.skip,
        # A level without watts is 0 dBm, and CHIRP treats a 0 dBm
        # PowerLevel as false: "mem.power or" blanked every channel's
        # power for Ferrite and other label-only drivers, so the app showed
        # Low (2026-12-15 RT-950 Pro Ferrite report, mailbox UID 1476).
        "power": str(mem.power) if mem.power is not None else "",
        "comment": mem.comment,
        "extras": extra_fields_json(mem),
    }


def external_memory_owner(radio):
    """Return the object that loads and stores a channel's metadata fields.

    A whole radio keeps comments in its own image metadata. A channel
    subdevice (a zone or band) has none, and its channel numbers restart at
    1, so storing its comments on the parent by its own numbers made channel
    n of every zone share one comment (2026-12-06 Baofeng 5RH Pro report,
    mailbox UID 1290). A subdevice that maps its numbers to the parent's
    (it overrides get_memory_extra) handles them itself; any other gets its
    own keys in the parent's metadata.
    """
    from chirp import chirp_common

    if not isinstance(radio, chirp_common.ExternalMemoryProperties):
        return None
    if hasattr(radio, "_metadata"):
        return radio
    parent = getattr(radio, "_parent", None)
    if not (
        isinstance(parent, chirp_common.ExternalMemoryProperties)
        and hasattr(parent, "_metadata")
    ):
        return None
    own = getattr(type(radio), "get_memory_extra", None)
    if own not in (
        getattr(type(parent), "get_memory_extra", None),
        chirp_common.ExternalMemoryProperties.get_memory_extra,
        chirp_common.CloneModeRadio.get_memory_extra,
    ):
        return radio
    return _SubdeviceExtras(parent, _subdevice_index(parent, radio))


def _subdevice_index(parent, radio):
    """Position of [radio] among [parent]'s subdevices (0 if not found)."""
    cached = getattr(radio, "_newchirp_subdevice_index", None)
    if cached is not None:
        return cached
    index = 0
    try:
        for position, candidate in enumerate(parent.get_sub_devices()):
            if type(candidate).__name__ == type(radio).__name__ and (
                getattr(candidate, "VARIANT", None)
                == getattr(radio, "VARIANT", None)
            ):
                index = position
                break
    except Exception:
        pass
    try:
        radio._newchirp_subdevice_index = index
    except Exception:
        pass
    return index


class _SubdeviceExtras:
    """Comments of one subdevice, stored in its parent's image metadata.

    The first subdevice keeps CHIRP's plain "0001_comment" keys, so images
    saved before this change keep their comments there; the others use
    "sub2/0001_comment" and so on.
    """

    def __init__(self, parent, index):
        self._parent = parent
        self._prefix = "" if index == 0 else "sub%i/" % (index + 1)

    def _key(self, number):
        if not isinstance(number, int):
            return None
        if self._parent.get_features().has_comment:
            return None
        return "%s%04i_comment" % (self._prefix, number)

    def _extras(self):
        return self._parent._metadata.setdefault("mem_extra", {})

    def get_memory_extra(self, memory):
        key = self._key(memory.number)
        if key is not None:
            try:
                memory.comment = self._extras().get(key, "")
            except Exception:
                pass
        return memory

    def set_memory_extra(self, memory):
        key = self._key(memory.number)
        if key is None:
            return
        if memory.comment:
            self._extras()[key] = memory.comment
        else:
            self._extras().pop(key, None)

    def erase_memory_extra(self, number):
        key = self._key(number)
        if key is not None:
            self._extras().pop(key, None)


def memory_with_extras(radio, number):
    """Load a channel plus CHIRP's metadata-backed fields such as comments."""
    memory = radio.get_memory(number)
    owner = external_memory_owner(radio)
    if owner is not None:
        memory = owner.get_memory_extra(memory)
    return memory


def list_channels(radio, progress=None):
    """Decode every channel, one at a time.

    A driver that cannot decode one slot (a value outside its tables, a
    record written by other software) used to stop the whole channel list
    with "could not decode the channel map" (2026-11-26 IC-E90 report,
    mailbox UID 1017). Each slot is now decoded on its own: failures are
    returned separately with the raw record so the app can say which
    channels were left untouched, and the bug report carries the details.
    Upload already refuses a slot that cannot be loaded, so those channels
    are protected from writes. If no slot decodes at all, the decoder
    itself is wrong and the first error is raised as before.
    """
    start, end = radio.get_features().memory_bounds
    locations = list(range(start, end + 1))
    channels = []
    undecoded = []
    first_error = None
    for index, location in enumerate(locations):
        try:
            mem = memory_with_extras(radio, location)
        except Exception as exc:
            if first_error is None:
                first_error = exc
            try:
                raw = str(radio.get_raw_memory(location))
            except Exception:
                raw = ""
            detail = str(exc).strip() or exc.__class__.__name__
            print("Channel %s could not be decoded: %s" % (location, detail),
                  file=sys.stderr)
            undecoded.append({
                "location": location,
                "error": detail,
                "raw": raw[:512],
            })
        else:
            if not mem.empty:
                channels.append(memory_json(mem))
        if progress is not None:
            progress(index, len(locations))
    if locations and len(undecoded) == len(locations):
        raise first_error
    return channels, undecoded


def repair_uninitialized_extras(memory):
    """Give extras that failed to load a valid default before writing.

    A slot written by other software can hold a byte outside a driver's
    option table (for example Baofeng 5RM PTT-ID 0xFF). CHIRP then logs
    "Failed to load ... out of range", leaves the value unset, and the
    driver's set_memory fails with "x not in list", blocking the whole
    upload. The stored byte was invalid, so the first valid option is the
    safe replacement. Returns the names of repaired settings.
    """
    from chirp.settings import (
        RadioSetting,
        RadioSettingValueBoolean,
        RadioSettingValueFloat,
        RadioSettingValueInteger,
        RadioSettingValueList,
        RadioSettingValueString,
    )

    repaired = []
    extra = getattr(memory, "extra", None)
    if not extra:
        return repaired
    for setting in extra.walk() if hasattr(extra, "walk") else extra:
        if not isinstance(setting, RadioSetting):
            continue
        for value in setting.values():
            if value.initialized:
                continue
            try:
                if isinstance(value, RadioSettingValueList):
                    value.set_value(value.get_options()[0])
                elif isinstance(value, RadioSettingValueBoolean):
                    value.set_value(False)
                elif isinstance(value, (RadioSettingValueInteger,
                                        RadioSettingValueFloat)):
                    value.set_value(value.get_min())
                elif isinstance(value, RadioSettingValueString):
                    value.set_value("")
                else:
                    continue
            except Exception:
                continue
            repaired.append(setting.get_name())
    if repaired:
        logging.getLogger("newchirp.bridge").warning(
            "Channel %s: reset invalid stored value(s) for %s",
            getattr(memory, "number", "?"),
            ", ".join(repaired),
        )
    return repaired


def set_memory_with_extras(radio, memory):
    """Write a channel and persist fields CHIRP stores outside radio memory."""
    repair_uninitialized_extras(memory)
    radio.set_memory(memory)
    owner = external_memory_owner(radio)
    if owner is not None:
        owner.set_memory_extra(memory)


def erase_memory_with_extras(radio, number):
    """Erase a channel and remove its metadata-backed fields."""
    radio.erase_memory(number)
    owner = external_memory_owner(radio)
    if owner is not None:
        owner.erase_memory_extra(number)


def extra_fields_json(mem):
    from chirp.settings import (
        RadioSettingValueBoolean,
        RadioSettingValueFloat,
        RadioSettingValueInteger,
        RadioSettingValueList,
    )

    fields = []
    for setting in mem.extra:
        value = setting.value
        if not value.initialized:
            try:
                value.initialize()
            except Exception:
                pass
        current = value.get_value()
        choices = []
        if current is None:
            kind = "unsupported"
            current = None
            is_mutable = False
        elif isinstance(value, RadioSettingValueBoolean):
            kind = "boolean"
            current = bool(current)
            is_mutable = value.get_mutable()
        elif isinstance(value, RadioSettingValueList):
            kind = "choice"
            choices = [str(option) for option in value.get_options()]
            current = str(current)
            is_mutable = value.get_mutable()
        elif isinstance(value, RadioSettingValueInteger):
            kind = "integer"
            current = int(current)
            is_mutable = value.get_mutable()
        elif isinstance(value, RadioSettingValueFloat):
            kind = "number"
            current = float(current)
            is_mutable = value.get_mutable()
        else:
            kind = "string"
            current = str(current).rstrip()
            is_mutable = value.get_mutable()
        fields.append({
            "name": setting.get_name(),
            "label": setting.get_shortname(),
            "documentation": extra_field_doc(setting),
            "kind": kind,
            "value": current,
            "choices": choices,
            "mutable": is_mutable,
        })
    return fields


_EXTRA_FIELD_DOCS = {
    "bcl": (
        "Busy Channel Lockout. Prevents transmitting when the channel is "
        "already in use; the radio sounds an alert instead of transmitting."
    ),
    "bclo": (
        "Busy Channel Lockout. Prevents transmitting when the channel is "
        "already in use; the radio sounds an alert instead of transmitting."
    ),
    "pttid": (
        "PTT ID. Controls when the radio sends its programmed station ID: "
        "at the beginning (BOT), end (EOT), both, or not at all."
    ),
    "pttidcode": (
        "PTT ID Code. Selects which programmed station-identification code "
        "this channel transmits."
    ),
    "scode": (
        "S-CODE. Selects which stored signaling or PTT-ID code this channel "
        "uses. The code text is configured in the radio's signaling settings."
    ),
    "rxdtmf": (
        "RX DTMF. Controls whether incoming DTMF signaling is decoded on "
        "this channel."
    ),
    "fhss": (
        "Frequency-hopping spread spectrum. Changes frequency rapidly to "
        "reduce interference; only supported by compatible radios."
    ),
    "scramble": (
        "Voice inversion scrambling. Obscures analog voice; another compatible "
        "radio or scanner must use the same scramble setting."
    ),
    "compander": (
        "Compander. Compresses loud audio before transmission and expands it "
        "on receive to reduce level differences."
    ),
    "talkaround": (
        "Talkaround. Transmits on the receive frequency, bypassing the "
        "repeater input offset."
    ),
}


def extra_field_doc(setting):
    """Return CHIRP's documentation or a concise fallback for common terms."""
    documentation = setting_doc(setting)
    if documentation:
        return documentation
    for value in (setting.get_shortname(), setting.get_name()):
        key = re.sub(r"[^a-z0-9]+", "", str(value).lower())
        if key in _EXTRA_FIELD_DOCS:
            return _EXTRA_FIELD_DOCS[key]
    return None


def features_json(radio):
    features = radio.get_features()
    memory_start, memory_end = features.memory_bounds
    return {
        "duplexes": list(features.valid_duplexes),
        "toneModes": list(features.valid_tmodes),
        "crossModes": list(features.valid_cross_modes),
        "modes": list(features.valid_modes),
        "steps": list(features.valid_tuning_steps),
        "skips": list(features.valid_skips),
        "powers": [str(level) for level in features.valid_power_levels],
        "tones": list(features.valid_tones),
        "dtcsCodes": list(features.valid_dtcs_codes),
        "memoryStart": memory_start,
        "memoryEnd": memory_end,
        "nameLength": features.valid_name_length,
        "validCharacters": features.valid_characters,
        "validBands": [
            {
                "startMhz": start / 1_000_000,
                "endMhz": end / 1_000_000,
            }
            for start, end in features.valid_bands
        ],
        "hasTuningStep": features.has_tuning_step,
        "hasNostepTuning": features.has_nostep_tuning,
    }


def setting_doc(element):
    doc = getattr(element, "__doc__", None)
    if not isinstance(doc, str):
        return None
    doc = doc.strip()
    if not doc or doc == element.get_name():
        return None
    return doc


def setting_value_json(setting):
    from chirp.settings import (
        RadioSettingValueBoolean,
        RadioSettingValueFloat,
        RadioSettingValueInteger,
        RadioSettingValueList,
        RadioSettingValueString,
    )

    value = setting.value
    if not value.initialized:
        try:
            value.initialize()
        except Exception:
            pass
    current = value.get_value()
    options = []
    minimum = None
    maximum = None
    step = None
    min_length = None
    max_length = None
    if current is None:
        kind = "unsupported"
        current = None
        mutable = False
    elif isinstance(value, RadioSettingValueBoolean):
        kind = "boolean"
        current = bool(current)
        mutable = value.get_mutable()
    elif isinstance(value, RadioSettingValueList):
        kind = "choice"
        options = [str(option) for option in value.get_options()]
        current = str(current)
        mutable = value.get_mutable()
    elif isinstance(value, RadioSettingValueInteger):
        kind = "integer"
        current = int(current)
        minimum = int(value.get_min())
        maximum = int(value.get_max())
        step = int(value.get_step())
        mutable = value.get_mutable()
    elif isinstance(value, RadioSettingValueFloat):
        kind = "number"
        current = float(current)
        minimum_value = value.get_min()
        maximum_value = value.get_max()
        if maximum_value is None:
            maximum_value = getattr(value, "_max", None)
        if minimum_value is not None:
            minimum = float(minimum_value)
        if maximum_value is not None:
            maximum = float(maximum_value)
        mutable = value.get_mutable()
    else:
        kind = "string"
        current = str(current).rstrip()
        if isinstance(value, RadioSettingValueString):
            min_length = int(value.minlength)
            max_length = int(value.maxlength)
        mutable = value.get_mutable()
    return {
        "kind": kind,
        "value": current,
        "options": options,
        "mutable": bool(mutable),
        "min": minimum,
        "max": maximum,
        "step": step,
        "minLength": min_length,
        "maxLength": max_length,
    }


def settings_tree_json(elements, prefix=()):
    from chirp.settings import RadioSetting, RadioSettingGroup

    result = []
    for index, element in enumerate(elements):
        path = list(prefix + (index,))
        base = {
            "id": path,
            "name": element.get_name(),
            "shortName": element.get_shortname(),
            "documentation": setting_doc(element),
        }
        if isinstance(element, RadioSetting):
            if len(element) != 1:
                result.append({
                    **base,
                    "kind": "unsupported",
                    "value": None,
                    "options": [],
                    "mutable": False,
                    "min": None,
                    "max": None,
                    "step": None,
                    "minLength": None,
                    "maxLength": None,
                })
                continue
            result.append({**base, **setting_value_json(element)})
        elif isinstance(element, RadioSettingGroup):
            result.append({
                **base,
                "kind": "group",
                "value": None,
                "options": [],
                "mutable": False,
                "min": None,
                "max": None,
                "step": None,
                "minLength": None,
                "maxLength": None,
                "children": settings_tree_json(element, tuple(path)),
            })
    return result


def coerce_setting_value(element, value):
    """Match JSON values to labels or native option values.

    Some drivers expose numeric RadioSettingValueList options such as
    0-8. JSON serializes those as strings, but CHIRP expects the original
    integer when applying the value.
    """
    from chirp.settings import RadioSettingValueList

    if not isinstance(element.value, RadioSettingValueList):
        return value
    for option in element.value.get_options():
        if option == value or str(option) == str(value):
            return option
    return value


def _keep_list_index(value, raw):
    """Make a list setting hold an index its option list does not cover.

    Drivers store a list setting with int(value), which looks the current
    option up in the list. A raw index such as 13 against a 12-entry key list
    then fails with "13 is not in list" and blocks every settings write
    (2026-11-29 KG-1000G Key C, mailbox UID 1131). Give this one value its
    own option list, padded with placeholders, so int(value) is the radio's
    own index. The shared module-level list stays unchanged.
    """
    options = list(value.get_options())
    if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 0:
        while len(options) <= raw:
            options.append("Radio value %i" % len(options))
        value._options = options
        value._current = options[raw]
    else:
        label = str(raw)
        if label not in options:
            options.append(label)
        value._options = options
        value._current = label


def preserve_unloadable_settings(settings):
    """Write back settings CHIRP could not load exactly as the radio had them.

    A driver's range can be narrower than what a radio really stores, for
    example a UV-5R factory squelch calibration of 124 against CHIRP's 0-123.
    CHIRP logs "Failed to load ...", leaves the value unset, and the driver's
    set_settings then fails on int(None), so no setting can be written
    (2026-11-20 UV-5R report, mailbox INBOX:833). The app shows such a value
    as unsupported and never changes it. Restore the radio's own stored value
    without validation and mark it read-only so drivers that honour
    mutability skip it; either way the radio's bytes stay unchanged.
    Returns the names of preserved settings.
    """
    from chirp.settings import RadioSetting, RadioSettingValueList

    preserved = []
    if not settings:
        return preserved
    for group in settings:
        for setting in group.walk() if hasattr(group, "walk") else [group]:
            if not isinstance(setting, RadioSetting):
                continue
            for value in setting.values():
                if value.initialized:
                    continue
                raw = getattr(value, "_preinit_current", None)
                if raw is None or isinstance(raw, Exception):
                    continue
                if isinstance(value, RadioSettingValueList):
                    _keep_list_index(value, raw)
                else:
                    value._current = raw
                value._preinit_current = None
                value.set_mutable(False)
                preserved.append(setting.get_name())
    if preserved:
        logging.getLogger("newchirp.bridge").info(
            "Preserving radio values CHIRP could not load: %s",
            ", ".join(preserved))
    return preserved


def apply_setting_changes(settings, changes):
    from chirp.settings import RadioSetting, RadioSettingValueList

    for change in changes:
        path = change.get("id")
        if not isinstance(path, list) or not path:
            raise RuntimeError("A radio setting change was missing its path.")
        element = settings
        try:
            for index in path:
                element = list(element)[int(index)]
        except (IndexError, TypeError, ValueError) as exc:
            raise RuntimeError(
                "A radio setting change no longer matches the image."
            ) from exc
        if not isinstance(element, RadioSetting) or len(element) != 1:
            raise RuntimeError(
                "A radio setting change targeted an unsupported value."
            )
        if not element.value.get_mutable():
            continue
        value = coerce_setting_value(element, change.get("value"))
        try:
            element.value = value
        except Exception as exc:
            label = element.get_shortname() or element.get_name()
            raise RuntimeError(
                "Radio setting %r rejected value %r: %s"
                % (label, value, exc)
            ) from exc


def _valid_ctcss(chirp_common, value):
    try:
        return float(value) in chirp_common.TONES
    except (TypeError, ValueError):
        return False


def _tone_in_use(target, item):
    """Whether a channel's tone mode uses rtone or ctone (CHIRP rules)."""
    mode = item.get("tone") or ""
    if mode == "Tone":
        return target == "rtone"
    if mode == "TSQL":
        return target == "ctone"
    if mode == "Cross":
        tx, _, rx = (item.get("crossMode") or "").partition("->")
        return (target == "rtone" and tx == "Tone") or (
            target == "ctone" and rx == "Tone")
    return False


_POWER_SYNONYMS = {"super high": "turbo", "turbo": "super high"}
_WATTS = re.compile(r"^\s*(\d+(?:\.\d+)?|\.\d+)\s*(?:w|watts?)?\s*$", re.I)


def match_power_level(levels, text):
    """The radio's power level for a channel's power text, or None.

    CSV files name power in many ways: the driver's own label ("H"), a word
    ("High" for a radio labelled "H"), or watts ("5", "5.0W"; upstream
    CHIRP's CSV export). Only exact labels used to match, so a KG-935G Plus
    CSV with watts left every new channel at the driver's default Low
    (2026-12-14 report, mailbox UID 1471).
    """
    levels = list(levels or [])
    text = str(text or "").strip()
    if not levels or not text:
        return None
    for level in levels:
        if str(level) == text:
            return level
    folded = text.casefold()
    for level in levels:
        if str(level).casefold() == folded:
            return level
    # AnyTone's manuals say "Super High" where its CPS and NewChirp say
    # "Turbo" (AT-D168UV, mailbox UID 1491).
    synonym = _POWER_SYNONYMS.get(" ".join(folded.split()))
    if synonym:
        for level in levels:
            if str(level).casefold() == synonym:
                return level
    prefixed = [
        level for level in levels
        if str(level).casefold().startswith(folded)
        or folded.startswith(str(level).casefold())
    ]
    if len(prefixed) == 1:
        return prefixed[0]
    watts = _WATTS.match(text)
    if watts and float(watts.group(1)) > 0:
        from chirp import chirp_common
        # A CHIRP PowerLevel's float() is dBm, so compare in dBm.
        target = chirp_common.watts_to_dBm(float(watts.group(1)))
        try:
            return min(levels, key=lambda level: abs(float(level) - target))
        except (TypeError, ValueError):
            return None
    return None


def apply_json(radio, mem, item, dropped_extras=None, notes=None):
    """Apply a channel's JSON fields to a memory; return the locked fields.

    With a dropped_extras list, an extra value the slot does not accept is
    left as the radio has it and recorded as (label, value) instead of
    stopping the write. Notes about values NewChirp could not use go in
    notes when given.
    """
    from chirp import chirp_common
    from chirp.settings import InvalidValueError

    fields = {
        "name": "name", "duplex": "duplex", "tone": "tmode",
        "txTone": "rtone", "rxTone": "ctone", "dtcs": "dtcs",
        "dtcsPolarity": "dtcs_polarity", "rxDtcs": "rx_dtcs",
        "crossMode": "cross_mode", "mode": "mode", "step": "tuning_step",
        "skip": "skip", "comment": "comment",
    }
    skipped_fields = []

    def set_mem(name, value):
        if name in mem.immutable:
            if getattr(mem, name, None) != value:
                skipped_fields.append(name)
            return
        setattr(mem, name, value)

    set_mem("number", int(item["location"]))
    set_mem("freq", int(round(float(item["frequency"]) * 1_000_000)))
    set_mem("offset", int(round(float(item["offset"]) * 1_000_000)))
    for source, target in fields.items():
        value = item[source]
        if (target == "cross_mode" and item.get("tone") != "Cross"
                and value not in chirp_common.CROSS_MODES):
            # Only Cross channels use the cross mode. A CSV with a blank
            # CrossMode cell must not stop the write of an ordinary channel
            # (2026-11-20 UV-32 report, mailbox INBOX:828).
            continue
        if (target in ("rtone", "ctone")
                and not _valid_ctcss(chirp_common, value)
                and not _tone_in_use(target, item)):
            # Spreadsheets write "0" or "0.0" for "no tone". CHIRP rejects
            # that even for a tone the channel's mode never uses (2026-12-03
            # AT-778UV report, UIDs 1232/1236: Tone channels with a blank
            # downlink tone). Keep the driver's own value for an unused tone.
            continue
        if (target == "skip" and value != mem.skip
                and value not in (radio.get_features().valid_skips or [])):
            # The radio has no such scan setting. The IC-7300 has none at
            # all (valid_skips = []), yet a CSV or the edit screen can mark
            # a channel Skip, and CHIRP's CI-V write then stopped with
            # KeyError: 'skip' (2026-12-22 report, mailbox UID 1670). Keep
            # the driver's value and report the field as left unchanged.
            skipped_fields.append("skip")
            continue
        set_mem(target, value)
    if item.get("power"):
        levels = radio.get_features().valid_power_levels
        level = match_power_level(levels, item["power"])
        if level is not None:
            set_mem("power", level)
        elif levels:
            if notes is not None:
                notes.append(
                    "Power %r is not one of this radio's levels (%s); the "
                    "channel kept its current power"
                    % (str(item["power"]), ", ".join(str(x) for x in levels))
                )
    extra_values = {
        field["name"]: field.get("value")
        for field in item.get("extras", [])
    }
    for setting in mem.extra:
        if extra_values.get(setting.get_name()) is None:
            # No value: the driver could not decode the radio's own value
            # (2026-11-25 5RX report: S-CODE byte 15, outside the CPS's
            # 1-15 list, read as None and stopped the write with "None is
            # not in list"). Leave the setting as the radio has it.
            continue
        if setting.value.get_mutable():
            value = coerce_setting_value(
                setting, extra_values[setting.get_name()]
            )
            if dropped_extras is None:
                setting.value = value
                continue
            try:
                setting.value = value
            except InvalidValueError:
                dropped_extras.append(
                    (setting.get_shortname() or setting.get_name(), value)
                )
    set_mem("empty", False)
    return skipped_fields


def nearest_programmable_frequency(frequency_hz, steps_khz):
    """Return the closest frequency representable by one of the steps."""
    nearest = None
    nearest_distance = None
    for step_khz in steps_khz:
        if abs(float(step_khz) - 8.33) < 0.001:
            continue
        step_hz = int(round(float(step_khz) * 1000))
        if step_hz <= 0:
            continue
        candidate = int(round(frequency_hz / step_hz)) * step_hz
        distance = abs(candidate - frequency_hz)
        if nearest_distance is None or distance < nearest_distance:
            nearest = candidate
            nearest_distance = distance
    return nearest


def channel_validation_message(memory, errors, steps_khz):
    """Add a frequency suggestion to CHIRP's unsupported-step error."""
    message = str(errors[0])
    if message.startswith("Unable to find a supported tuning step for "):
        nearest = nearest_programmable_frequency(memory.freq, steps_khz)
        if nearest is not None:
            message += (
                "\nNearest frequency supported by this radio: %.6f MHz."
                % (nearest / 1_000_000)
            )
    return message


def fit_tuning_step(radio, memory):
    """Give a channel a tuning step the radio accepts, when one fits.

    2026-11-28 MD-UV380 report (mailbox UID 1105): the GMRS starter's 2.5 kHz
    step was refused ("Tuning step 2.50 not supported") although the radio
    stores no step at all. Radios without a step field get any valid step
    silently; radios with one get the first valid step that fits the
    frequency and the change is reported.
    """
    from chirp import chirp_common

    features = radio.get_features()
    steps = list(features.valid_tuning_steps or [])
    step = getattr(memory, "tuning_step", None)
    if not steps or features.has_nostep_tuning or step in steps:
        return None
    freq = int(getattr(memory, "freq", 0) or 0)

    def fits(candidate):
        return freq > 0 and freq % int(round(candidate * 1000)) == 0

    try:
        required = chirp_common.required_step(freq) if freq else None
    except Exception:
        required = None
    choice = required if required in steps else next(
        (candidate for candidate in steps if fits(candidate)), None)
    if not features.has_tuning_step:
        memory.tuning_step = choice if choice is not None else steps[0]
        return None
    if choice is None:
        return None
    memory.tuning_step = choice
    return "tuning step %.2f kHz is not offered; using %.2f kHz" % (
        step or 0, choice)


def normalize_upload_memory(radio, memory):
    """Apply safe coercions advertised by CHIRP validation warnings.

    CHIRP distinguishes fatal errors from warnings that describe values the
    driver will coerce. NewChirp used to abort on both, which made custom
    receive-only GMRS and MURS channels impossible to upload.
    """
    from chirp import chirp_common

    changed_fields = []
    notes = []
    step_note = fit_tuning_step(radio, memory)
    if step_note:
        changed_fields.append("tuning_step")
        notes.append(step_note)

    messages = radio.validate_memory(memory)
    warnings, errors = chirp_common.split_validation_msgs(messages)

    for warning in warnings:
        text = str(warning)
        if (
            text == 'Duplex must be "off" for this frequency'
            and memory.duplex != "off"
        ):
            memory.duplex = "off"
            memory.offset = 0
            changed_fields.extend(("duplex", "offset"))
            notes.append(
                "frequency is outside the radio's transmit plan; "
                "duplex was changed to TX off"
            )
        elif (
            text == "Only simplex or +5 MHz offset allowed on GMRS"
            and memory.offset != 5_000_000
        ):
            memory.offset = 5_000_000
            changed_fields.append("offset")
            notes.append("repeater offset was changed to +5 MHz")

    if changed_fields:
        messages = radio.validate_memory(memory)
        warnings, errors = chirp_common.split_validation_msgs(messages)

    return errors, warnings, sorted(set(changed_fields)), notes


def memory_with_new_extras(radio, location, item):
    """Reload a slot after giving it the incoming channel's basic fields.

    A channel's extra fields describe the channel that was in the slot. When
    inserting or moving shifts a channel into a slot that held a different
    kind (an analog channel onto a DMR one, for example), some drivers offer
    different choices for the same field, so the incoming value is rejected
    ("Allow TX is not valid for this setting", 2026-11-21 DM-32UV report,
    mailbox INBOX:863). Writing the basic fields first lets the driver switch
    the slot's kind; the reloaded memory then lists the matching choices.
    """
    mem = radio.get_memory(location)
    apply_json(radio, mem, dict(item, extras=[]))
    radio.set_memory(mem)
    return radio.get_memory(location)


def prepare_upload_channels(radio, items, progress_callback=None):
    """Validate and apply imported channels without touching invalid slots."""
    from chirp import chirp_common
    from chirp.settings import InvalidValueError

    start, end = radio.get_features().memory_bounds
    skipped = []
    adjusted = []
    written = 0

    for index, source_item in enumerate(items):
        item = dict(source_item)
        raw_location = item.get("location")
        try:
            location = int(raw_location)
        except (TypeError, ValueError):
            skipped.append({
                "location": raw_location,
                "name": str(item.get("name", "")),
                "reason": (
                    "Channel location must be a whole number between "
                    "%s and %s." % (start, end)
                ),
                "skipped": True,
            })
            location = None

        if location is not None and not start <= location <= end:
            filtered_name = radio.filter_name(str(item.get("name", "")))
            skipped.append({
                "location": location,
                "name": filtered_name,
                "reason": (
                    "Location %s is outside this radio's supported range "
                    "%s-%s." % (location, start, end)
                ),
                "skipped": True,
            })
            location = None

        if location is not None:
            requested_name = str(item.get("name", ""))
            filtered_name = radio.filter_name(requested_name)
            item["location"] = location
            item["name"] = filtered_name
            try:
                mem = radio.get_memory(location)
                load_live_extras = getattr(radio, "load_live_extras", None)
                if load_live_extras is not None:
                    load_live_extras(mem)
            except Exception as exc:
                skipped.append({
                    "location": location,
                    "name": filtered_name,
                    "reason": (
                        "The selected driver could not load channel %s: %s"
                        % (location, exc)
                    ),
                    "skipped": True,
                })
                location = None

        if location is not None:
            try:
                dropped_extras = []
                power_notes = []
                try:
                    locked_fields = apply_json(
                        radio, mem, item, notes=power_notes)
                except InvalidValueError:
                    mem = memory_with_new_extras(radio, location, item)
                    power_notes = []
                    try:
                        locked_fields = apply_json(
                            radio, mem, item, notes=power_notes)
                    except InvalidValueError:
                        # The slot still rejects a value: an extra copied
                        # from another kind of channel, e.g. the DMR-only
                        # TX admit "Always" on an analog channel (2026-12-09
                        # DM-32UV report, mailbox UID 1378). Keep the
                        # radio's value for that setting instead of
                        # stopping the whole write.
                        mem = memory_with_new_extras(radio, location, item)
                        power_notes = []
                        locked_fields = apply_json(
                            radio, mem, item, dropped_extras,
                            notes=power_notes,
                        )
                (
                    errors,
                    warnings,
                    normalized_fields,
                    normalization_notes,
                ) = normalize_upload_memory(radio, mem)
                if power_notes:
                    normalized_fields.append("power")
                    normalization_notes.extend(power_notes)
                for label, value in dropped_extras:
                    normalized_fields.append(label)
                    normalization_notes.append(
                        "%s kept the radio's value: %s is not valid for "
                        "this channel" % (label, value)
                    )
                if (errors or warnings) and locked_fields:
                    skipped.append({
                        "location": location,
                        "name": filtered_name,
                        "reason": (
                            "locked field(s): %s left a required value "
                            "unchanged" % ", ".join(locked_fields)
                        ),
                        "skipped": True,
                    })
                elif errors:
                    skipped.append({
                        "location": location,
                        "name": filtered_name,
                        "reason": channel_validation_message(
                            mem,
                            errors,
                            radio.get_features().valid_tuning_steps,
                        ),
                        "skipped": True,
                    })
                else:
                    set_memory_with_extras(radio, mem)
                    written += 1
                    if (
                        locked_fields
                        or normalized_fields
                        or filtered_name != requested_name
                    ):
                        fields = sorted(
                            set(locked_fields + normalized_fields)
                        )
                        adjusted.append({
                            "location": location,
                            "name": filtered_name,
                            "fields": fields,
                            "nameFrom": requested_name,
                            "nameTo": filtered_name,
                            "reason": (
                                "; ".join(normalization_notes)
                                if normalization_notes
                                else None
                            ),
                        })
            except chirp_common.ImmutableValueError as exc:
                skipped.append({
                    "location": location,
                    "name": filtered_name,
                    "reason": str(exc),
                    "skipped": True,
                })
            except Exception as exc:
                raise RuntimeError(
                    "Could not prepare channel %s (%s): %s"
                    % (location, filtered_name, exc)
                ) from exc

        if progress_callback is not None:
            progress_callback(index, len(items))

    return skipped, adjusted, written


def serial_read_timeout(radio_class):
    # A driver may ask for a longer per-read wait (NEWCHIRP_READ_TIMEOUT),
    # e.g. the IC-41S answers its identify about 320 ms after the request.
    custom = getattr(radio_class, "NEWCHIRP_READ_TIMEOUT", None)
    if custom:
        return float(custom)
    # Legacy Wouxun radios can take longer than CHIRP's 250 ms default to
    # finish the first 64-byte memory page. A one-byte-late response otherwise
    # appears as "Failed to read full block (67!=68)".
    if getattr(radio_class, "MODEL", "") == "KG-UVD1P":
        return 1.0
    if getattr(radio_class, "__module__", "").endswith(".kguv9dplus"):
        return 2.0
    # The KG-935G family can also pause mid-page: a 71-byte page arrived as
    # 69 bytes after 0.55 s and the read stopped with "index out of range"
    # (2026-12-09 KG-935G report, mailbox UID 1379).
    if getattr(radio_class, "__module__", "").endswith(".kg935g"):
        return 1.0
    return 0.25


def open_serial(radio_class, port):
    import serial

    software_flow = getattr(radio_class, "XON_XOFF", False)
    timeout = serial_read_timeout(radio_class)
    stopbits = getattr(radio_class, "SERIAL_STOPBITS", None)
    if "://" in port:
        handle = serial.serial_for_url(port, do_not_open=True)
        handle.timeout = timeout
        handle.write_timeout = SERIAL_WRITE_TIMEOUT
        if stopbits is not None:
            handle.stopbits = stopbits
        handle.rtscts = radio_class.HARDWARE_FLOW
        handle.xonxoff = software_flow
        handle.rts = radio_class.WANTS_RTS
        handle.dtr = radio_class.WANTS_DTR
        handle.open()
        handle.baudrate = radio_class.BAUD_RATE
    else:
        # Configure baud and modem-control lines before opening the device.
        # This mirrors CHIRP's clone dialog and avoids a pulse at the radio.
        kwargs = dict(
            baudrate=radio_class.BAUD_RATE,
            rtscts=radio_class.HARDWARE_FLOW,
            xonxoff=software_flow,
            timeout=timeout,
            write_timeout=SERIAL_WRITE_TIMEOUT,
        )
        if stopbits is not None:
            kwargs["stopbits"] = stopbits
        handle = serial.Serial(**kwargs)
        handle.rts = radio_class.WANTS_RTS
        handle.dtr = radio_class.WANTS_DTR
        handle.port = port
        handle.open()
    # Some modern CHIRP drivers annotate the GUI's SerialTrace stream. The
    # headless bridge does not need a trace file, but it must expose the same
    # interface as CHIRP's serial wrapper.
    handle.log = lambda message: None
    return handle


def live_refusal_message(exc, memory, start, end):
    """Say which channel a live radio refused and how far the write got.

    2026-11-24 TH-D7G report: "Radio refused 191" after a CSV from another
    model; the slot's values and the stopping point were not shown.
    """
    text = str(exc).strip() or exc.__class__.__name__
    if not text.lower().startswith("radio refused"):
        return text
    number = memory.number
    if memory.empty:
        what = "clearing channel %s" % number
    else:
        parts = ["%.5f MHz" % (memory.freq / 1e6), memory.mode or "FM"]
        step = getattr(memory, "tuning_step", None)
        if step:
            parts.append("step %g kHz" % step)
        if memory.duplex == "split":
            parts.append("TX %.5f MHz" % (memory.offset / 1e6))
        elif memory.duplex in ("+", "-") and memory.offset:
            parts.append("offset %s%.3f MHz" % (memory.duplex,
                                                memory.offset / 1e6))
        if memory.tmode == "Tone":
            parts.append("Tone %.1f" % memory.rtone)
        elif memory.tmode == "TSQL":
            parts.append("TSQL %.1f" % memory.ctone)
        elif memory.tmode:
            parts.append(memory.tmode)
        if memory.name:
            parts.append('name "%s"' % memory.name)
        what = "channel %s (%s)" % (number, ", ".join(parts))
    done = ("channels %s-%s were written" % (start, number - 1)
            if number > start else "nothing was written")
    return (
        "The radio refused %s. %s; %s-%s were not. Check that the frequency "
        "is within this radio's bands and on one of its tuning steps, and "
        "that the mode and tone are ones it supports, then edit or clear "
        "that channel and write again. (%s)"
        % (what, done[0].upper() + done[1:], number, end, text)
    )


# First line of a live snapshot whose radio changed its channel numbering
# (see HeadlessLiveAdapter._renumber_legacy_snapshot).
LIVE_SNAPSHOT_NUMBERING_MARKER = "# NewChirp live snapshot: radio numbering"


def headless_live_adapter(live_radio):
    """Give a live radio the file-backed interfaces NewChirp requires."""
    from chirp import chirp_common, errors
    from chirp.drivers import generic_csv

    class HeadlessLiveAdapter(generic_csv.CSVRadio):
        FILE_EXTENSION = "img"

        def __init__(self, radio):
            bounds = radio.get_features().memory_bounds
            super().__init__(None, max_memory=bounds[1])
            # CSVRadio starts with a sample channel 0 (146.010 MHz, 50W).
            # A radio whose memories start at 1 never overwrites it, so it
            # was saved into the FT-991's snapshot (mailbox UID 1395).
            self._blank(False, max_memory=bounds[1])
            self._live_radio = radio
            self.VENDOR = radio.VENDOR
            self.MODEL = radio.MODEL
            self.VARIANT = getattr(radio, "VARIANT", "")
            self.BAUD_RATE = radio.BAUD_RATE
            self.HARDWARE_FLOW = radio.HARDWARE_FLOW
            self.SERIAL_STOPBITS = getattr(radio, "SERIAL_STOPBITS", 1)
            self.pipe = radio.pipe
            self._features = radio.get_features()

        def get_features(self):
            return self._features

        def _live_power(self, power):
            """The live radio's own power level for a stored one.

            CHIRP's CSV store renames every power level by its watts
            ("Low" becomes "0.5W") and gives a channel without one "50W".
            Drivers such as the BTECH UV-PRO accept only their own labels,
            so every write stopped with "Refused: power level '50W'"
            (2026-12-10 reports, mailbox UIDs 1391/1392). Use the radio's
            level with the same name, else the nearest in power.
            """
            levels = list(
                getattr(self._features, "valid_power_levels", None) or [])
            if power is None or not levels:
                return power
            for level in levels:
                if str(level) == str(power):
                    return level
            try:
                target = float(power)
            except (TypeError, ValueError):
                return power
            return min(levels, key=lambda level: abs(float(level) - target))

        def get_memory(self, number):
            memory = super().get_memory(number)
            if not memory.empty:
                memory.power = self._live_power(memory.power)
            return memory

        def validate_memory(self, memory):
            # A zone's own limits (bands, offsets) belong to its driver.
            if getattr(self, "_newchirp_zone_context", None) is not None:
                return self._live_radio.validate_memory(memory)
            return super().validate_memory(memory)

        def load_live_extras(self, memory):
            """Give a snapshot channel its driver's extra fields again.

            Snapshots are CSV, which has no extras, so an edited filter or
            D-STAR call sign had no field to go into and was dropped. A
            driver opts in with NEWCHIRP_LIVE_EXTRAS and returns extras for
            blank slots too.
            """
            if (getattr(self._live_radio, "NEWCHIRP_LIVE_EXTRAS", False)
                    and not memory.extra):
                memory.extra = self._live_radio.get_memory(
                    memory.number).extra

        def get_prompts(self):
            return self._live_radio.get_prompts()

        def set_pipe(self, pipe):
            self.pipe = pipe
            self._live_radio.pipe = pipe

        def sync_in(self):
            start, end = self._features.memory_bounds
            for number in range(start, end + 1):
                self.set_memory(self._live_radio.get_memory(number))
                if self.status_fn:
                    status = chirp_common.Status()
                    status.cur = number
                    status.max = end
                    status.msg = "Reading from radio"
                    self.status_fn(status)

        def sync_out(self):
            start, end = self._features.memory_bounds
            written = []
            # Channels the radio kept because it cannot erase over its
            # control protocol, or could not store, as marked by the driver
            # (FTX-1, mailbox UID 1308; FT-991, UID 1316). They are reported
            # with the write instead of stopping it.
            self.delete_refused = []
            for number in range(start, end + 1):
                memory = self.get_memory(number)
                try:
                    if memory.empty:
                        try:
                            self._live_radio.erase_memory(number)
                        except errors.RadioError as exc:
                            if not getattr(exc, "newchirp_delete_refused",
                                           False):
                                raise
                            self.delete_refused.append({
                                "location": number,
                                "name": getattr(exc, "channel_name", ""),
                                "reason": str(exc).rstrip("."),
                                "deleteRefused": True,
                                "skipped": True,
                            })
                    else:
                        try:
                            self._live_radio.set_memory(memory)
                        except errors.RadioError as exc:
                            # A driver marks a channel the radio cannot
                            # hold so it is reported with the write instead
                            # of stopping it (FT-991, mailbox UID 1316).
                            if not getattr(exc, "newchirp_skip_channel",
                                           False):
                                raise
                            self.delete_refused.append({
                                "location": number,
                                "name": memory.name,
                                "reason": str(exc).rstrip("."),
                                "skipped": True,
                            })
                        else:
                            written.append(memory.dupe())
                except (errors.InvalidDataError, errors.RadioError) as exc:
                    raise errors.RadioError(
                        live_refusal_message(exc, memory, start, end)
                    ) from exc
                if self.status_fn:
                    status = chirp_common.Status()
                    status.cur = number
                    status.max = end
                    status.msg = "Writing to radio"
                    self.status_fn(status)
            verify_live_write(self._live_radio, written, [])

        def _legacy_offset(self):
            return int(getattr(
                self._live_radio, "NEWCHIRP_LEGACY_SNAPSHOT_OFFSET", 0) or 0)

        def _write_to(self, handle):
            # A radio whose numbering changed marks its snapshots, so an
            # older one (without the marker) can be renumbered on open.
            if self._legacy_offset():
                csv.writer(handle, delimiter=self.SEPCHAR).writerow(
                    [LIVE_SNAPSHOT_NUMBERING_MARKER])
            return super()._write_to(handle)

        def _renumber_legacy_snapshot(self):
            """Move a snapshot saved before the radio's numbering changed.

            The BTECH UV-PRO was shown as 0-29 and is now 1-30 like the
            BTECH app (ledger w-20261217-9a3f). Its older snapshots, Undo
            backups and tab restores hold the old numbers; without this
            every channel would open one slot early and be written to the
            neighbouring radio channel.
            """
            marked = any(
                text.strip() == LIVE_SNAPSHOT_NUMBERING_MARKER
                for _, text in self._comments
            )
            self._comments = [
                (index, text) for index, text in self._comments
                if text.strip() != LIVE_SNAPSHOT_NUMBERING_MARKER
            ]
            offset = self._legacy_offset()
            if marked or not offset:
                return
            start, end = self._features.memory_bounds
            used = [memory for memory in self.memories if not memory.empty]
            self._blank(False, max_memory=end)
            for memory in used:
                memory.number += offset
                if not start <= memory.number <= end:
                    raise errors.InvalidDataError(
                        "Snapshot channel %i does not fit this radio's "
                        "channels %i-%i"
                        % (memory.number - offset, start - offset,
                           end - offset))
                self.memories[memory.number] = memory
            self._comments = [
                (index + offset if index >= 0 else index, text)
                for index, text in self._comments
            ]

        def load_mmap(self, filename):
            try:
                super().load_mmap(filename)
            except errors.InvalidDataError as exc:
                if str(exc) != "No channels found":
                    raise
                # Live radios are persisted as CSV snapshots. A freshly reset
                # radio legitimately produces a header-only snapshot. Grow the
                # CSV map to its full bounds so an upload can fill selected
                # channels and erase the remaining slots.
                self._grow(self._features.memory_bounds[1])
            self._renumber_legacy_snapshot()

        def get_settings(self):
            return self._live_radio.get_settings()

        def set_settings(self, settings):
            return self._live_radio.set_settings(settings)

    return HeadlessLiveAdapter(live_radio)


def live_snapshot_radio(directory, model, image_path):
    """Open a live radio's saved snapshot, or None if it is not one.

    A live radio keeps no clone image; NewChirp saves what it read as CSV
    text in the radio's .img file. CHIRP recognises CSV only by a .csv name,
    so reopening the tab, Discard changes and Undo last write all stopped
    with "Unknown file format" (BTECH UV-PRO report, mailbox UID 1376).
    """
    from chirp import chirp_common

    if not model:
        return None
    try:
        radio_class = get_radio_class(directory, model)
    except Exception:
        return None
    if not issubclass(radio_class, chirp_common.LiveRadio):
        return None
    try:
        with open(image_path, "rb") as handle:
            handle.read(4096).decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    try:
        live_radio = radio_class(None)
    except Exception:
        # Drivers such as the FT-991 talk to the radio as soon as they are
        # created, so without a port they stopped on pipe.timeout and the
        # tab did not reopen (mailbox UID 1395). The FTX-1 refuses a
        # missing port with a RadioError, which stopped the tab restore and
        # the check after a write that skipped a channel (mailbox UID
        # 1529). The snapshot needs only the driver's features; nothing
        # here talks to the radio.
        live_radio = radio_class.__new__(radio_class)
        live_radio.pipe = None
    radio = headless_live_adapter(live_radio)
    radio.load_mmap(image_path)
    return radio


def live_memory_matches(expected, actual, features=None):
    """Compare fields that every live radio must retain after a write.

    With the radio's features, a field the radio cannot store (a name on a
    radio without names, a tone or duplex on one without them) is not
    compared. 2026-12-13 IC-7200 report (mailbox UIDs 1463, 1472): four
    named channels were stored correctly but reported as "did not retain"
    because the IC-7200 has no names and reads them back blank.
    """
    if actual is None:
        return False
    if expected.empty or actual.empty:
        return expected.empty == actual.empty
    has_name = getattr(features, "has_name", True)
    has_duplex = bool(getattr(features, "valid_duplexes", True))
    has_tones = bool(getattr(features, "valid_tmodes", True))
    if (
        int(expected.freq) != int(actual.freq)
        or expected.mode != actual.mode
        or (has_duplex and expected.duplex != actual.duplex)
        or (has_name
            and str(expected.name).rstrip() != str(actual.name).rstrip())
    ):
        return False
    if has_duplex and expected.duplex in ("+", "-", "split"):
        if int(expected.offset) != int(actual.offset):
            return False
    if not has_tones:
        return True
    if expected.tmode != actual.tmode:
        return False
    if expected.tmode in ("Tone", "TSQL", "Cross"):
        if abs(float(expected.rtone) - float(actual.rtone)) > 0.05:
            return False
    if expected.tmode in ("TSQL", "Cross"):
        if abs(float(expected.ctone) - float(actual.ctone)) > 0.05:
            return False
    if expected.tmode == "Cross" and expected.cross_mode != actual.cross_mode:
        return False
    if expected.tmode == "DTCS":
        if (
            int(expected.dtcs) != int(actual.dtcs)
            or expected.dtcs_polarity != actual.dtcs_polarity
        ):
            return False
    return True


# Seconds to wait before reading a channel back again, so a late reply to
# the previous command arrives and can be discarded.
LIVE_VERIFY_RETRY_DELAY = 0.5
LIVE_VERIFY_ATTEMPTS = 3


def _live_reread(live_radio, number):
    """Read one live channel again, from the radio and not the cache."""
    cache = getattr(live_radio, "_memcache", None)
    if isinstance(cache, dict):
        cache.pop(number, None)
    if LIVE_VERIFY_RETRY_DELAY:
        time.sleep(LIVE_VERIFY_RETRY_DELAY)
    pipe = getattr(live_radio, "pipe", None)
    reset = getattr(pipe, "reset_input_buffer", None)
    if callable(reset):
        try:
            reset()
        except Exception:
            pass
    return live_radio.get_memory(number)


def _live_readback(live_radio, number, matches):
    """Read a written channel back, retrying a mismatch or a failed read.

    Returns "ok", "different" (every readback came back but differed) or
    "unreadable" (at least one readback failed and none matched).
    Kenwood live commands give up after one second and return a partial
    reply; a channel name cut short that way used to be reported as a
    channel the radio "did not retain" (2026-12-05 TM-V71 report, mailbox
    UID 1282: five timeouts, five such channels after a 410-channel write).
    """
    read_failed = False
    for attempt in range(LIVE_VERIFY_ATTEMPTS):
        try:
            if attempt == 0:
                actual = live_radio.get_memory(number)
            else:
                actual = _live_reread(live_radio, number)
        except Exception as exc:
            logging.getLogger("newchirp.bridge").warning(
                "Channel %s readback failed: %s", number, exc)
            read_failed = True
            continue
        if matches(actual):
            return "ok"
    return "unreadable" if read_failed else "different"


def verify_live_write(live_radio, memories, cleared):
    """Read back live memories so a rejected write cannot report success."""
    failures = []
    unreadable = []
    try:
        features = live_radio.get_features()
    except Exception:
        features = None

    def check(number, matches, label):
        result = _live_readback(live_radio, number, matches)
        if result == "different":
            failures.append(label)
        elif result == "unreadable":
            unreadable.append("channel %i" % number)

    for expected in memories:
        check(
            expected.number,
            lambda actual, expected=expected: live_memory_matches(
                expected, actual, features),
            "channel %i" % expected.number,
        )
    for number in cleared:
        check(
            number,
            lambda actual: actual is not None and actual.empty,
            "channel %i was not cleared" % number,
        )

    def listed(items):
        detail = ", ".join(items[:8])
        if len(items) > 8:
            detail += " and %i more" % (len(items) - 8)
        return detail

    messages = []
    if failures:
        messages.append(
            "The radio acknowledged the transfer but did not retain the "
            "changes: %s." % listed(failures)
        )
    if unreadable:
        messages.append(
            "The write finished, but NewChirp could not read back %s to "
            "check %s: the radio answered too slowly or not at all. Read "
            "the radio again to check %s." % (
                listed(unreadable),
                "it" if len(unreadable) == 1 else "them",
                "that channel" if len(unreadable) == 1 else "those channels",
            )
        )
    if messages:
        raise RuntimeError(" ".join(messages))


def live_channel_context(radio, zone=None):
    """Choose a live-radio subdevice without probing every memory slot."""
    from chirp import chirp_common

    if not isinstance(radio, chirp_common.LiveRadio):
        return radio, [], None
    features = radio.get_features()
    if not features.has_sub_devices:
        return radio, [], None
    subdevices = radio.get_sub_devices()
    if not subdevices:
        return radio, [], None

    zones = []
    for index, subdevice in enumerate(subdevices):
        start, end = subdevice.get_features().memory_bounds
        name = str(getattr(subdevice, "VARIANT", "")).strip()
        zones.append({
            "index": index,
            "name": name or "Zone %i" % (index + 1),
            "channelCount": max(0, end - start + 1),
        })
    selected = zone if zone is not None and 0 <= zone < len(subdevices) else 0
    return subdevices[selected], zones, selected


def radio_for(
    directory,
    model,
    port,
    progress_range=(0.0, 1.0),
    image=None,
    detect_serial=True,
    channel_zone=None,
):
    from chirp import chirp_common

    radio_class = get_radio_class(directory, model)
    RADIO_TRACE.set_radio_class(radio_class)
    if image is not None and not issubclass(
        radio_class, chirp_common.LiveRadio
    ):
        # Writes must use the exact class recorded in the image. The driver's
        # sync_out() owns its programming-mode handshake, like CHIRP's upload
        # dialog, so probing first would make strict drivers handshake twice.
        try:
            radio_class = directory.get_radio_by_image(image).__class__
        except Exception:
            pass
    transport_kind = getattr(radio_class, "NEWCHIRP_TRANSPORT", None)
    if transport_kind == "scsi_rap":
        from newchirp_mass_storage import ScsiPassthrough

        handle = ScsiPassthrough(port)
    elif transport_kind == "usb_dfu":
        from newchirp_usb_dfu import DfuTransport

        handle = DfuTransport(port)
    elif transport_kind == "usb_hid":
        from newchirp_usb_hid import HidTransport

        handle = HidTransport(port)
    else:
        handle = TracedSerial(open_serial(radio_class, port), RADIO_TRACE)
        # Drop bytes left from an earlier attempt before anything is asked
        # or the "press now" cue is shown. A radio-initiated clone that
        # starts on stale bytes fails its first frame (2026-11-22 FTM-300DR
        # report: three read attempts on two ports, then "Block failed
        # checksum" on the first frame).
        try:
            handle.reset_input_buffer()
        except Exception:
            pass
    try:
        if detect_serial and transport_kind is None:
            try:
                radio_class = radio_class.detect_from_serial(handle)
                RADIO_TRACE.set_radio_class(radio_class)
            except NotImplementedError:
                pass
        radio = radio_class(handle)
        if isinstance(radio, chirp_common.LiveRadio):
            if channel_zone is None:
                radio = headless_live_adapter(radio)
            else:
                channel_radio, zones, selected_zone = live_channel_context(
                    radio, channel_zone
                )
                radio = headless_live_adapter(channel_radio)
                if zones:
                    radio._newchirp_zone_context = (
                        channel_radio,
                        zones,
                        selected_zone,
                    )
        # CHIRP's status callbacks become structured progress events on
        # stderr, leaving stdout available for the final JSON response.
        radio.status_fn = lambda status: status_progress(
            status, *progress_range
        )
        return radio
    except Exception:
        handle.close()
        raise


def download_decode_error_message(model, image, exc):
    """Explain a post-download map failure without losing the saved image."""
    detail = str(exc).strip() or exc.__class__.__name__
    return (
        "The radio image downloaded successfully and was saved to:\n"
        "%s\n\n"
        "NewChirp could not decode the %s channel map: %s\n\n"
        "Do not write this image back to the radio. Send the saved .img "
        "file with a bug report so the memory map can be corrected."
        % (image, model, detail)
    )


# The step a clone prompt gives after "After clicking OK": the radio key or
# control that starts the transfer (FT-1D "[BAND]", FT-8800 "left" [V/M],
# FT-2900 "SET MHz", FTM-300 the DIAL knob, FT-2800 the MHz key, ...).
_SEND_STEP = re.compile(
    r'after\s+clicking\s+(?:OK|"[^"]+")(?:\s+here)?(?:\s+in\s+chirp)?,'
    r'\s*(.+?)(?:\n\s*\d+\.|\Z)',
    re.IGNORECASE | re.DOTALL,
)
_SEND_KEY = re.compile(
    r'\b(?i:press)(?:es|ing)?\s+(?:the\s+)?(?:"(?:left|right)"\s+)?'
    r'(?P<key>\[[^\]]+\](?:\([^)]*\))?|"[^"]+"'
    r'|[A-Z][A-Za-z0-9()/.]*(?:\s+[A-Z][A-Za-z0-9()/.]*)?)'
    r'(?:\s+(?P<kind>key|knob|button|switch))?',
)


def manual_send_key(pre_download):
    """Return the control a clone prompt says to press after OK, if any.

    Bracketed and quoted names are returned as written; a named key or knob
    becomes e.g. "the DIAL knob". A step that says to press an unnamed key
    gives "the send key".
    """
    text = re.sub(r"<[^>]+>", "", pre_download or "")
    step = _SEND_STEP.search(text)
    if not step or not re.search(r"\bpress", step.group(1), re.IGNORECASE):
        return None
    match = _SEND_KEY.search(step.group(1))
    if not match:
        return "the send key"
    key = match.group("key")
    if key.startswith(("[", '"')):
        return key
    kind = match.group("kind")
    return "the %s %s" % (key, kind) if kind else key


def manual_send_ready_message(key):
    """Ready cue for a radio that starts the clone from its own key."""
    if key.lower() == "[send]":
        return MANUAL_SEND_READY_MESSAGE
    return "Radio is ready - press %s on the radio now." % key


def emit_read_ready(radio):
    """Tell the user when a manually triggered clone read can begin.

    The bridge opens the port only after the user confirms the prompt, so a
    radio key pressed before this message sends the image to a closed port.
    The radio then waits for an ACK that never comes (2026-11-21 FT-1D
    report: ID block lost, then "No response from radio").
    """
    prompts = radio.get_prompts()
    pre_download = getattr(prompts, "pre_download", "") or ""
    key = manual_send_key(pre_download)
    if "[PTT]" in pre_download:
        emit_progress(MANUAL_READ_READY_MESSAGE, 0.01)
    elif key:
        emit_progress(manual_send_ready_message(key), 0.01)
    elif "[Send]" in pre_download:
        emit_progress(MANUAL_SEND_READY_MESSAGE, 0.01)
    else:
        emit_progress("Connecting to radio...", 0.01)


def radio_from_image(directory, model, image):
    """Build a driver instance backed only by a saved radio image."""
    radio = get_radio_class(directory, model)(None)
    radio.load_mmap(image)
    return radio


def apply_channel_edits(radio, channel_radio, args):
    """Put the app's channels, deletions, banks and zones into the image.

    Shared by a radio write and by saving a radio file, so both hold the
    same data. Returns (skipped, adjusted, mappings).
    """
    with open(args.channels, encoding="utf-8") as handle:
        items = json.load(handle)
    def channel_progress(index, total):
        if total and (index % 10 == 0 or index == total - 1):
            emit_progress(
                "Preparing channels...",
                0.03 + 0.06 * (index + 1) / total,
            )

    # A live radio's zone is written from its snapshot by
    # sync_out below. Edits made straight on the live zone were
    # then overwritten with the snapshot's old values while the
    # write reported success (IC-9700; found 2026-12-26 with a
    # simulated IC-7110). Edit the snapshot instead.
    edit_radio = (
        radio
        if getattr(radio, "_newchirp_zone_context", None)
        is not None
        else channel_radio
    )
    skipped, adjusted, written = prepare_upload_channels(
        edit_radio,
        items,
        channel_progress,
    )
    if items and written == 0:
        detail = (
            " First incompatible channel: %s."
            % skipped[0]["reason"]
            if skipped
            else ""
        )
        raise RuntimeError(
            "None of the selected channels is compatible with "
            "this radio.%s" % detail
        )
    cleared = [
        int(part) for part in args.cleared.split(",") if part.strip()
    ]
    for location in cleared:
        # Every unused slot arrives here; only a slot that still
        # holds a channel needs the delete to succeed.
        try:
            current = edit_radio.get_memory(location)
        except Exception:
            current = None
        try:
            erase_memory_with_extras(edit_radio, location)
        except Exception as exc:
            if current is None or current.empty:
                continue
            # A driver that refuses deletes used to leave the
            # channel in the radio without saying so (TK-359,
            # mailbox UIDs 1196/1197).
            skipped.append({
                "location": location,
                "name": str(current.name or "").strip(),
                "reason": (str(exc).rstrip(".")
                           or "the radio cannot delete it"),
                "deleteRefused": True,
                "skipped": True,
            })
    mappings = None
    if args.mappings:
        with open(args.mappings, encoding="utf-8") as handle:
            requested_mappings = json.load(handle)
        requested_mappings = drop_skipped_from_mappings(
            channel_radio, requested_mappings, skipped
        )
        start, end = channel_radio.get_features().memory_bounds
        active_locations = set()
        for location in range(start, end + 1):
            try:
                if not channel_radio.get_memory(location).empty:
                    active_locations.add(location)
            except Exception:
                continue
        emit_progress("Preparing banks and zones...", 0.09)
        mappings = apply_mapping_payload(
            channel_radio,
            requested_mappings,
            active_locations,
        )
    return skipped, adjusted, mappings


def save_image_copy(directory, args):
    """Save the loaded image plus the app's edits as a new radio file.

    No radio is contacted and ``args.image`` stays as it was: it records
    what the radio held after its last read or write.
    """
    from chirp import chirp_common

    if issubclass(get_radio_class(directory, args.model),
                  chirp_common.LiveRadio):
        raise RuntimeError(
            "This radio is read one channel at a time, so there is no radio "
            "file to save. Use Save to keep its channels as CSV.")
    if os.path.abspath(args.output) == os.path.abspath(args.image):
        raise RuntimeError("Choose a different file for the saved copy.")
    radio = radio_from_image(directory, args.model, args.image)
    channel_radio, _zones, _selected = channel_context(radio, args.zone)
    skipped, adjusted, _mappings = apply_channel_edits(
        radio, channel_radio, args)
    radio.save_mmap(args.output)
    return {"ok": True, "skipped": skipped, "adjusted": adjusted}


def channel_context(radio, zone=None):
    """Return the selected channel owner plus available radio zones."""
    live_context = getattr(radio, "_newchirp_zone_context", None)
    if live_context is not None:
        return live_context
    features = radio.get_features()
    if not features.has_sub_devices:
        return radio, [], None
    subdevices = radio.get_sub_devices()
    if not subdevices:
        return radio, [], None
    zones = []
    populated = []
    for index, subdevice in enumerate(subdevices):
        start, end = subdevice.get_features().memory_bounds
        count = 0
        for location in range(start, end + 1):
            try:
                if not subdevice.get_memory(location).empty:
                    count += 1
            except Exception:
                continue
        name = str(getattr(subdevice, "VARIANT", "")).strip()
        zones.append({
            "index": index,
            "name": name or "Zone %i" % (index + 1),
            "channelCount": count,
        })
        if count:
            populated.append(index)
    selected = zone if zone is not None and 0 <= zone < len(subdevices) else None
    if selected is None:
        selected = populated[0] if populated else 0
    return subdevices[selected], zones, selected


def channel_radio_for(radio, zone=None):
    """Return the radio object that owns channel memories."""
    return channel_context(radio, zone)[0]


def _mapping_index_key(index):
    return str(index)


def display_mapping_name(value):
    """Return a safe display name for a CHIRP bank or zone."""
    text = str(value).split("\x00", 1)[0].replace("\xff", "").strip()
    return "".join(
        character if character.isprintable() else "?" for character in text
    )


def mapping_payload(radio):
    """Describe CHIRP's bank/zone models for an image or channel owner."""
    from chirp import chirp_common

    models_json = []
    for model_index, model in enumerate(radio.get_mapping_models()):
        try:
            editable = (
                not isinstance(model, chirp_common.StaticBankModel)
                and model.__class__.add_memory_to_mapping
                is not chirp_common.MappingModel.add_memory_to_mapping
                and model.__class__.remove_memory_from_mapping
                is not chirp_common.MappingModel.remove_memory_from_mapping
            )
            mappings_json = []
            for mapping in model.get_mappings():
                members = model.get_mapping_memories(mapping)
                locations = [int(memory.number) for memory in members]
                mappings_json.append({
                    "index": _mapping_index_key(mapping.get_index()),
                    "name": display_mapping_name(mapping.get_name()),
                    "channelLocations": list(dict.fromkeys(locations)),
                    "nameEditable": (
                        editable
                        and callable(getattr(mapping, "set_name", None))
                    ),
                })
        except Exception:
            # A partial bank model is unsafe to edit: saving it could erase
            # memberships that could not be read.
            continue
        models_json.append({
            "index": model_index,
            "name": str(model.get_name()),
            "editable": editable,
            "multiple": mapping_model_allows_multiple(model),
            "mappings": mappings_json,
        })
    return models_json


# Bank models CHIRP declares one-bank-per-channel although the radio keeps
# a separate channel list per bank, so one channel can sit in several banks.
# VX-3: a read from the radio had 27 channels in a band bank and in a
# favourites bank (mailbox UID 1321).
# HA1G and HA2: a read from the radio had channels 66 and 67 in three zones
# (mailbox UID 1973).
MULTI_MEMBERSHIP_BANK_MODELS = {"VX3BankModel", "HA1GBankModel"}

# Bank models whose list grows and shrinks with the zones in use: zones are
# numbered without gaps, one empty spare follows the last, and emptying the
# last zone removes it (DM-32UV, on Baofeng's, WaveX and OpenDMR firmware).
GROWING_MAPPING_MODELS = {"DM32UVZoneModel", "WaveXDM32ZoneModel",
                          "OpenDMRZoneModel"}


def mapping_model_allows_multiple(model):
    from chirp import chirp_common

    return (
        isinstance(model, chirp_common.MTOBankModel)
        or type(model).__name__ in MULTI_MEMBERSHIP_BANK_MODELS
    )


def _mapping_models_by_index(radio):
    return {
        str(index): model
        for index, model in enumerate(radio.get_mapping_models())
    }


def _mapping_entries_by_index(model):
    return {
        _mapping_index_key(mapping.get_index()): mapping
        for mapping in model.get_mappings()
    }


def _recreate_empty_zones_before(radio, model, key, requested, location):
    """Bring back the empty zones a growing list lost ahead of zone ``key``.

    Clearing unused slots empties zones, and the radio drops empty zones from
    the end. A zone with channels can then not be made while an empty zone
    before it is gone (DM-32UV, mailbox UID 1993). Each lost zone is made with
    a channel in it, which the caller takes out once the zones after it exist.
    Returns the ``(mapping, location)`` pairs to take out.
    """
    held = []
    for earlier, entry in requested.items():
        if earlier == key:
            break
        if entry.get("channelLocations"):
            continue
        current = model.get_mappings()
        mapping = next(
            (item for item in current
             if _mapping_index_key(item.get_index()) == earlier), None)
        if mapping is None:
            break
        if mapping is not current[-1]:
            continue
        name = str(entry.get("name", ""))
        model.add_memory_to_mapping(radio.get_memory(location), mapping)
        if name and callable(getattr(mapping, "set_name", None)):
            mapping.set_name(name)
        held.append((mapping, location))
    return held


def drop_skipped_from_mappings(radio, requested_models, skipped):
    """Leave channels the radio could not take out of its banks and zones.

    The client sends bank members before it knows which channels the driver
    refuses. A refused channel's slot stays empty, and placing it in a bank
    then stopped the whole write with "Channel 64 is empty and cannot be
    placed in a bank", hiding the real reason (mailbox UIDs 1757/1774).
    A slot that still holds an older channel keeps its place.
    """
    dropped = set()
    for entry in skipped:
        try:
            location = int(entry.get("location"))
        except (TypeError, ValueError):
            continue
        try:
            if not radio.get_memory(location).empty:
                continue
        except Exception:
            pass
        dropped.add(location)
    if not dropped:
        return requested_models
    return [
        {
            **model,
            "mappings": [
                {
                    **entry,
                    "channelLocations": [
                        location
                        for location in entry.get("channelLocations", [])
                        if int(location) not in dropped
                    ],
                }
                for entry in model.get("mappings", [])
            ],
        }
        for model in requested_models
    ]


def apply_mapping_payload(radio, requested_models, active_locations):
    """Apply bank/zone names and memberships to an already loaded image.

    The client sends the complete state for each model. Unchanged models are
    left alone so writing channels cannot accidentally reorder unrelated
    banks. Removing memberships happens before additions, which also supports
    one-bank-per-channel models when a channel moves between banks.
    """
    from chirp import chirp_common, errors

    active_locations = {int(location) for location in active_locations}
    models = _mapping_models_by_index(radio)
    for requested_model in requested_models:
        model_index = str(requested_model.get("index"))
        model = models.get(model_index)
        if model is None:
            raise RuntimeError(
                "The selected bank model is no longer available."
            )

        current_entries = _mapping_entries_by_index(model)
        requested_entries = requested_model.get("mappings", [])
        requested_by_index = {
            _mapping_index_key(entry.get("index")): entry
            for entry in requested_entries
        }
        current_state = mapping_payload(radio)[int(requested_model["index"])]
        current_by_index = {
            entry["index"]: entry for entry in current_state["mappings"]
        }
        changed = set(current_by_index) != set(requested_by_index)
        if not changed:
            for key, current_entry in current_by_index.items():
                requested_entry = requested_by_index[key]
                if (
                    str(requested_entry.get("name", current_entry["name"]))
                    != current_entry["name"]
                    or [
                        int(location)
                        for location in requested_entry.get(
                            "channelLocations", []
                        )
                    ]
                    != current_entry["channelLocations"]
                ):
                    changed = True
                    break
        if not changed:
            continue
        if not current_state["editable"]:
            # Fixed zones follow channel numbers and cannot be edited, so a
            # different membership list only reflects channels the user
            # added, moved or removed. The radio derives the real zones.
            logging.getLogger("newchirp.bridge").info(
                "Ignoring membership changes to fixed %s", current_state["name"]
            )
            continue

        desired = {}
        for key, entry in requested_by_index.items():
            mapping = current_entries.get(key)
            requested_locations = [
                int(location)
                for location in entry.get("channelLocations", [])
            ]
            if mapping is None and not requested_locations:
                # Drivers with a growing zone list (DM-32UV) drop an empty
                # last zone, and the spare after it, when the channel write
                # deletes or moves that zone's only channel. An empty entry
                # for a zone that is gone asks for nothing (mailbox UID 1525).
                continue
            # A missing entry that holds channels is looked up again when
            # its channels are added: the zone it needs may be created by
            # the zones before it.
            if len(requested_locations) != len(set(requested_locations)):
                raise RuntimeError(
                    "Bank %s contains a duplicate channel." % entry.get("name")
                )
            locations = requested_locations
            for location in locations:
                if location not in active_locations:
                    raise RuntimeError(
                        "Channel %i is empty and cannot be placed in a bank."
                        % location
                    )
                try:
                    memory = radio.get_memory(location)
                except Exception as exc:
                    raise RuntimeError(
                        "Could not load channel %i for bank %s."
                        % (location, entry.get("name"))
                    ) from exc
                if memory.empty:
                    raise RuntimeError(
                        "Channel %i is empty and cannot be placed in a bank."
                        % location
                    )
            desired[key] = {
                "mapping": mapping,
                "locations": locations,
                "name": str(
                    entry.get("name", "")
                    if mapping is None
                    else entry.get("name", mapping.get_name())
                ),
            }

        if not current_state["multiple"]:
            # A channel the radio already holds in several banks stays
            # writable; only a new second membership is refused.
            existing_counts = {}
            for current_entry in current_state["mappings"]:
                for location in current_entry["channelLocations"]:
                    existing_counts[location] = (
                        existing_counts.get(location, 0) + 1
                    )
            already_shared = {
                location for location, count in existing_counts.items()
                if count > 1
            }
            seen_locations = set()
            for entry in desired.values():
                overlap = (
                    seen_locations.intersection(entry["locations"])
                    - already_shared
                )
                if overlap:
                    location = sorted(overlap)[0]
                    raise RuntimeError(
                        "Channel %i is in more than one of the %s. This "
                        "radio keeps a channel in one at a time: leave it in "
                        "one and try again."
                        % (location, current_state["name"].lower())
                    )
                seen_locations.update(entry["locations"])

        for key, entry in desired.items():
            mapping = entry["mapping"]
            if mapping is None:
                continue
            current_locations = {
                int(memory.number)
                for memory in model.get_mapping_memories(mapping)
            }
            removed_locations = current_locations - set(entry["locations"])
            for location in sorted(removed_locations):
                model.remove_memory_from_mapping(
                    radio.get_memory(location), mapping
                )

        growing = type(model).__name__ in GROWING_MAPPING_MODELS
        held_open = []
        for key, entry in desired.items():
            mapping = entry["mapping"]
            if mapping is None:
                mapping = _mapping_entries_by_index(model).get(key)
                if mapping is None and growing and entry["locations"]:
                    held_open += _recreate_empty_zones_before(
                        radio, model, key, requested_by_index,
                        entry["locations"][0],
                    )
                    mapping = _mapping_entries_by_index(model).get(key)
                if mapping is None:
                    raise RuntimeError(
                        "Bank %s is no longer available; reopen the radio "
                        "image." % key
                    )
                entry["mapping"] = mapping
            current_locations = {
                int(memory.number)
                for memory in model.get_mapping_memories(mapping)
            }
            for location in entry["locations"]:
                if location not in current_locations:
                    try:
                        model.add_memory_to_mapping(
                            radio.get_memory(location), mapping
                        )
                    except errors.RadioError as exc:
                        message = str(exc)
                        if " is full" not in message:
                            raise
                        name = display_mapping_name(mapping.get_name())
                        capacity = re.search(
                            r"\((\d+) channels\)", message
                        )
                        limit = (
                            "This radio allows at most %s channels per zone."
                            % capacity.group(1)
                            if capacity
                            else "This radio limits the channels in each zone."
                        )
                        raise RuntimeError(
                            "Zone %r is full. %s Remove at least one channel "
                            "from this zone or place the additional channels "
                            "in another zone, then try the write again."
                            % (name, limit)
                        ) from exc

        for mapping, location in held_open:
            model.remove_memory_from_mapping(
                radio.get_memory(location), mapping
            )

        for key, entry in desired.items():
            mapping = entry["mapping"]
            if growing and not entry["locations"]:
                # An empty entry here is the spare zone, or a zone the write
                # just removed; naming it would leave a stale name in the
                # radio's unused zone slot.
                continue
            if (
                entry["name"] != display_mapping_name(mapping.get_name())
                and callable(getattr(mapping, "set_name", None))
            ):
                mapping.set_name(entry["name"])

    return mapping_payload(radio)


REPEATERBOOK_BROKER_MAX_RESPONSE_BYTES = 4 * 1024 * 1024


def fetch_repeaterbook_search(
    country,
    state,
    service,
    query="",
    latitude=None,
    longitude=None,
    distance=None,
    fm_only=False,
    open_only=False,
    limit=200,
):
    """Query NewChirp's relay without exposing RepeaterBook credentials."""
    base = os.environ.get(
        "REPEATERBOOK_BROKER_BASE",
        "https://newchirp.net",
    ).rstrip("/")
    payload = json.dumps({
        "country": country,
        "state": state,
        "service": service,
        "query": query,
        "latitude": latitude,
        "longitude": longitude,
        "distance": distance,
        "fmOnly": bool(fm_only),
        "openOnly": bool(open_only),
        "limit": int(limit),
    }).encode("utf-8")
    request = urllib.request.Request(
        base + "/api/repeaters/repeaterbook/search",
        data=payload,
        method="POST",
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "NewChirp repeater relay client",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            body = response.read(REPEATERBOOK_BROKER_MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            error_body = exc.read(4096)
            parsed = json.loads(error_body.decode("utf-8"))
            detail = str(parsed.get("error") or "").strip()
        except Exception:
            pass
        message = "RepeaterBook search service returned HTTP %s" % exc.code
        if detail:
            message += ": " + detail[:300]
        raise RuntimeError(message) from exc
    except Exception as exc:
        raise RuntimeError(
            "Could not reach NewChirp's RepeaterBook search service: %s" % exc
        ) from exc
    if len(body) > REPEATERBOOK_BROKER_MAX_RESPONSE_BYTES:
        raise RuntimeError(
            "RepeaterBook search returned an unexpectedly large response."
        )
    try:
        data = json.loads(body)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("RepeaterBook search returned invalid JSON.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise RuntimeError("RepeaterBook search returned an unexpected response.")
    return data


def repeaterbook_tone(value):
    from chirp import chirp_common

    value = str(value or "").strip()
    if value.startswith("D"):
        return "DTCS", chirp_common.DTCS_CODES[int(value[1:])], "N"
    if "." in value:
        return "Tone", float(value), "N"
    return "", None, "N"


def repeaterbook_item_to_channel(item, number):
    from chirp import chirp_common, errors

    memory = chirp_common.Memory()
    memory.number = number
    memory.empty = False
    memory.freq = chirp_common.parse_freq(item.get("Frequency") or "0")
    try:
        memory.tuning_step = chirp_common.required_step(memory.freq)
    except errors.InvalidDataError:
        memory.tuning_step = 5.0
    tx_frequency = chirp_common.parse_freq(item.get("Input Freq") or "0")
    if tx_frequency:
        chirp_common.split_to_offset(memory, memory.freq, tx_frequency)
    else:
        memory.duplex = "off"
        memory.offset = 0
    chirp_common.split_tone_decode(
        memory,
        repeaterbook_tone(item.get("PL")),
        repeaterbook_tone(item.get("TSQ")),
    )
    if item.get("FM Analog") == "Yes":
        memory.mode = "FM"
    elif item.get("DMR") == "Yes":
        memory.mode = "DMR"
    elif item.get("D-Star") == "Yes":
        memory.mode = "DV"
    elif item.get("System Fusion") == "Yes":
        memory.mode = "DN"
    else:
        memory.mode = "FM"
    memory.name = str(item.get("Landmark") or item.get("Callsign") or "")
    location = ", ".join(
        part
        for part in (
            item.get("Nearest City"),
            item.get("County") and "%s County" % item.get("County"),
            item.get("State") or item.get("Region"),
        )
        if part
    )
    comment = "RepeaterBook: %s" % (
        item.get("Callsign") or "Unknown callsign"
    )
    if location:
        comment += " - %s" % location
    if item.get("Use"):
        comment += " - %s" % item.get("Use")
    if item.get("Notes"):
        comment += " - %s" % item.get("Notes")
    memory.comment = comment
    return memory_json(memory)


def repeaterbook_api_tone(tone):
    if not isinstance(tone, dict):
        return "", None, "N"
    mode = str(tone.get("mode") or "").lower()
    try:
        value = int(tone["value"]) if mode == "dtcs" else float(tone["value"])
    except (KeyError, TypeError, ValueError):
        return "", None, "N"
    if mode == "dtcs":
        polarity = "R" if str(tone.get("polarity")).upper() == "R" else "N"
        return "DTCS", value, polarity
    if mode == "ctcss":
        return "Tone", value, "N"
    return "", None, "N"


def repeaterbook_api_result_to_channel(result, number):
    from chirp import chirp_common, errors

    memory = chirp_common.Memory()
    memory.number = number
    memory.empty = False
    memory.freq = int(result["rxFrequency"])
    try:
        memory.tuning_step = chirp_common.required_step(memory.freq)
    except errors.InvalidDataError:
        memory.tuning_step = 5.0
    tx_frequency = (
        int(result["txFrequency"])
        if result.get("txFrequency") not in (None, "")
        else None
    )
    if tx_frequency:
        chirp_common.split_to_offset(memory, memory.freq, tx_frequency)
    else:
        memory.duplex = "off"
        memory.offset = 0
    chirp_common.split_tone_decode(
        memory,
        repeaterbook_api_tone(result.get("txTone")),
        repeaterbook_api_tone(result.get("rxTone")),
    )
    memory.mode = "NFM" if result.get("mode") == "NFM" else "FM"
    memory.name = str(
        result.get("name") or result.get("callsign") or ""
    ).strip()
    location = ", ".join(
        part
        for part in (
            str(result.get("city") or "").strip(),
            (
                "%s County" % str(result.get("county")).strip()
                if str(result.get("county") or "").strip()
                else ""
            ),
            str(result.get("state") or "").strip(),
        )
        if part
    )
    service = str(result.get("service") or "Amateur").strip()
    comment = "RepeaterBook %s: %s" % (
        service,
        str(result.get("callsign") or "Unknown callsign").strip(),
    )
    if location:
        comment += " - %s" % location
    use = str(result.get("use") or "").strip()
    if use:
        comment += " - %s" % use
    notes = str(result.get("notes") or "").strip()
    if notes:
        comment += " - %s" % notes
    memory.comment = comment
    return memory_json(memory)


US_ZIP_PATTERN = re.compile(r"^\d{5}(?:-\d{4})?$")
REPEATERBOOK_DEFAULT_ZIP_RADIUS_KM = 50.0
ZIP_LOOKUP_MAX_AGE_SECONDS = 30 * 86400


def zip_lookup_cache_path(zip_code):
    cache_dir = os.path.join(tempfile.gettempdir(), "newchirp-zipcodes")
    os.makedirs(cache_dir, exist_ok=True)
    return os.path.join(cache_dir, "%s.json" % zip_code)


def resolve_us_zip_code(zip_code):
    """Resolve a US ZIP code to a representative latitude and longitude."""
    requested_zip = str(zip_code or "").strip()
    if not US_ZIP_PATTERN.fullmatch(requested_zip):
        raise RuntimeError("Enter a valid 5-digit US ZIP code.")
    lookup_zip = requested_zip[:5]
    cache_path = zip_lookup_cache_path(lookup_zip)

    def cached_result():
        try:
            with open(cache_path, encoding="utf-8") as handle:
                cached = json.load(handle)
            latitude = float(cached["latitude"])
            longitude = float(cached["longitude"])
            state = str(cached["state"]).strip()
            city = str(cached.get("city") or "").strip()
            if not state:
                return None
            return {
                "zip": lookup_zip,
                "city": city,
                "state": state,
                "latitude": latitude,
                "longitude": longitude,
            }
        except (OSError, KeyError, TypeError, ValueError):
            return None

    cache_age = (
        time.time() - os.path.getmtime(cache_path)
        if os.path.exists(cache_path)
        else None
    )
    if cache_age is not None and cache_age < ZIP_LOOKUP_MAX_AGE_SECONDS:
        result = cached_result()
        if result is not None:
            return result

    emit_progress("Resolving ZIP code...", 0.06)
    url = "https://api.zippopotam.us/us/%s" % lookup_zip
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "NewChirp repeater search"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            payload = json.load(response)
        places = payload.get("places") or []
        if not places:
            raise ValueError("ZIP lookup returned no places")
        place = places[0]
        result = {
            "zip": lookup_zip,
            "city": str(place.get("place name") or "").strip(),
            "state": str(place.get("state") or "").strip(),
            "latitude": float(place["latitude"]),
            "longitude": float(place["longitude"]),
        }
        if not result["state"]:
            raise ValueError("ZIP lookup returned no state")
        if not -90 <= result["latitude"] <= 90:
            raise ValueError("ZIP lookup returned an invalid latitude")
        if not -180 <= result["longitude"] <= 180:
            raise ValueError("ZIP lookup returned an invalid longitude")
        with open(cache_path + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(result, handle)
        os.replace(cache_path + ".tmp", cache_path)
        return result
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise RuntimeError(
                "Could not resolve ZIP code %s. Check the ZIP code and try "
                "again." % lookup_zip
            ) from exc
        failure = str(exc)
    except Exception as exc:
        failure = str(exc)

    result = cached_result()
    if result is not None:
        emit_progress("Using cached ZIP location.", 0.07)
        return result
    raise RuntimeError(
        "Could not resolve ZIP code %s (%s). Try again, or enter latitude "
        "and longitude instead." % (lookup_zip, failure)
    )


def normalize_repeaterbook_query(query):
    """Treat location words like "Broward County" as a county name."""
    normalized = re.sub(
        r"\b(?:county|parish)\b",
        " ",
        str(query or ""),
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", normalized).strip().lower()


def search_repeaterbook(
    country,
    state,
    service="amateur",
    query="",
    latitude=None,
    longitude=None,
    distance=None,
    fm_only=False,
    open_only=False,
    limit=200,
):
    if country != "United States":
        service = "amateur"
    if (latitude is None) != (longitude is None):
        raise RuntimeError("Enter both latitude and longitude, or neither.")
    query_text = str(query or "").strip()
    zip_search = US_ZIP_PATTERN.fullmatch(query_text)
    if zip_search:
        if country != "United States":
            raise RuntimeError(
                "ZIP-code repeater searches are available for the United "
                "States. Choose United States or enter latitude and longitude."
            )
        if latitude is not None:
            raise RuntimeError(
                "Use either a ZIP code or latitude and longitude, not both."
            )
        zip_location = resolve_us_zip_code(query_text)
        if (
            state
            and str(state).strip().lower() != "all"
            and str(state).strip().casefold()
            != zip_location["state"].strip().casefold()
        ):
            raise RuntimeError(
                "ZIP code %s is in %s, but Region is %s. Choose %s or enter "
                "the correct ZIP code."
                % (
                    query_text[:5],
                    zip_location["state"],
                    state,
                    zip_location["state"],
                )
            )
        latitude = zip_location["latitude"]
        longitude = zip_location["longitude"]
        if distance is None:
            distance = REPEATERBOOK_DEFAULT_ZIP_RADIUS_KM
        query = ""
    else:
        query = normalize_repeaterbook_query(query_text)
    data = fetch_repeaterbook_search(
        country=country,
        state=state,
        service=service,
        query=query,
        latitude=latitude,
        longitude=longitude,
        distance=distance,
        fm_only=fm_only,
        open_only=open_only,
        limit=limit,
    )
    results = []
    for index, item in enumerate(data.get("results", [])[:limit]):
        try:
            channel = repeaterbook_api_result_to_channel(item, index + 1)
        except Exception:
            continue
        results.append({
            "channel": channel,
            "callsign": item.get("callsign") or "",
            "city": item.get("city") or "",
            "county": item.get("county") or "",
            "state": item.get("state") or "",
            "use": item.get("use") or "",
            "service": item.get("service") or "Amateur",
            "latitude": item.get("latitude"),
            "longitude": item.get("longitude"),
            "distanceKm": item.get("distanceKm"),
        })
    total_matches = data.get("totalMatches")
    return {
        "source": "RepeaterBook",
        "sourceUrl": "https://repeaterbook.com",
        "totalMatches": (
            int(total_matches)
            if total_matches is not None
            else len(results)
        ),
        "results": results,
    }


def has_global_settings(radio):
    return bool(getattr(radio.get_features(), "has_settings", False))


def settings_payload(radio):
    if not has_global_settings(radio):
        return {"hasSettings": False, "settings": []}
    settings = radio.get_settings()
    return {
        "hasSettings": True,
        "settings": settings_tree_json(settings or []),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--vendor", required=True)
    parser.add_argument("--newchirp-driver-dir")
    parser.add_argument(
        "--module",
        help="Load a session-scoped CHIRP .py or .mod module",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list-models")
    sub.add_parser("list-interfaces")
    model_info = sub.add_parser("model-info")
    model_info.add_argument("--model", required=True)
    repeaterbook = sub.add_parser("repeaterbook-search")
    repeaterbook.add_argument("--country", default="United States")
    repeaterbook.add_argument("--state", required=True)
    repeaterbook.add_argument(
        "--service", choices=("amateur", "gmrs", "all"), default="all"
    )
    repeaterbook.add_argument("--filter", default="")
    repeaterbook.add_argument("--latitude", type=float)
    repeaterbook.add_argument("--longitude", type=float)
    repeaterbook.add_argument("--distance", type=float)
    repeaterbook.add_argument("--fm-only", action="store_true")
    repeaterbook.add_argument("--open-only", action="store_true")
    repeaterbook.add_argument("--limit", type=int, default=200)
    read_image = sub.add_parser("read-image")
    read_image.add_argument("--image", required=True)
    read_image.add_argument("--metadata-only", action="store_true")
    read_image.add_argument("--zone", type=int)
    # The radio the image belongs to. Used only when CHIRP cannot identify
    # the file: a live radio's snapshot is CSV text without metadata.
    read_image.add_argument("--model")
    for name in ("download", "upload"):
        command = sub.add_parser(name)
        command.add_argument("--model", required=True)
        command.add_argument("--port", required=True)
        command.add_argument("--zone", type=int)
        if name == "upload":
            command.add_argument("--image", required=True)
            command.add_argument("--channels", required=True)
            command.add_argument("--cleared", default="")
            command.add_argument("--mappings")
    save_image = sub.add_parser("save-image")
    save_image.add_argument("--model", required=True)
    save_image.add_argument("--zone", type=int)
    save_image.add_argument("--image", required=True)
    save_image.add_argument("--output", required=True)
    save_image.add_argument("--channels", required=True)
    save_image.add_argument("--cleared", default="")
    save_image.add_argument("--mappings")
    read_settings = sub.add_parser("read-settings")
    read_settings.add_argument("--model", required=True)
    settings_source = read_settings.add_mutually_exclusive_group(required=True)
    settings_source.add_argument("--image")
    settings_source.add_argument("--port")
    write_settings = sub.add_parser("write-settings")
    write_settings.add_argument("--model", required=True)
    write_settings.add_argument("--port", required=True)
    write_settings.add_argument("--image", required=True)
    write_settings.add_argument("--settings", required=True)
    args = parser.parse_args()
    try:
        directory = load_chirp(
            args.source,
            args.vendor,
            args.newchirp_driver_dir,
            args.module,
        )
        if args.command == "list-models":
            models_by_vendor = live_models_by_vendor(directory)
            vendors = [
                {
                    "name": vendor,
                    "models": sorted(identifiers),
                }
                for vendor, identifiers in sorted(
                    models_by_vendor.items(),
                    key=lambda item: item[0].casefold(),
                )
            ]
            print(json.dumps({
                "models": sorted(
                    identifier
                    for identifiers in models_by_vendor.values()
                    for identifier in identifiers
                ),
                "vendors": vendors,
            }))
            return
        if args.command == "list-interfaces":
            interfaces = []
            try:
                from newchirp_mass_storage import list_devices

                interfaces.extend(list_devices())
            except Exception:
                pass
            try:
                from newchirp_usb_dfu import list_devices as list_dfu_devices

                interfaces.extend(list_dfu_devices())
            except Exception:
                pass
            try:
                from newchirp_usb_hid import list_devices as list_hid_devices

                interfaces.extend(list_hid_devices())
            except Exception:
                pass
            print(json.dumps({"interfaces": interfaces}))
            return
        if args.command == "model-info":
            from chirp import chirp_common

            radio_class = get_radio_class(directory, args.model)
            prompts = radio_class.get_prompts()
            print(json.dumps({
                "info": prompts.info,
                "experimental": prompts.experimental,
                "preDownload": prompts.pre_download,
                "preUpload": prompts.pre_upload,
                # Drivers that always refuse uploads declare it so the app
                # can say so before a write starts (RT-950 Pro report,
                # 2026-11-19: the refusal surfaced only on channel 1).
                "writeDisabled": bool(
                    getattr(radio_class, "NEWCHIRP_WRITE_DISABLED", False)
                ),
                # Live (CI-V style) radios keep no clone image. Their saved
                # snapshot holds only the band that was read, so switching
                # bands must read that band from the radio (2026-11-19
                # IC-9700 report, mailbox INBOX:825).
                "liveRadio": issubclass(radio_class, chirp_common.LiveRadio),
            }))
            return
        if args.command == "repeaterbook-search":
            emit_progress("Searching RepeaterBook...", 0.04)
            print(json.dumps(search_repeaterbook(
                country=args.country,
                state=args.state,
                service=args.service,
                query=args.filter,
                latitude=args.latitude,
                longitude=args.longitude,
                distance=args.distance,
                fm_only=args.fm_only,
                open_only=args.open_only,
                limit=max(1, min(args.limit, 500)),
            )))
            emit_progress("RepeaterBook search complete.", 1.0)
            return
        if args.command == "read-image":
            from chirp import errors as chirp_errors

            image_path = os.path.abspath(args.image)
            try:
                radio = directory.get_radio_by_image(image_path)
            except chirp_errors.ImageDetectFailed:
                radio = live_snapshot_radio(directory, args.model, image_path)
                if radio is None:
                    raise
                model = args.model
            else:
                try:
                    model = directory.get_driver(radio.__class__)
                except Exception:
                    model = directory.radio_class_id(radio.__class__)
            channel_radio, zones, selected_zone = channel_context(radio, args.zone)
            channels = []
            undecoded = []
            if not args.metadata_only:
                channels, undecoded = list_channels(channel_radio)
            print(json.dumps({
                "model": model,
                "firmware": radio_firmware(radio),
                "channels": channels,
                "undecodedChannels": undecoded,
                "imagePath": image_path,
                "zones": zones,
                "zone": selected_zone,
                "mappings": mapping_payload(channel_radio),
                "features": features_json(channel_radio),
            }))
            return
        if args.command == "save-image":
            print(json.dumps(save_image_copy(directory, args)))
            return
        if args.command == "read-settings":
            if args.port is not None:
                radio = radio_for(
                    directory,
                    args.model,
                    args.port,
                    progress_range=(0.02, 0.97),
                )
                try:
                    if not has_global_settings(radio):
                        emit_progress(
                            "This radio does not expose global settings.",
                            1.0,
                        )
                        print(json.dumps(settings_payload(radio)))
                        return
                    emit_read_ready(radio)
                    radio.sync_in()
                    fd, image = tempfile.mkstemp(
                        prefix="newchirp-", suffix=".img"
                    )
                    os.close(fd)
                    radio.save_mmap(image)
                    payload = settings_payload(radio)
                    payload["imagePath"] = image
                    payload["firmware"] = radio_firmware(radio)
                    emit_progress("Radio settings read.", 1.0)
                    print(json.dumps(payload))
                finally:
                    radio.pipe.close()
            else:
                radio = radio_from_image(directory, args.model, args.image)
                payload = settings_payload(radio)
                payload["firmware"] = radio_firmware(radio)
                print(json.dumps(payload))
            return
        if args.command == "download":
            progress_range = (0.02, 0.92)
        elif args.command == "upload":
            progress_range = (0.10, 0.98)
        else:
            progress_range = (0.12, 0.97)
        is_write = args.command in ("upload", "write-settings")
        radio = radio_for(
            directory,
            args.model,
            args.port,
            progress_range=progress_range,
            image=args.image if is_write else None,
            detect_serial=not is_write,
            channel_zone=(
                (args.zone if args.zone is not None else 0)
                if args.command in ("download", "upload")
                else None
            ),
        )
        try:
            if args.command == "download":
                emit_read_ready(radio)
                switched_from = None
                try:
                    radio.sync_in()
                except Exception as exc:
                    # A driver that recognises another firmware generation
                    # names the model to read it with (UV-5RM Plus on v2
                    # firmware). Reading changes nothing, so read again with
                    # that model and tell the app to switch.
                    target = getattr(exc, "newchirp_switch_model", None)
                    if not target or target == args.model:
                        raise
                    radio.pipe.close()
                    target_class = directory.get_radio(target)
                    emit_progress(
                        "This radio has newer firmware; reading it as %s %s..."
                        % (target_class.VENDOR, target_class.MODEL),
                        0.03,
                    )
                    switched_from, args.model = args.model, target
                    radio = radio_for(
                        directory,
                        target,
                        args.port,
                        progress_range=progress_range,
                        detect_serial=True,
                        channel_zone=(
                            args.zone if args.zone is not None else 0
                        ),
                    )
                    emit_read_ready(radio)
                    radio.sync_in()
                emit_progress("Saving the radio image...", 0.93)
                fd, image = tempfile.mkstemp(prefix="newchirp-", suffix=".img")
                os.close(fd)
                radio.save_mmap(image)
                try:
                    channel_radio, zones, selected_zone = channel_context(
                        radio, args.zone
                    )
                    def channel_progress(index, total):
                        if index % 20 == 0 or index == total - 1:
                            emit_progress(
                                "Building the channel list...",
                                0.94 + 0.05 * (index + 1) / total,
                            )

                    channels, undecoded = list_channels(
                        channel_radio, channel_progress
                    )
                except Exception as exc:
                    raise RuntimeError(
                        download_decode_error_message(
                            args.model,
                            image,
                            exc,
                        )
                    ) from exc
                emit_progress("Read complete.", 1.0)
                print(json.dumps({
                    "firmware": radio_firmware(radio),
                    **({"switchedModel": args.model,
                        "switchedFrom": switched_from}
                       if switched_from else {}),
                    "channels": channels,
                    "undecodedChannels": undecoded,
                    "imagePath": image,
                    "zones": zones,
                    "zone": selected_zone,
                    "mappings": mapping_payload(channel_radio),
                    "features": features_json(channel_radio),
                }))
            elif args.command == "upload":
                emit_progress("Preparing channels...", 0.02)
                radio.load_mmap(args.image)
                channel_radio, zones, selected_zone = channel_context(
                    radio, args.zone
                )
                skipped, adjusted, mappings = apply_channel_edits(
                    radio, channel_radio, args)
                emit_progress("Writing the image to the radio...", 0.10)
                watchdog = start_write_watchdog()
                try:
                    radio.sync_out()
                finally:
                    watchdog.set()
                skipped.extend(getattr(radio, "delete_refused", None) or [])
                # Drivers that send only changed blocks set this to 0 when
                # nothing differed from the read.
                nothing_written = getattr(
                    radio, "_newchirp_blocks_written", None) == 0
                emit_progress("Saving the updated image...", 0.99)
                radio.save_mmap(args.image)
                emit_progress(
                    "Nothing to write." if nothing_written
                    else "Write complete.", 1.0)
                print(json.dumps({
                    "ok": True,
                    "firmware": radio_firmware(radio),
                    "nothingWritten": nothing_written,
                    "skipped": skipped,
                    "adjusted": adjusted,
                    "mappings": (
                        mappings
                        if mappings is not None
                        else mapping_payload(channel_radio)
                    ),
                }))
            else:
                emit_progress("Preparing radio settings...", 0.02)
                if not has_global_settings(radio):
                    raise RuntimeError(
                        "This radio does not expose global settings."
                    )
                radio.load_mmap(args.image)
                with open(args.settings, encoding="utf-8") as handle:
                    payload = json.load(handle)
                settings = radio.get_settings()
                preserve_unloadable_settings(settings)
                changes = payload.get("changes", [])
                apply_setting_changes(settings, changes)
                emit_progress("Applying settings...", 0.10)
                radio.set_settings(settings)
                emit_progress("Writing settings to the radio...", 0.12)
                watchdog = start_write_watchdog()
                try:
                    radio.sync_out()
                finally:
                    watchdog.set()
                emit_progress("Saving the updated image...", 0.99)
                radio.save_mmap(args.image)
                emit_progress("Settings write complete.", 1.0)
                print(json.dumps({
                    "ok": True,
                    "firmware": radio_firmware(radio),
                    "changed": len(changes),
                }))
        finally:
            radio.pipe.close()
    except Exception as exc:
        print(
            bridge_error_message(
                exc,
                getattr(args, "command", None),
                getattr(args, "model", None),
                getattr(args, "port", None),
            ),
            file=sys.stderr,
        )
        raise SystemExit(1)


if __name__ == "__main__":
    main()
