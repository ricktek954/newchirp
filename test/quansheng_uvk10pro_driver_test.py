"""Offline tests for the Quansheng UV-K10 Pro driver.

The fake radio answers as Quansheng's CPS "UV-K10 Pro 0.57" expects
(docs/QUANSHENG_UVK10PRO_PROTOCOL.md): XOR-masked AB CD ... DC BA frames,
connect 700 -> 701, read 707 -> 708 with up to 128 data bytes, write
709 -> 710 with a 128-byte data field, reboot 1501. Offline only: none of
this proves the radio accepts a write.
"""

import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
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
    def __init__(self, image=None, params=0, password=0, silent=False,
                 ignore_writes=False):
        from newchirp_quansheng_uvk10pro_mod import make_frame, parse_frame
        self.make_frame, self.parse_frame = make_frame, parse_frame
        self.image = image or _image()
        self.params, self.password, self.silent = params, password, silent
        self.ignore_writes = ignore_writes
        self.image = bytearray(self.image)
        self.written = []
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
        elif msg == 709:
            msg_len, address, length, advance, _rsv, magic = \
                struct.unpack_from("<HIHBBI", body, 2)
            assert (msg_len, advance, magic) == (12, 0, self.magic)
            assert len(body) == 4 + 12 + 128 and 0 < length <= 128
            self.written.append((address, length))
            if self.ignore_writes:
                return len(data)
            self.image[address:address + length] = body[16:16 + length]
            self.rx.extend(self.make_frame(struct.pack("<HHI", 710, 4,
                                                       address)))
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

    def setUp(self):
        mod = sys.modules[self.radio_class.__module__]
        self._delays = mod.PRE_REBOOT_DELAY, mod.POST_REBOOT_DELAY
        mod.PRE_REBOOT_DELAY = mod.POST_REBOOT_DELAY = 0

    def tearDown(self):
        mod = sys.modules[self.radio_class.__module__]
        mod.PRE_REBOOT_DELAY, mod.POST_REBOOT_DELAY = self._delays

    def _write(self, radio, serial):
        radio.set_pipe(serial)
        radio.sync_out()
        return [struct.unpack_from("<H", b)[0] for b in serial.requests]

    def test_write_follows_cps_write_channel(self):
        self.assertFalse(getattr(self.radio_class, "NEWCHIRP_WRITE_DISABLED",
                                 False))
        # Graduated 2026-12-22 (UID 1660): no experimental warning.
        self.assertFalse(self.radio_class.get_prompts().experimental)
        radio = self._read(FakeK10())
        mem = radio.get_memory(10)
        mem.name = "PMR 2"
        mem.freq = 446_018_750
        radio.set_memory(mem)

        serial = FakeK10()
        msgs = self._write(radio, serial)
        self.assertEqual(msgs[0], 700)
        self.assertEqual(msgs[-1], 1501)
        self.assertEqual(set(msgs[1:-1]), {709})
        # Every used channel as one 64-byte write, then the 1024-byte
        # table in eight 128-byte writes; nothing else.
        self.assertEqual(serial.written,
                         [(0, 64), (3 * 64, 64), (9 * 64, 64), (10 * 64, 64),
                          (11 * 64, 64)] +
                         [(FLAG_ADDR + n, 128) for n in range(0, 1024, 128)])
        self.assertEqual(bytes(serial.image[FLAG_ADDR + 999:FLAG_ADDR + 1024]),
                         bytes(range(7)) + b"\xFF" * 18)
        # The stale record behind an empty slot is not rewritten.
        self.assertIn(b"GHOST", bytes(serial.image[12 * 64:13 * 64]))

        again = self._read(serial)
        tenth = again.get_memory(10)
        self.assertEqual((tenth.freq, tenth.name, tenth.tmode, tenth.ctone,
                          tenth.mode, str(tenth.power), tenth.skip),
                         (446_018_750, "PMR 2", "TSQL", 100.0, "NFM", "Low",
                          "S"))
        for number in (1, 4, 11, 12):
            self.assertEqual(again.get_raw_memory(number),
                             radio.get_raw_memory(number))

    def test_new_and_deleted_channels(self):
        radio = self._read(FakeK10())
        mem = radio.get_memory(500)
        mem.empty = False
        mem.freq = 145_500_000
        mem.duplex, mem.offset = "split", 435_500_000
        mem.tmode, mem.cross_mode = "Cross", "DTCS->Tone"
        mem.dtcs, mem.dtcs_polarity, mem.ctone = 754, "RN", 63.0
        mem.mode, mem.name = "AM", "SAT"
        radio.set_memory(mem)
        radio.erase_memory(4)

        serial = FakeK10()
        self._write(radio, serial)
        self.assertNotIn((3 * 64, 64), serial.written)
        self.assertIn((499 * 64, 64), serial.written)
        self.assertEqual(serial.image[FLAG_ADDR + 3], 0xFF)
        self.assertEqual(serial.image[FLAG_ADDR + 499], 2)
        record = bytes(serial.image[499 * 64:500 * 64])
        self.assertEqual(struct.unpack_from("<II", record, 0),
                         (14_550_000, 29_000_000))
        # direction +, TX DCS 754 inverted, RX CTCSS 63.0, AM, high power,
        # squelch 4, scan list 1 (skip off)
        self.assertEqual((record[0x0A], record[0x0B], record[0x0C],
                          record[0x15], record[0x10], record[0x16],
                          record[0x17]), (1, 3, 1, 1, 1, 0, 4))
        self.assertEqual(struct.unpack_from("<II", record, 0x28),
                         (630, 0o754))
        self.assertEqual(record[24:40], b"SAT".ljust(16, b"\0"))

        again = self._read(serial)
        self.assertTrue(again.get_memory(4).empty)
        new = again.get_memory(500)
        self.assertEqual((new.freq, new.duplex, new.offset, new.mode),
                         (145_500_000, "+", 290_000_000, "AM"))

    def test_accepts_frequencies_off_common_steps(self):
        # 2026-12-21 owner report (mailbox UID 1629): PMR 446.05625 MHz was
        # refused with "Unable to find a supported tuning step".
        radio = self._read(FakeK10())
        for freq in (446_056_250, 446_006_250, 145_162_500, 433_337_500):
            mem = radio.get_memory(2)
            mem.empty = False
            mem.freq = freq
            self.assertEqual(
                [str(m) for m in radio.validate_memory(mem)
                 if "tuning step" in str(m)], [], freq)
            radio.set_memory(mem)
            self.assertEqual(radio.get_memory(2).freq, freq)

    def test_rejects_out_of_band_and_stops_without_reply(self):
        radio = self._read(FakeK10())
        mem = radio.get_memory(1)
        mem.freq = 80_000_000
        self.assertTrue(radio.validate_memory(mem))
        with self.assertRaises(Exception):
            radio.set_memory(mem)
        serial = FakeK10(ignore_writes=True)
        with self.assertRaisesRegex(Exception, "did not confirm"):
            self._write(radio, serial)
        self.assertEqual(len(serial.written), 1)
        self.assertNotIn(1501, [struct.unpack_from("<H", b)[0]
                                for b in serial.requests])

    def test_opens_cps_dat_backup(self):
        dat = bytearray(b"\xFF" * 880640)
        dat[:0x11400] = _image()
        dat[FLAG_ADDR + 999:FLAG_ADDR + 1024] = bytes(range(7)) + b"\xFF" * 18
        self.assertTrue(self.radio_class.match_model(bytes(dat), "x.dat"))
        self.assertFalse(self.radio_class.match_model(_image(), "x.img"))
        self.assertFalse(self.radio_class.match_model(bytes(dat[:-1]),
                                                      "x.dat"))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "UV-K10 Pro.dat"
            path.write_bytes(bytes(dat))
            radio = self.directory.get_radio_by_image(str(path))
            self.assertIsInstance(radio, self.radio_class)
            self.assertEqual(radio.get_memory(10).name, "PMR1")
            serial = FakeK10()
            self._write(radio, serial)
            # Only channels and the table go to the radio, never the
            # .dat's settings regions.
            self.assertTrue(all(a < FLAG_ADDR + 1024
                                for a, _length in serial.written))

    def test_read_sends_only_reads(self):
        serial = FakeK10()
        self._read(serial)
        self.assertFalse([b for b in serial.requests
                          if struct.unpack_from("<H", b)[0] not in (700, 707)])


if __name__ == "__main__":
    unittest.main()
