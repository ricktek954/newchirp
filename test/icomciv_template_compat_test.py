"""An empty template memory must not stop a live Icom CI-V write.

IC-7410 report (mailbox UID 1371, Linux 1.0.92): the read worked, but every
write stopped with "ord() expected a character, but string of length 0
found". CHIRP's set_memory edits memory 99 into the channel being written,
and an empty 99 comes back as 00 99 FF.
"""

import importlib.util
from pathlib import Path
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_icomciv_template", ROOT / "scripts/chirp_bridge.py"
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class FakeIC7410:
    """CI-V radio at address 0x80 behind an echoing interface.

    Memory reads (1A 00 + two BCD bytes) answer with the stored frame, or
    with the number and FF for an empty memory, as the radio does. Writes
    are stored and acknowledged with FB.
    """

    def __init__(self, memories=None):
        self.memories = dict(memories or {})
        self.writes = []
        self.out = bytearray()
        self.timeout = 1
        self.baudrate = 9600

    def write(self, raw):
        raw = bytes(raw)
        self.out += raw
        if raw[4:6] == b"\x1a\x00":
            body = raw[6:-1]
            if len(body) == 2:
                data = self.memories.get(body, body + b"\xff")
                self.out += b"\xfe\xfe\xe0\x80\x1a\x00" + data + b"\xfd"
            else:
                self.writes.append(body)
                self.memories[body[:2]] = body
                self.out += b"\xfe\xfe\xe0\x80\xfb\xfd"
        return len(raw)

    def read(self, count):
        data = bytes(self.out[:count])
        del self.out[:count]
        return data


class IcomCIVTemplateCompatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = _load_bridge().load_chirp(
            str(chirp_source()), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio("Icom_IC-7410")
        from chirp import chirp_common
        cls.chirp_common = chirp_common

    def _memory(self, number, freq, mode, name):
        mem = self.chirp_common.Memory()
        mem.number = number
        mem.freq = freq
        mem.mode = mode
        mem.name = name
        return mem

    def _stored(self, number, freq, mode_index, filter_value, name):
        frame = self.radio_class(None)._classes["mem"]()
        frame.initialize()
        obj = frame.get_obj()
        obj.number = number
        obj.freq = freq
        obj.mode = mode_index
        obj.filter = filter_value
        obj.name = name.ljust(9)
        return bytes(frame.get_data().get_packed())

    def test_write_with_empty_memory_99_and_empty_channel(self):
        pipe = FakeIC7410()
        radio = self.radio_class(pipe)
        radio.set_memory(self._memory(1, 14_250_000, "USB", "TEST"))

        self.assertEqual(len(pipe.writes), 1)
        self.assertEqual(len(pipe.writes[0]), 42)
        mem = radio.get_memory(1)
        self.assertEqual(mem.freq, 14_250_000)
        self.assertEqual(mem.mode, "USB")
        self.assertEqual(mem.name, "TEST")
        extra = {s.get_name(): str(s.value) for s in mem.extra}
        self.assertEqual(extra["filter"], "Wide")
        # The TX block starts from the channel's mode, FIL1 and 88.5 Hz.
        frame = radio._classes["mem"]()
        frame.set_data(pipe.writes[0])
        obj = frame.get_obj()
        self.assertEqual(int(obj.mode_tx), radio._MODES.index("USB"))
        self.assertEqual(int(obj.filter_tx), 1)
        self.assertEqual(int(obj.rtone_tx), 885)
        self.assertEqual(int(obj.ctone_tx), 885)

    def test_write_with_empty_memory_99_keeps_the_channels_fields(self):
        stored = self._stored(2, 29_680_000, 5, 2, "OLDNAME")
        pipe = FakeIC7410({b"\x00\x02": stored})
        radio = self.radio_class(pipe)
        radio.set_memory(self._memory(2, 29_600_000, "FM", "NEW"))

        mem = radio.get_memory(2)
        self.assertEqual(mem.freq, 29_600_000)
        self.assertEqual(mem.mode, "FM")
        self.assertEqual(mem.name, "NEW")
        extra = {s.get_name(): str(s.value) for s in mem.extra}
        self.assertEqual(extra["filter"], "Mid")

    def test_filled_memory_99_is_still_the_template(self):
        template = self._stored(99, 7_100_000, 0, 3, "TEMPLATE")
        pipe = FakeIC7410({b"\x00\x99": template})
        radio = self.radio_class(pipe)
        radio.set_memory(self._memory(5, 7_200_000, "LSB", "FIVE"))

        reads = [w for w in pipe.writes]
        self.assertEqual(len(reads), 1)
        mem = radio.get_memory(5)
        self.assertEqual(mem.freq, 7_200_000)
        extra = {s.get_name(): str(s.value) for s in mem.extra}
        # Unchanged CHIRP behaviour: fields come from memory 99.
        self.assertEqual(extra["filter"], "Narrow")

    def test_erasing_a_channel_is_unchanged(self):
        stored = self._stored(3, 29_610_000, 5, 1, "THREE")
        pipe = FakeIC7410({b"\x00\x03": stored})
        radio = self.radio_class(pipe)
        mem = self.chirp_common.Memory()
        mem.number = 3
        mem.empty = True
        radio.set_memory(mem)
        self.assertEqual(pipe.writes[-1], b"\x00\x03\xff")


if __name__ == "__main__":
    unittest.main()
