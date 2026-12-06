"""Offline tests for the AnyTone 778UV family driver override."""

import importlib.util
from pathlib import Path
import sys
import unittest


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
IMAGE = SOURCE / "tests/images/AnyTone_778UV.img"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_anytone778uv",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class AnyTone778UVCompatTest(unittest.TestCase):
    """2026-12-06 report (mailbox UID 1289): channel 200 was marked in use
    but its record was all 0xFF, so every read said "Some channels couldn't
    be decoded" and the channel could not be written."""

    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(SOURCE),
            str(VENDOR),
            str(ROOT / "drivers"),
        )
        from chirp.drivers import anytone778uv

        cls.driver = anytone778uv

    def _radio_with_erased_used_channel(self, number):
        radio = self.directory.get_radio_by_image(str(IMAGE))
        record = radio._memobj.memory[number - 1]
        record.set_raw(b"\xff" * (record.size() // 8))
        status = radio._memobj.memory_status
        status.occupied_bitfield = self.driver.set_bitfield(
            status.occupied_bitfield, number - 1, True)
        return radio

    def _occupied(self, radio, number):
        return bool(self.driver.get_bitfield(
            radio._memobj.memory_status.occupied_bitfield, number - 1))

    def test_erased_record_marked_in_use_reads_as_empty(self):
        radio = self._radio_with_erased_used_channel(200)

        memory = radio.get_memory(200)

        self.assertTrue(memory.empty)
        self.assertEqual(memory.number, 200)

    def test_channel_list_has_no_undecoded_channel(self):
        radio = self._radio_with_erased_used_channel(200)

        channels, undecoded = self.bridge.list_channels(radio)[:2]

        self.assertEqual(undecoded, [])

    def test_next_write_clears_the_stale_in_use_bit(self):
        # Upload erases every unused slot; the erase clears the bit.
        radio = self._radio_with_erased_used_channel(200)
        self.assertTrue(self._occupied(radio, 200))

        radio.erase_memory(200)

        self.assertFalse(self._occupied(radio, 200))
        self.assertTrue(radio.get_memory(200).empty)

    def test_channel_can_be_programmed_again(self):
        from chirp import chirp_common

        radio = self._radio_with_erased_used_channel(200)
        memory = chirp_common.Memory()
        memory.number = 200
        memory.freq = 439_000_000
        memory.name = "RPT"
        radio.set_memory(memory)

        restored = radio.get_memory(200)
        self.assertFalse(restored.empty)
        self.assertEqual(restored.freq, 439_000_000)

    def test_other_damage_is_still_reported(self):
        # Only a fully erased record is treated as empty.
        from chirp import errors

        radio = self._radio_with_erased_used_channel(200)
        radio._memobj.memory[199].freq = 43900000
        with self.assertRaises(errors.UnsupportedToneError):
            radio.get_memory(200)


if __name__ == "__main__":
    unittest.main()
