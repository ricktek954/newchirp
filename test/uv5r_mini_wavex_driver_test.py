"""Offline checks for the WaveX Mini firmware profile (UV-5R Mini).

The fake radio follows WaveX Mini 1.0.7 (c7329e57): prog.c for the stock
commands (0xC000 reads as FF and refuses writes) and proglink.c for the
``X`` commands. Set NEWCHIRP_WAVEX_HOST to WaveX's own compiled
tests/host prog_host to run the same read and write against the real
firmware code. Neither says anything about a physical radio.
"""

import binascii
import importlib.util
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from chirp_test_source import chirp_source
from uv5r_mini_open_driver_test import (
    FakeOpenMini, _channel, _load_bridge, _zone_table, scramble)

ROOT = Path(__file__).resolve().parent.parent
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _crc(data):
    return binascii.crc_hqx(bytes(data), 0).to_bytes(2, "little")


class FakeWaveX(FakeOpenMini):
    def __init__(self, battery=84, memory_ok=True, caps=0x3F, **kwargs):
        super().__init__(**kwargs)
        self.battery, self.memory_ok, self.caps = battery, memory_ok, caps
        self.staged = None
        self.commits = 0
        self.link_requests = []
        self.refuse_commit = False
        self.drop_block_acks = 0

    @staticmethod
    def readable(a, n):
        return (a + n <= 0x8000 or (0xA000 <= a and a + n <= 0xB000)
                or (a == 0x8000 and n == 64) or (a == 0x9000 and n == 64))

    def _process(self):
        while self._session and self._buf[:1] == b"X":
            if len(self._buf) < 9:
                return
            op, area = self._buf[1], self._buf[2]
            off = int.from_bytes(self._buf[3:7], "little")
            n = int.from_bytes(self._buf[7:9], "little")
            body = 9 + (n if op == 2 else 0)
            if len(self._buf) < body + 2:
                return
            frame, crc = self._buf[:body], self._buf[body:body + 2]
            self._buf = self._buf[body + 2:]
            self.link_requests.append((op, area, off, n))
            if _crc(frame) != crc or n > 512:
                self._reply(b"\x15")
            elif op == 0:
                data = (b"WXM2" + b"1.0.7".ljust(16, b"\0")
                        + self.caps.to_bytes(4, "little") + b"\x01\0\0\0"
                        + b"\x01\x02\x03\x04")
                self._data(b"X\0\0" + bytes(4) + b"\x20\0", data)
            elif op == 1 and area in (2, 11):
                src = (self.flash[0xC000:0xD000] if area == 2 else
                       bytes([self.battery, 0xFA, 2, 0xFF, 0xFF, 0x29, 0x48,
                              int(self.memory_ok)]))
                self._data(frame, bytes(src[off:off + n]))
            elif op == 2 and area == 2:
                if off == 0:
                    self.staged = b""
                if self.staged is None or off != len(self.staged):
                    self._reply(b"\x15")
                    continue
                self.staged += frame[9:]
                if self.drop_block_acks:
                    self.drop_block_acks -= 1
                    continue
                self._reply(b"\x06")
            elif op == 3 and area == 2:
                good = (self.staged is not None and off == 4096
                        and len(self.staged) == 4096
                        and not self.refuse_commit)
                if good:
                    self.flash[0xC000:0xD000] = self.staged
                    self.commits += 1
                self.staged = None
                self._reply(b"\x06" if good else b"\x15")
            else:
                self._reply(b"\x15")
        super()._process()
        if self._session and self._buf[:1] == b"X":
            self._process()

    def _data(self, head, data):
        self._reply(head + data + _crc(head + data))


class HostRadio:
    """WaveX's prog.c and proglink.c compiled for this computer."""

    def __init__(self, program, flash):
        self.folder = tempfile.TemporaryDirectory()
        self.output = Path(self.folder.name) / "out.bin"
        source = Path(self.folder.name) / "in.bin"
        source.write_bytes(bytes(flash).ljust(0x200000, b"\xFF"))
        self.process = subprocess.Popen(
            [program, str(source), str(self.output)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
            env={**os.environ, "WX_X": "1"})
        self.timeout = 1.5
        self.port = "/dev/cu.fake"

    def write(self, data):
        self.process.stdin.write(bytes(data))
        return len(data)

    def read(self, size=1):
        out = b""
        end = time.monotonic() + self.timeout
        while len(out) < size:
            left = end - time.monotonic()
            if left <= 0 or not select.select(
                    [self.process.stdout], [], [], left)[0]:
                break
            out += os.read(self.process.stdout.fileno(), size - len(out))
        return out

    def log(self, _message):
        pass

    def finish(self):
        time.sleep(0.1)
        self.process.stdin.close()
        code = self.process.wait(10)
        self.process.stdout.close()
        flash = self.output.read_bytes()
        self.folder.cleanup()
        return code, flash


class UV5RMiniWaveXDriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = _load_bridge().load_chirp(
            str(chirp_source()), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio("Baofeng_UV-5R_Mini_WaveX")
        cls.open_class = cls.directory.get_radio(
            "Baofeng_UV-5R_Mini_Open_FW")
        cls.module = sys.modules[cls.radio_class.__module__]
        cls.openfw = cls.module.openfw

    def _sync(self, serial, direction, radio=None, radio_class=None):
        if radio is None:
            radio = (radio_class or self.radio_class)(serial)
        radio.pipe = serial
        radio.status_fn = lambda _status: None
        with mock.patch("time.sleep", return_value=None):
            getattr(radio, "sync_" + direction)()
        return radio

    def _flash(self):
        flash = bytearray(b"\xFF" * 0x10000)
        flash[0:32] = _channel(146520000, "CALL")
        flash[32:64] = _channel(446000000, "PMR1")
        flash[0xC000:0xD000] = _zone_table(
            [("Local", {0, 1}), ("UHF", {1})])
        return flash

    def _seeded(self, **kwargs):
        fake = FakeWaveX(**kwargs)
        fake.flash[:] = self._flash()
        return fake

    def _with_scan_sets(self, flash, zones, sets):
        flash[0xC000:0xD000] = self.module.build_scan_sets(
            flash[0xC000:0xD000], zones, sets)

    def test_registered_as_experimental_and_shares_the_zone_model(self):
        self.assertEqual(self.radio_class.VARIANT, "WaveX")
        self.assertTrue(self.radio_class.get_prompts().experimental)
        self.assertTrue(issubclass(self.radio_class, self.open_class))

    def test_read_gets_channels_and_zones(self):
        fake = self._seeded()
        radio = self._sync(fake, "in")
        self.assertEqual(len(radio.get_mmap()), 0x9240)
        self.assertEqual(radio.get_memory(1).name.strip(), "CALL")
        self.assertEqual(radio.get_zones(),
                         [("Local", {0, 1}), ("UHF", {1})])
        self.assertFalse(fake.writes)
        self.assertFalse([a for a in fake.reads if a >= 0xB000])
        self.assertEqual(fake.ends, 1)

    def test_unchanged_write_leaves_flash_identical_and_skips_zones(self):
        fake = self._seeded()
        before = bytes(fake.flash)
        radio = self._sync(fake, "in")
        self._sync(fake, "out", radio)
        self.assertEqual(bytes(fake.flash), before)
        self.assertEqual(fake.commits, 0)
        self.assertTrue(all(fake.readable(a, n) for a, n in fake.writes))

    def test_zone_edit_is_committed_and_lost_answer_is_retried(self):
        fake = self._seeded()
        radio = self._sync(fake, "in")
        model = radio.get_bank_model()
        model.add_memory_to_mapping(radio.get_memory(1),
                                    model.get_mappings()[2])
        fake.drop_block_acks = 1
        self._sync(fake, "out", radio)
        self.assertEqual(fake.commits, 1)
        self.assertEqual(
            self.openfw.parse_zone_table(fake.flash[0xC000:0xD000]),
            [("Local", {0, 1}), ("UHF", {1}), ("Zone 3", {0})])

    def test_refused_commit_is_reported(self):
        fake = self._seeded()
        radio = self._sync(fake, "in")
        radio.set_zones([("Only", {1})])
        fake.refuse_commit = True
        before = bytes(fake.flash[0xC000:0xD000])
        with self.assertRaisesRegex(Exception, "did not accept the zones"):
            self._sync(fake, "out", radio)
        self.assertEqual(bytes(fake.flash[0xC000:0xD000]), before)

    def test_nothing_is_written_when_a_check_fails(self):
        image = self._sync(self._seeded(), "in")
        image.set_zones([("Only", {1})])
        foreign = self._seeded()
        foreign.flash[0xC000:0xC010] = b"SOMETHING ELSE!!"
        cases = [(self._seeded(battery=4), "battery"),
                 (self._seeded(memory_ok=False), "memory"),
                 (foreign, "other firmware"),
                 (self._seeded(caps=0), "too old")]
        for fake, message in cases:
            with self.subTest(message):
                with self.assertRaisesRegex(Exception, message):
                    self._sync(fake, "out", image)
                self.assertFalse(fake.writes)
                self.assertEqual(fake.commits, 0)

    def test_stock_file_keeps_the_radios_zones(self):
        from chirp import memmap
        fake = self._seeded()
        stock = self._sync(fake, "in").get_mmap().get_packed()[:0x8240]
        self._sync(fake, "out", self.radio_class(
            memmap.MemoryMapBytes(stock)))
        self.assertEqual(fake.commits, 0)
        self.assertEqual(bytes(fake.flash[0xC000:0xC004]), b"MMZ1")

    def test_each_profile_refuses_the_other_firmwares(self):
        cases = [
            (self.open_class, self._seeded(), "running WaveX"),
            (self.radio_class, FakeOpenMini(), "not running WaveX"),
            (self.radio_class, FakeOpenMini(stock=True), "not running"),
            (self.open_class, FakeOpenMini(stock=True), "not running")]
        for radio_class, fake, message in cases:
            for direction in ("in", "out"):
                with self.subTest(message, direction=direction):
                    fake.idle_timeout()
                    image = self._sync(self._seeded(), "in")
                    radio = radio_class(image.get_mmap())
                    with self.assertRaisesRegex(Exception, message):
                        self._sync(fake, direction, radio)
                    self.assertFalse(fake.writes)

    def test_scan_sets_survive_a_zone_edit(self):
        zones = [("Local", {0, 1, 5}), ("UHF", {1, 7})]
        sector = bytearray(_zone_table(zones))
        flash = bytearray(b"\xFF" * 0xC000) + sector
        self._with_scan_sets(flash, zones, {0: {1}, 1: {7}})
        sector = flash[0xC000:0xD000]
        self.assertEqual(self.module.parse_scan_sets(sector, zones),
                         {0: {1}, 1: {7}})
        fake = self._seeded()
        fake.flash[0xC000:0xD000] = sector
        radio = self._sync(fake, "in")
        new = [("Local", {0, 1, 9}), ("UHF", {1, 7})]
        radio.set_zones(new)
        # 1 keeps its mark, 9 is new and scans, 0 still does not.
        self.assertEqual(
            self.module.parse_scan_sets(radio._zone_sector(), new),
            {0: {1, 9}, 1: {7}})

    @unittest.skipUnless(os.environ.get("NEWCHIRP_WAVEX_HOST"),
                         "WaveX's compiled prog_host is not configured")
    def test_against_wavex_compiled_firmware_code(self):
        program = os.environ["NEWCHIRP_WAVEX_HOST"]
        flash = self._flash()
        zones = [("Local", {0, 1}), ("UHF", {1})]
        self._with_scan_sets(flash, zones, {0: {1}})
        flash[0xF000:0xF280] = bytes(range(256)) * 2 + bytes(128)
        flash[0xA000:0xA1C0] = bytes(i % 16 for i in range(0x1C0))
        host = HostRadio(program, flash)
        radio = self.radio_class(host)
        radio.status_fn = lambda _status: None
        radio.sync_in()
        self.assertEqual(radio.get_zones(), zones)
        memory = radio.get_memory(1)
        memory.name = "WAVEX"
        radio.set_memory(memory)
        new = [("Local", {0, 1}), ("UHF", {1}), ("New", {0})]
        radio.set_zones(new)
        radio.sync_out()
        again = self.radio_class(host)
        again.status_fn = lambda _status: None
        again.sync_in()
        self.assertEqual(again.get_memory(1).name.strip(), "WAVEX")
        self.assertEqual(again.get_zones(), new)
        self.assertEqual(self.module.parse_scan_sets(
            again._zone_sector(), new), {0: {1}})
        other = self.open_class(host)
        other.status_fn = lambda _status: None
        with self.assertRaisesRegex(Exception, "running WaveX"):
            other.sync_in()
        code, after = host.finish()
        self.assertEqual(code, 0)           # no write outside its areas
        self.assertEqual(after[0xF000:0xF280], bytes(flash[0xF000:0xF280]))
        self.assertEqual(after[32:0x8000], bytes(flash[32:0x8000]))
        self.assertEqual(after[0xA000:0xA1C0], bytes(flash[0xA000:0xA1C0]))


if __name__ == "__main__":
    unittest.main()
