"""Offline protocol and memory-map tests for the read-only Ailunce HD2."""

from collections import deque
import importlib.util
import os
from pathlib import Path
import struct
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"

IMAGE_SIZE = 1065300
OFFSETS = {3: 14, 4: 82, 7: 240, 8: 3442, 11: 201644, 30: 205346,
           32: 206116, 33: 556118}
SIZES = {3: 68, 4: 10, 7: 3202, 8: 198002, 11: 3618, 30: 770,
         32: 350002, 33: 69502}


def crc16(data):
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def frame(body):
    prefix = b"RDTP\x01" + b"\x00" * 7 + struct.pack("<H", len(body)) + body
    crc = crc16(prefix)
    return prefix + bytes([crc & 0xFF, crc >> 8, 0xFF])


def name(text, length):
    return text.encode("ascii").ljust(length, b"\x00")


def channel(name_text, rx, tx, digital=False, bandwidth=1, power=2,
            half=False, rx_tone=0, tx_tone=0, cc=1, slot=0, rx_group=0,
            contact=0x100000, radio_id=1, scan=127, admit=0, squelch=3):
    rec = bytearray(b"\x00" * 64)
    rec[0:14] = name(name_text, 14)
    rec[14] = (1 if digital else 0) << 4
    rec[15] = bandwidth | power << 2
    struct.pack_into("<II", rec, 16, rx, tx)
    struct.pack_into(">H", rec, 24, rx_tone)
    rec[26] = squelch
    struct.pack_into(">H", rec, 27, tx_tone)
    rec[29] = admit << 6 | 10
    rec[30] = 1 if half else 0
    rec[32] = scan
    rec[37] = cc | slot << 4
    rec[38] = rx_group
    rec[39:42] = contact.to_bytes(3, "big")
    rec[42] = radio_id
    return bytes(rec)


def list_block(size, max_count, rec_size, entries):
    """entries: [(slot, record)] in list order."""
    block = bytearray(b"\xFF" * size)
    struct.pack_into("<H", block, 0, len(entries))
    base = 2 + 2 * max_count
    for i, (slot, record) in enumerate(entries):
        struct.pack_into("<H", block, 2 + 2 * i, slot)
        block[base + slot * rec_size:base + slot * rec_size + len(record)] = (
            record)
    return bytes(block)


def zone(zone_name, members, rec=48):
    record = bytearray(b"\xFF" * rec)
    record[0:14] = name(zone_name, 14)
    struct.pack_into("<H", record, 14, len(members))
    for k, member in enumerate(members):
        struct.pack_into("<H", record, 16 + 2 * k, member)
    return bytes(record)


CTCSS_885 = 0x4000 | 885           # CTCSS 88.5 Hz
DCS_023_I = 0xC000 | 0o23          # DCS 023 inverted
DCS_754_N = 0x8000 | 0o754


def sample_blocks(massios=False):
    channels = [
        (0, channel("REPEATER", 146940000, 146340000, rx_tone=0,
                    tx_tone=CTCSS_885, bandwidth=3, power=2, scan=0)),
        (1, channel("DMR TG91", 439500000, 434500000, digital=True, cc=7,
                    slot=1, rx_group=2, contact=1, radio_id=2, power=0)),
        # List order differs from the slot: channel 41 is the third entry.
        (40, channel("FRS 1", 462562500, 462562500, rx_tone=DCS_023_I,
                     tx_tone=DCS_754_N, bandwidth=1, half=True, admit=3)),
        (2, channel("ADDR BOOK", 438000000, 438000000, digital=True,
                    contact=(1 << 19) | 41)),
    ]
    rec = 80 if massios else 48
    zones = bytearray(b"\xFF" * 3202)
    zone_list = [("HOME", [0, 40]),
                 ("DMR", [1, 2] + ([0] * 17 if massios else []))]
    struct.pack_into("<H", zones, 0, len(zone_list))
    for i, (zone_name, members) in enumerate(zone_list):
        struct.pack_into("<H", zones, 2 + 2 * i, i)
        zones[130 + i * rec:130 + (i + 1) * rec] = zone(zone_name, members,
                                                       rec)
    info = bytearray(b"\x00" * 68)
    info[0:16] = name("HD2-P-0000000000", 16)
    version = bytes([1, 1, 3, 1, 9]) + b"\xFF" * 5
    scans = list_block(3618, 16, 224, [(0, name("SCAN A", 14))])
    ids = list_block(770, 32, 22, [(0, name("Main", 16)),
                                   (1, name("Second", 16))])
    contacts = list_block(350002, 5000, 68, [
        (0, name("Local", 16) + b"\x00\x09\x00\x00"),
        (1, name("Worldwide", 16) + b"\x00\x5B\x00\x00"),
    ])
    groups = list_block(69502, 250, 276, [(0, name("Group A", 16)),
                                          (1, name("Group B", 16))])
    return {
        3: bytes(info), 4: version, 7: bytes(zones),
        8: list_block(198002, 3000, 64, channels), 11: scans, 30: ids,
        32: contacts, 33: groups,
    }


def image_from(blocks):
    image = bytearray(b"\xFF" * IMAGE_SIZE)
    for data_type, data in blocks.items():
        image[OFFSETS[data_type]:OFFSETS[data_type] + len(data)] = data
    return bytes(image)


class FakeHD2:
    """Answers the RDTP requests the official CPS sends."""

    def __init__(self, blocks, ident=b"HD2  ", drop=(), corrupt=()):
        self.blocks = blocks
        self.ident = ident
        self.drop = set(drop)
        self.corrupt = set(corrupt)
        self.writes = []
        self.out = deque()
        self.timeout = 1
        self.reads = []

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        self.assert_frame(data)
        body = data[14:-3]
        if body[:6] == b"\x00\x00\x00\x00\x01\x00":
            self.out.append(frame(b"\x00\x01\x00\x00\x00\x00"
                                  + self.ident.ljust(32, b"\x00")))
            return len(data)
        data_type, code = body[0], body[1]
        if code == 0:
            return len(data)
        page = struct.unpack_from("<H", body, 6)[0]
        self.reads.append((data_type, page))
        key = (data_type, page, self.reads.count((data_type, page)))
        if key in self.drop:
            return len(data)
        block = self.blocks[data_type]
        total = max(1, -(-len(block) // 1024))
        payload = block[page * 1024:(page + 1) * 1024]
        reply = frame(bytes([data_type, 3]) + struct.pack("<HH", page, total)
                      + payload)
        if key in self.corrupt:
            reply = reply[:-3] + bytes([reply[-3] ^ 0xFF]) + reply[-2:]
        self.out.append(reply)
        return len(data)

    @staticmethod
    def assert_frame(data):
        assert data[:4] == b"RDTP", data[:16]
        length = struct.unpack_from("<H", data, 12)[0]
        assert len(data) == 14 + length + 3
        crc = crc16(data[:-3])
        assert data[-3:] == bytes([crc & 0xFF, crc >> 8, 0xFF])

    def read(self, size):
        if not self.out:
            return b""
        data = self.out.popleft()
        if len(data) > size:
            self.out.appendleft(data[size:])
            data = data[:size]
        return data


class AilunceHD2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_chirp_bridge_hd2", ROOT / "scripts/chirp_bridge.py")
        bridge = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = bridge
        spec.loader.exec_module(bridge)
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.cls = cls.directory.get_radio("Ailunce_HD2")
        cls.module = sys.modules[cls.cls.__module__]
        from chirp import errors, memmap
        cls.errors = errors
        cls.memmap = memmap

    def setUp(self):
        self._saved = (self.module.READ_WAIT, self.module.HANDSHAKE_WAIT,
                       self.module.HANDSHAKE_TRIES)
        self.module.READ_WAIT = 0.05
        self.module.HANDSHAKE_WAIT = 0.05
        self.module.HANDSHAKE_TRIES = 3

    def tearDown(self):
        (self.module.READ_WAIT, self.module.HANDSHAKE_WAIT,
         self.module.HANDSHAKE_TRIES) = self._saved

    def _download(self, fake):
        radio = self.cls(fake)
        radio.status_fn = None
        radio.sync_in()
        return radio

    def _loaded(self, blocks):
        radio = self.cls(None)
        radio._mmap = self.memmap.MemoryMapBytes(image_from(blocks))
        radio.process_mmap()
        return radio

    def test_registered_experimental_and_read_only(self):
        self.assertEqual((self.cls.VENDOR, self.cls.MODEL), ("Ailunce", "HD2"))
        self.assertTrue(self.cls.NEWCHIRP_WRITE_DISABLED)
        self.assertEqual(self.cls.BAUD_RATE, 115200)
        self.assertIn("read-only", self.cls.get_prompts().experimental)
        rf = self.cls(None).get_features()
        self.assertEqual(rf.memory_bounds, (1, 3000))
        self.assertEqual([str(p) for p in rf.valid_power_levels],
                         ["Extra Low", "Low", "Middle", "High"])

    def test_frames_match_the_official_cps(self):
        self.assertEqual(self.module.crc16(b"123456789"), 0xBB3D)
        hs = self.module.handshake_frame()
        # 14 header + 6 command + 32 radio id + 9 password field + 3.
        self.assertEqual(len(hs), 64)
        self.assertEqual(hs[12:14], b"\x2f\x00")
        self.assertEqual(hs[14:20], b"\x00\x00\x00\x00\x01\x00")
        self.assertEqual(hs[20:52], b"HD2  " + b"\x00" * 27)
        self.assertEqual(hs[52:61], b"\x00" * 9)
        FakeHD2.assert_frame(hs)
        read = self.module.read_frame(8, 0x0102)
        self.assertEqual(read[12:22],
                         b"\x08\x00\x08\x02\x00\x00\x01\x00\x02\x01")
        FakeHD2.assert_frame(read)
        self.assertEqual(self.module.end_frame()[14:22],
                         b"\x6f\x00\x00\x00\x01\x00\x00\x00")

    def test_download_reads_only_and_ends_the_session(self):
        fake = FakeHD2(sample_blocks())
        radio = self._download(fake)
        self.assertEqual(radio.get_memory(1).name, "REPEATER")
        bodies = [w[14:-3] for w in fake.writes]
        self.assertEqual(bodies[0][:6], b"\x00\x00\x00\x00\x01\x00")
        self.assertEqual(bodies[-1], b"\x6f\x00\x00\x00\x01\x00\x00\x00")
        for body in bodies[1:-1]:
            self.assertEqual(len(body), 8)          # read requests only
            self.assertEqual(body[1:6], b"\x02\x00\x00\x01\x00")
        types = [t for t, _p in fake.reads]
        self.assertEqual(sorted(set(types)), [3, 4, 7, 8, 11, 30, 32, 33])
        self.assertNotIn(6, types)                  # settings / passwords
        self.assertNotIn(35, types)                 # encryption keys
        # Channel pages 0-5 hold the index; slot 40 ends in page 8.
        self.assertEqual([p for t, p in fake.reads if t == 8],
                         list(range(9)))
        # Contacts: index (10 pages) plus slot 1.
        self.assertEqual([p for t, p in fake.reads if t == 32],
                         list(range(10)))
        self.assertEqual([p for t, p in fake.reads if t == 7],
                         list(range(4)))

    def test_channel_fields(self):
        radio = self._loaded(sample_blocks())
        rpt = radio.get_memory(1)
        self.assertEqual((rpt.freq, rpt.duplex, rpt.offset, rpt.mode),
                         (146940000, "-", 600000, "FM"))
        self.assertEqual((rpt.tmode, rpt.rtone), ("Tone", 88.5))
        self.assertEqual(str(rpt.power), "High")
        extra = {s.get_name(): str(s.value) for s in rpt.extra}
        self.assertEqual(extra["scan_list"], "1: SCAN A")
        self.assertEqual(extra["squelch"], "3")

        dmr = radio.get_memory(2)
        self.assertEqual((dmr.mode, dmr.duplex, str(dmr.power)),
                         ("DMR", "-", "Low"))
        extra = {s.get_name(): str(s.value) for s in dmr.extra}
        self.assertEqual(extra["color_code"], "7")
        self.assertEqual(extra["time_slot"], "2")
        self.assertEqual(extra["tx_contact"], "Worldwide")
        self.assertEqual(extra["rx_group"], "2: Group B")
        self.assertEqual(extra["radio_id"], "2: Second")
        self.assertEqual(extra["scan_list"], "Off")

        frs = radio.get_memory(41)
        self.assertEqual((frs.mode, str(frs.power)), ("NFM", "Extra Low"))
        self.assertEqual((frs.tmode, frs.cross_mode, frs.dtcs, frs.rx_dtcs),
                         ("Cross", "DTCS->DTCS", 754, 23))
        self.assertEqual(frs.dtcs_polarity, "NR")
        extra = {s.get_name(): str(s.value) for s in frs.extra}
        self.assertEqual(extra["tx_admit"], "Receive only")

        book = radio.get_memory(3)
        extra = {s.get_name(): str(s.value) for s in book.extra}
        self.assertEqual(extra["tx_contact"], "Address book #42")
        self.assertTrue(radio.get_memory(4).empty)
        self.assertTrue(radio.get_memory(3000).empty)

    def test_non_standard_tone_is_reported_not_guessed(self):
        blocks = sample_blocks()
        odd = channel("ODD", 146520000, 146520000, rx_tone=0x4000 | 1878,
                      tx_tone=0x8000 | 0xB57)
        blocks[8] = list_block(198002, 3000, 64, [(0, odd)])
        mem = self._loaded(blocks).get_memory(1)
        self.assertEqual(mem.tmode, "")
        extra = {s.get_name(): str(s.value) for s in mem.extra}
        self.assertEqual(extra["odd_tones"], "RX 187.8 Hz, TX D5527N")

    def test_zones_follow_the_index_table(self):
        radio = self._loaded(sample_blocks())
        model = radio.get_bank_model()
        self.assertEqual([b.get_name() for b in model.get_mappings()],
                         ["HOME", "DMR"])
        self.assertEqual(
            [m.number for m in model.get_mapping_memories(
                model.get_mappings()[0])], [1, 41])
        self.assertEqual(
            [b.get_name() for b in model.get_memory_mappings(
                radio.get_memory(2))], ["DMR"])
        self.assertEqual(radio._zone_layout()[0], "stock")
        settings = {s.get_name(): str(s.value)
                    for group in radio.get_settings() for s in group}
        self.assertEqual(settings["firmware"], "V3.1.9")

    def test_massios_zone_layout_is_detected(self):
        radio = self._loaded(sample_blocks(massios=True))
        self.assertEqual(radio._zone_layout()[0], "MassiOS 32-channel")
        zones = radio._zones()
        self.assertEqual(zones[0], ("HOME", [1, 41]))
        self.assertEqual(len(zones[1][1]), 19)

    def test_dropped_and_corrupt_replies_are_retried(self):
        fake = FakeHD2(sample_blocks(), drop={(8, 2, 1)},
                       corrupt={(7, 0, 1)})
        radio = self._download(fake)
        self.assertEqual(fake.reads.count((8, 2)), 2)
        self.assertEqual(fake.reads.count((7, 0)), 2)
        self.assertEqual(radio.get_memory(41).name, "FRS 1")

    def test_password_and_wrong_model_are_refused(self):
        fake = FakeHD2(sample_blocks(), ident=b"\x01")
        with self.assertRaisesRegex(self.errors.RadioError, "password"):
            self._download(fake)
        self.assertEqual(fake.reads, [])
        fake = FakeHD2(sample_blocks(), ident=b"RB48D")
        with self.assertRaisesRegex(self.errors.RadioError, "RB48D"):
            self._download(fake)
        self.assertEqual(fake.reads, [])

    def test_no_answer_gives_a_clear_error(self):
        class Silent(FakeHD2):
            def write(self, data):
                self.writes.append(bytes(data))
                return len(data)
        fake = Silent(sample_blocks())
        with self.assertRaisesRegex(self.errors.RadioError, "No answer"):
            self._download(fake)
        self.assertEqual(len(fake.writes), 3)

    def test_write_paths_are_refused_before_any_radio_io(self):
        fake = FakeHD2(sample_blocks())
        radio = self._download(fake)
        count = len(fake.writes)
        with self.assertRaisesRegex(self.errors.RadioError, "not enabled"):
            radio.sync_out()
        with self.assertRaisesRegex(self.errors.RadioError, "read-only"):
            radio.set_memory(radio.get_memory(1))
        self.assertEqual(len(fake.writes), count)

    def test_raw_image_files_match(self):
        image = image_from(sample_blocks())
        self.assertTrue(self.cls.match_model(image, "hd2.bin"))
        self.assertFalse(self.cls.match_model(image[:-1], "hd2.bin"))

    @unittest.skipUnless(os.environ.get("NEWCHIRP_HD2_SAMPLE"),
                         "set NEWCHIRP_HD2_SAMPLE to a local HD2 read")
    def test_local_sample_read(self):
        """Owner-sent reads stay local; this only runs when one is given."""
        data = Path(os.environ["NEWCHIRP_HD2_SAMPLE"]).read_bytes()
        radio = self.cls(None)
        radio._mmap = self.memmap.MemoryMapBytes(data)
        radio.process_mmap()
        for number in radio._channels():
            memory = radio.get_memory(number)
            extra = {s.get_name() for s in memory.extra}
            self.assertNotIn("odd_tones", extra, number)


if __name__ == "__main__":
    unittest.main()
