"""TD-H9 per-channel receive modulation (FM/AM), mailbox UID 1533."""

import importlib
import importlib.util
from pathlib import Path
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_tdh9_am", ROOT / "scripts/chirp_bridge.py"
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class TDH9RxModulationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers")
        )
        cls.driver = importlib.import_module(
            "newchirp.drivers.newchirp_tdh8_serial"
        )
        from chirp import chirp_common, memmap

        cls.chirp_common = chirp_common
        cls.memmap = memmap

    def _radio(self, radio_class=None):
        radio_class = radio_class or self.driver.TIDRadioTDH9
        image = b"\xff" * self.driver.TDH8_G4_IMAGE_SIZE
        return radio_class(self.memmap.MemoryMapBytes(image))

    def _channel(self, radio, number, freq, mode, name="ATC"):
        mem = self.chirp_common.Memory()
        mem.number = number
        mem.freq = freq
        mem.mode = mode
        mem.duplex = "off"
        mem.name = name
        mem.power = radio.get_features().valid_power_levels[0]
        return mem

    def _raw(self, radio, number):
        return bytes(radio._get_mem(number).get_raw())

    def test_am_sets_the_cps_rx_model_bits(self):
        radio = self._radio()
        radio.set_memory(self._channel(radio, 51, 120_600_000, "AM"))
        raw = self._raw(radio, 51)
        self.assertEqual(raw[15] & 0x03, 0x01)
        self.assertEqual(raw[14] & 0x08, 0x00)  # wide, not the NFM bit
        self.assertEqual(radio.get_memory(51).mode, "AM")

    def test_airband_fm_channel_reads_as_fm_not_am(self):
        """The radio receives FM when the Rx Model bits are 0 (UID 1533)."""
        radio = self._radio()
        radio.set_memory(self._channel(radio, 52, 121_500_000, "NFM"))
        raw = self._raw(radio, 52)
        self.assertEqual(raw[15] & 0x03, 0x00)
        self.assertEqual(radio.get_memory(52).mode, "NFM")

    def test_reporter_layout_decodes_like_the_radio(self):
        """UID 1533 image bytes: 0x2801 is AM (narrow), 0x2800 is FM."""
        radio = self._radio()
        record = bytes.fromhex("00008511ffffffffffffffff00002801")
        radio._get_mem(49).set_raw(record)
        radio._get_mem(54).set_raw(
            bytes.fromhex("00504512ffffffffffffffff00002800"))
        self.assertEqual(radio.get_memory(49).mode, "AM")
        self.assertEqual(radio.get_memory(54).mode, "NFM")

    def test_rewrite_keeps_bandwidth_and_upper_reserved_bits(self):
        radio = self._radio()
        radio._get_mem(49).set_raw(
            bytes.fromhex("00008511ffffffffffffffff000028fd"))
        mem = radio.get_memory(49)
        self.assertEqual(mem.mode, "AM")
        radio.set_memory(mem)
        raw = self._raw(radio, 49)
        self.assertEqual(raw[15], 0xFD)
        self.assertEqual(raw[14] & 0x08, 0x08)
        mem.mode = "FM"
        radio.set_memory(mem)
        self.assertEqual(self._raw(radio, 49)[15], 0xFC)
        self.assertEqual(radio.get_memory(49).mode, "FM")

    def test_am_on_other_bands_and_all_td_h9_profiles(self):
        for cls in (self.driver.TIDRadioTDH9, self.driver.TIDRadioTDH9HAM,
                    self.driver.TIDRadioTDH9GMRS):
            radio = self._radio(cls)
            radio.set_memory(self._channel(radio, 70, 146_520_000, "AM"))
            self.assertEqual(radio.get_memory(70).mode, "AM", cls.__name__)

    def test_td_h8_fourth_generation_is_unchanged(self):
        self.assertFalse(issubclass(
            self.driver.TIDRadioTDH8FourthGen,
            self.driver._TDH9RxModulationMixin,
        ))


if __name__ == "__main__":
    unittest.main()
