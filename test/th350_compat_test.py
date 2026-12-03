"""Offline checks for the TH-350 00 00 tone fix."""

import importlib.util
from pathlib import Path
import sys
import tempfile
import os
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_th350", ROOT / "scripts/chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class TH350CompatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))

    def _radio(self, model, rx=(0x00, 0x00), tx=(0x30, 0x12)):
        from chirp import memmap
        cls = self.directory.get_radio(model)
        radio = cls(None)
        image = bytearray(b"\xff" * cls._memsize)
        image[0:32] = b"TRI350 Radio Program data v1.08\x00"
        # Channel 1 as in the owner's image: 438.525 MHz, RX tone bytes
        # 00 00, TX tone 123.0 (30 12), duplex bits 01.
        channel = bytes.fromhex("00258543" "00000600" "00") + bytes(rx) \
            + bytes(tx) + bytes.fromhex("89 00 00")
        radio._mmap = memmap.MemoryMapBytes(bytes(image))
        radio.process_mmap()
        mem, _ = radio._get_memobjs(1)
        mem.set_raw(channel)
        return radio

    def test_zero_tone_reads_as_none_on_both_variants(self):
        for model in ("TYT_TH-350", "TYT_TH-350_US"):
            radio = self._radio(model)
            memory = radio.get_memory(1)
            self.assertEqual(memory.freq, 438_525_000)
            self.assertEqual(memory.tmode, "Tone")
            self.assertEqual(memory.rtone, 123.0)

    def test_real_tones_are_unchanged(self):
        radio = self._radio("TYT_TH-350_US", rx=(0x30, 0x12))
        memory = radio.get_memory(1)
        self.assertEqual(memory.tmode, "TSQL")
        self.assertEqual(memory.ctone, 123.0)

    def test_writing_the_channel_stores_no_tone_as_ff(self):
        radio = self._radio("TYT_TH-350_US")
        radio.set_memory(radio.get_memory(1))
        mem, _ = radio._get_memobjs(1)
        self.assertEqual((int(mem.rxtonea), int(mem.rxtoneb)), (0xFF, 0xFF))
        self.assertEqual((int(mem.txtonea), int(mem.txtoneb)), (0x12, 0x30))


if __name__ == "__main__":
    unittest.main()
