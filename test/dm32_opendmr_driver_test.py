"""Offline tests for the Baofeng DM-32UV (OpenDMR) profile.

FakeOpenDMR models the radio side of OpenDMR 0.13.1's cable protocol
(src/services/cable_link.c) and how the firmware reads its codeplug
(src/services/codeplug.c). These tests are offline evidence only; they say
nothing about a physical radio.
"""

import contextlib
import importlib.util
import io
import json
import random
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

from chirp_test_source import chirp_source

ROOT = Path(__file__).resolve().parent.parent
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
MODEL = "Baofeng_DM-32UV_OpenDMR"
SECTOR = 4096


def bcd(value):
    return int(str(value), 16)


def rec(name, rx, tx=None, mode=0, tag=0, rxt=0xFFFF, txt=0xFFFF, power=0,
        tot=0, flag1=0, own=b"\x00\x16\x00", b42=0, rxg=0, code=1, contact=0,
        flag2=0, flag3=0, flag4=0x02, sql=0):
    raw = (name.encode().ljust(16, b"\xff")
           + struct.pack("<II", bcd(rx // 10),
                         bcd((rx if tx is None else tx) // 10))
           + bytes((mode, power, 0x11, tot, 0x22, 0x33, 0x44, 0x55))
           + struct.pack("<HH", rxt, txt)
           + bytes((0x66, tag, flag1)) + own + bytes((b42, rxg, code, 3))
           + struct.pack("<H", contact)
           + bytes((5, flag2, flag3, flag4, 0x10, 0x27, 0x40, sql)))
    assert len(raw) == 56
    return raw


def channel_at(number):
    index = number - 1
    if index < 128:
        return 0x3790 + index * 56
    index -= 128
    return 0x20000 + 0x7B1C0 + 16 * (index // 128) + index * 56


def bits_at(number):
    bank = (number - 1) // 128
    return 0x3780 if not bank else 0x9B1B0 + (bank - 1) * (128 * 56 + 16)


class FakeOpenDMR:
    """The radio side of the cable protocol and its data flash window."""

    def __init__(self, radio_type=11, version=b"proto=1\ngit=c1a03b8\n",
                 silent=False):
        self.flash = bytearray(b"\xff" * 0xB0000)
        for bank in range(8):
            self.put(bits_at(bank * 128 + 1), bytes(16))
        self.put(0x8010, bytes(32))
        self.put(0xAD620, bytes(76))
        self.radio_type, self.version = radio_type, version
        self.silent = silent
        self.output = b""
        self.sector, self.buffer = None, None
        self.requests, self.saved = [], []
        self.lose = {}
        self.corrupt_save = None
        self.die_after_saves = None
        self.restarted = False
        self.timeout = 0.05

    def put(self, at, data):
        self.flash[at:at + len(data)] = data

    # contents
    def fill(self, zones, records, size=80):
        for number, raw in records.items():
            self.put(channel_at(number), raw)
            at = bits_at(number) + (number - 1) % 128 // 8
            self.flash[at] |= 1 << (number - 1) % 8
        for slot, (name, members) in zones.items():
            self.flash[0x8010 + slot // 8] |= 1 << slot % 8
            self.put(0x8030 + slot * (16 + 2 * size),
                     name.encode().ljust(16, b"\xff")
                     + struct.pack("<%dH" % len(members), *members)
                     .ljust(2 * size, b"\0"))
        for index, name, number, kind in ((1, "World", 91, 0),
                                          (7, "Bob", 3100001, 1)):
            self.put(0xA7620 + (index - 1) * 24,
                     name.encode().ljust(16, b"\xff")
                     + bcd(number).to_bytes(4, "big") + bytes((kind, 0, 0, 1)))
        self.flash[0xAD620 + 1] = 2
        self.put(0xAD6A0 + 80, b"Statewide".ljust(16, b"\xff")
                 + struct.pack("<H", 1).ljust(64, b"\0"))
        return self

    def in_use(self, number):
        at = bits_at(number) + (number - 1) % 128 // 8
        return bool(self.flash[at] >> (number - 1) % 8 & 1)

    def record(self, number):
        at = channel_at(number)
        return bytes(self.flash[at:at + 56])

    def zones(self):
        """codeplug_init and codeplug_get_zone."""
        size = 80 if self.flash[0x806F] <= 4 else 16
        result = []
        for slot in range(256):
            if not self.flash[0x8010 + slot // 8] >> slot % 8 & 1:
                continue
            raw = self.flash[0x8030 + slot * (16 + 2 * size):][:16 + 2 * size]
            members = []
            for number in struct.unpack("<%dH" % size, raw[16:]):
                if not number:
                    break
                members.append(number)
            result.append((slot, bytes(raw[:16]).split(b"\xff")[0].decode(),
                           members))
        return result

    # pyserial surface
    @property
    def in_waiting(self):
        return len(self.output)

    def reset_input_buffer(self):
        self.output = b""

    def read(self, size=1):
        result, self.output = self.output[:size], self.output[size:]
        return result

    def close(self):
        pass

    def write(self, data):
        data = bytes(data)
        if self.silent or (self.die_after_saves is not None
                           and len(self.saved) >= self.die_after_saves):
            return len(data)
        kind = data[:2] if data[:1] in b"XDC" else data[:1]
        self.requests.append(data)
        answer = self.answer(kind, data)
        if self.lose.get(kind):
            self.lose[kind] -= 1
        else:
            self.output += answer
        return len(data)

    def answer(self, kind, data):
        if kind == b"R":
            assert len(data) == 8
            area, at, length = struct.unpack(">BIH", data[1:])
            if area == 9:
                body = struct.pack(
                    "<II16s16sIH", 3, self.radio_type, b"c1a03b8",
                    b"20261225212400", 0x1840EF, 0)
            else:
                assert area == 1 and length <= 1533
                body = bytes(self.flash[at:at + length])
            return b"R" + struct.pack(">H", len(body)) + body
        if kind == b"Dt":
            assert data == b"Dt\x00\x07version"
            if self.version is None:
                return b"-"
            return b"Dt" + struct.pack(">H", len(self.version)) + self.version
        if kind == b"DK":
            at, = struct.unpack(">I", data[2:])
            assert at % SECTOR == 0
            return b"DK" + struct.pack(
                ">I", zlib.crc32(self.flash[at:at + SECTOR]))
        if kind == b"X\x01":
            assert len(data) == 5
            if self.sector is not None:
                self.sector = None
                return b"-"
            self.sector = int.from_bytes(data[2:], "big")
            at = self.sector * SECTOR
            self.buffer = bytearray(self.flash[at:at + SECTOR])
            return kind
        if kind == b"X\x02":
            at, length = struct.unpack(">IH", data[2:8])
            assert len(data) == 8 + length <= 1536
            if self.sector is None:
                return b"-"
            assert at // SECTOR == (at + length - 1) // SECTOR == self.sector
            self.buffer[at % SECTOR:at % SECTOR + length] = data[8:]
            return kind
        if kind == b"X\x03":
            if self.sector is None:
                return b"-"
            block = bytes(self.buffer)
            if self.corrupt_save == self.sector:
                self.corrupt_save = None
                block = block[:-1] + bytes((block[-1] ^ 1,))
            self.put(self.sector * SECTOR, block)
            self.saved.append(self.sector)
            self.sector = None
            return kind
        if data in (b"C\x05", b"C\x06\x01"):
            self.restarted |= data != b"C\x05"
            return b"-"
        raise AssertionError("%r must never be sent" % data[:8])


RECORDS = {
    1: rec("Repeater", 146940000, 146340000, txt=0x1000, power=7, tot=12),
    2: rec("Local DMR", 443100000, 448100000, mode=1, code=3, contact=1,
           rxg=2, flag2=0x40, flag4=0),
    3: rec("Airband", 121500000, tag=0xA1, flag4=0x34),
    4: rec("P25 county", 154800000, mode=1, tag=0xA4, code=0x61, b42=0xA0,
           flag3=1, flag4=0),
    5: rec("NXDN", 451000000, mode=1, tag=0xA5, code=33, flag3=2, flag4=0),
    6: rec("M17 net", 145670000, mode=1, tag=0xA6, code=7, flag4=0),
    7: rec("Split code", 462550000, 467550000, rxt=0x8023, txt=0xC754,
           flag4=0, sql=5),
    8: rec("Fusion", 446500000, 441500000, mode=1, tag=0xA7, code=42,
           b42=0xB0, flag3=4, flag4=0),
    9: rec("D-STAR", 445000000, 440000000, mode=1, tag=0xA8, code=0x0B,
           b42=0xB1, flag4=0),
    10: rec("Tetra", 390000000, mode=1, tag=0xA9, flag4=4),
    11: rec("SSB", 144200000, tag=0xA2),
    128: rec("Bank end", 146520000),
    129: rec("Bank start", 146550000, flag1=0x80, own=b"\x2f\x4d\x61",
             mode=1),
    1024: rec("Last one", 147000000, flag4=0x42),
}
ZONES = {0: ("Home", [1, 2, 7, 1024]), 1: ("Digital", [2, 4, 5, 8]),
         3: ("Air", [3])}


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_dm32_opendmr", ROOT / "scripts/chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def extras(memory):
    return {item.get_name(): str(item.value) for item in memory.extra}


class DM32OpenDMRDriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(chirp_source()), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio(MODEL)
        cls.driver = sys.modules[cls.radio_class.__module__]
        # Time moves only when the driver waits, so silence costs nothing.
        cls.clock = [0.0]
        cls.driver._sleep = lambda seconds: None

        def monotonic():
            cls.clock[0] += 0.01
            return cls.clock[0]
        cls.driver.time = mock.Mock(monotonic=monotonic)

    def fake(self, size=80, **options):
        return FakeOpenDMR(**options).fill(ZONES, RECORDS, size)

    def read(self, fake):
        radio = self.radio_class(fake)
        radio.sync_in()
        return radio

    def set_extra(self, memory, name, value):
        for item in memory.extra:
            if item.get_name() == name:
                item.value = value
                return
        self.fail(name)

    def only_changed(self, before, fake, allowed):
        """Flash bytes that differ must lie in the allowed ranges."""
        for at, (old, new) in enumerate(zip(before, fake.flash)):
            if old != new and not any(a <= at < b for a, b in allowed):
                self.fail("byte 0x%05x changed" % at)

    # Reading

    def test_decodes_channels(self):
        radio = self.read(self.fake())
        mem = radio.get_memory(1)
        self.assertEqual(
            (mem.name, mem.freq, mem.duplex, mem.offset, mem.mode, mem.tmode,
             mem.rtone, str(mem.power), extras(mem)["timeout"]),
            ("Repeater", 146940000, "-", 600000, "FM", "Tone", 100.0, "5 W",
             "12"))
        mem = radio.get_memory(2)
        values = extras(mem)
        self.assertEqual((mem.mode, mem.tmode), ("DMR", ""))
        self.assertEqual(
            [values[key] for key in ("color_code", "timeslot", "contact",
                                     "rx_list")],
            ["3", "2", "1", "2: Statewide"])
        mem = radio.get_memory(3)
        self.assertEqual((mem.mode, mem.duplex, mem.skip,
                          extras(mem)["all_skip"]),
                         ("AM", "off", "S", "True"))
        mem = radio.get_memory(4)
        self.assertEqual((mem.mode, extras(mem)["nac"], extras(mem)["trunk"]),
                         ("P25", "061", "True"))
        mem = radio.get_memory(5)
        self.assertEqual((mem.mode, extras(mem)["ran"],
                          extras(mem)["nxdn_rate"]), ("NXDN", "33", "9600"))
        mem = radio.get_memory(6)
        self.assertEqual((mem.mode, extras(mem)["dig_mode"],
                          extras(mem)["can"]), ("DIG", "M17", "7"))
        mem = radio.get_memory(7)
        self.assertEqual(
            (mem.mode, mem.tmode, mem.cross_mode, mem.dtcs, mem.rx_dtcs,
             mem.dtcs_polarity, extras(mem)["squelch"]),
            ("NFM", "Cross", "DTCS->DTCS", 754, 23, "RN", "20%"))
        mem = radio.get_memory(8)
        self.assertEqual((mem.mode, extras(mem)["dgid"],
                          extras(mem)["ysf_voice"]), ("DN", "42", "VW"))
        mem = radio.get_memory(9)
        self.assertEqual((mem.mode, extras(mem)["dstar_via"],
                          extras(mem)["dstar_rpt"]),
                         ("DV", "Repeater / hotspot", "5"))
        self.assertEqual(extras(radio.get_memory(10))["dig_mode"], "TETRA")
        self.assertEqual(radio.get_memory(11).mode, "USB")
        self.assertTrue(radio.get_memory(12).empty)
        self.assertEqual(radio.get_memory(128).name, "Bank end")
        self.assertEqual(extras(radio.get_memory(129))["my_id"], "3100001")
        self.assertEqual(extras(radio.get_memory(1024))["vox"], "True")

    def test_a_read_never_writes_or_restarts(self):
        fake = self.fake()
        before = bytes(fake.flash)
        self.read(fake)
        self.assertEqual({r[:1] for r in fake.requests}, set(map(
            lambda c: bytes((c,)), b"RDC")))
        self.assertEqual((fake.saved, fake.restarted), ([], False))
        self.assertEqual(bytes(fake.flash), before)

    def test_channel_addresses_follow_the_firmware(self):
        for number in range(1, 1025):
            self.assertEqual(self.driver._channel_address(number),
                             channel_at(number))
            self.assertEqual(self.driver._bits_address(number),
                             bits_at(number))

    def test_every_standard_tone_is_known(self):
        codes = [23, 25, 26, 31, 754, 346, 612, 743]
        for code in codes:
            self.assertIn(code, self.driver.DCS_CODES)
        for value in (0x0670, 0x1000, 0x2541, 0x8023, 0xC754):
            self.assertEqual(
                self.driver._tone_value(self.driver._tone(value)), value)
        self.assertEqual(self.driver._tone(0x8345)[1], 346)

    def test_refuses_other_radios_and_firmware(self):
        for options in ({"radio_type": 10}, {"version": None},
                        {"version": b"error: version"}):
            fake = self.fake(**options)
            with self.assertRaisesRegex(Exception, "not as a DM-32 running"):
                self.read(fake)
            self.assertEqual(fake.saved, [])

    def test_silence_names_the_settings_and_the_stock_profile(self):
        with self.assertRaisesRegex(Exception, "PIN.*Hotspot.*Baofeng DM-32UV"):
            self.read(self.fake(silent=True))

    def test_the_stock_profile_names_this_one(self):
        # OpenDMR answers Baofeng's PSEARCH with a lone "-".
        stock = sys.modules[
            self.directory.get_radio("Baofeng_DM-32UV").__module__]
        link = mock.Mock()
        link.recv.return_value = b"-"
        with self.assertRaisesRegex(Exception, r"DM-32UV \(OpenDMR\)"):
            stock.baofeng_dm32uv._search(link)

    def test_never_written_memory_reads_empty(self):
        fake = FakeOpenDMR()
        fake.flash[:] = b"\xff" * len(fake.flash)
        radio = self.read(fake)
        self.assertTrue(all(radio.get_memory(n).empty
                            for n in range(1, 1025)))
        self.assertEqual(radio.zones, [])
        mem = radio.get_memory(5)
        mem.empty = False
        mem.freq, mem.name, mem.mode = 146520000, "First", "FM"
        radio.set_memory(mem)
        radio.sync_out()
        self.assertEqual([n for n in range(1, 129) if fake.in_use(n)], [5])

    def test_unknown_layout_is_refused(self):
        fake = self.fake()
        fake.put(channel_at(2) + 16, b"\xab\xcd\xef\x01")
        with self.assertRaisesRegex(Exception, "Channel 2 has no usable"):
            self.read(fake)

    # Writing

    def test_unchanged_upload_writes_nothing(self):
        fake = self.fake()
        radio = self.read(fake)
        for number in range(1, 1025):
            radio.set_memory(radio.get_memory(number))
        radio.sync_out()
        self.assertEqual((fake.saved, fake.restarted), ([], False))

    def test_edit_sends_only_the_changed_bytes_and_restarts(self):
        fake = self.fake()
        radio = self.read(fake)
        before = bytes(fake.flash)
        mem = radio.get_memory(2)
        self.set_extra(mem, "color_code", 9)
        radio.set_memory(mem)
        fake.requests.clear()
        radio.sync_out()
        want = bytearray(before)
        want[channel_at(2) + 44] = 9
        self.assertEqual(bytes(fake.flash), bytes(want))
        self.assertEqual(fake.saved, [3])
        self.assertTrue(fake.restarted)
        self.assertEqual([r for r in fake.requests if r[:2] == b"X\x02"],
                         [b"X\x02" + struct.pack(
                             ">IH", channel_at(2) + 44, 1) + b"\x09"])

    def test_changes_made_on_the_radio_elsewhere_survive(self):
        fake = self.fake()
        radio = self.read(fake)
        fake.put(0x3000, b"dtmf contact")       # shares the first sector
        fake.put(0x8000, b"before the zones")
        fake.put(0xA7620 + 48, b"New contact")  # shares the last one
        mem = radio.get_memory(1)
        mem.name = "Renamed"
        radio.set_memory(mem)
        radio.set_memory(self.moved(radio.get_memory(1024), 1000))
        radio.sync_out()
        self.assertEqual(bytes(fake.flash[0x3000:0x300C]), b"dtmf contact")
        self.assertEqual(bytes(fake.flash[0x8000:0x8010]),
                         b"before the zones")
        self.assertEqual(bytes(fake.flash[0xA7650:0xA765B]), b"New contact")

    def moved(self, memory, number):
        memory = memory.dupe()
        memory.number = number
        return memory

    def test_new_and_deleted_channels(self):
        fake = self.fake()
        radio = self.read(fake)
        before = bytes(fake.flash)
        gone = self.driver.chirp_common.Memory(7)
        gone.empty = True
        radio.set_memory(gone)
        radio.set_memory(self.moved(radio.get_memory(2), 300))
        radio.sync_out()
        self.assertFalse(fake.in_use(7))
        self.assertTrue(fake.in_use(300))
        self.assertEqual([n for n in range(1, 1025) if fake.in_use(n)],
                         sorted((set(RECORDS) | {300}) - {7}))
        self.assertEqual(fake.zones()[0], (0, "Home", [1, 2, 1024]))
        copy = self.driver.decode_record(fake.record(300))
        self.assertEqual((copy["mode"], copy["color_code"], copy["contact"]),
                         ("DMR", 3, 1))
        self.only_changed(before, fake, [
            (0x3780, 0x3790), (0x8030, 0x8030 + 176),
            (bits_at(300), bits_at(300) + 16),
            (channel_at(300), channel_at(300) + 56)])
        # Records before their in-use bits, zones last.
        self.assertEqual(fake.saved, sorted(
            [s for s in fake.saved if s > 0x10], reverse=True) + [3, 8])

    def test_zone_slots_and_order_are_kept(self):
        fake = self.fake()
        radio = self.read(fake)
        model = radio.get_mapping_models()[0]
        zones = model.get_mappings()
        self.assertEqual([z.get_name() for z in zones],
                         ["Home", "Digital", "Air", "New zone"])
        model.add_memory_to_mapping(radio.get_memory(1), zones[3])
        model.get_mappings()[3].set_name("Fresh")
        model.remove_memory_from_mapping(radio.get_memory(4), zones[1])
        radio.sync_out()
        self.assertEqual(fake.zones(), [
            (0, "Home", [1, 2, 7, 1024]), (1, "Digital", [2, 5, 8]),
            (3, "Air", [3]), (4, "Fresh", [1])])

    def test_sixteen_channel_zones_stay_that_size(self):
        fake = self.fake(size=16)
        radio = self.read(fake)
        self.assertEqual(radio.zone_size, 16)
        model = radio.get_mapping_models()[0]
        home = model.get_mappings()[0]
        for number in (3, 4, 5, 6, 8, 9, 10, 11, 128, 129):
            model.add_memory_to_mapping(radio.get_memory(number), home)
        self.assertEqual(len(radio.zones[0]["members"]), 14)
        radio.sync_out()
        self.assertEqual(fake.zones()[0][2],
                         [1, 2, 7, 1024, 3, 4, 5, 6, 8, 9, 10, 11, 128, 129])
        self.assertEqual(fake.zones()[1:], [
            (1, "Digital", [2, 4, 5, 8]), (3, "Air", [3])])

    def test_full_zone_and_first_zone(self):
        fake = FakeOpenDMR().fill({}, {
            n: rec("CH%d" % n, 146000000 + n * 1000) for n in range(1, 83)})
        radio = self.read(fake)
        model = radio.get_mapping_models()[0]
        for number in range(1, 81):
            model.add_memory_to_mapping(
                radio.get_memory(number), model.get_mappings()[0])
        with self.assertRaisesRegex(Exception, r"is full \(80 channels\)"):
            model.add_memory_to_mapping(
                radio.get_memory(81), model.get_mappings()[0])
        radio.sync_out()
        self.assertEqual(fake.zones(), [(0, "Zone 1", list(range(1, 81)))])

    def test_lost_answers_and_a_bad_save_are_repeated(self):
        for lose in ({b"X\x01": 1}, {b"X\x02": 1}, {b"X\x03": 1},
                     {b"DK": 1}, {b"R": 2}, {}):
            with self.subTest(lose=lose):
                fake = self.fake()
                radio = self.read(fake)
                mem = radio.get_memory(1)
                mem.name = "Edited"
                radio.set_memory(mem)
                fake.lose = dict(lose)
                if not lose:
                    fake.corrupt_save = 3
                radio.sync_out()
                want = b"Edited".ljust(16, b"\xff") + RECORDS[1][16:]
                self.assertEqual(fake.record(1), want)
                self.assertTrue(fake.restarted)
                self.assertEqual(
                    self.read(fake).get_memory(1).name, "Edited")

    def test_interrupted_upload_does_not_restart_and_can_be_repeated(self):
        fake = self.fake()
        radio = self.read(fake)
        radio.set_memory(self.moved(radio.get_memory(1), 200))
        radio.set_memory(self.moved(radio.get_memory(1), 20))
        fake.die_after_saves = 1
        with self.assertRaises(Exception):
            radio.sync_out()
        self.assertFalse(fake.restarted)
        self.assertFalse(fake.in_use(20))
        fake.die_after_saves, fake.sector = None, None
        radio.sync_out()
        self.assertTrue(fake.in_use(20) and fake.in_use(200))
        self.assertTrue(fake.restarted)

    # Fields

    def test_mode_change_uses_the_new_modes_fields(self):
        radio = self.read(self.fake())
        mem = radio.get_memory(4)                # P25, NAC 061, trunked
        mem.mode = "DMR"
        radio.set_memory(mem)
        raw = radio._record(4)
        self.assertEqual((raw[24], raw[37], raw[42], raw[44], raw[50]),
                         (1, 0, 0, 1, 0))
        mem = radio.get_memory(4)
        mem.mode = "DN"
        self.set_extra(mem, "dgid", 12)
        radio.set_memory(mem)
        raw = radio._record(4)
        self.assertEqual((raw[37], raw[42], raw[44]), (0xA7, 0xB0, 12))
        mem = radio.get_memory(4)
        mem.mode = "FM"
        radio.set_memory(mem)
        raw = radio._record(4)
        self.assertEqual((raw[24], raw[37], raw[51] & 2), (0, 0, 2))

    def test_random_records_survive_get_and_set(self):
        fake = self.fake()
        radio = self.read(fake)
        rng = random.Random(32)
        for _ in range(3000):
            raw = bytearray(rng.randbytes(56))
            raw[0:16] = bytes(rng.choice(b"AZaz09 \xff\xc4")
                              for _ in range(16))
            raw[16:20] = struct.pack("<I", bcd(rng.randint(
                1600000, 62800000)))
            raw[20:24] = struct.pack("<I", bcd(rng.randint(
                1600000, 62800000)))
            raw[24] = rng.randint(0, 1)
            raw[37] = rng.choice((0, 1, *range(0xA0, 0xAA)))
            raw[42] = rng.choice((0, 0xA2, 0xB0, 0xB1, 0xFF))
            for at in (32, 34):
                raw[at:at + 2] = struct.pack("<H", rng.choice(
                    (0, 0xFFFF, 0x0885, 0x8023, 0xC754, 0x8345, 0x4123)))
            radio._put(channel_at(1), raw)
            radio.set_memory(radio.get_memory(1))
            self.assertEqual(radio._record(1), bytes(raw))

    def test_validation(self):
        radio = self.read(self.fake())
        mem = radio.get_memory(1)
        self.assertEqual(radio.validate_memory(mem), [])
        for change in ({"freq": 700000000}, {"freq": 146520005},
                       {"duplex": "split", "offset": 900000000}):
            bad = mem.dupe()
            for key, value in change.items():
                setattr(bad, key, value)
            self.assertTrue(radio.validate_memory(bad), change)
        mem = radio.get_memory(2)
        self.set_extra(mem, "contact", 7)
        self.assertEqual(radio.validate_memory(mem), [])
        self.set_extra(mem, "contact", 8)
        self.assertIn("no contact number 8",
                      str(radio.validate_memory(mem)[0]))
        mem.tmode = "Tone"
        self.assertTrue(radio.validate_memory(mem))

    def test_image_round_trip(self):
        radio = self.read(self.fake())
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "opendmr.img")
            radio.save_mmap(path)
            again = self.directory.get_radio_by_image(path)
            self.assertIsInstance(again, self.radio_class)
            self.assertEqual(again.get_memory(1024).name, "Last one")
            self.assertEqual(len(again.zones), 3)

    # Through the bridge, as the app does it

    def run_bridge(self, serial, *arguments):
        output, log = io.StringIO(), io.StringIO()
        argv = ["chirp_bridge.py", "--source", str(chirp_source()),
                "--vendor", str(PYTHON_VENDOR),
                "--newchirp-driver-dir", str(ROOT / "drivers"), *arguments]
        with mock.patch.object(self.bridge, "open_serial",
                               return_value=serial), \
                mock.patch.object(sys, "argv", argv), \
                contextlib.redirect_stdout(output), \
                contextlib.redirect_stderr(log):
            code = self.bridge.main()
        self.assertFalse(code, log.getvalue())
        return json.loads(output.getvalue().strip().splitlines()[-1])

    def test_app_round_trip_with_zone_edit(self):
        fake = self.fake()
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            read = self.run_bridge(
                fake, "download", "--model", MODEL, "--port", "X")
            image = read["imagePath"]
            self.addCleanup(Path(image).unlink)
            by_number = {item["location"]: item for item in read["channels"]}
            edited = by_number[2]
            edited["name"] = "Edited DMR"
            for extra in edited["extras"]:
                if extra["name"] == "contact":
                    extra["value"] = "7"
            mappings = read["mappings"]
            zones = mappings[0]["mappings"]
            zones[1]["name"] = "Digi"
            zones[2]["channelLocations"].append(1)
            zones[3]["name"] = "Fresh"
            zones[3]["channelLocations"] = [8]
            (folder / "c.json").write_text(json.dumps([edited]))
            (folder / "m.json").write_text(json.dumps(mappings))
            self.run_bridge(
                fake, "upload", "--model", MODEL, "--port", "X",
                "--image", image, "--channels", str(folder / "c.json"),
                "--mappings", str(folder / "m.json"))
        self.assertEqual(fake.zones(), [
            (0, "Home", [1, 2, 7, 1024]), (1, "Digi", [2, 4, 5, 8]),
            (3, "Air", [3, 1]), (4, "Fresh", [8])])
        want = bytearray(RECORDS[2])
        want[:16] = b"Edited DMR".ljust(16, b"\xff")
        want[46] = 7
        self.assertEqual(fake.record(2), bytes(want))
        for number in set(RECORDS) - {2}:
            self.assertEqual(fake.record(number), RECORDS[number])


if __name__ == "__main__":
    unittest.main()
