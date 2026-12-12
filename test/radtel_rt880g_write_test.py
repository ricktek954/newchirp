"""Offline tests for NewChirp's Radtel RT-880G write ACK timing."""

import importlib.util
from pathlib import Path
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
FIXTURE = SOURCE / "tests/images/Radtel_RT-880G.img"

ZONE_REGION = 0x92


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_rt880g",
        ROOT / "scripts/chirp_bridge.py",
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class FakeRT880GSerial:
    """Answers like the radio; the first zone block's ACK can be late."""

    def __init__(self, zone_silent_reads=0, zone_never_acks=False):
        self.timeout = 0.25
        self.writes = []
        self.pending = bytearray()
        self.zone_silent_reads = zone_silent_reads
        self.zone_never_acks = zone_never_acks
        self.silent_reads = 0

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        if data[:1] == b"4":            # enter / exit magic
            self.pending += b"\x06"
        elif data[:1] == b"R":          # read the first block
            body = bytes(1024)
            frame = data[:3] + body
            self.pending += frame + bytes([sum(frame) & 0xFF])
        elif data[:1] == bytes((ZONE_REGION,)) and data[1:3] == b"\0\0":
            if self.zone_never_acks:
                self.silent_reads = 10 ** 9
            else:
                self.silent_reads = self.zone_silent_reads
                self.pending += b"\x06"
        else:
            self.pending += b"\x06"
        return len(data)

    def read(self, size):
        if self.silent_reads:
            self.silent_reads -= 1
            return b""
        data = bytes(self.pending[:size])
        del self.pending[:size]
        return data

    def flush(self):
        pass

    def reset_input_buffer(self):
        self.pending.clear()


class RT880GWriteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = directory.get_radio("Radtel_RT-880G")
        cls.driver = sys.modules[cls.radio_class.__module__]
        cls.stock = sys.modules["chirp.drivers.radtel_rt880g"]

    def setUp(self):
        self._sleep = self.driver.time.monotonic
        self.clock = [0.0]

        def fake_monotonic():
            self.clock[0] += 0.25       # each empty read costs the timeout
            return self.clock[0]

        self.driver.time.monotonic = fake_monotonic

    def tearDown(self):
        self.driver.time.monotonic = self._sleep

    def _radio(self, pipe):
        radio = self.radio_class(None)
        radio.load_mmap(str(FIXTURE))
        radio.pipe = pipe
        radio.status_fn = lambda _status: None
        return radio

    def test_newchirp_driver_owns_the_rt880g_entry(self):
        self.assertEqual(
            self.radio_class.__module__,
            "newchirp.drivers.newchirp_radtel_rt880g")

    def test_waits_for_a_late_zone_ack_and_sends_stock_frames(self):
        # Mailbox UID 1424: no ACK within stock CHIRP's one second for the
        # first zone block. Here the ACK comes after ~3 seconds.
        pipe = FakeRT880GSerial(zone_silent_reads=12)
        radio = self._radio(pipe)
        radio.sync_out()

        blocks = [w for w in pipe.writes if len(w) == 1028]
        self.assertEqual(len(blocks), 4 + 48 + 128 + 4)

        # Same bytes as stock CHIRP's _write_block for every block.
        data = radio.get_mmap()
        expected = []
        for item in self.stock.MemoryRegions:
            _start, length, region = self.stock.MEMORY_REGIONS_RANGES[item]
            region_bytes = self.stock.get_bytes_for_region(data, item, 0x400)
            for block in range(length):
                body = bytes(region_bytes[block * 0x400:(block + 1) * 0x400])
                frame = bytes((region, block >> 8, block & 0xFF)) + body
                expected.append(frame + bytes([sum(frame) & 0xFF]))
        self.assertEqual(blocks, expected)

    def test_a_missing_zone_ack_names_the_region_and_is_not_resent(self):
        pipe = FakeRT880GSerial(zone_never_acks=True)
        radio = self._radio(pipe)
        with self.assertRaisesRegex(Exception, "zones block 1"):
            radio.sync_out()
        zone_frames = [w for w in pipe.writes
                       if len(w) == 1028 and w[0] == ZONE_REGION]
        self.assertEqual(len(zone_frames), 1)


if __name__ == "__main__":
    unittest.main()
