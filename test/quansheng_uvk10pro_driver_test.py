"""Offline tests for the read-only Quansheng UV-K10 Pro driver.

The fake radio answers as Quansheng's CPS "UV-K10 Pro 0.57" expects
(docs/QUANSHENG_UVK10PRO_PROTOCOL.md): XOR-masked AB CD ... DC BA frames,
connect 700 -> 701, read 707 -> 708 with up to 128 data bytes.
"""

import importlib.util
from pathlib import Path
import struct
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
FLAG_ADDR = 0x11000


def _record(freq, diff=0, direction=0, name=b"", rx=(0, 0), tx=(0, 0),
            bandwidth=0, power=1, demod=0, scanlist=0, squelch=4):
    record = bytearray(64)
    struct.pack_into("<II", record, 0, freq // 10, diff // 10)
    record[8:24] = bytes([0, 2, rx[0], tx[0], direction, bandwidth, 0, 0,
                          power, 0, 0, 0, 0, demod, scanlist, squelch])
    record[24:24 + len(name)] = name
    struct.pack_into("<II", record, 40, rx[1], tx[1])
    return bytes(record)


def _image():
    image = bytearray(b"\xFF" * 0x11400)

    def put(number, band, record):
        image[(number - 1) * 64:number * 64] = record
        image[FLAG_ADDR + number - 1] = band

    # The owner's CSV rows 1 and 4: CTCSS 63.0 on TX only, high power
    put(1, 2, _record(144_390_000, tx=(1, 630)))
    put(4, 2, _record(145_250_000, 600_000, 2, tx=(1, 630)))
    # 446.056 named, narrow, low power, TSQL 100.0, not in a scan list
    put(10, 5, _record(446_056_250, name=b"PMR1", rx=(1, 1000),
                       tx=(1, 1000), bandwidth=1, power=0, scanlist=0xFF))
    # DCS 023 normal TX, 023 inverted RX (stored as the octal digits' value)
    put(11, 5, _record(433_500_000, rx=(3, 0o23), tx=(2, 0o23)))
    # AM airband, ultra high power
    put(12, 1, _record(118_100_000, demod=1, power=2))
    # A stale record whose flag says empty is ignored
    image[12 * 64:13 * 64] = _record(145_000_000, name=b"GHOST")
    return bytes(image)


class FakeK10:
    def __init__(self, image=None, params=0, password=0, silent=False):
        from newchirp_quansheng_uvk10pro_mod import make_frame, parse_frame
        self.make_frame, self.parse_frame = make_frame, parse_frame
        self.image = image or _image()
        self.params, self.password, self.silent = params, password, silent
        self.rx = bytearray()
        self.requests = []
        self.timeout = 0.05
        self.baudrate = 38400

    def write(self, data):
        body = self.parse_frame(bytes(data))
        msg = struct.unpack_from("<H", body)[0]
        self.requests.append(body)
        if self.silent:
            return len(data)
        if msg == 700:
            self.magic = struct.unpack_from("<I", body, 4)[0]
            reply = struct.pack("<HH", 701, 48) + b"K10P-0.57".ljust(16, b"\0")
            reply += bytes([self.password, 0, self.params, 0]) + bytes(32)
            self.rx.extend(self.make_frame(reply))
        elif msg == 707:
            address, length = struct.unpack_from("<IH", body, 4)
            assert struct.unpack_from("<I", body, 12)[0] == self.magic
            assert length <= 128
            reply = struct.pack("<HHIH2s", 708, 8 + length, address, length,
                                b"\0\0") + self.image[address:address + length]
            self.rx.extend(self.make_frame(reply))
        return len(data)

    def read(self, size):
        chunk, self.rx = bytes(self.rx[:size]), self.rx[size:]
        return chunk


class UVK10ProTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_chirp_bridge_k10pro", ROOT / "scripts/chirp_bridge.py")
        bridge = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = bridge
        spec.loader.exec_module(bridge)
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio("Quansheng_UV-K10_Pro")
        sys.modules["newchirp_quansheng_uvk10pro_mod"] = sys.modules[
            cls.radio_class.__module__]

    def _read(self, serial):
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None
        radio.sync_in()
        return radio

    def test_frame_matches_cps_encoding(self):
        mod = sys.modules[self.radio_class.__module__]
        # CRC-16/X-25 check value
        self.assertEqual(mod.crc16_x25(b"123456789"), 0x906E)
        frame = mod.make_frame(b"\xc3\x02\x00\x00")
        self.assertEqual(frame[:4], b"\xab\xcd\x04\x00")
        self.assertEqual(frame[4], 0xC3 ^ 0x16)
        self.assertEqual(frame[-2:], b"\xdc\xba")
        self.assertEqual(mod.parse_frame(frame), b"\xc3\x02\x00\x00")

    def test_reads_only_used_channels_and_decodes(self):
        serial = FakeK10()
        radio = self._read(serial)
        reads = [struct.unpack_from("<IH", body, 4)
                 for body in serial.requests if body[:2] == b"\xc3\x02"]
        self.assertEqual(reads[:8], [(FLAG_ADDR + n, min(128, 999 - n))
                                     for n in range(0, 999, 128)])
        self.assertEqual(reads[8:], [(0, 64), (3 * 64, 64), (9 * 64, 64),
                                     (10 * 64, 64), (11 * 64, 64)])
        self.assertEqual(radio.metadata["uvk10pro_firmware"], "K10P-0.57")

        first = radio.get_memory(1)
        self.assertEqual((first.freq, first.duplex, first.tmode, first.rtone,
                          first.mode, str(first.power), first.name),
                         (144_390_000, "", "Tone", 63.0, "FM", "High", ""))
        fourth = radio.get_memory(4)
        self.assertEqual((fourth.duplex, fourth.offset), ("-", 600_000))
        tenth = radio.get_memory(10)
        self.assertEqual((tenth.freq, tenth.name, tenth.tmode, tenth.ctone,
                          tenth.mode, str(tenth.power), tenth.skip),
                         (446_056_250, "PMR1", "TSQL", 100.0, "NFM", "Low",
                          "S"))
        dcs = radio.get_memory(11)
        self.assertEqual((dcs.tmode, dcs.dtcs, dcs.dtcs_polarity),
                         ("DTCS", 23, "NR"))
        air = radio.get_memory(12)
        self.assertEqual((air.mode, str(air.power)), ("AM", "Ultra High"))
        self.assertTrue(radio.get_memory(13).empty)
        self.assertTrue(radio.get_memory(999).empty)

    def test_refuses_password_unknown_layout_and_silence(self):
        with self.assertRaisesRegex(Exception, "password"):
            self._read(FakeK10(password=1))
        with self.assertRaisesRegex(Exception, "parameter version 3"):
            self._read(FakeK10(params=3))
        with self.assertRaisesRegex(Exception, "did not answer"):
            self._read(FakeK10(silent=True))

    def test_read_only(self):
        self.assertTrue(self.radio_class.NEWCHIRP_WRITE_DISABLED)
        radio = self._read(FakeK10())
        features = radio.get_features()
        self.assertEqual(features.memory_bounds, (1, 999))
        with self.assertRaisesRegex(Exception, "read-only"):
            radio.sync_out()
        with self.assertRaisesRegex(Exception, "read-only"):
            radio.set_memory(radio.get_memory(1))
        serial = FakeK10()
        self._read(serial)
        self.assertFalse([b for b in serial.requests
                          if struct.unpack_from("<H", b)[0] not in (700, 707)])


if __name__ == "__main__":
    unittest.main()
