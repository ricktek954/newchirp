"""Offline compatibility tests for the AnyTone 5888UV driver override."""

import importlib.util
from pathlib import Path
import sys
import unittest
import warnings


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_anytone",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class AnyTone5888UVCompatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = _load_bridge().load_chirp(
            str(SOURCE),
            str(VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_class = cls.directory.get_radio("AnyTone_5888UV")

    def test_unknown_sql_mode_does_not_abort_channel_read(self):
        from chirp import memmap

        radio = self.radio_class(memmap.MemoryMapBytes(b"\x00" * 0x8000))
        radio.process_mmap()
        radio._memobj.memory[0].sqlMode = 7

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            memory = radio.get_memory(1)

        self.assertEqual(memory.number, 1)
        self.assertFalse(memory.empty)
        self.assertFalse(
            any("RadioSettingValueList" in str(warning.message)
                for warning in caught)
        )

    def _uvn_radio(self):
        # 588UVN layout (mailbox UID 1429): flag nibble 4 on every slot,
        # channel 1 programmed, every other slot 32 FF bytes.
        from chirp import memmap

        image = bytearray(b"\xFF" * 0x8000)
        image[0x100:0x100 + 379] = b"\x44" * 379
        image[0x2000:0x2020] = bytes.fromhex(
            "01451500000060000400000009090f0f"
            "0000000000000020202020202020e705")
        radio = self.radio_class(memmap.MemoryMapBytes(bytes(image)))
        radio.process_mmap()
        return radio

    def test_588uvn_blank_slots_read_as_empty(self):
        radio = self._uvn_radio()
        self.assertFalse(radio.get_memory(1).empty)
        self.assertEqual(radio.get_memory(1).freq, 145150000)
        for number in (2, 100, 758):
            self.assertTrue(radio.get_memory(number).empty)

    def test_deleted_channel_is_stored_as_a_blank_slot(self):
        from chirp import chirp_common

        radio = self._uvn_radio()
        empty = chirp_common.Memory()
        empty.number = 1
        empty.empty = True
        radio.set_memory(empty)
        self.assertEqual(radio._memobj.memory[0].get_raw(), b"\xFF" * 32)
        self.assertTrue(radio.get_memory(1).empty)


if __name__ == "__main__":
    unittest.main()
