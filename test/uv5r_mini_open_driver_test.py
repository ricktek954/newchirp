"""Offline checks for the Open UV-5R Mini firmware profile.

The fake radio follows Open UV-5R Mini's src/app/program.c (release
v1.0.26): PROGRAMCOLORPROU -> 0x06, F -> 16 bytes, M -> "5RMINI  +L" and
5 bytes, SEND! -> 0x06, R/W frames scrambled with the "CO 7" key, 0x15
for a refused write, the 0xC000 write emptying the zone sector. These
are source-derived tests only; they say nothing about a physical radio.
"""

import binascii
from collections import deque
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"

IDENT = b"PROGRAMCOLORPROU"
SEND = (b"\x53\x45\x4E\x44\x21\x05\x0D\x01\x01\x01\x04\x11\x08\x05"
        b"\x0D\x0D\x01\x11\x0F\x09\x12\x09\x10\x04\x00")
KEY = b"CO 7"


def scramble(data):
    """program.c scramble(); its own inverse."""
    out = bytearray()
    for i, x in enumerate(data):
        k = KEY[i & 3]
        if k == 0x20 or x in (0, 0xFF, k, k ^ 0xFF):
            out.append(x)
        else:
            out.append(x ^ k)
    return bytes(out)


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_uv5r_mini_open",
        ROOT / "scripts/chirp_bridge.py",
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class FakeOpenMini:
    """Enough of program.c's command loop for the CHIRP walk."""

    SECTOR = 0x1000

    def __init__(self, open_firmware=True, refuse_writes=False,
                 stock=False):
        self.timeout = 1
        self.port = "/dev/cu.fake"
        self.flash = bytearray(b"\xFF" * 0x10000)
        self.open_firmware = open_firmware
        self.refuse_writes = refuse_writes
        # Stock NRF V0.27 (radio read 2027-01-01): the same M text as the
        # replacement firmware, but R is not answered before SEND!.
        self.stock = stock
        self.sent = False
        self.writes = []
        self.reads = []
        self._rx = deque()
        self._buf = b""
        self._session = False
        self.ends = 0

    def idle_timeout(self):
        """3 s of silence: program.c leaves the session."""
        self._session = False
        self._buf = b""

    # --- program.c ranges ---------------------------------------------
    @staticmethod
    def readable(a, n):
        return (a + n <= 0x8000 or (0xA000 <= a and a + n <= 0xB000)
                or (0xC000 <= a and a + n <= 0xD000)
                or (a == 0x8000 and n <= 64) or (a == 0x9000 and n <= 64))

    def write(self, data):
        self._buf += bytes(data)
        self._process()
        return len(data)

    def _reply(self, data):
        self._rx.extend(data)

    def _process(self):
        while True:
            if not self._session:
                if IDENT in self._buf:
                    self._buf = self._buf.split(IDENT, 1)[1]
                    self._session = True
                    self.sent = False
                    self._reply(b"\x06")
                    continue
                return
            if not self._buf:
                return
            cmd = self._buf[:1]
            if cmd == b"F":
                self._buf = self._buf[1:]
                self._reply(b"\x00" * 16)
            elif cmd == b"M":
                self._buf = self._buf[1:]
                if self.open_firmware:
                    self._reply(b"5RMINI  +L" + b"\x01\x02\x03\x04\x05")
                else:
                    self._reply(b"\xA5\x5A\x10\x20\x30\x40" + b"\x00" * 9)
            elif self._buf.startswith(SEND):
                self._buf = self._buf[len(SEND):]
                self.sent = True
                self._reply(b"\x06")
            elif cmd == b"R":
                if len(self._buf) < 4:
                    return
                a = self._buf[1] << 8 | self._buf[2]
                n = self._buf[3]
                self._buf = self._buf[4:]
                if self.stock and not self.sent:
                    continue
                self.reads.append(a)
                if self.readable(a, n):
                    data = bytes(self.flash[a:a + n])
                else:
                    data = b"\xFF" * n
                self._reply(b"R" + bytes([a >> 8, a & 0xFF, n])
                            + scramble(data))
            elif cmd == b"W":
                if len(self._buf) < 4:
                    return
                n = self._buf[3]
                if len(self._buf) < 4 + n:
                    return
                a = self._buf[1] << 8 | self._buf[2]
                data = scramble(self._buf[4:4 + n])
                self._buf = self._buf[4 + n:]
                self.writes.append((a, n))
                if self.refuse_writes or not self.readable(a, n):
                    self._reply(b"\x15")
                    continue
                if a == 0xC000:
                    self.flash[0xC000:0xD000] = b"\xFF" * self.SECTOR
                self.flash[a:a + n] = data
                self._reply(b"\x06")
            elif cmd == b"E":
                self._buf = self._buf[1:]
                self._session = False
                self.ends += 1
            else:
                self._buf = self._buf[1:]

    def read(self, size=1):
        out = bytearray()
        while self._rx and len(out) < size:
            out.append(self._rx.popleft())
        return bytes(out)

    def reset_input_buffer(self):
        self._rx.clear()

    def log(self, _message):
        pass


def _zone_table(zones):
    """An MMZ1 v1 table built independently (binascii.crc_hqx = XMODEM)."""
    sector = bytearray(b"\xFF" * 0x1000)
    head = bytearray(64)
    head[0:4] = b"MMZ1"
    head[4] = 1
    head[5] = len(zones)
    head[8:10] = (999).to_bytes(2, "little")
    names = b""
    bits = b""
    for name, members in zones:
        entry = bytearray(16)
        entry[:len(name)] = name.encode()
        entry[12:14] = len(members).to_bytes(2, "little")
        names += entry
        bitmap = bytearray(128)
        for n in members:
            bitmap[n >> 3] |= 1 << (n & 7)
        bits += bitmap
    crc = binascii.crc_hqx(bytes(head[:62]) + names + bits, 0)
    head[62:64] = crc.to_bytes(2, "little")
    sector[0:64] = head
    for z in range(len(zones)):
        sector[0x200 + 16 * z:0x210 + 16 * z] = names[16 * z:16 * z + 16]
        sector[0x400 + 128 * z:0x480 + 128 * z] = bits[128 * z:128 * z + 128]
    return bytes(sector)


def _channel(rx_hz, name):
    rec = bytearray(32)
    digits = "%08d" % (rx_hz // 10)
    bcd = bytes(int(digits[i:i + 2], 16) for i in range(0, 8, 2))[::-1]
    rec[0:4] = bcd
    rec[4:8] = bcd
    rec[8:12] = b"\x00" * 4
    rec[20:20 + len(name)] = name.encode()
    return bytes(rec)


class UV5RMiniOpenDriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.bridge = bridge
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio(
            "Baofeng_UV-5R_Mini_Open_FW")
        cls.module = sys.modules[cls.radio_class.__module__]

    def _radio(self, serial):
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None
        return radio

    def _sync_in(self, serial):
        radio = self._radio(serial)
        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()
        return radio

    def _seeded(self, **kwargs):
        fake = FakeOpenMini(**kwargs)
        fake.flash[0:32] = _channel(146520000, "CALL")
        fake.flash[32:64] = _channel(446000000, "PMR1")
        fake.flash[0xC000:0xD000] = _zone_table([("Local", {0, 1}),
                                                  ("UHF", {1})])
        return fake

    def test_registered_as_supported_open_fw_variant(self):
        self.assertEqual(self.radio_class.VARIANT, "Open FW")
        # Core read/write hardware-confirmed 2026-12-24.
        self.assertFalse(self.radio_class.get_prompts().experimental)
        stock = self.directory.get_radio("Baofeng_UV-5R_Mini")
        self.assertIsNot(stock, self.radio_class)

    def test_download_reads_stock_ranges_then_zone_sector(self):
        fake = self._seeded()
        radio = self._sync_in(fake)
        self.assertEqual(len(radio.get_mmap()), 0x9240)
        self.assertEqual(fake.reads[0], 0x0000)
        self.assertEqual(fake.reads[-1], 0xCFC0)
        self.assertIn(0x9000, fake.reads)
        self.assertIn(0xA1C0 - 0x40, fake.reads)
        self.assertFalse(fake.writes)
        mem = radio.get_memory(1)
        self.assertEqual(mem.freq, 146520000)
        self.assertEqual(mem.name.strip(), "CALL")

    def test_zones_decode_as_multi_membership_banks(self):
        radio = self._sync_in(self._seeded())
        model = radio.get_bank_model()
        mappings = model.get_mappings()
        self.assertEqual(len(mappings), 24)
        self.assertEqual(mappings[0].get_name(), "Local")
        self.assertEqual(mappings[1].get_name(), "UHF")
        self.assertEqual(mappings[2].get_name(), "Zone 3")
        in_zones = model.get_memory_mappings(radio.get_memory(2))
        self.assertEqual([m.get_index() for m in in_zones], [0, 1])

    def test_stock_firmware_is_refused_before_any_block_moves(self):
        fake = self._seeded(open_firmware=False)
        radio = self._radio(fake)
        with mock.patch("time.sleep", return_value=None):
            with self.assertRaisesRegex(Exception, "not running Open"):
                radio.sync_in()
        self.assertFalse(fake.reads)
        radio = self._sync_in(self._seeded())
        fake.idle_timeout()                 # the refused read's session
        radio.pipe = fake
        with mock.patch("time.sleep", return_value=None):
            with self.assertRaisesRegex(Exception, "not running Open"):
                radio.sync_out()
        self.assertFalse(fake.writes)

    def test_stock_radio_with_the_same_model_text_is_refused(self):
        """A stock NRF V0.27 radio also answers M with 5RMINI  +L."""
        for direction in ("in", "out"):
            fake = self._seeded(stock=True)
            radio = self._sync_in(self._seeded())
            radio.pipe = fake
            with mock.patch("time.sleep", return_value=None):
                with self.assertRaisesRegex(Exception, "not running Open"):
                    getattr(radio, "sync_" + direction)()
            self.assertFalse(fake.reads)
            self.assertFalse(fake.writes)

    def test_unchanged_upload_writes_back_identical_flash(self):
        fake = self._seeded()
        fake.flash[0xCF00:0xCF10] = b"MMZS-keep-me-ok!"
        before = bytes(fake.flash)
        radio = self._sync_in(fake)
        with mock.patch("time.sleep", return_value=None):
            radio.sync_out()
        self.assertEqual(bytes(fake.flash), before)
        addrs = [a for a, _n in fake.writes]
        self.assertEqual(addrs, sorted(addrs))
        self.assertTrue(all(fake.readable(a, n) for a, n in fake.writes))
        self.assertEqual(addrs[-64], 0xC000)

    def test_zone_edit_builds_a_table_the_firmware_accepts(self):
        fake = self._seeded()
        radio = self._sync_in(fake)
        model = radio.get_bank_model()
        zones = model.get_mappings()
        model.add_memory_to_mapping(radio.get_memory(1), zones[2])
        model.get_mappings()[2].set_name("Simplex")
        model.remove_memory_from_mapping(radio.get_memory(2),
                                         model.get_mappings()[0])
        with mock.patch("time.sleep", return_value=None):
            radio.sync_out()
        expected = _zone_table([("Local", {0}), ("UHF", {1}),
                                ("Simplex", {0})])
        self.assertEqual(bytes(fake.flash[0xC000:0xC040]), expected[:64])
        self.assertEqual(bytes(fake.flash[0xC200:0xC230]),
                         expected[0x200:0x230])
        self.assertEqual(bytes(fake.flash[0xC400:0xC580]),
                         expected[0x400:0x580])
        self.assertEqual(
            self.module.parse_zone_table(fake.flash[0xC000:0xD000]),
            [("Local", {0}), ("UHF", {1}), ("Simplex", {0})])

    def test_saved_radio_file_keeps_new_zone_when_reopened(self):
        """Forum report 2026-12-27: zones were gone after saving to disk."""
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            image = folder / "radio.img"
            self._sync_in(self._seeded()).save_mmap(str(image))
            before = image.read_bytes()
            radio = self.directory.get_radio_by_image(str(image))
            channels, _undecoded = self.bridge.list_channels(radio)
            channels[0]["name"] = "EDITED"
            mappings = self.bridge.mapping_payload(radio)
            mappings[0]["mappings"][2]["name"] = "Simplex"
            mappings[0]["mappings"][2]["channelLocations"] = [1, 2]
            (folder / "c.json").write_text(json.dumps(channels))
            (folder / "m.json").write_text(json.dumps(mappings))
            result = self.bridge.save_image_copy(
                self.directory, SimpleNamespace(
                    model="Baofeng_UV-5R_Mini_Open_FW", zone=None,
                    image=str(image), output=str(folder / "saved.img"),
                    channels=str(folder / "c.json"), cleared="3,4",
                    mappings=str(folder / "m.json")))
            self.assertEqual(result["skipped"], [])
            self.assertEqual(image.read_bytes(), before)
            reopened = self.directory.get_radio_by_image(
                str(folder / "saved.img"))
            self.assertIsInstance(reopened, self.radio_class)
            self.assertEqual(reopened.get_memory(1).name.strip(), "EDITED")
            self.assertEqual(
                reopened.get_zones(),
                [("Local", {0, 1}), ("UHF", {1}), ("Simplex", {0, 1})])

    def test_each_operation_ends_the_session(self):
        fake = self._seeded()
        radio = self._sync_in(fake)
        self.assertEqual(fake.ends, 1)
        with mock.patch("time.sleep", return_value=None):
            radio.sync_out()
        self.assertEqual(fake.ends, 2)

    def test_hello_inside_an_open_session_waits_and_retries(self):
        fake = self._seeded()
        fake.write(IDENT)                   # a session left open
        fake.read(1)
        sleeps = []

        def sleep(seconds):
            sleeps.append(seconds)
            if seconds >= 3:
                fake.idle_timeout()

        radio = self._radio(fake)
        with mock.patch("time.sleep", side_effect=sleep):
            radio.sync_in()
        self.assertIn(self.module.IDLE_END_S, sleeps)
        self.assertEqual(len(radio.get_mmap()), 0x9240)
        self.assertFalse(fake.writes)

    def test_invalid_table_reads_as_no_zones(self):
        fake = self._seeded()
        fake.flash[0xC03E] ^= 0x01          # break the CRC
        radio = self._sync_in(fake)
        names = [m.get_name() for m in radio.get_bank_model().get_mappings()]
        self.assertEqual(names[0], "Zone 1")
        self.assertEqual(radio.get_zones(), [])

    def test_zone_names_follow_firmware_rules(self):
        enc = self.module.encode_zone_name
        self.assertEqual(enc("A very long zone name", 0), b"A very long")
        self.assertEqual(enc("", 4), b"Zone 5")
        self.assertEqual(enc("Caf\u00e9", 0), b"Caf?")

    def test_refused_write_reports_settings_saving(self):
        fake = self._seeded()
        radio = self._sync_in(fake)
        fake.refuse_writes = True
        with mock.patch("time.sleep", return_value=None):
            with self.assertRaisesRegex(Exception, "refused the write"):
                radio.sync_out()
        self.assertEqual(len(fake.writes), 1)

    def test_stock_image_loads_with_empty_zone_sector(self):
        radio = self._sync_in(self._seeded())
        stock_image = radio.get_mmap().get_packed()[:0x8240]
        from chirp import memmap
        other = self.radio_class(memmap.MemoryMapBytes(stock_image))
        self.assertEqual(len(other.get_mmap()), 0x9240)
        self.assertEqual(other.get_zones(), [])
        self.assertEqual(other.get_memory(1).freq, 146520000)


if __name__ == "__main__":
    unittest.main()
