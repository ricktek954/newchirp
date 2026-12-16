"""Offline checks for NewChirp's TD-H3 settings compatibility."""

import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from collections import deque


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
TDH3_IMAGE = SOURCE / "tests/images/TIDRADIO_TD-H3.img"
BRIGHTNESS_OFFSET = 0x0CA5
TDH3_MAGIC = b"PVOJH\x5c\x14"


class FakeTDH3Serial:
    def __init__(self, silent_probes=0):
        self.timeout = 0.25
        self.silent_probes = silent_probes
        self.probes = 0
        self.resets = 0
        self._responses = deque()

    def reset_input_buffer(self):
        self.resets += 1

    def write(self, data):
        data = bytes(data)
        if data == TDH3_MAGIC:
            self.probes += 1
            if self.probes > self.silent_probes:
                self._responses.append(b"\x06")
        elif data == b"\x02":
            self._responses.append(b"P31183\xff\xff")
        elif data == b"\x06":
            self._responses.append(b"\x06")

    def read(self, size):
        result = bytearray()
        while self._responses and len(result) < size:
            data = self._responses[0]
            take = min(size - len(result), len(data))
            result.extend(data[:take])
            if take == len(data):
                self._responses.popleft()
            else:
                self._responses[0] = data[take:]
        return bytes(result)


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_tdh3",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _find_setting(elements, name):
    for element in elements:
        if not hasattr(element, "get_name"):
            continue
        if element.get_name() == name:
            return element
        try:
            found = _find_setting(element, name)
        except TypeError:
            continue
        if found is not None:
            return found
    return None


class TDH3DriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = _load_bridge().load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_class = cls.directory.get_radio("TIDRADIO_TD-H3-GMRS")

    def _radio_with_brightness(self, value):
        image = bytearray(TDH3_IMAGE.read_bytes())
        image[BRIGHTNESS_OFFSET] = value
        handle = tempfile.NamedTemporaryFile(suffix=".img", delete=False)
        handle.write(image)
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        radio = self.radio_class(handle.name)
        radio.load_mmap(handle.name)
        return radio

    def test_newchirp_driver_replaces_bundled_tdh3(self):
        self.assertEqual(
            self.radio_class.__module__,
            "newchirp.drivers.newchirp_tdh3",
        )

    def test_detection_retries_a_silent_probe(self):
        serial = FakeTDH3Serial(silent_probes=1)

        detected = self.radio_class.detect_from_serial(serial)

        self.assertIs(
            detected,
            self.directory.get_radio("TIDRADIO_TD-H3"),
        )
        self.assertEqual(serial.probes, 2)
        self.assertEqual(serial.resets, 1)

    def test_detection_stops_after_five_silent_probes(self):
        serial = FakeTDH3Serial(silent_probes=10)
        from chirp import errors

        with self.assertRaises(errors.RadioNoResponse):
            self.radio_class.detect_from_serial(serial)

        self.assertEqual(serial.probes, 5)

    def test_unset_brightness_becomes_a_visible_setting(self):
        radio = self._radio_with_brightness(0xFF)

        settings = radio.get_settings()
        brightness = _find_setting(settings, "brightness")

        self.assertIsNotNone(brightness)
        self.assertEqual(str(brightness.value), "5")
        self.assertEqual(int(radio._memobj.settings.brightness), 0)

    def test_shortcut_key_change_applies_with_sanitized_brightness(self):
        radio = self._radio_with_brightness(0xFF)
        settings = radio.get_settings()
        shortcut = _find_setting(settings, "ssidekey1")

        shortcut.value = "Monitor"
        radio.set_settings(settings)

        self.assertEqual(int(radio._memobj.press.ssidekey1), 3)


class TDH3CorruptRecordTest(unittest.TestCase):
    """A record with a byte missing after RX must still load, with TX off."""

    # Reporter's channel 90 (GMRS 18): the TX frequency lost its last byte,
    # so every later field shifted and the TX tone read as 476.5 Hz.
    CORRUPT = bytes.fromhex("00252646002526ffffffff46ffff7fff")

    @classmethod
    def setUpClass(cls):
        cls.directory = _load_bridge().load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )

    def test_corrupt_record_reads_with_rx_only(self):
        for model in ("TIDRADIO_TD-H3", "TIDRADIO_TD-H3-HAM",
                      "TIDRADIO_TD-H3-GMRS"):
            with self.subTest(model=model):
                radio = self.directory.get_radio(model)(str(TDH3_IMAGE))
                radio._memobj.memory[90].set_raw(self.CORRUPT)
                mem = radio.get_memory(90)
                self.assertEqual(mem.freq, 462625000)
                self.assertEqual(mem.duplex, "off")
                self.assertEqual(mem.tmode, "")
                radio.set_memory(mem)
                raw = radio._memobj.memory[90].get_raw()
                self.assertEqual(raw[4:8], b"\xff\xff\xff\xff")

    def test_valid_tone_still_decodes(self):
        radio = self.directory.get_radio("TIDRADIO_TD-H3")(str(TDH3_IMAGE))
        self.assertEqual(radio._decode_tone(885), ("Tone", 88.5, None))
        self.assertEqual(radio._decode_tone(8023), ("DTCS", 23, "N"))
        self.assertEqual(radio._decode_tone(4765), ("", None, None))


if __name__ == "__main__":
    unittest.main()
