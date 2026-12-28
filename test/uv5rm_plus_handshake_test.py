"""Offline checks for the UV-5RM Plus OEM handshake retry."""

from collections import deque
import importlib
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest import mock


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_uv5rm_plus",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class _SequenceSerial:
    def __init__(self, replies):
        self.replies = deque(replies)
        self.timeout = 1.5
        self.writes = []

    def read(self, size):
        if size == 256:
            return b""
        if not self.replies:
            return b""
        return self.replies.popleft()[:size]

    def write(self, data):
        self.writes.append(bytes(data))


class LateTailMini:
    """UV-5R Mini whose F replies hold back ``late`` bytes.

    The held bytes go out ahead of the next reply, which gives the traces in
    mailbox UIDs 1782/1787/1788: 00 00 0e 06, then 13 of 16 bytes.
    """

    LIMITS = bytes.fromhex("01360174040005200220026003500390")[:13] + (
        b"\x00\x00\x0e")

    def __init__(self, late=3, held=b"", late_blocks=False):
        self.late = late
        self.late_blocks = late_blocks
        self.held = held
        self.rx = bytearray()
        self.timeout = 1.5
        self.writes = []

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        keep = 0
        if data == b"PROGRAMCOLORPROU":
            reply = b"\x06"
        elif data == b"F":
            reply, keep = self.LIMITS, self.late
        elif data == b"M":
            reply = b"5RMINI  " + b"\x00" * 7
        elif data[:4] == b"SEND":
            reply = b"\x06"
        elif data[:1] == b"R":
            reply = data + b"\xff" * 64
            keep = self.late if self.late_blocks else 0
        else:
            reply = b"\x06"
        out = self.held + reply
        self.held = out[len(out) - keep:] if keep else b""
        self.rx += out[:len(out) - keep]
        return len(data)

    def read(self, size=1):
        out = bytes(self.rx[:size])
        del self.rx[:size]
        return out

    def log(self, _message):
        pass


class UV5RMPlusHandshakeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.bridge = bridge
        cls.directory = bridge.load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_module = importlib.import_module(
            "chirp.drivers.baofeng_uv17Pro"
        )
        cls.compat = importlib.import_module(
            "newchirp.drivers.newchirp_uv5rm_plus"
        )

    def test_retries_stray_byte_like_official_cps(self):
        serial = _SequenceSerial([
            b"\x05",
            b"",
            b"\x06",
            b"F" * 16,
            b"M" * 15,
            b"\x06",
        ])
        radio = self.radio_module.BaofengUV5RMPlus(serial)

        with mock.patch.object(self.compat.time, "sleep") as sleep:
            self.assertTrue(self.radio_module._do_ident(radio))

        sleep.assert_called_once_with(self.compat.RETRY_DELAY)
        self.assertEqual(serial.writes[:2], [
            b"PROGRAMBFNORMALU",
            b"PROGRAMBFNORMALU",
        ])

    def test_retries_stray_byte_for_uv5rh(self):
        serial = _SequenceSerial([
            b"\xE0",
            b"",
            b"\x06",
            b"F" * 16,
            b"M" * 15,
            b"\x06",
        ])
        radio = self.radio_module.UV5RH(serial)

        with mock.patch.object(self.compat.time, "sleep") as sleep:
            self.assertTrue(self.radio_module._do_ident(radio))

        sleep.assert_called_once_with(self.compat.RETRY_DELAY)
        self.assertEqual(serial.writes[:2], [
            b"PROGRAMBFNORMALU",
            b"PROGRAMBFNORMALU",
        ])

    def test_retries_stray_byte_for_uv32_like_its_cps(self):
        # 2026-11-22 UV-32 report: PROGRAMCOLORPROU answered 0x40. The
        # "BF-UVs Pro" CPS v1.4.7 discards a non-ACK byte and resends.
        radio = self.radio_module.UV32(None)
        magic = radio._idents[0]
        replies = [b"\x40", b"", b"\x06"] + [
            reply for _magic, length in radio._magics
            for reply in (b"\x00" * length,)
        ]
        serial = _SequenceSerial(replies)
        radio = self.radio_module.UV32(serial)

        with mock.patch.object(self.compat.time, "sleep") as sleep:
            self.assertTrue(self.radio_module._do_ident(radio))

        sleep.assert_called_once_with(self.compat.RETRY_DELAY)
        self.assertEqual(serial.writes[:2], [magic, magic])

    def test_stray_byte_then_ack_is_accepted_without_resend(self):
        # The CPS keeps reading after a non-ACK byte and accepts a later ACK.
        radio = self.radio_module.UV5RMini(None)
        replies = [b"\x40", b"\x06"] + [
            b"\x06" * length for _magic, length in radio._magics
        ] + [b"R\x00\x00\x40" + b"\xff" * 64]
        serial = _SequenceSerial(replies)
        radio = self.radio_module.UV5RMini(serial)

        with mock.patch.object(self.compat.time, "sleep") as sleep:
            self.assertTrue(self.radio_module._do_ident(radio))

        sleep.assert_not_called()
        self.assertEqual(serial.writes[0], b"PROGRAMCOLORPROU")
        # Code, queries, then one block read to prove replies line up.
        self.assertEqual(len(serial.writes), 2 + len(radio._magics))

    def test_mini_late_reply_tail_recovers(self):
        """w-20261227-2eb5: 00 00 0e 06, then 13 of 16 bytes, every time."""
        for held in (b"", b"\x00\x00\x0e"):
            serial = LateTailMini(held=held)
            radio = self.radio_module.UV5RMini(serial)
            with mock.patch.object(self.compat.time, "sleep"):
                self.assertTrue(self.radio_module._do_ident(radio))
            self.assertEqual(serial.writes.count(b"F"), 2)
            # Nothing stale is left for the first channel block, and only
            # queries were sent.
            self.assertEqual(bytes(serial.rx) + serial.held, b"")
            self.assertFalse([w for w in serial.writes if w[:1] == b"W"])

    def test_mini_reads_and_writes_fully_after_a_late_tail(self):
        from chirp import memmap

        serial = LateTailMini(held=b"\x00\x00\x0e")
        radio = self.radio_module.UV5RMini(serial)
        radio.status_fn = lambda _status: None
        with mock.patch.object(self.compat.time, "sleep"):
            data = radio.download_function()
        self.assertEqual(data, b"\xff" * radio.MEM_TOTAL)

        serial = LateTailMini(held=b"\x00\x00\x0e")
        radio = self.radio_module.UV5RMini(serial)
        radio.status_fn = lambda _status: None
        radio._mmap = memmap.MemoryMapBytes(data)
        with mock.patch.object(self.compat.time, "sleep"):
            radio.upload_function()
        written = [w for w in serial.writes if w[:1] == b"W"]
        self.assertEqual(len(written), radio.MEM_TOTAL // radio.BLOCK_SIZE)

    def test_mini_late_tail_matches_the_reported_trace(self):
        serial = LateTailMini(held=b"\x00\x00\x0e")
        serial.write(b"PROGRAMCOLORPROU")
        self.assertEqual(serial.read(256), b"\x00\x00\x0e\x06")
        serial.write(b"F")
        self.assertEqual(len(serial.read(16)), 13)

    def test_mini_with_late_blocks_is_refused_before_any_write(self):
        serial = LateTailMini(late_blocks=True)
        radio = self.radio_module.UV5RMini(serial)
        with mock.patch.object(self.compat.time, "sleep"):
            with self.assertRaisesRegex(Exception, "arrive late") as raised:
                self.radio_module._do_ident(radio)
        self.assertFalse([w for w in serial.writes if w[:1] == b"W"])
        message = self.bridge.bridge_error_message(
            raised.exception, command="upload", model="Baofeng_UV-5R_Mini")
        self.assertIn("The radio was not changed", message)

    def test_mini_normal_handshake_sends_each_command_once(self):
        serial = LateTailMini(late=0)
        radio = self.radio_module.UV5RMini(serial)
        self.assertTrue(self.radio_module._do_ident(radio))
        self.assertEqual(len(serial.writes), 4)

    def test_mini_echo_followed_by_ack_reads(self):
        """2026-11-24 INBOX:948/950: PROGRAMCOLORPROU answered "P"."""
        radio = self.radio_module.UV5RMini(None)
        magic = radio._idents[0]
        replies = [bytes((b,)) for b in magic] + [b"\x06"] + [
            b"\x06" * length for _magic, length in radio._magics
        ] + [b"R\x00\x00\x40" + b"\xff" * 64]
        serial = _SequenceSerial(replies)
        radio = self.radio_module.UV5RMini(serial)

        with mock.patch.object(self.compat.time, "sleep"):
            self.assertTrue(self.radio_module._do_ident(radio))

        self.assertEqual(serial.writes[0], magic)

    def test_gm30_skips_the_echo_and_explains_it_when_alone(self):
        for name in ("RadioddityGM30Pro", "RadioddityGM30Plus"):
            with self.subTest(radio=name):
                cls = getattr(self.radio_module, name)
                ident = bytes(cls._idents[0])
                # Echo, then the radio's ACK: carries on.
                echo = [bytes((byte,)) for byte in ident]
                replies = echo + [b"\x06"]
                replies += [b"\x00" * n for _m, n in cls._magics]
                radio = cls(None)
                radio.pipe = _SequenceSerial(replies)
                self.assertTrue(self.radio_module._do_ident(radio))
                self.assertEqual(radio.pipe.writes.count(ident), 1)
                # Echo only (mailbox UID 1833): five tries, then the plug.
                radio.pipe = _SequenceSerial((echo + [b""]) * 5)
                with mock.patch("time.sleep"):
                    with self.assertRaisesRegex(Exception, "push the plug"):
                        self.radio_module._do_ident(radio)
                self.assertEqual(radio.pipe.writes, [ident] * 5)

    def test_uv32_status_text_is_explained(self):
        # 2026-12-15 report, mailbox UID 1481: every PROGRAMCOLOR attempt
        # got a status line, "#st m=0 f=00dda248 rssi=", not an ACK.
        from chirp import errors

        text = b"#st m=0 f=00dda248 rssi="
        # The radio streams status lines continuously.
        stream = text * (self.compat.HANDSHAKE_RETRIES + 1)
        serial = _SequenceSerial([bytes((b,)) for b in stream])
        radio = self.radio_module.UV32(serial)

        with mock.patch.object(self.compat.time, "sleep"):
            with self.assertRaisesRegex(errors.RadioError,
                                        "WaveX status text") as caught:
                self.radio_module._do_ident(radio)

        self.assertIn("#st m=0", str(caught.exception))
        # UIDs 1498/1507: the radio runs WaveX; point to its profile.
        self.assertIn("Baofeng UV-32 (WaveX)", str(caught.exception))
        self.assertIn("was not changed", str(caught.exception))

    def test_other_status_text_keeps_generic_explanation(self):
        from chirp import errors

        text = b"STATUS OK 145.250 MHz"
        stream = text * (self.compat.HANDSHAKE_RETRIES + 1)
        serial = _SequenceSerial([bytes((b,)) for b in stream])
        radio = self.radio_module.UV32(serial)

        with mock.patch.object(self.compat.time, "sleep"):
            with self.assertRaisesRegex(errors.RadioError,
                                        "sending text") as caught:
                self.radio_module._do_ident(radio)
        self.assertNotIn("WaveX", str(caught.exception))

    def test_short_stray_bytes_are_not_called_text(self):
        self.assertFalse(self.compat._looks_like_text(b"\x40"))
        self.assertFalse(self.compat._looks_like_text(bytes(range(24))))
        self.assertTrue(self.compat._looks_like_text(b"#st m=0 f=00dd"))

    def test_mini_echo_only_explains_the_plug(self):
        from chirp import errors

        radio = self.radio_module.UV5RMini(None)
        magic = radio._idents[0]
        replies = []
        for _attempt in range(self.compat.HANDSHAKE_RETRIES):
            replies += [bytes((b,)) for b in magic] + [b""]
        serial = _SequenceSerial(replies)
        radio = self.radio_module.UV5RMini(serial)

        with mock.patch.object(self.compat.time, "sleep") as sleep:
            with self.assertRaisesRegex(errors.RadioError,
                                        "hearing its own") as caught:
                self.radio_module._do_ident(radio)

        self.assertIn("was not changed", str(caught.exception))
        self.assertEqual(sleep.call_count, self.compat.HANDSHAKE_RETRIES - 1)
        self.assertEqual(serial.writes,
                         [magic] * self.compat.HANDSHAKE_RETRIES)

    def test_uv5rh_garbled_echo_explains_the_plug(self):
        # 2026-12-16 UV-5RH reports, mailbox UIDs 1528/1535: the same
        # mostly-zero burst answered every PROGRAMBFNORMALU.
        from chirp import errors

        burst = bytes.fromhex("20 00 48 00 00 00 08 08 00 02 00 10 02 00")
        replies = []
        for _attempt in range(self.compat.HANDSHAKE_RETRIES):
            replies += [bytes((b,)) for b in burst] + [b""]
        serial = _SequenceSerial(replies)
        radio = self.radio_module.UV5RH(serial)

        with mock.patch.object(self.compat.time, "sleep"):
            with self.assertRaisesRegex(errors.RadioError,
                                        "garbled copy") as caught:
                self.radio_module._do_ident(radio)

        self.assertIn("plug", str(caught.exception))
        self.assertIn("was not changed", str(caught.exception))
        self.assertEqual(serial.writes,
                         [b"PROGRAMBFNORMALU"] *
                         self.compat.HANDSHAKE_RETRIES)

    def test_mini_fragment_then_held_low_line_explains_the_plug(self):
        # 2026-12-18 UV-5R Mini report, mailbox UID 1563 (FTDI, macOS):
        # every PROGRAMCOLORPROU drew a 16-byte fragment and then only 00.
        # It stopped as "Unexpected response". Each attempt here is the
        # 24 bytes the handshake scan reads.
        from chirp import errors

        fragments = [
            "25 15 2a 4a 55 54 54 80 28 41 50 09 a8 02 41 55",
            "25 15 08 4a 00 54 54 28 28 00 50 00 a8 00 41 55",
            "25 15 2a 4a 55 54 54 a0 28 51 50 a9 a8 52 41 55",
            "25 15 2a 4a 55 54 54 a8 28 51 50 a9 a8 52 41 55",
        ]
        replies = []
        for attempt in range(self.compat.HANDSHAKE_RETRIES):
            burst = (bytes.fromhex(fragments[attempt % len(fragments)])
                     + b"\x00" * (self.compat.SCAN_LIMIT - 16))
            # The scan stops at SCAN_LIMIT bytes; the rest of the run is
            # discarded when CHIRP clears the buffer for the next attempt.
            replies += [bytes((b,)) for b in burst]
        serial = _SequenceSerial(replies)
        radio = self.radio_module.UV5RMini(serial)

        with mock.patch.object(self.compat.time, "sleep"):
            with self.assertRaisesRegex(errors.RadioError,
                                        "garbled copy") as caught:
                self.radio_module._do_ident(radio)

        self.assertIn("plug", str(caught.exception))
        self.assertIn("was not changed", str(caught.exception))

    def test_held_low_needs_a_fragment_and_a_zero_tail(self):
        magic = b"PROGRAMCOLORPROU"
        held = self.compat._looks_like_held_low_echo
        fragment = bytes.fromhex(
            "25 15 2a 4a 55 54 54 80 28 41 50 09 a8 02 41 55")
        self.assertTrue(held(fragment + b"\x00" * 8, magic))
        self.assertFalse(held(fragment, magic))
        self.assertFalse(held(b"\x00" * 24, magic))
        self.assertFalse(held(fragment + b"\x00\x00\x01\x00\x00", magic))
        self.assertFalse(held(b"#st m=0 f=00dda248 rssi=", magic))

    def test_garbled_echo_needs_a_command_sized_zero_burst(self):
        magic = b"PROGRAMBFNORMALU"
        garbled = self.compat._looks_like_garbled_echo
        self.assertTrue(garbled(
            bytes.fromhex("20 00 00 00 00 08 00 00 00 00 10 00"), magic))
        self.assertFalse(garbled(b"\x00", magic))
        self.assertFalse(garbled(b"\x00" * 40, magic))
        self.assertFalse(garbled(b"#st m=0 f=00dd", magic))
        self.assertFalse(garbled(bytes.fromhex("e0 4e e0 4e e0 4e e0 4e"),
                                 magic))

    def test_uv32_stray_bytes_only_explain_model_and_plug(self):
        # 2026-12-17 report, mailbox UID 1558: each PROGRAMCOLORPROU drew 3
        # varying bytes and never 0x06; it stopped as "Unexpected response".
        from chirp import errors

        triples = ["00 ff 02", "00 fe 12", "00 ff 02", "00 ff 9a", "00 ff 12"]
        replies = []
        for attempt in range(self.compat.HANDSHAKE_RETRIES):
            burst = bytes.fromhex(triples[attempt % len(triples)])
            replies += [bytes((b,)) for b in burst] + [b""]
        serial = _SequenceSerial(replies)
        radio = self.radio_module.UV32(serial)

        with mock.patch.object(self.compat.time, "sleep"):
            with self.assertRaisesRegex(errors.RadioError,
                                        "stray bytes") as caught:
                self.radio_module._do_ident(radio)

        self.assertIn("DM-32UV", str(caught.exception))
        self.assertIn("was not changed", str(caught.exception))

    def test_line_noise_needs_a_few_bytes_without_the_ack(self):
        noise = self.compat._looks_like_line_noise
        self.assertTrue(noise(b"\x00\xff\x02", b"\x06"))
        self.assertFalse(noise(b"\x00\x06", b"\x06"))
        self.assertFalse(noise(b"", b"\x06"))
        self.assertFalse(noise(b"\x00" * 5, b"\x06"))

    def test_uv32_0x41_reply_is_not_called_v2_firmware(self):
        from chirp import errors

        serial = _SequenceSerial([b"\x41"] * 12)
        radio = self.radio_module.UV32(serial)
        with mock.patch.object(self.compat.time, "sleep"):
            with self.assertRaises(errors.RadioError) as caught:
                self.radio_module._do_ident(radio)
        self.assertNotIn("v2", str(caught.exception))

    def test_does_not_retry_other_handshake_failures(self):
        serial = _SequenceSerial([])
        radio = self.radio_module.BaofengUV5RMPlus(serial)

        with self.assertRaisesRegex(Exception, "No response"):
            self.radio_module._do_ident(radio)

        self.assertEqual(serial.writes, [b"PROGRAMBFNORMALU"])

    def test_v2_firmware_reply_names_the_v2_model(self):
        """2026-11-19 Linux report: replies 41, 03, 41, 03 then silence."""
        from chirp import errors
        serial = _SequenceSerial([b"\x41", b"\x03", b"\x41", b"\x03"])
        radio = self.radio_module.BaofengUV5RMPlus(serial)

        with mock.patch.object(self.compat.time, "sleep"):
            with self.assertRaisesRegex(errors.RadioError,
                                        "UV-5RM Plus v2"):
                self.radio_module._do_ident(radio)
        # The recording hook is removed again.
        self.assertNotEqual(self.radio_module._sendmagic.__name__,
                            "recording_sendmagic")

    def test_v2_error_names_the_driver_to_switch_to(self):
        serial = _SequenceSerial([b"\x41", b"\x03", b"\x41", b"\x03"])
        radio = self.radio_module.BaofengUV5RMPlus(serial)
        with mock.patch.object(self.compat.time, "sleep"):
            with self.assertRaises(self.compat.V2FirmwareDetected) as caught:
                self.radio_module._do_ident(radio)
        self.assertEqual(caught.exception.newchirp_switch_model,
                         "Baofeng_UV-5RM_Plus_v2")
        self.directory.get_radio("Baofeng_UV-5RM_Plus_v2")
        # A UV-5RH could be a Pro or a Plus: no automatic switch.
        radio = self.radio_module.UV5RH(_SequenceSerial([b"\x41"]))
        with mock.patch.object(self.compat.time, "sleep"):
            with self.assertRaises(self.compat.V2FirmwareDetected) as caught:
                self.radio_module._do_ident(radio)
        self.assertIsNone(caught.exception.newchirp_switch_model)

    def test_bridge_reads_again_as_v2_and_reports_the_switch(self):
        """2026-12-02: a v2 UV-5RM Plus read as UV-5RM Plus switched to v2."""
        from contextlib import redirect_stdout
        import io
        import json
        image = SOURCE / "tests/images/Baofeng_UV-5RM_Plus.img"
        calls = []

        class _Pipe:
            def close(self):
                pass

        def fake_radio_for(directory, model, port, **_kwargs):
            radio = directory.get_radio_by_image(str(image))
            radio.pipe = _Pipe()
            calls.append(model)
            if model == "Baofeng_UV-5RM_Plus":
                def fail():
                    raise self.compat.V2FirmwareDetected(
                        "v2 reply", "Baofeng_UV-5RM_Plus_v2")
                radio.sync_in = fail
            else:
                radio.sync_in = lambda: None
            return radio

        argv = [
            "chirp_bridge.py", "--source", str(SOURCE),
            "--vendor", str(PYTHON_VENDOR),
            "--newchirp-driver-dir", str(ROOT / "drivers"),
            "download", "--model", "Baofeng_UV-5RM_Plus",
            "--port", "COM_TEST",
        ]
        with (
            mock.patch.object(sys, "argv", argv),
            mock.patch.object(self.bridge, "radio_for", fake_radio_for),
            redirect_stdout(io.StringIO()) as output,
        ):
            self.bridge.main()
        result = json.loads(output.getvalue().strip().splitlines()[-1])
        self.assertEqual(calls, ["Baofeng_UV-5RM_Plus",
                                 "Baofeng_UV-5RM_Plus_v2"])
        self.assertEqual(result["switchedModel"], "Baofeng_UV-5RM_Plus_v2")
        self.assertEqual(result["switchedFrom"], "Baofeng_UV-5RM_Plus")
        self.assertTrue(result["channels"])

    def test_v2_hint_for_uv5rh(self):
        from chirp import errors
        serial = _SequenceSerial([b"\x41"])
        radio = self.radio_module.UV5RH(serial)
        with mock.patch.object(self.compat.time, "sleep"):
            with self.assertRaisesRegex(errors.RadioError, "UV-5RH Pro"):
                self.radio_module._do_ident(radio)

    def test_unprogrammed_pttid_is_exposed_as_off(self):
        radio = self.bridge.radio_from_image(
            self.directory,
            "Baofeng_UV-5RM_Plus",
            str(SOURCE / "tests/images/Baofeng_UV-5RM_Plus.img"),
        )
        radio._memobj.memory[0].pttid = 0xFF

        memory = radio.get_memory(1)
        pttid = next(
            setting
            for setting in memory.extra
            if setting.get_name() == "pttid"
        )

        self.assertEqual(str(pttid.value), "Off")
        self.assertEqual(int(radio._memobj.memory[0].pttid), 0)


if __name__ == "__main__":
    unittest.main()
