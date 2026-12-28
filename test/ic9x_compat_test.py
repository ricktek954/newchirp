"""IC-91/92AD memories must decode, and a write must send the user's channel.

IC-92AD report (mailbox UID 1872, macOS 1.0.113): the radio answered the
first memory request, then the read stopped with "Unknown attribute mode in
<class 'chirp.bitwise.arrayDataElement'>".
"""

import importlib.util
from pathlib import Path
import sys
import unittest
from unittest import mock

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"

# CHIRP's own example of a valid record: channel 3, 146.010 MHz FM.
FM_RECORD = bytes.fromhex(
    "01000300000146010000600000088508850023228006000000002020202020202020"
)


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_ic9x", ROOT / "scripts/chirp_bridge.py"
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class FakeIC92:
    """Both bands of an IC-92AD: wake-up, memory read, write and erase."""

    def __init__(self):
        self.memories = {1: {}, 2: {}}
        self.writes = []
        self.out = bytearray()
        self.baudrate = 4800
        self.timeout = 1

    def write(self, raw):
        raw = bytes(raw)
        body = raw[raw.rindex(b"\xfe") + 1:-1]
        if body[2:3] == b"\x19":
            self.out += b"\xfe\xfe\x80\x01\x19\xfd"
            return len(raw)
        band, payload = body[0], body[4:]
        assert body[1:4] == b"\x80\x1a\x00", body.hex()
        head = b"\xfe\xfe\x80" + bytes([band])
        slot = payload[:3]
        if len(payload) == 3:
            record = self.memories[band].get(slot, slot + b"\xff")
            self.out += head + b"\x1a\x00" + record + b"\xfd"
            return len(raw)
        self.writes.append((band, payload))
        if payload[3:] == b"\xff":
            self.memories[band].pop(slot, None)
        else:
            assert len(payload) == (34 if band == 1 else 60)
            self.memories[band][slot] = payload
        self.out += head + b"\xfb\xfd"
        return len(raw)

    def read(self, count=1):
        data = bytes(self.out[:count])
        del self.out[:count]
        return data

    def flush(self):
        pass

    def reset_input_buffer(self):
        self.out.clear()

    def close(self):
        pass


class IC9xCompatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(chirp_source()), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        from chirp import chirp_common
        cls.chirp_common = chirp_common

    def setUp(self):
        patcher = mock.patch("chirp.drivers.ic9x.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.pipe = FakeIC92()
        self.pipe.memories[1][FM_RECORD[:3]] = FM_RECORD
        parent = self.directory.get_radio("Icom_IC-91_92AD")(self.pipe)
        self.bands = parent.get_sub_devices()

    def test_reads_the_reported_record_size(self):
        mem = self.bands[0].get_memory(3)
        self.assertEqual(
            (mem.freq, mem.mode, mem.rtone, mem.dtcs, mem.empty),
            (146_010_000, "FM", 88.5, 23, False))
        self.assertTrue(self.bands[0].get_memory(4).empty)

    def test_unused_last_channel_is_empty(self):
        self.assertTrue(self.bands[0].get_memory(849).empty)
        self.assertTrue(self.bands[1].get_memory(399).empty)

    def test_whole_band_read_through_the_app(self):
        adapter = self.bridge.headless_live_adapter(self.bands[0])
        adapter.status_fn = None
        adapter.sync_in()
        used = [m.number for m in adapter.memories if not m.empty]
        self.assertEqual(used, [3])

    def test_write_sends_the_users_channel(self):
        for band, mode in ((0, "FM"), (1, "NFM")):
            mem = self.chirp_common.Memory()
            mem.number = 125
            mem.freq = 446_025_000
            mem.duplex = "-"
            mem.offset = 5_000_000
            mem.tmode = "TSQL"
            mem.ctone = 100.0
            mem.mode = mode
            mem.name = "REPEATER"
            mem.skip = "S"
            self.bands[band].set_memory(mem)
            _, payload = self.pipe.writes[-1]
            self.assertEqual(payload[:8], bytes.fromhex("0101250050024604"))
            back = self.bands[band].get_memory(125)
            for field in ("freq", "duplex", "offset", "tmode", "ctone",
                          "mode", "name", "skip"):
                self.assertEqual(getattr(back, field), getattr(mem, field))

    def test_dv_channel_keeps_its_call_signs(self):
        mem = self.chirp_common.DVMemory()
        mem.number = 7
        mem.freq = 145_670_000
        mem.mode = "DV"
        mem.name = "DSTAR"
        mem.dv_urcall = "CQCQCQ"
        mem.dv_rpt1call = "W1AW  C"
        mem.dv_rpt2call = "W1AW  G"
        self.bands[1].set_memory(mem)
        back = self.bands[1].get_memory(7)
        self.assertEqual(
            (back.mode, back.dv_urcall, back.dv_rpt1call, back.dv_rpt2call),
            ("DV", "CQCQCQ", "W1AW  C", "W1AW  G"))

    def test_edit_keeps_the_bank(self):
        record = bytearray(FM_RECORD)
        record[24:26] = b"C\x07"
        self.pipe.memories[1][FM_RECORD[:3]] = bytes(record)
        mem = self.bands[0].get_memory(3).dupe()
        plain = self.chirp_common.Memory()
        plain.number, plain.freq, plain.name = 3, mem.freq, "NEW"
        self.bands[0].set_memory(plain)
        self.assertEqual(self.pipe.writes[-1][1][24:26], b"C\x07")

    def test_whole_band_write_through_the_app(self):
        adapter = self.bridge.headless_live_adapter(self.bands[0])
        adapter.status_fn = None
        adapter.sync_in()
        mem = adapter.get_memory(3).dupe()
        mem.name = "EDITED"
        adapter.set_memory(mem)
        adapter.sync_out()
        self.assertEqual(
            self.pipe.memories[1][FM_RECORD[:3]][26:34], b"EDITED  ")
        self.assertEqual(len(self.pipe.memories[1]), 1)


if __name__ == "__main__":
    unittest.main()
