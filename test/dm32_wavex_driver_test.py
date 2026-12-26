"""Offline tests for the Baofeng DM-32UV (WaveX 1.7/1.8) profile.

FakeWaveX models the radio side of WaveX's PC link as written in src/port.c
(pc_byte, pc_frame), src/pcread.c (pcread_crcs) and src/chans.c (chans_load,
decode) of github.com/uv32-wavex/wavex-dm32 at c245d15. These tests are
offline evidence only; they say nothing about a physical radio.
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
MODEL = "Baofeng_DM-32UV_WaveX"
SECTOR = 4096
RECS = 3 * SECTOR


def rec(name, rx, tx=None, rxt=0, txt=0, flags=0x03, digital=0, b28=0, sq=0,
        tg=0, rxg=0, own=b"", tones=None):
    tones = struct.pack("<HH", rxt, txt) if tones is None else tones
    return (name.encode().ljust(14, b"\0")
            + struct.pack("<II", rx, rx if tx is None else tx) + tones
            + bytes((flags, digital, b28, sq)) + struct.pack("<IB", tg, rxg)
            + own.ljust(5, b"\0"))


class FakeWaveX:
    """The radio side of the PC link and its channel area."""

    def __init__(self, version="1.8", cable_ok=True, echo=False):
        self.area = bytearray(b"\xff" * SECTOR * 48)
        self.version, self.cable_ok, self.echo = version, cable_ok, echo
        self.sect = bytearray(SECTOR)
        self.output, self.input = b"", bytearray()
        self.commands, self.saved = [], []
        self.lose_answers = 0
        self.die_after_saves = None
        self.corrupt_save = None
        self.timeout = 0.05

    # contents
    def fill(self, zones, records, lists=b""):
        table = b"WXC1" + struct.pack("<HH", len(zones), 0) + bytes(8)
        members = []
        for name, items, *flags in zones:
            table += name.encode().ljust(16, b"\0") + struct.pack(
                "<HH", len(members), len(items)) + bytes(
                    (flags[0] if flags else 0, 0, 0, 0))
            members += items
        self.area[:len(table)] = table
        self.area[SECTOR:SECTOR + 2 * len(members)] = struct.pack(
            "<%dH" % len(members), *members)
        for index, raw in records.items():
            assert len(raw) == 40
            at = RECS + index * 40
            self.area[at:at + 40] = raw
        self.area[0xC20:0xC20 + len(lists)] = lists
        return self

    def zones(self):
        """chans_load and chans_rec_of."""
        if self.area[:4] != b"WXC1":
            return []
        result = []
        for z in range(struct.unpack_from("<H", self.area, 4)[0]):
            at = 16 + 24 * z
            first, count = struct.unpack_from("<HH", self.area, at + 16)
            result.append((
                bytes(self.area[at:at + 16]).split(b"\0")[0].decode(),
                list(struct.unpack_from(
                    "<%dH" % count, self.area, SECTOR + 2 * first))))
        return result

    def record(self, index):
        return bytes(self.area[RECS + index * 40:RECS + index * 40 + 40])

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
        if self.echo:
            self.output += bytes(data)
        if not self.cable_ok:
            return len(data)
        self.input += data
        while True:
            at = self.input.find(b"\xab\xcd")
            if at < 0 or len(self.input) < at + 6:
                break
            length = self.input[at + 3] | self.input[at + 4] << 8
            if len(self.input) < at + 6 + length:
                break
            frame = bytes(self.input[at + 2:at + 6 + length])
            del self.input[:at + 6 + length]
            if sum(frame[:-1]) & 0xFF == frame[-1]:
                self.handle(chr(frame[0]), frame[3:-1])
        return len(data)

    def reply(self, cmd, payload):
        if self.lose_answers and cmd == "H":
            self.lose_answers -= 1
            return
        body = bytes((ord(cmd) | 0x80,)) + struct.pack(
            "<H", len(payload)) + payload
        self.output += b"\xab\xcd" + body + bytes((sum(body) & 0xFF,))

    def handle(self, cmd, data):
        if self.die_after_saves is not None and (
                len(self.saved) >= self.die_after_saves):
            return
        self.commands.append(cmd)
        if cmd == "I":
            name = ("WAVEX DM-32 " + self.version).encode()
            self.reply(cmd, name.ljust(24, b"\0") + struct.pack("<HB", 2120, 5)
                       + bytes(13))
        elif cmd == "N":
            self.reply(cmd, bytes(11) + bytes((len(self.zones()), 1, 31, 0, 0)))
        elif cmd == "h":
            self.reply(cmd, b"\x00\x30" + b"".join(
                struct.pack("<I", zlib.crc32(
                    self.area[i * SECTOR:(i + 1) * SECTOR]))
                for i in range(48)))
        elif cmd == "L":
            sector, part = struct.unpack("<HB", data)
            at = sector * SECTOR + part * 1024
            self.reply(cmd, bytes(self.area[at:at + 1024]))
        elif cmd == "H":
            sector, part = struct.unpack_from("<HB", data)
            assert len(data) == 1027 and sector < 48 and part < 4
            self.sect[part * 1024:(part + 1) * 1024] = data[3:]
            if part == 3:
                block = bytes(self.sect)
                if self.corrupt_save == sector:
                    self.corrupt_save = None
                    block = block[:-1] + bytes((block[-1] ^ 1,))
                self.area[sector * SECTOR:(sector + 1) * SECTOR] = block
                self.saved.append(sector)
            self.reply(cmd, b"\x01")
        else:
            raise AssertionError("command %r must never be sent" % cmd)


RECORDS = {
    0: rec("Repeater", 146940000, 146340000, 0, 1000, flags=0x33),
    1: rec("Local DMR", 443100000, 448100000, flags=0x02, digital=1,
           b28=0x13, tg=3100, rxg=2),
    2: rec("Airband", 121500000, 0, flags=0x45),
    3: rec("P25 county", 154800000, digital=3, b28=0x80,
           tones=struct.pack("<HH", 0x8293, 0), tg=101,
           own=b"\x39\x30\x00\x01"),
    5: rec("M17 net", 145670000, digital=7, b28=0x80,
           tones=b"\x01\x01\x34\x12", own=b"\x01\x02\x03A"),
    6: rec("Split code", 462550000, 467550000, 0x8000 | 0o23,
           0x8000 | 0o754 | 0x4000, flags=0x12, sq=4),
    7: rec("Fusion", 446500000, 441500000, digital=6, tg=100),
    3999: rec("Last one", 146520000, flags=0x02),
}
ZONES = [("Home", [0, 1, 6, 3999], 1), ("Digital", [1, 3, 5, 7]),
         ("Air", [2])]
LISTS = b"Listone\0" + struct.pack("<12I", 91, 3100, *([0] * 10))


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_dm32_wavex", ROOT / "scripts/chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def extras(memory):
    return {item.get_name(): str(item.value) for item in memory.extra}


class DM32WaveXDriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(chirp_source()), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio(MODEL)
        cls.driver = sys.modules[cls.radio_class.__module__]
        cls.driver._sleep = lambda seconds: None

    def fake(self, **options):
        return FakeWaveX(**options).fill(ZONES, RECORDS, LISTS)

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

    # Reading

    def test_decodes_channels(self):
        radio = self.read(self.fake())
        mem = radio.get_memory(1)
        self.assertEqual(
            (mem.name, mem.freq, mem.duplex, mem.offset, mem.mode, mem.tmode,
             mem.rtone, str(mem.power)),
            ("Repeater", 146940000, "-", 600000, "FM", "Tone", 100.0, "High"))
        mem = radio.get_memory(2)
        values = extras(mem)
        self.assertEqual((mem.mode, mem.tmode), ("DMR", ""))
        self.assertEqual(
            [values[key] for key in ("color_code", "timeslot", "talkgroup",
                                     "call_type", "rx_list")],
            ["3", "2", "3100", "Group", "2"])
        mem = radio.get_memory(3)
        self.assertEqual((mem.mode, mem.duplex, mem.skip), ("AM", "off", "S"))
        values = extras(radio.get_memory(4))
        self.assertEqual((values["nac_rx"], values["nac_tx"],
                          values["my_id"]), ("293", "", "12345"))
        self.assertTrue(radio.get_memory(5).empty)
        mem = radio.get_memory(6)
        self.assertEqual((mem.mode, extras(mem)["dig_mode"],
                          extras(mem)["can"]), ("DIG", "M17", "0"))
        mem = radio.get_memory(7)
        self.assertEqual(
            (mem.mode, mem.tmode, mem.cross_mode, mem.dtcs, mem.rx_dtcs,
             mem.dtcs_polarity, extras(mem)["squelch"]),
            ("NFM", "Cross", "DTCS->DTCS", 754, 23, "RN", "3"))
        self.assertEqual(extras(radio.get_memory(8))["dgid_tx"], "00")
        self.assertEqual(radio.get_memory(4000).name, "Last one")

    def test_reads_only_identify_read_and_checksum_commands(self):
        fake = self.fake(echo=True)
        self.read(fake)
        self.assertEqual(set(fake.commands), set("INhL"))

    def test_zones_keep_order_and_sharing(self):
        radio = self.read(self.fake())
        model = radio.get_mapping_models()[0]
        found = [(z.get_name(), [m.number for m in
                                 model.get_mapping_memories(z)])
                 for z in model.get_mappings()]
        self.assertEqual(found, [
            ("Home", [1, 2, 7, 4000]), ("Digital", [2, 4, 6, 8]),
            ("Air", [3]), ("New zone", [])])

    def test_radio_without_own_zones_reads_empty(self):
        radio = self.read(FakeWaveX())
        self.assertTrue(all(radio.get_memory(n).empty for n in (1, 4000)))
        self.assertEqual(radio.zones, [])

    def test_leftover_records_and_broken_members_are_not_shown(self):
        fake = self.fake()
        at = RECS + 100 * 40
        fake.area[at:at + 40] = rec("Leftover", 146000000)
        fake.area[SECTOR:SECTOR + 2] = struct.pack("<H", 200)    # free record
        radio = self.read(fake)
        self.assertTrue(radio.get_memory(101).empty)
        self.assertEqual(radio.zones[0]["members"], [1, 6, 3999])

    # Refusals

    def test_refuses_other_versions_and_other_radios(self):
        for version in ("1.6", "1.8.1", "1.9", "2.0"):
            fake = self.fake(version=version)
            with self.assertRaisesRegex(Exception, "supports WaveX"):
                self.read(fake)
            self.assertEqual(fake.commands, ["I"])
        self.read(self.fake(version="1.7"))

    def test_silence_names_the_cable_setting_and_the_stock_profile(self):
        with mock.patch.object(self.driver.PCLink.command, "__defaults__",
                               (b"", 0.01, 3, None)):
            with self.assertRaisesRegex(
                    Exception, "PC link.*choose Baofeng DM-32UV instead"):
                self.read(self.fake(cable_ok=False))

    def test_stock_profile_names_wavex_when_the_radio_is_silent(self):
        from chirp.drivers import baofeng_dm32uv

        class Link:
            def send(self, data):
                pass

            def recv(self, length):
                return b""

        with self.assertRaisesRegex(Exception, r"DM-32UV \(WaveX\)"):
            baofeng_dm32uv._search(Link())

    # Writing

    def test_unchanged_upload_sends_no_writes(self):
        fake = self.fake()
        before = bytes(fake.area)
        radio = self.read(fake)
        for number in range(1, 9):
            mem = radio.get_memory(number)
            if not mem.empty:
                radio.set_memory(mem)
        radio.sync_out()
        # The two header counts differ from the fixture's at most.
        self.assertEqual(bytes(fake.area), before)
        self.assertEqual(fake.saved, [])

    def test_edit_changes_one_field_and_writes_zone_list_last(self):
        fake = self.fake()
        names = bytes(fake.area[46 * SECTOR:])
        fake.area[43 * SECTOR:43 * SECTOR + 4] = b"KEEP"
        before = bytes(fake.area)
        radio = self.read(fake)
        mem = radio.get_memory(6)
        mem.name = "M17 new"
        radio.set_memory(mem)
        radio.sync_out()
        self.assertEqual(fake.saved, [0, 3, 0])
        want = bytearray(before)
        at = RECS + 5 * 40
        want[at:at + 14] = b"M17 new".ljust(14, b"\0")
        self.assertEqual(bytes(fake.area), bytes(want))
        self.assertEqual(bytes(fake.area[46 * SECTOR:]), names)
        self.assertLessEqual(set(fake.commands), set("INhLH"))

    def test_receive_lists_edited_on_the_radio_since_are_kept(self):
        fake = self.fake()
        radio = self.read(fake)
        fake.area[0xC20:0xC28] = b"Changed\0"
        fake.area[42 * SECTOR + 300] = 0x55
        mem = radio.get_memory(4000)
        mem.name = "Edited"
        radio.set_memory(mem)
        radio.sync_out()
        self.assertEqual(bytes(fake.area[0xC20:0xC28]), b"Changed\0")
        self.assertEqual(fake.area[42 * SECTOR + 300], 0x55)
        self.assertEqual(fake.record(3999)[:6], b"Edited")

    def test_interrupted_upload_shows_no_zones_and_can_be_repeated(self):
        fake = self.fake()
        radio = self.read(fake)
        for number in (1, 4000):
            mem = radio.get_memory(number)
            mem.name = "Changed"
            radio.set_memory(mem)
        fake.die_after_saves = 2
        with mock.patch.object(self.driver.time, "monotonic",
                               side_effect=iter(range(10**6)).__next__):
            with self.assertRaisesRegex(Exception, "stopped answering"):
                radio.sync_out()
        self.assertEqual(fake.zones(), [])
        self.assertEqual(bytes(fake.area[0xC20:0xC20 + len(LISTS)]), LISTS)
        fake.die_after_saves = None
        fake.input.clear()
        radio.sync_out()
        self.assertEqual(fake.zones(), [(z[0], z[1]) for z in ZONES])
        self.assertEqual(fake.record(0)[:7], b"Changed")
        self.assertEqual(bytes(fake.area[0xC20:0xC20 + len(LISTS)]), LISTS)

    def test_bad_flash_write_is_found_and_repeated(self):
        for sector in (3, 0):
            fake = self.fake()
            radio = self.read(fake)
            mem = radio.get_memory(1)
            mem.name = "Changed"
            radio.set_memory(mem)
            if sector:
                fake.corrupt_save = sector
            else:
                zone = radio.get_mapping_models()[0].get_mappings()[0]
                zone.set_name("Base")
                radio.sync_out()
                zone.set_name("Base 2")
                fake.corrupt_save = 0
            radio.sync_out()
            self.assertEqual(fake.record(0)[:7], b"Changed")
            self.assertEqual(self.read(fake).get_memory(1).name, "Changed")

    def test_lost_answers_are_retried(self):
        fake = self.fake()
        radio = self.read(fake)
        mem = radio.get_memory(1)
        mem.name = "Changed"
        radio.set_memory(mem)
        fake.lose_answers = 2
        with mock.patch.object(self.driver.time, "monotonic",
                               side_effect=(n * 0.5 for n in
                                            range(10**6)).__next__):
            radio.sync_out()
        self.assertEqual(self.read(fake).get_memory(1).name, "Changed")

    def test_new_channel_without_zone_lands_in_my_channels(self):
        fake = self.fake()
        radio = self.read(fake)
        mem = radio.get_memory(5)
        mem.empty = False
        mem.freq, mem.name, mem.mode = 446000000, "Simplex", "NFM"
        radio.set_memory(mem)
        radio.sync_out()
        self.assertEqual(fake.zones()[-1], ("My channels", [4]))
        self.assertEqual(self.read(fake).get_memory(5).name, "Simplex")
        self.assertEqual(self.read(fake).get_memory(5).mode, "NFM")

    def test_empty_radio_gets_a_first_zone(self):
        fake = FakeWaveX()
        radio = self.read(fake)
        mem = radio.get_memory(1)
        mem.empty = False
        mem.freq, mem.name, mem.mode = 146520000, "Call", "FM"
        radio.set_memory(mem)
        radio.sync_out()
        self.assertEqual(fake.zones(), [("My channels", [0])])
        self.assertEqual(fake.record(0), rec("Call", 146520000, flags=0x03))

    def test_empty_upload_is_refused(self):
        with self.assertRaisesRegex(Exception, "no channels to send"):
            self.read(FakeWaveX()).sync_out()

    def test_delete_leaves_every_zone(self):
        fake = self.fake()
        radio = self.read(fake)
        mem = radio.get_memory(2)
        mem.empty = True
        radio.set_memory(mem)
        radio.sync_out()
        self.assertEqual(fake.record(1), b"\xff" * 40)
        self.assertEqual(fake.zones()[0][1], [0, 6, 3999])
        self.assertEqual(fake.zones()[1][1], [3, 5, 7])
        self.assertEqual(fake.area[16 + 20], 1)     # the zone's scan tick

    # Records

    def test_mode_change_clears_the_old_modes_settings(self):
        radio = self.read(self.fake())
        mem = radio.get_memory(6)
        mem.mode = "DMR"
        self.set_extra(mem, "talkgroup", 91)
        self.set_extra(mem, "color_code", 7)
        radio.set_memory(mem)
        self.assertEqual(radio._record(5), rec(
            "M17 net", 145670000, digital=1, b28=0x07, tg=91))
        mem = radio.get_memory(6)
        mem.mode, mem.tmode, mem.ctone = "FM", "TSQL", 88.5
        radio.set_memory(mem)
        self.assertEqual(radio._record(5)[22:28],
                         struct.pack("<HH", 885, 885) + b"\x03\x00")

    def test_every_field_round_trips_through_decode_and_patch(self):
        driver, rng = self.driver, random.Random(7)
        have_all = []
        for _ in range(3000):
            raw = bytearray(rng.randbytes(40))
            raw[27] = rng.randrange(9)
            struct.pack_into("<II", raw, 14, rng.randrange(136, 480) * 10**6,
                             rng.randrange(136, 480) * 10**6)
            have_all.append(bytes(raw))
        for raw in have_all:
            have = driver.decode_record(raw)
            if raw[26] != 0xFF and raw[28] != 0xFF:
                self.assertEqual(driver.patch_record(raw, have, have), raw)
        for old, new in zip(have_all, have_all[1:]):
            want = driver.decode_record(new)
            result = driver.decode_record(driver.patch_record(
                old, driver.decode_record(old), want))
            self.assertEqual(result["name"], want["name"].rstrip())
            for key in ("rx", "tx", "mode", "digital", "power",
                        "skip", "squelch", "rx_tone", "tx_tone", "my_id",
                        "nac_rx", "nac_tx", "ran_rx", "ran_tx", "dpmr_cc",
                        "dgid_rx", "can"):
                self.assertEqual(result[key], want[key], key)
            if want["digital"] in driver.HAS_TALKGROUP:
                for key in ("group", "talkgroup", "rx_list"):
                    self.assertEqual(result[key], want[key], key)

    def test_get_then_set_never_changes_a_record(self):
        rng = random.Random(3)
        records = {}
        for index in range(400):
            raw = bytearray(rng.randbytes(40))
            raw[:14] = b"Channel".ljust(14, b"\0")
            raw[27] = rng.randrange(12)
            raw[26] &= 0x7F
            raw[28] &= 0x9F
            struct.pack_into("<IIHH", raw, 14,
                             rng.randrange(136, 480) * 10**6,
                             rng.randrange(136, 480) * 10**6,
                             rng.choice((0, 885, 0x8013, 0xC1EC, 0x2FFF)),
                             rng.choice((0, 1000, 0x8013, 0xC1EC)))
            records[index] = bytes(raw)
        radio = self.read(FakeWaveX().fill(
            [("All", list(records))], records))
        for index, raw in records.items():
            radio.set_memory(radio.get_memory(index + 1))
            self.assertEqual(radio._record(index).hex(), raw.hex())

    def test_validation(self):
        radio = self.read(self.fake())
        mem = radio.get_memory(2)
        mem.tmode = "Tone"
        self.assertTrue(any("Tones are for FM" in str(m)
                            for m in radio.validate_memory(mem)))
        mem = radio.get_memory(4)
        self.assertEqual(radio.validate_memory(mem), [])
        mem.mode = "NXDN"
        self.set_extra(mem, "my_id", 70000)
        self.assertTrue(any("65519" in str(m)
                            for m in radio.validate_memory(mem)))

    def test_image_round_trip(self):
        radio = self.read(self.fake())
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "wavex.img")
            radio.save_mmap(path)
            again = self.directory.get_radio_by_image(path)
            self.assertIsInstance(again, self.radio_class)
            self.assertEqual(again.get_memory(4000).name, "Last one")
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
            self.assertEqual(by_number[1]["name"], "Repeater")
            edited = by_number[2]
            edited["name"] = "Edited DMR"
            for extra in edited["extras"]:
                if extra["name"] == "talkgroup":
                    extra["value"] = "3101"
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
            ("Home", [0, 1, 6, 3999]), ("Digi", [1, 3, 5, 7]),
            ("Air", [2, 0]), ("Fresh", [7])])
        want = bytearray(RECORDS[1])
        want[:14] = b"Edited DMR".ljust(14, b"\0")
        struct.pack_into("<I", want, 30, 3101)
        self.assertEqual(fake.record(1), bytes(want))
        for index in (0, 2, 3, 5, 6, 7, 3999):
            self.assertEqual(fake.record(index), RECORDS[index])


if __name__ == "__main__":
    unittest.main()
