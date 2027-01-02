"""Radioddity DB40-G channels that store a tone of 0 (mailbox UID 1974)."""

import importlib.util
from pathlib import Path
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


class Db40gCompatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_chirp_bridge_db40g", ROOT / "scripts/chirp_bridge.py")
        bridge = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = bridge
        spec.loader.exec_module(bridge)
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))

    def _radio(self):
        from chirp import memmap

        radio = self.directory.get_radio("Radioddity_DB40-G")(None)
        radio._mmap = memmap.MemoryMapBytes(bytes(0x19A0))
        radio.process_mmap()
        record = radio._memobj.memory[35]
        record.rxfreq = 462625000
        record.txfreq = 467625000
        record.bandwidth = 1
        record.txpower = 2
        record.name = "TEST\0\0\0\0"
        record.rxtone = 0xFFFF
        record.txtone = 0
        return radio

    def test_zero_tone_reads_as_no_tone(self):
        radio = self._radio()
        before = radio._mmap.get_packed()
        mem = radio.get_memory(36)
        self.assertEqual((mem.freq, mem.duplex, mem.offset, mem.tmode),
                         (462625000, "+", 5000000, ""))
        self.assertEqual(radio._mmap.get_packed(), before)

    def test_zero_receive_tone_keeps_the_transmit_tone(self):
        radio = self._radio()
        radio._memobj.memory[35].rxtone = 0
        radio._memobj.memory[35].txtone = 1413
        mem = radio.get_memory(36)
        self.assertEqual((mem.tmode, mem.rtone), ("Tone", 141.3))

    def test_edited_channel_is_stored_with_the_stock_no_tone_value(self):
        radio = self._radio()
        mem = radio.get_memory(36)
        mem.name = "NEW"
        radio.set_memory(mem)
        record = radio._memobj.memory[35]
        self.assertEqual((int(record.rxtone), int(record.txtone)),
                         (0xFFFF, 0xFFFF))


if __name__ == "__main__":
    unittest.main()
