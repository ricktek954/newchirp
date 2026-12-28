"""Offline checks for UV-K5 firmware identification retries."""

from collections import deque
import importlib
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest import mock
from types import SimpleNamespace


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_uvk5",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _reply(body):
    from chirp.drivers import uvk5

    encoded = uvk5.xorarr(body)
    return (
        b"\xab\xcd"
        + bytes([len(body), 0])
        + encoded
        + b"\x00\x00\xdc\xba"
    )


class _SequenceSerial:
    def __init__(self, replies):
        self.chunks = deque()
        for reply in replies:
            self.chunks.extend([
                reply[:4],
                reply[4:-4],
                reply[-4:],
            ])
        self.writes = []

    def write(self, data):
        self.writes.append(bytes(data))

    def log(self, _message):
        pass

    def read(self, size):
        if not self.chunks:
            return b""
        return self.chunks.popleft()[:size]


class UVK5DriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.directory = bridge.load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.uvk5 = importlib.import_module("chirp.drivers.uvk5")
        cls.retry_driver = importlib.import_module(
            "newchirp.drivers.newchirp_uvk5"
        )

    def test_newchirp_hello_retry_is_loaded(self):
        self.assertTrue(
            getattr(self.uvk5._sayhello, "newchirp_hello_retry", False)
        )

    def test_f4hwn_profile_names_the_model_for_factory_firmware(self):
        def message(firmware):
            with self.assertRaises(Exception) as caught:
                self.retry_driver._f4hwn_require_firmware(firmware)
            return str(caught.exception)

        # Mailbox UID 1882: a new radio on Quansheng's 7.00.16.
        self.assertIn('Select "Quansheng UV-K5"', message("7.00.16"))
        self.assertNotIn("UV-K1", message("7.00.16"))
        self.assertIn("UV-K1", message("7.03.01"))
        self.assertIn("not supported yet", message("F4HWN v8.0.0"))

    def test_ksun_uvk60_is_a_uvk5_rebrand_profile(self):
        radio_class = self.directory.get_radio("KSUN_UV-K60")

        self.assertTrue(issubclass(radio_class, self.uvk5.UVK5Radio))
        self.assertEqual(radio_class.VENDOR, "KSUN")
        self.assertEqual(radio_class.MODEL, "UV-K60")
        self.assertEqual(radio_class.BAUD_RATE, self.uvk5.UVK5Radio.BAUD_RATE)
        self.assertIn(
            "Quansheng UV-K5-family rebrand",
            radio_class.get_prompts().experimental,
        )

    def test_ksun_uvk60_keeps_its_profile_after_download_probe(self):
        radio_class = self.directory.get_radio("KSUN_UV-K60")

        with mock.patch.object(self.uvk5, "_sayhello", return_value="2.01.26"):
            self.assertIs(radio_class.detect_from_serial(None), radio_class)
        with mock.patch.object(self.uvk5, "_sayhello", return_value="unknown"):
            self.assertIs(
                radio_class.detect_from_serial(None),
                self.uvk5.UVK5RestrictedRadio,
            )

    def test_hello_retries_after_reply_without_printable_firmware(self):
        serial = _SequenceSerial([
            _reply(b"\x00\x00\x00\x00"),
            _reply(b"\x00\x00\x00\x00XYZ123"),
        ])

        firmware = self.uvk5._sayhello(serial)

        self.assertEqual(firmware, "XYZ123")
        self.assertEqual(len(serial.writes), 2)

    def _ra79_serial(self, refuse_from, echo=False, silent=False):
        from chirp.drivers import uvk5

        image = bytearray(b"\xff" * 0x2000)
        # Channel 1: 146.520 MHz FM, named, so the decode is exercised.
        image[0:16] = bytes.fromhex("60 92 df 00 00 00 00 00"
                                    "00 00 00 00 00 00 00 00")
        image[0x0F50:0x0F60] = b"RA79 TEST".ljust(16, b"\0")
        image[0x0D60] = 0x07
        image = bytes(image)

        class FakeRA79:
            def __init__(self):
                self.rx = bytearray()
                self.reads = []

            def log(self, _message):
                pass

            def write(self, data):
                data = bytes(data)
                if echo:
                    self.rx += data
                if silent:
                    return
                body = uvk5.xorarr(data[4:-4])[:-2]
                if body[:2] == b"\x14\x05":
                    self.rx += _reply(b"\x15\x05\x24\x002.01.32\x00")
                elif body[:2] == b"\x1b\x05":
                    offset, length = body[4] | body[5] << 8, body[6]
                    self.reads.append(offset)
                    if offset >= refuse_from:
                        return
                    self.rx += _reply(b"\x1c\x05" + bytes([length + 4, 0])
                                      + body[4:8]
                                      + image[offset:offset + length])

            def read(self, size):
                chunk, self.rx = bytes(self.rx[:size]), self.rx[size:]
                return chunk

        return FakeRA79(), image

    def test_cable_echo_is_skipped_before_the_radio_reply(self):
        # Mailbox UID 1204/1257: the RA79 owner's cable echoes every
        # command; stock CHIRP decoded the echo as the reply.
        radio_class = self.directory.get_radio("Retevis_RA79")
        serial, image = self._ra79_serial(0x1D00, echo=True)
        radio = radio_class(serial)
        radio.status_fn = lambda _status: None
        radio.sync_in()
        self.assertEqual(radio.get_mmap().get_packed()[:0x1D00], image[:0x1D00])
        self.assertEqual(radio.get_memory(1).freq, 146_520_000)

    def test_echo_only_cable_fails_as_no_response(self):
        from chirp import errors

        radio_class = self.directory.get_radio("Retevis_RA79")
        serial, _image = self._ra79_serial(0x1D00, echo=True, silent=True)
        radio = radio_class(serial)
        radio.status_fn = lambda _status: None
        with self.assertRaises(errors.RadioError) as caught:
            radio.sync_in()
        self.assertNotIn("incomplete", str(caught.exception))
        self.assertEqual(serial.reads, [])

    def test_ra79_read_skips_refused_calibration_like_the_cps(self):
        # Retevis's RA79 CPS (Quansheng PSCPS) never reads 0x1D00-0x1FFF;
        # mailbox UID 1204 failed with "Memory download incomplete".
        radio_class = self.directory.get_radio("Retevis_RA79")
        serial, image = self._ra79_serial(0x1D00)
        radio = radio_class(serial)
        radio.status_fn = lambda _status: None
        radio.sync_in()
        data = radio.get_mmap().get_packed()
        self.assertEqual(data[:0x1D00], image[:0x1D00])
        self.assertEqual(data[0x1D00:], b"\xff" * 0x300)
        self.assertTrue(radio.metadata["newchirp_calibration_unread"])
        self.assertEqual(radio.get_memory(1).freq, 146_520_000)
        radio.get_settings()

    def test_ra79_read_names_the_refused_address_below_calibration(self):
        radio_class = self.directory.get_radio("Retevis_RA79")
        serial, _image = self._ra79_serial(0x0C80)
        radio = radio_class(serial)
        radio.status_fn = lambda _status: None
        with self.assertRaisesRegex(Exception, "memory at 0x0C80"):
            radio.sync_in()

    def test_hello_failure_reports_the_malformed_reply(self):
        bad = _reply(b"\x00\x00\x00\x00")
        serial = _SequenceSerial([bad] * self.retry_driver.HELLO_RETRIES)

        with self.assertRaisesRegex(Exception, r"reply 00 00 00 00"):
            self.uvk5._sayhello(serial)

        self.assertEqual(
            len(serial.writes),
            self.retry_driver.HELLO_RETRIES,
        )

    def test_trace_identifies_uvk5_hello_and_reply_bytes(self):
        bridge = _load_bridge()
        trace = bridge.RadioCommunicationTrace()
        reply = _reply(b"\x00\x00\x00\x00\xde\xad")

        trace.begin(b"\xab\xcd\x08\x00" + b"\x00" * 12)
        trace.received(reply)
        rendered = trace.format()

        self.assertIn("UV-K5 hello | reply=", rendered)
        self.assertIn("ab cd 06 00", rendered)

    def test_trace_decodes_uvk5_firmware_from_hello(self):
        bridge = _load_bridge()
        trace = bridge.RadioCommunicationTrace()
        body = b"\x15\x05\x24\x00" + b"2.01.39\x00"
        body = body.ljust(0x24, b"\x00")
        reply = _reply(body)

        trace.begin(b"\xab\xcd\x08\x00" + b"\x00" * 12)
        trace.received(reply)
        rendered = trace.format()

        self.assertIn("firmware=2.01.39", rendered)
        self.assertIn("UV-K5 hello", rendered)

    def test_radio_firmware_uses_driver_metadata(self):
        bridge = _load_bridge()

        self.assertEqual(
            bridge.radio_firmware(
                SimpleNamespace(metadata={"uvk5_firmware": "2.01.39"})
            ),
            "2.01.39",
        )
        self.assertEqual(
            bridge.radio_firmware(
                SimpleNamespace(metadata={"dm32uv_firmware": b"V1.2.3"})
            ),
            "V1.2.3",
        )


if __name__ == "__main__":
    unittest.main()
