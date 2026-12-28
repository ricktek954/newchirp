"""Offline tests for the Baofeng UV-32 (WaveX 9.0) profile.

FakeWaveX models the radio side of WaveX 9.0's cable link as written in
src/main.c (lk_run, poll's FF knock, vc_allowed, xw_page) of
github.com/uv32-wavex/wavex-uv32 at 678ec87f. These tests are offline
evidence only; they say nothing about a physical radio.
"""

import importlib.util
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

from chirp_test_source import chirp_source

ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
MODEL = "Baofeng_UV-32_WaveX"


def crc16(data):
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


def record(freq_hz, name, shift_hz=0, num=1, dcs=0, tone=0, flags=0,
           zone=0, mp=0):
    return struct.pack("<IiHHBB12sBB", freq_hz // 10, shift_hz // 10, num,
                       dcs, tone, flags, name.encode(), zone, mp)


def chip_list(records):
    return b"CHXB" + struct.pack("<I", len(records)) + bytes(8) + b"".join(
        records)


class FakeWaveX:
    """The radio side of the WaveX 9.0 link, byte for byte."""

    def __init__(self, version=(9, 0), chip_id=b"\xc4\x60\x15",
                 on_home=True, refuse_v=False):
        self.chip = bytearray(b"\xff" * 0x200000)
        self.program = bytearray(b"\x00" * 0x1F000)
        self.version = version
        self.caps = 3
        self.chip_id = chip_id
        self.on_home = on_home
        self.refuse_v = refuse_v
        self.linked = False
        self.ff = 0
        self.rx = bytearray()
        self.inbuf = bytearray()
        self.frames = []
        self.restarted = False
        self.timeout = 0.05
        self.drop_next_write_ack = False

    # pyserial surface
    def reset_input_buffer(self):
        self.rx.clear()

    def read(self, size=1):
        chunk, self.rx = bytes(self.rx[:size]), self.rx[size:]
        return chunk

    def write(self, data):
        for byte in bytes(data):
            self._byte(byte)
        return len(data)

    def _byte(self, byte):
        if not self.linked:
            self.ff = self.ff + 1 if byte == 0xFF else 0
            if self.ff >= 24 and self.on_home:
                self.linked = True
                self.inbuf.clear()
            elif not self.on_home and byte == 0x0A:
                self.rx += b"#st m=0 f=00dda248 rssi=040\r\n"
            return
        self.inbuf.append(byte)
        self._parse()

    def _parse(self):
        buf = self.inbuf
        while buf and buf[0] != 0x5A:
            del buf[0]
        if len(buf) < 2:
            return
        if buf[1] != 0xA5:
            del buf[0]
            return self._parse()
        if len(buf) < 8:
            return
        length = buf[6] << 8 | buf[7]
        if length > 256:
            del buf[:2]
            return
        if len(buf) < 10 + length:
            return
        body = bytes(buf[2:8 + length])
        crc = buf[8 + length] << 8 | buf[9 + length]
        del buf[:10 + length]
        if crc16(body) != crc:
            self.rx += b"\x15C"
            return
        self._command(chr(body[0]), int.from_bytes(body[1:4], "big"),
                      body[6:])

    def _command(self, cmd, addr, data):
        self.frames.append((cmd, addr, len(data)))
        if cmd == "H":
            self.rx += b"\x06" + self.chip_id + b"\x00"
        elif cmd == "V":
            if self.refuse_v:
                self.rx += b"\x15F"
            else:
                self.rx += bytes((6, self.version[0], self.version[1], self.caps,
                                  0, 0, 0, 0))
        elif cmd == "Q":
            self.rx += b"\x06"
            self.linked = False
            self.restarted = any(c in "EW" for c, _a, _n in self.frames)
        elif cmd == "R":
            n = int.from_bytes(data, "big")
            if len(data) == 2 and 1 <= n <= 256 and addr + n <= 0x200000:
                out = bytes(self.chip[addr:addr + n])
            elif 0x801000 <= addr and addr + n <= 0x820000:
                at = addr - 0x801000
                out = bytes(self.program[at:at + n]).ljust(n, b"\xff")
            else:
                self.rx += b"\x15A"
                return
            self.rx += b"\x06" + out + crc16(out).to_bytes(2, "big")
        elif cmd == "E":
            if addr & 0xFFF or not 0x180000 <= addr < 0x200000:
                self.rx += b"\x15A"
                return
            self.chip[addr:addr + 4096] = b"\xff" * 4096
            self.rx += b"\x06"
        elif cmd == "W":
            if (not data or (addr & 0xFF) + len(data) > 256
                    or not 0x180000 <= addr <= 0x200000 - len(data)):
                self.rx += b"\x15A"
                return
            for i, byte in enumerate(data):
                self.chip[addr + i] &= byte          # NOR programming
            if bytes(self.chip[addr:addr + len(data)]) != data:
                self.rx += b"\x15V"
                return
            if self.drop_next_write_ack:
                self.drop_next_write_ack = False
                return
            self.rx += b"\x06"
        else:
            self.rx += b"\x15F"


class UV32WaveXTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_chirp_bridge_uv32_wavex",
            ROOT / "scripts/chirp_bridge.py")
        bridge = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = bridge
        spec.loader.exec_module(bridge)
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio(MODEL)
        cls.driver = sys.modules[cls.radio_class.__module__]
        # Keep the tests fast: the real timings are the radio.js ones.
        cls.driver.HELLO_WAIT = 0.05
        cls.driver.HELLO_TRIES = 3
        cls.driver.BYTE_GAP = 0.05
        cls.driver._sleep = lambda _s: None

    def _radio_with_list(self):
        fake = FakeWaveX()
        records = [
            # 146.940 -600 kHz, TSQL 100.0 (9.0: XT + rx tone in dcs 9-14)
            record(146_940_000, "W1AW RPT", -600_000, 1, dcs=13 << 9,
                   tone=13, flags=0x08, zone=2, mp=(2 << 2) | 3),
            # 462.5625 GMRS 1 low, skip
            record(462_562_500, "GMRS 1", 0, 2, flags=0x01, mp=1),
            # DCS 023, sent inverted, Ch squelch decides (no XT)
            record(446_000_000, "DCS", 0, 3, dcs=0o23, flags=0x04 | 0x20),
            # deleted place (radio writes f = 0)
            record(0, "", 0, 4),
            # 121.5 AM, listen only
            record(121_500_000, "AIR GUARD", 0, 5, flags=0x02, mp=3 << 2),
            # Cross: Tone 88.5 out, DCS 754 in
            record(147_000_000, "XB", 600_000, 6, dcs=0o754, tone=9,
                   flags=0x08 | 0x10),
        ]
        image = chip_list(records)
        fake.chip[0x1F0000:0x1F0000 + len(image)] = image
        zones = b"WXZN" + b"HOME".ljust(12, b"\x00") + b"RPT".ljust(
            12, b"\x00") + bytes(13 * 12)
        fake.chip[0x1F8000:0x1F8000 + len(zones)] = zones
        return fake

    def _read(self, fake):
        radio = self.radio_class(fake)
        radio.status_fn = None
        radio.sync_in()
        return radio

    def test_registered_experimental_with_write(self):
        from chirp import chirp_common
        self.assertTrue(issubclass(self.radio_class,
                                   chirp_common.ExperimentalRadio))
        self.assertTrue(self.radio_class.get_prompts().experimental)
        self.assertFalse(getattr(self.radio_class,
                                 "NEWCHIRP_WRITE_DISABLED", False))
        features = self.radio_class(None).get_features()
        self.assertEqual(features.memory_bounds, (1, 1000))
        self.assertEqual(features.valid_name_length, 11)

    def test_reads_sent_list(self):
        fake = self._radio_with_list()
        radio = self._read(fake)
        first = radio.get_memory(1)
        self.assertEqual(
            (first.name, first.freq, first.duplex, first.offset, first.tmode,
             first.ctone, first.mode, str(first.power)),
            ("W1AW RPT", 146_940_000, "-", 600_000, "TSQL", 100.0, "NFM",
             "High"))
        self.assertEqual(str(first.extra["zone"].value), "2")
        second = radio.get_memory(2)
        self.assertEqual((second.skip, str(second.power), second.mode),
                         ("S", "Low", "Auto"))
        third = radio.get_memory(3)
        self.assertEqual((third.tmode, third.dtcs, third.dtcs_polarity),
                         ("DTCS", 23, "RN"))
        self.assertEqual(str(third.extra["rxsource"].value),
                         "Radio (Ch squelch)")
        self.assertTrue(radio.get_memory(4).empty)
        air = radio.get_memory(5)
        self.assertEqual((air.mode, air.duplex), ("AM", "off"))
        cross = radio.get_memory(6)
        self.assertEqual((cross.tmode, cross.cross_mode, cross.rtone,
                          cross.rx_dtcs),
                         ("Cross", "Tone->DTCS", 88.5, 754))
        self.assertTrue(radio.get_memory(7).empty)
        zones = radio.get_settings()[0]
        self.assertEqual(str(zones["zone1"].value), "HOME")
        # Read-only session: no erase or write reached the radio.
        self.assertFalse([f for f in fake.frames if f[0] in "EW"])
        self.assertEqual(fake.frames[-1][0], "Q")
        self.assertFalse(fake.restarted)

    def test_reads_builtin_list_from_program(self):
        fake = FakeWaveX()
        table = b"CHTB" + struct.pack("<I", 2) + record(
            162_550_000, "NOAA WX", 0, 1, flags=1) + record(
            146_520_000, "2M CALL", 0, 2)
        fake.program[0x4000:0x4000 + len(table)] = table
        radio = self._read(fake)
        self.assertEqual(radio.get_memory(1).name, "NOAA WX")
        self.assertEqual(radio.get_memory(2).freq, 146_520_000)
        self.assertTrue(radio.get_memory(3).empty)
        values = {s.get_name(): str(s.value) for s in radio.get_settings()[1]}
        self.assertIn("Built-in", values["list"])

    def test_round_trip_write_matches_wavex_layout(self):
        fake = self._radio_with_list()
        before = bytes(fake.chip)
        radio = self._read(fake)
        mem = radio.get_memory(2)
        mem.name = "GMRS ONE"
        radio.set_memory(mem)
        new = radio.get_memory(10)
        new.empty = False
        new.freq = 145_500_000
        new.name = "CALL"
        new.tmode = "Cross"
        new.cross_mode = "DTCS->Tone"
        new.dtcs = 23
        new.ctone = 67.0
        new.dtcs_polarity = "NN"
        radio.set_memory(new)
        fake.frames.clear()
        radio.sync_out()
        # Only the channel list area changed; the head was written last.
        changed = [i for i in range(len(before)) if before[i] != fake.chip[i]]
        self.assertTrue(changed)
        self.assertTrue(all(0x1F0000 <= i < 0x1F1000 for i in changed))
        writes = [f for f in fake.frames if f[0] == "W"]
        self.assertEqual(writes[-1], ("W", 0x1F0000, 16))
        self.assertEqual({f[0] for f in fake.frames}, set("HVREWQ"))
        self.assertTrue(fake.restarted)
        head = bytes(fake.chip[0x1F0000:0x1F0010])
        self.assertEqual(head[:8], b"CHXB" + struct.pack("<I", 10))
        rec = bytes(fake.chip[0x1F0010 + 9 * 28:0x1F0010 + 10 * 28])
        freq, shift, num, dcs, tone, flags = struct.unpack_from(
            "<IiHHBB", rec)
        self.assertEqual((freq, shift, num, tone), (14_550_000, 0, 10, 0))
        self.assertEqual(flags, 0x04 | 0x08)
        self.assertEqual(dcs, 0o23 | (1 << 9))
        # A deleted place inside the list is written as f = 0.
        gap = bytes(fake.chip[0x1F0010 + 3 * 28:0x1F0010 + 4 * 28])
        self.assertEqual(gap[:4], bytes(4))
        again = self._read(fake)
        self.assertEqual(again.get_memory(2).name, "GMRS ONE")
        call = again.get_memory(10)
        self.assertEqual((call.tmode, call.cross_mode, call.dtcs,
                          call.ctone), ("Cross", "DTCS->Tone", 23, 67.0))
        for number in (1, 3, 5, 6):
            self.assertEqual(again.get_raw_memory(number),
                             radio.get_raw_memory(number))

    def test_zone_names_written_only_when_changed(self):
        fake = self._radio_with_list()
        radio = self._read(fake)
        radio.sync_out()
        self.assertFalse([f for f in fake.frames if f[0] in "EW"
                          and f[1] >= 0x1F8000])
        settings = radio.get_settings()
        settings[0]["zone3"].value = "PARK"
        radio.set_settings(settings)
        fake.frames.clear()
        radio.sync_out()
        self.assertIn(("E", 0x1F8000, 0), fake.frames)
        self.assertEqual(bytes(fake.chip[0x1F8000 + 4 + 24:0x1F8000 + 32
                                         + 24]).rstrip(b"\x00"), b"PARK")

    def test_never_sends_firmware_or_theme_commands(self):
        fake = self._radio_with_list()
        sent = bytearray()
        original = fake.write

        def spy(data):
            sent.extend(data)
            return original(data)
        fake.write = spy
        radio = self._read(fake)
        radio.sync_out()
        self.assertNotIn(bytes.fromhex("aa42000000 83f4ef"), bytes(sent))
        self.assertFalse([f for f in fake.frames if f[0] in "TU"])
        for cmd, addr, _n in fake.frames:
            if cmd in "EW":
                self.assertTrue(0x1F0000 <= addr < 0x1F9000, hex(addr))

    def test_lost_write_ack_is_retried_safely(self):
        fake = self._radio_with_list()
        radio = self._read(fake)
        fake.drop_next_write_ack = True
        radio.sync_out()
        self.assertEqual(self._read(fake).get_memory(1).name, "W1AW RPT")

    def test_newer_checked_versions_read_and_write_like_9_0(self):
        baseline = self._read(self._radio_with_list())
        for version, caps in (((9, 2), 3), ((9, 3), 3), ((9, 4), 7)):
            with self.subTest(version=version):
                fake = self._radio_with_list()
                fake.version = version
                fake.caps = caps
                radio = self._read(fake)
                self.assertEqual(radio.firmware_version, "%d.%d" % version)
                for number in range(1, 20):
                    self.assertEqual(str(radio.get_memory(number)),
                                     str(baseline.get_memory(number)))
                mem = radio.get_memory(1)
                mem.name = "CHANGED"
                radio.set_memory(mem)
                radio.sync_out()
                self.assertTrue(fake.restarted)
                self.assertEqual(self._read(fake).get_memory(1).name,
                                 "CHANGED")
                self.assertFalse([f for f in fake.frames if f[0] in "TUP"])

    def test_refuses_other_versions(self):
        for version in ((8, 5), (9, 1), (9, 5), (10, 0)):
            with self.subTest(version=version):
                fake = self._radio_with_list()
                fake.version = version
                with self.assertRaisesRegex(Exception, "9.4 only"):
                    self._read(fake)
                self.assertFalse(fake.linked)
        fake = self._radio_with_list()
        fake.refuse_v = True
        with self.assertRaisesRegex(Exception, "8.4 or older"):
            self._read(fake)

    def test_status_text_without_link_is_explained(self):
        fake = FakeWaveX(on_home=False)
        original = fake.write

        def chatty(data):
            fake.rx += b"#st m=0 f=00dda248 rssi=040\r\n"
            return original(data)
        fake.write = chatty
        with self.assertRaisesRegex(Exception, "home screen"):
            self._read(fake)

    def test_silent_port_points_to_stock_profile(self):
        class Silent:
            timeout = 0.05

            def write(self, data):
                return len(data)

            def read(self, size=1):
                return b""

            def reset_input_buffer(self):
                pass
        with self.assertRaisesRegex(Exception, "Baofeng UV-32 instead"):
            self._read(Silent())

    def test_refuses_foreign_data_in_list_area(self):
        fake = self._radio_with_list()
        radio = self._read(fake)
        fake.chip[0x1F0000:0x1F0004] = b"ABCD"
        with self.assertRaisesRegex(Exception, "did not put there"):
            radio.sync_out()
        self.assertFalse([f for f in fake.frames if f[0] in "EW"])

    def test_refuses_pending_journal(self):
        fake = self._radio_with_list()
        radio = self._read(fake)
        fake.chip[0x1EF000:0x1EF008] = b"JRNL" + struct.pack("<I", 0x1F0000)
        with self.assertRaisesRegex(Exception, "off and on"):
            radio.sync_out()

    def test_validation(self):
        radio = self._read(self._radio_with_list())
        mem = radio.get_memory(1)
        mem.tmode = "Cross"
        mem.cross_mode = "DTCS->DTCS"
        mem.dtcs, mem.rx_dtcs = 23, 25
        self.assertTrue(radio.validate_memory(mem))
        mem.rx_dtcs = 23
        self.assertFalse([m for m in radio.validate_memory(mem)
                          if isinstance(m, Exception)])

    def test_image_round_trip_and_match(self):
        radio = self._read(self._radio_with_list())
        handle, path = tempfile.mkstemp(suffix=".img")
        os.close(handle)
        self.addCleanup(os.unlink, path)
        radio.save_mmap(path)
        opened = self.directory.get_radio_by_image(path)
        self.assertIsInstance(opened, self.radio_class)
        self.assertEqual(opened.get_memory(1).name, "W1AW RPT")


if __name__ == "__main__":
    unittest.main()
