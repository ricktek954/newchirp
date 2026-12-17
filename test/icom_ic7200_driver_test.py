"""Offline tests for the corrected Icom IC-7200 memory frame."""

import sys
from pathlib import Path
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_icom_ic7200",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _bcd_number(number):
    return bytes.fromhex("%04d" % number)


def _record(number, freq, mode=0, split=0):
    block = bytes.fromhex("%010d" % freq)[::-1] + bytes([mode, 1, 0])
    return _bcd_number(number) + bytes([split]) + block + block


class FakeIC7200:
    """IC-7200 behind its own USB port (which echoes), per the manual's
    19-byte 1A 00 record: number, split, RX block, TX block."""

    def __init__(self, memories):
        self.memories = dict(memories)
        self.writes = []
        self.out = bytearray()
        self.timeout = 1
        self.baudrate = 19200

    def reset_input_buffer(self):
        self.out.clear()

    def write(self, raw):
        raw = bytes(raw)
        self.out += raw
        if raw[4:6] == b"\x1a\x00":
            body = raw[6:-1]
            key = body[:2]
            reply = b"\xfe\xfe\xe0\x76"
            if len(body) == 2:
                self.out += (reply + b"\x1a\x00"
                             + self.memories.get(key, key + b"\xff")
                             + b"\xfd")
            elif len(body) == 3 and body[2] == 0xFF:
                self.memories.pop(key, None)
                self.out += reply + b"\xfb\xfd"
            else:
                self.writes.append(body)
                self.memories[key] = body
                self.out += reply + b"\xfb\xfd"
        return len(raw)

    def read(self, count):
        data = bytes(self.out[:count])
        del self.out[:count]
        return data


class Icom7200MemoryFrameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.bridge.LIVE_VERIFY_RETRY_DELAY = 0
        cls.directory = cls.bridge.load_chirp(
            str(chirp_source()),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_class = cls.directory.get_radio("Icom_IC-7200")

    def test_override_replaces_the_broken_upstream_memory_grammar(self):
        self.assertEqual(
            self.radio_class.__name__,
            "NewChirpIcom7200Radio",
        )

        radio = self.radio_class(None)
        frame = radio._classes["mem"]()
        data = bytearray(11)
        data[2] = 1 << 4
        frame._data = bytes(data)

        parsed = frame.get_obj()

        self.assertEqual(parsed.split, 1)
        self.assertEqual(parsed.size() // 8, 11)

    def _write(self, memories):
        from chirp import chirp_common

        pipe = FakeIC7200({
            _bcd_number(1): _record(1, 3_845_000),
            # P2 scan edge, CHIRP's template memory.
            _bcd_number(201): _record(201, 29_999_990, mode=1),
        })
        live = self.radio_class(pipe)
        for number, freq, name in memories:
            mem = chirp_common.Memory()
            mem.number = number
            mem.freq = freq
            mem.mode = "AM"
            mem.name = name
            live.set_memory(mem)
            expected = mem.dupe()
            self.bridge.verify_live_write(live, [expected], [])
        return pipe

    def test_named_channels_on_a_radio_without_names_verify(self):
        # 2026-12-13 report (mailbox UIDs 1463, 1472): channels 196-199
        # were stored but reported as "did not retain"; the IC-7200 has no
        # names and reads them back blank.
        pipe = self._write([(196, 5_000_000, "WWV5"),
                            (197, 10_000_000, "WWV10")])
        self.assertEqual(len(pipe.writes), 2)

    def test_transmit_block_matches_receive_block_when_split_is_off(self):
        pipe = self._write([(196, 5_000_000, "")])
        body = pipe.writes[0]
        self.assertEqual(len(body), 19)
        self.assertEqual(body[2], 0)
        self.assertEqual(body[11:19], body[3:11])
        self.assertEqual(body[3:8], bytes.fromhex("0000000500"))


if __name__ == "__main__":
    unittest.main()
