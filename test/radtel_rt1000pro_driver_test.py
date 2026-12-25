"""Offline checks for the Radtel RT-1000 Pro driver against its CPS protocol.

The fake radio answers as Radtel's RT-1000 Pro CPS (V1.06/V1.09) expects
(ProcessUartData, TaskProcessPCUart): connect -> 06, 52 hi lo sum -> 52 hi
lo + 1024 + sum, write frames -> 06, end -> nothing. Source-derived only;
no physical radio.
"""

from collections import deque
import importlib.util
from pathlib import Path
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
CONNECT = b"\x34\x52\x05\x10\x9B"
END = b"\x34\x52\x05\xEE\x79"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_rt1000pro", ROOT / "scripts/chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def sum8(data):
    return sum(data) & 0xFF


def channel(rx_hz, tx_hz=None, byte0=0x40, byte2=0x4E, byte3=0x01,
            byte4=0x00, rxtone=0, txtone=0, name=b""):
    tx_hz = rx_hz if tx_hz is None else tx_hz
    rec = bytes([byte0, 0x10, byte2, byte3, byte4])
    rec += (rx_hz // 10).to_bytes(4, "little")
    rec += (tx_hz // 10).to_bytes(4, "little")
    rec += rxtone.to_bytes(2, "little") + txtone.to_bytes(2, "little")
    rec += bytes(5) + b"\x01\x00\x00\x00" + bytes(6)
    rec += name + b"\xFF" * (16 - len(name))
    assert len(rec) == 48
    return rec


class FakeRT1000Pro:
    def __init__(self):
        self.timeout = 0.05
        self.port = "/dev/cu.fake"
        self.mem = bytearray(b"\xFF" * 0x100000)
        self.log = []           # ("connect"|"end"|"read"|"write", ...)
        self.corrupt_once = set()
        self.silent = set()
        self._rx = deque()
        self._buf = b""

    def write(self, data):
        self._buf += bytes(data)
        while self._buf:
            if self._buf.startswith(CONNECT):
                self.log.append(("connect",))
                self._rx.append(0x06)
                self._buf = self._buf[5:]
            elif self._buf.startswith(END):
                self.log.append(("end",))
                self._buf = self._buf[5:]
            elif self._buf[0] == 0x52 and len(self._buf) >= 4:
                frame, self._buf = self._buf[:4], self._buf[4:]
                assert frame[3] == sum8(frame[:3])
                block = frame[1] << 8 | frame[2]
                self.log.append(("read", block))
                if block in self.silent:
                    continue
                reply = bytes([0x52, frame[1], frame[2]])
                reply += bytes(self.mem[block * 0x400:(block + 1) * 0x400])
                reply += bytes([sum8(reply)])
                if block in self.corrupt_once:
                    self.corrupt_once.discard(block)
                    reply = reply[:-1] + bytes([reply[-1] ^ 0xFF])
                self._rx.extend(reply)
            elif 0x90 <= self._buf[0] <= 0x9A and len(self._buf) >= 1028:
                frame, self._buf = self._buf[:1028], self._buf[1028:]
                assert frame[-1] == sum8(frame[:-1])
                self.log.append(("write", frame[0],
                                 frame[1] << 8 | frame[2], frame[3:-1]))
                self._rx.append(0x06)
            else:
                break
        return len(data)

    def read(self, size=1):
        out = bytearray()
        while self._rx and len(out) < size:
            out.append(self._rx.popleft())
        return bytes(out)

    def reset_input_buffer(self):
        self._rx.clear()


class RadtelRT1000ProTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.cls = cls.directory.get_radio("Radtel_RT-1000_Pro")
        cls.module = sys.modules[cls.cls.__module__]
        cls.module.TIMEOUT = 0.05

    def _fake(self):
        fake = FakeRT1000Pro()
        base = 0x4000
        recs = [
            channel(146520000, name=b"CALL"),
            channel(145230000, 144630000, rxtone=0x1000 | 1000,
                    txtone=0x1000 | 1000, name=b"RPT"),
            channel(446000000, txtone=0x2000 | 0o23,
                    rxtone=0x3000 | 0o754, byte4=0x40, byte3=0x81),
            channel(127500000, byte4=0x10, byte2=0x0E),       # AM, Low
            channel(28400000, byte4=0x20),                     # SSB
            channel(462562500, 467562500, byte0=0x50),         # Only RX
        ]
        for i, rec in enumerate(recs):
            fake.mem[base + i * 48:base + (i + 1) * 48] = rec
        zone = bytearray(b"\xFF" * 520)
        zone[0:6] = bytes(6)
        zone[6:10] = b"HAMS"
        zone[20:26] = b"\x00\x00\x01\x00\x05\x00"
        fake.mem[0x1E000:0x1E000 + 520] = zone
        fake.mem[0x2000:0x2000 + 12] = b"PASSWORD1234"
        fake.mem[0x2000 + 960:0x2000 + 1024] = bytes(range(64))
        return fake

    def _read(self, fake):
        radio = self.cls(fake)
        radio.status_fn = lambda s: None
        radio.sync_in()
        return radio

    def test_read_follows_the_cps_block_list(self):
        fake = self._fake()
        self._read(fake)
        reads = [entry[1] for entry in fake.log if entry[0] == "read"]
        expected = ([8] + list(range(16, 64)) + [112] + list(range(120, 248))
                    + list(range(960, 965)) + list(range(1016, 1020)))
        self.assertEqual(reads, expected)
        self.assertEqual(len(reads), 187)
        self.assertEqual(fake.log[0], ("connect",))
        self.assertEqual(fake.log[-1], ("end",))
        self.assertFalse([e for e in fake.log if e[0] == "write"])

    def test_bad_checksum_is_read_again(self):
        fake = self._fake()
        fake.corrupt_once.add(20)
        radio = self._read(fake)
        reads = [entry[1] for entry in fake.log if entry[0] == "read"]
        self.assertEqual(reads.count(20), 2)
        self.assertEqual(radio.get_memory(1).name, "CALL")

    def test_silent_radio_stops_with_end(self):
        fake = self._fake()
        fake.silent.add(16)
        radio = self.cls(fake)
        radio.status_fn = lambda s: None
        with self.assertRaises(self.module.errors.RadioError):
            radio.sync_in()
        self.assertEqual(fake.log[-1], ("end",))

    def test_channels_decode(self):
        radio = self._read(self._fake())
        m = radio.get_memory(1)
        self.assertEqual((m.freq, m.duplex, m.mode, m.name, str(m.power)),
                         (146520000, "", "FM", "CALL", "High"))
        m = radio.get_memory(2)
        self.assertEqual((m.duplex, m.offset, m.tmode, m.ctone),
                         ("-", 600000, "TSQL", 100.0))
        m = radio.get_memory(3)
        self.assertEqual((m.mode, m.skip, m.tmode, m.cross_mode),
                         ("NFM", "S", "Cross", "DTCS->DTCS"))
        self.assertEqual((m.dtcs, m.rx_dtcs, m.dtcs_polarity),
                         (23, 754, "NR"))
        m = radio.get_memory(4)
        self.assertEqual((m.mode, str(m.power)), ("AM", "Low"))
        self.assertEqual(radio.get_memory(5).mode, "USB")
        m = radio.get_memory(6)
        self.assertEqual((m.duplex, str(m.extra["rxtx"].value)),
                         ("off", "Only RX"))
        self.assertTrue(radio.get_memory(7).empty)
        self.assertEqual(str(radio.get_memory(1).extra["tot"].value),
                         "180 s")
        self.assertEqual(str(radio.get_memory(1).extra["tail"].value),
                         "55 Hz")

    def test_zones_are_banks(self):
        radio = self._read(self._fake())
        model = radio.get_bank_model()
        zones = model.get_mappings()
        self.assertEqual(len(zones), 250)
        self.assertEqual(zones[0].get_name(), "HAMS")
        self.assertEqual(zones[1].get_name(), "Zone2")
        self.assertEqual(model.zone_members(0), [1, 2, 6])
        names = [z.get_name() for z in
                 model.get_memory_mappings(radio.get_memory(6))]
        self.assertEqual(names, ["HAMS"])

    def test_read_only(self):
        radio = self._read(self._fake())
        self.assertTrue(self.cls.NEWCHIRP_WRITE_DISABLED)
        self.assertTrue(issubclass(
            self.cls, self.module.chirp_common.ExperimentalRadio))
        self.assertTrue(self.cls.get_prompts().experimental)
        with self.assertRaises(self.module.errors.RadioError):
            radio.set_memory(radio.get_memory(1))
        with self.assertRaises(self.module.errors.RadioError):
            radio.sync_out()

    def test_upload_sequence_follows_the_cps(self):
        """do_upload (not reachable while writes are off) matches state 3:
        read block 0, read block 8, then 186 frames in CPS order."""
        fake = self._fake()
        radio = self._read(fake)
        image = bytearray(radio.get_mmap().get_packed())
        image[0x2000:0x2000 + 12] = b"OTHERRADIO!!"
        image[0x2000 + 960:0x2000 + 1024] = b"\xEE" * 64
        image[0x2000 + 12:0x2000 + 16] = b"\x00\x00\x00\x00"
        radio._mmap = self.module.memmap.MemoryMapBytes(bytes(image))
        fake.log.clear()
        self.module.do_upload(radio)
        self.assertEqual(fake.log[0], ("connect",))
        self.assertEqual(fake.log[1], ("read", 0))
        self.assertEqual(fake.log[2], ("read", 8))
        self.assertEqual(fake.log[-1], ("end",))
        writes = [e for e in fake.log if e[0] == "write"]
        self.assertEqual(len(writes), 186)
        ops = [(op, idx) for _w, op, idx, _p in writes]
        expected = ([(0x90, 0)] + [(0x91, i) for i in range(48)]
                    + [(0x92, 0)] + [(0x93, i) for i in range(128)]
                    + [(0x98, i) for i in range(4)]
                    + [(0x99, i) for i in range(4)])
        self.assertEqual(ops, expected)
        cfg = writes[0][3]
        self.assertEqual(cfg[0:12], b"PASSWORD1234")      # radio's own
        self.assertEqual(cfg[960:1024], bytes(range(64)))  # radio's own
        self.assertEqual(cfg[12:16], b"\xCD\xAB\xFF\xFF")
        self.assertEqual(writes[1][3][0:48], fake.mem[0x4000:0x4030])

    def test_channel_encoding_round_trips(self):
        radio = self._read(self._fake())
        for number in range(1, 7):
            mem = radio.get_memory(number)
            raw = bytes(radio._raw_channel(number))
            self.assertEqual(self.module.encode_channel(mem, raw), raw,
                             "channel %i" % number)

    def test_new_channel_uses_cps_defaults(self):
        radio = self._read(self._fake())
        mem = radio.get_memory(100)
        mem.empty = False
        mem.freq = 145500000
        mem.name = "NEW"
        rec = self.module.encode_channel(mem, b"\xFF" * 48)
        self.assertEqual(rec[0], 0x40)
        self.assertEqual(rec[1] >> 4, 1)            # colour code 1
        self.assertEqual(rec[2] & 0x3F, 14)         # TOT 180 s
        self.assertEqual(rec[3] & 0x07, 1)          # 55 Hz tail tone
        self.assertEqual(rec[22:26], b"\x01\x00\x00\x00")
        self.assertEqual(int.from_bytes(rec[9:13], "little"), 14550000)


if __name__ == "__main__":
    unittest.main()
