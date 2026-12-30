"""Offline checks for the Retevis H777D driver against its CPS protocol.

The fake radio answers as Retevis's H777D software expects (AFRW,
RW2_write, SC_Send*): magic -> 06, 02 -> 8 bytes, 06 -> 06, S/06+S
reads, X writes -> 06. Source-derived only; no physical radio.
"""

from collections import deque
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest import mock

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
MAGIC = b"\x50\xBB\xFF\x20\x12\x07\x25"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_h777d", ROOT / "scripts/chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def lbcd(hz):
    digits = "%08d" % (hz // 10)
    return bytes(int(digits[i:i + 2], 16) for i in range(0, 8, 2))[::-1]


def record(hz, rxtone=0, txtone=0, b14=0x00, b15=0x44):
    return (lbcd(hz) + lbcd(hz) + rxtone.to_bytes(2, "little")
            + txtone.to_bytes(2, "little") + bytes([0x01, 0x00, b14, b15]))


class FakeH777D:
    def __init__(self):
        self.timeout = 0.05
        self.port = "/dev/cu.fake"
        self.mem = bytearray(b"\xFF" * 0x2000)
        self.requests = []      # ("S"|"X", addr, len)
        self._rx = deque()
        self._buf = b""
        self.state = "idle"
        self.write_reply = b"\x06"

    def write(self, data):
        self._buf += bytes(data)
        self._run()
        return len(data)

    def _run(self):
        while self._buf:
            if self.state == "idle":
                if self._buf.startswith(MAGIC):
                    self._buf = self._buf[len(MAGIC):]
                    self._rx.extend(b"\x06")
                    self.state = "ident"
                    continue
                if len(self._buf) < len(MAGIC):
                    return
                self._buf = self._buf[1:]
            elif self.state == "ident":
                if self._buf[:1] == b"\x02":
                    self._buf = self._buf[1:]
                    self._rx.extend(b"\xAA\x30\x76\x04\x00\x05\x20\xDD")
                    self.state = "confirm"
                else:
                    self._buf = self._buf[1:]
            elif self.state == "confirm":
                if self._buf[:1] == b"\x06":
                    self._buf = self._buf[1:]
                    self._rx.extend(b"\x06")
                    self.state = "session"
                else:
                    self._buf = self._buf[1:]
            elif self.state == "session":
                c = self._buf[:1]
                if c == b"\x06":
                    # ACK of the previous block: the radio echoes 06.
                    self._buf = self._buf[1:]
                    self._rx.extend(b"\x06")
                elif c == b"S":
                    if len(self._buf) < 4:
                        return
                    a = self._buf[1] << 8 | self._buf[2]
                    n = self._buf[3]
                    self._buf = self._buf[4:]
                    self.requests.append(("S", a, n))
                    self._rx.extend(b"X" + bytes([a >> 8, a & 0xFF, n])
                                    + bytes(self.mem[a:a + n]))
                elif c == b"X":
                    if len(self._buf) < 4:
                        return
                    n = self._buf[3]
                    if len(self._buf) < 4 + n:
                        return
                    a = self._buf[1] << 8 | self._buf[2]
                    self.mem[a:a + n] = self._buf[4:4 + n]
                    self._buf = self._buf[4 + n:]
                    self.requests.append(("X", a, n))
                    self._rx.extend(self.write_reply)
                else:
                    self._buf = self._buf[1:]

    def read(self, size=1):
        out = bytearray()
        while self._rx and len(out) < size:
            out.append(self._rx.popleft())
        return bytes(out)

    def reset_input_buffer(self):
        self._rx.clear()

    def end_session(self):
        self.state = "idle"


class RetevisH777DTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.cls = cls.directory.get_radio("Retevis_H777D")
        cls.pmr = cls.directory.get_radio("Retevis_H777D_PMR")
        cls.module = sys.modules[cls.cls.__module__]

    def _fake(self):
        fake = FakeH777D()
        fake.mem[0:16] = record(462562500, 885, 885, 0x00, 0x44)   # FRS 1
        fake.mem[16:32] = record(462587500, 1, 106, 0x05, 0x4B)    # DCS
        fake.mem[0x1000:0x1010] = b"FRS 1" + b"\xFF" * 7 + b"\x00" * 4
        fake.mem[0x0E20:0x0E30] = bytes(range(16))                 # settings
        return fake

    def _read(self, fake, cls=None):
        radio = (cls or self.cls)(fake)
        radio.status_fn = lambda s: None
        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()
        fake.end_session()
        return radio

    def test_read_walks_the_cps_blocks(self):
        fake = self._fake()
        self._read(fake)
        reads = [a for kind, a, n in fake.requests if kind == "S"]
        expected = (list(range(0x0000, 0x0100, 0x40))
                    + list(range(0x0800, 0x1100, 0x40)))
        self.assertEqual(reads, expected)
        self.assertTrue(all(n == 0x40 for _k, _a, n in fake.requests))
        self.assertFalse([r for r in fake.requests if r[0] == "X"])

    def test_channels_decode(self):
        radio = self._read(self._fake())
        m = radio.get_memory(1)
        self.assertEqual(m.freq, 462562500)
        self.assertEqual(m.tmode, "TSQL")
        self.assertEqual(m.ctone, 88.5)
        self.assertEqual(m.mode, "FM")
        self.assertEqual(str(m.power), "High")
        self.assertEqual(m.name, "FRS 1")
        self.assertEqual(m.skip, "")
        m2 = radio.get_memory(2)
        self.assertEqual(m2.tmode, "DTCS")
        self.assertEqual(m2.dtcs, 23)
        # rx 1 = D023N, tx 106 = D023R
        self.assertEqual(m2.dtcs_polarity, "RN")
        self.assertEqual(str(m2.power), "Low")
        extra = {s.get_name(): s.value for s in m2.extra}
        self.assertEqual(str(extra["pttid"]), "Both")   # 0x4B bits 0-1
        self.assertEqual(m2.skip, "S")                     # 0x4B bit 2 clear
        self.assertTrue(bool(extra["bcl"]))
        self.assertTrue(bool(extra["scramble"]))
        self.assertTrue(radio.get_memory(3).empty)

    def test_dcs_polarity_follows_the_cps_index(self):
        dec = self.module._decode_tone
        self.assertEqual(dec(1), ("DTCS", 23, "N"))
        self.assertEqual(dec(105), ("DTCS", 754, "N"))
        self.assertEqual(dec(106), ("DTCS", 23, "R"))
        self.assertEqual(dec(885), ("Tone", 88.5, None))
        self.assertEqual(dec(0), ("", None, None))
        self.assertEqual(self.module._encode_tone("DTCS", 754, "R"), 210)
        self.assertEqual(self.module._encode_tone("", None, None), 0)

    def test_upload_follows_the_cps_write_list(self):
        fake = self._fake()
        radio = self._read(fake)
        fake.requests.clear()
        with mock.patch("time.sleep", return_value=None):
            radio.sync_out()
        writes = [(a, n) for kind, a, n in fake.requests if kind == "X"]
        addrs = [a for a, _n in writes]
        channel_rows = [r * 16 for r in range(16)]
        settings = [r * 16 for r in ([128] + list(range(160, 208))
                                     + list(range(224, 233))
                                     + list(range(240, 247)))]
        names = [0x1000 + r * 16 for r in range(16)]
        self.assertEqual(addrs, channel_rows + settings + names
                         + [0x1100, 0x1800])
        lengths = dict(writes)
        self.assertEqual(lengths[0x0000], 16)
        self.assertEqual(lengths[0x0020], 1)        # empty channel 3
        self.assertEqual(lengths[0x1000], 16)       # named
        self.assertEqual(lengths[0x1020], 16)       # names: full rows
        self.assertEqual(lengths[0x1100], 1)
        self.assertEqual(lengths[0x1800], 1)
        self.assertFalse([r for r in fake.requests if r[0] == "S"])
        self.assertEqual(bytes(fake.mem[0x0E20:0x0E30]), bytes(range(16)))

    def test_edit_round_trip(self):
        fake = self._fake()
        radio = self._read(fake)
        m = radio.get_memory(3)
        m.empty = False
        m.freq = 462612500
        m.tmode = "Tone"
        m.rtone = 100.0
        m.name = "PARK"
        m.power = self.module.POWER_LEVELS[1]
        radio.set_memory(m)
        m1 = radio.get_memory(1)
        m1.name = ""
        radio.set_memory(m1)
        with mock.patch("time.sleep", return_value=None):
            radio.sync_out()
        fake.end_session()
        back = self._read(fake)
        m = back.get_memory(3)
        self.assertEqual((m.freq, m.tmode, m.rtone, m.name), (
            462612500, "Tone", 100.0, "PARK"))
        self.assertEqual(str(m.power), "Low")
        self.assertEqual(m.mode, "FM")
        self.assertEqual(back.get_memory(1).name, "")
        self.assertEqual(bytes(fake.mem[0x1000:0x100C]), b"\xFF" * 12)
        self.assertEqual(bytes(fake.mem[0x20:0x24]), lbcd(462612500))
        self.assertEqual(bytes(fake.mem[0x24:0x28]), lbcd(462612500))

    def test_pmr446_6_25_khz_channel_validates(self):
        # Mailbox UID 1721: enabling TSQL on PMR446 channel 7 was refused
        # with "Unable to find a supported tuning step for 446.006250".
        fake = self._fake()
        radio = self._read(fake, self.pmr)
        m = radio.get_memory(3)
        m.empty = False
        m.freq = 446006250
        m.tmode = "TSQL"
        m.ctone = 88.5
        self.assertEqual(radio.validate_memory(m), [])
        radio.set_memory(m)
        with mock.patch("time.sleep", return_value=None):
            radio.sync_out()
        fake.end_session()
        back = self._read(fake, self.pmr).get_memory(3)
        self.assertEqual((back.freq, back.tmode, back.ctone),
                         (446006250, "TSQL", 88.5))
        self.assertEqual(bytes(fake.mem[0x20:0x24]), lbcd(446006250))

    def test_delete_writes_single_ff(self):
        fake = self._fake()
        radio = self._read(fake)
        m = radio.get_memory(2)
        m.empty = True
        radio.set_memory(m)
        fake.requests.clear()
        with mock.patch("time.sleep", return_value=None):
            radio.sync_out()
        self.assertIn(("X", 0x0010, 1), fake.requests)
        self.assertEqual(fake.mem[0x10], 0xFF)

    def test_00_reply_is_a_written_row(self):
        """Retevis's SC_Send.SCsend1 takes 06 or 00; an owner's PMR radio
        answered 00 to the second row (mailbox UID 1918)."""
        for reply, accepted in ((b"\x00", True), (b"\x15", False),
                                (b"", False)):
            fake = self._fake()
            radio = self._read(fake)
            fake.requests.clear()
            fake.write_reply = reply
            with mock.patch("time.sleep", return_value=None):
                if accepted:
                    radio.sync_out()
                    self.assertEqual(fake.requests[-1], ("X", 0x1800, 1))
                else:
                    with self.assertRaisesRegex(
                            Exception, "refused|did not answer"):
                        radio.sync_out()
                    self.assertEqual(len(fake.requests), 1)

    def test_pmr_power_is_fixed(self):
        radio = self._read(self._fake(), self.pmr)
        m = radio.get_memory(1)
        self.assertIn("power", m.immutable)
        self.assertEqual(self.pmr.VARIANT, "PMR")

    def test_no_reply_to_magic(self):
        fake = FakeH777D()
        fake.write = lambda data: len(data)
        radio = self.cls(fake)
        radio.status_fn = lambda s: None
        with mock.patch("time.sleep", return_value=None):
            with self.assertRaises(Exception):
                radio.sync_in()


if __name__ == "__main__":
    unittest.main()
