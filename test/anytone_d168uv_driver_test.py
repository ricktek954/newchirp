"""Offline tests for the AnyTone AT-D168UV driver against a pretend radio."""

import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest

from chirp_test_source import chirp_source

sys.path.insert(0, str(Path(__file__).resolve().parent))
from anytone_d878uvii_driver_test import FakeD878Serial  # noqa: E402


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"

# Channel records 1-8 of a factory-reset AT-D168UV read by NewChirp 1.0.96
# (mailbox UID 1488), matching the owner's CPS v1.07 export (UID 1491):
# A-Analog, D-Digital, A+D TX A and D+A TX D channels, Turbo power, 25K,
# CPS default tones (131.8 Hz / DCS 023, unused) and offset 0.1 MHz with
# the repeater bits off.
FACTORY = [
    ("435525000", 0x1C), ("436325000", 0x1D), ("437575000", 0x1E),
    ("438875000", 0x1F), ("144525000", 0x1C), ("146325000", 0x1D),
    ("147575000", 0x1E), ("147987500", 0x1F),
]


def _factory_record(index):
    freq, byte8 = FACTORY[index]
    record = bytearray(0x40)
    record[0:4] = bytes.fromhex("%08i" % (int(freq) // 10))
    record[4:8] = bytes.fromhex("00010000")
    record[8] = byte8
    record[0x0A:0x12] = bytes.fromhex("1515130013002605")
    record[0x1B] = record[0x1C] = 0xFF
    record[0x23:0x33] = ("Channel %i" % (index + 1)).encode().ljust(16, b"\0")
    record[0x3F] = 0x0D
    return bytes(record)


class FakeD168Serial(FakeD878Serial):
    """A D168UV with channels 1-8, zone "Home" and two talk groups."""

    def __init__(self, model=b"D168UV"):
        super().__init__(model=model)
        self.memory = {}
        self.log = []
        self.writes = []
        cp = self.cp
        for address, length in cp.FIXED:
            self._put(address, bytes(length))
        # A clear bit is a contact in use.
        self._put(cp.CONTACT_BITMAP, b"\xfc" + b"\xff" * 0x4FF)
        self._put(cp.MESSAGE_FLAGS, b"\xff" * 0x70)
        self._put(cp.CHANNEL_BITMAP, b"\xff" + bytes(0x23F))
        for index in range(8):
            address = cp.channel_address(index)
            self._put(address, _factory_record(index))
            self._put(address + 0x2000, bytes(0x40))
        self._put(cp.ZONE_BITMAP, b"\x01" + bytes(0x7F))
        self._put(cp.zone_name_address(0), b"Home".ljust(32, b"\0"))
        self._put(cp.zone_members_address(0),
                  bytes.fromhex("000001000200").ljust(0x200, b"\xff"))
        for i, name in enumerate((b"Local", b"World")):
            record = bytearray(100)
            record[0] = 1
            record[1:1 + len(name)] = name
            record[0x23:0x27] = bytes.fromhex("%08i" % (9 + i))
            self._merge_put(cp.contact_address(i), record)
        self._put(cp.radio_id_address(0),
                  bytes.fromhex("0244000100") + b"N0CALL".ljust(27, b"\0"))
        self._put(cp.RADIO_ID_BITMAP, b"\x01" + bytes(0x1F))

    def _merge_put(self, address, data):
        first = address & ~15
        last = (address + len(data) + 15) & ~15
        old = bytearray(b"".join(
            self.memory.get(a, bytes(16)) for a in range(first, last, 16)))
        old[address - first:address - first + len(data)] = data
        self._put(first, bytes(old))

    def stored(self, address, length):
        return b"".join(
            self.memory.get(a, b"\xff" * 16)
            for a in range(address, address + length, 16))[:length]

    # The connection drops after this many write frames.
    fail_after = None

    def write(self, data):
        if (self.fail_after is not None and bytes(data[:1]) == b"W"
                and len(self.writes) >= self.fail_after):
            raise OSError("unplugged")
        if bytes(data) == b"PROGRAM":
            self.erased = False
        elif bytes(data[:1]) == b"W" and not self.erased:
            # Like the radio: channel records that a write session does not
            # send again are erased. Erased up front, which is the worst
            # case for a write that stops part way.
            self.erased = True
            for address in self.memory:
                if 0x00800000 <= address < 0x01000000:
                    self.memory[address] = b"\xff" * 16
        self.log.append(bytes(data))
        return super().write(data)

    erased = False


class AnyToneD168UVTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_chirp_bridge_d168", ROOT / "scripts/chirp_bridge.py")
        bridge = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = bridge
        spec.loader.exec_module(bridge)
        cls.bridge = bridge
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.d168 = cls.directory.get_radio("AnyTone_AT-D168UV")
        cls.d878 = cls.directory.get_radio("AnyTone_AT-D878UVII_Plus")
        FakeD168Serial.cp = sys.modules[cls.d168.__module__]._CP
        cls.cp = FakeD168Serial.cp
        from chirp import chirp_common, errors
        cls.chirp_common = chirp_common
        cls.errors = errors

    def _read(self):
        serial = FakeD168Serial()
        radio = self.d168(serial)
        radio.status_fn = None
        radio.sync_in()
        serial.writes.clear()
        serial.log.clear()
        return serial, radio

    def _extra(self, radio, number, name, value):
        memory = radio.get_memory(number)
        memory.extra[name].value = value
        radio.set_memory(memory)

    def _new(self, number, freq=446_000_000):
        memory = self.chirp_common.Memory(number)
        memory.freq = freq
        memory.mode = "NFM"
        memory.name = "PMR"
        return memory

    def test_registered_writable_and_experimental(self):
        self.assertEqual(self.d168.VENDOR, "AnyTone")
        self.assertFalse(self.d168.NEWCHIRP_WRITE_DISABLED)
        self.assertIn("checked on one radio",
                      self.d168.get_prompts().experimental)
        features = self.d168(None).get_features()
        self.assertTrue(features.has_settings)
        self.assertEqual(
            [str(level) for level in features.valid_power_levels],
            ["Low", "Mid", "High", "Turbo"])

    def test_read_shows_channels_zones_and_types(self):
        _serial, radio = self._read()
        types = [str(radio.get_memory(n).extra["channel_type"].value)
                 for n in range(1, 5)]
        self.assertEqual(types, ["A-Analog", "D-Digital", "A+D TX A",
                                 "D+A TX D"])
        first = radio.get_memory(1)
        self.assertEqual((first.mode, first.tmode, first.duplex,
                          str(first.power)), ("FM", "", "", "Turbo"))
        self.assertEqual(str(first.extra["tx_contact"].value), "1: Local")
        zone = radio.get_bank_model().get_mappings()[0]
        self.assertEqual(zone.get_name(), "Home")
        self.assertEqual(radio._zone_members(0), [1, 2, 3])

    def test_unedited_image_writes_nothing(self):
        serial, radio = self._read()
        for number in range(1, 9):
            radio.set_memory(radio.get_memory(number))
        radio.sync_out()
        self.assertEqual(serial.log, [])
        self.assertEqual(radio._newchirp_blocks_written, 0)

    def test_name_edit_changes_only_that_record(self):
        serial, radio = self._read()
        before = dict(serial.memory)
        memory = radio.get_memory(1)
        memory.name = "SIMPLEX"
        radio.set_memory(memory)
        radio.sync_out()
        changed = {a for a in serial.memory
                   if serial.memory[a] != before.get(a)}
        first = self.cp.channel_address(0)
        self.assertEqual(changed - set(range(first, first + 0x40, 16)),
                         {a for a in changed if a not in before})
        record = bytearray(_factory_record(0))
        record[0x23:0x33] = b"SIMPLEX".ljust(16, b"\0")
        self.assertEqual(serial.stored(first, 0x40), bytes(record))
        self.assertEqual(serial.log[-1], b"END")
        # Written, then read back in a second session.
        self.assertEqual(serial.log.count(b"PROGRAM"), 2)

    def test_tx_color_code_and_cps_options(self):
        serial, radio = self._read()
        self._extra(radio, 2, "tx_color_code", 7)
        self._extra(radio, 2, "ptt_prohibit", "On")
        self._extra(radio, 2, "tx_contact", "2: World")
        self._extra(radio, 2, "channel_type", "D+A TX D")
        radio.sync_out()
        address = self.cp.channel_address(1)
        record = serial.stored(address, 0x40)
        self.assertEqual(serial.stored(address + 0x2000, 0x40)[3], 7)
        self.assertEqual(record[9] & 0x20, 0x20)
        self.assertEqual(record[0x14], 1)
        self.assertEqual(record[8] & 0x03, 3)

    def test_many_contacts_are_chosen_by_number(self):
        module = sys.modules[self.d168.__module__]
        _serial, radio = self._read()
        limit = module.CONTACT_CHOICE_LIMIT
        module.CONTACT_CHOICE_LIMIT = 1
        try:
            self._extra(radio, 1, "tx_contact_number", 2)
            self.assertEqual(radio._channel_record(1)[0x14], 1)
            with self.assertRaisesRegex(self.errors.RadioError, "contact 9"):
                self._extra(radio, 1, "tx_contact_number", 9)
        finally:
            module.CONTACT_CHOICE_LIMIT = limit

    def test_frequency_and_tones_encode_like_the_cps(self):
        _serial, radio = self._read()
        memory = radio.get_memory(5)
        memory.freq = 146_940_000
        memory.duplex = "-"
        memory.offset = 600_000
        memory.tmode = "DTCS"
        memory.dtcs = 23
        memory.dtcs_polarity = "NR"
        radio.set_memory(memory)
        record = radio._channel_record(5)
        self.assertEqual(record[0:8].hex(), "1469400000060000")
        self.assertEqual(record[8] >> 6, 2)
        self.assertEqual(int.from_bytes(record[0x0C:0x0E], "little"), 0o23)
        self.assertEqual(int.from_bytes(record[0x0E:0x10], "little"),
                         0o23 + 512)

    def test_add_channel_to_a_new_zone(self):
        serial, radio = self._read()
        radio.set_memory(self._new(20))
        model = radio.get_bank_model()
        zone = model.get_mappings()[1]
        zone.set_name("PMR zone")
        model.add_memory_to_mapping(radio.get_memory(20), zone)
        radio.sync_out()
        address = self.cp.channel_address(19)
        record = serial.stored(address, 0x40)
        self.assertEqual(record[0:4].hex(), "44600000")
        self.assertEqual(record[8] & 0xCF, 0)       # simplex, analog
        self.assertEqual(record[9] & 0x0F, 0)       # no tones
        self.assertEqual((record[0x1B], record[0x1C]), (255, 255))
        self.assertEqual(serial.stored(self.cp.CHANNEL_BITMAP, 16)[2], 0x08)
        self.assertEqual(serial.stored(self.cp.ZONE_BITMAP, 16)[0], 0x03)
        self.assertEqual(
            serial.stored(self.cp.zone_name_address(1), 16).rstrip(b"\0"),
            b"PMR zone")
        self.assertEqual(
            serial.stored(self.cp.zone_members_address(1), 16)[:4],
            b"\x13\x00\xff\xff")
        self.assertEqual(radio.get_memory(20).name, "PMR")

    def test_delete_channel_leaves_zone_and_keeps_selection(self):
        serial, radio = self._read()
        radio.erase_memory(1)
        radio.sync_out()
        self.assertEqual(serial.stored(self.cp.CHANNEL_BITMAP, 16)[0], 0xFE)
        self.assertEqual(
            serial.stored(self.cp.zone_members_address(0), 16)[:6],
            b"\x01\x00\x02\x00\xff\xff")
        self.assertTrue(radio.get_memory(1).empty)

    def test_settings_edit_and_reject(self):
        serial, radio = self._read()
        settings = radio.get_settings()
        found = {}

        def walk(element):
            if element.__class__.__name__ == "RadioSetting":
                found[element.get_name()] = element
                return
            for child in element:
                walk(child)

        walk(settings)
        found["call"].value = "OH0TEST"
        found["s02500000_00"].value = "On"          # key tone
        radio.set_settings(settings)
        radio.sync_out()
        self.assertEqual(
            serial.stored(self.cp.radio_id_address(0), 32)[5:12], b"OH0TEST")
        self.assertEqual(serial.stored(self.cp.BASE, 16)[0], 1)

        before = dict(radio._sparse.blocks)
        found["dmr_id"].value = "99999999"
        with self.assertRaisesRegex(self.errors.RadioError, "DMR ID"):
            radio.set_settings(settings)
        self.assertEqual(radio._sparse.blocks, before)

    def test_aprs_settings_are_shown_and_written(self):
        serial, radio = self._read()
        settings = radio.get_settings()
        found = {}

        def walk(group, tab=""):
            for element in group:
                if element.__class__.__name__ == "RadioSetting":
                    found[tab, element.get_shortname()] = element
                else:
                    walk(element, element.get_shortname())

        walk(settings)
        found["APRS: Station", "Your call sign"].value = "N0CALL"
        found["APRS: Frequencies", "Frequency 1 (MHz)"].value = "144.80000"
        found["APRS: Digital report 1", "Report channel"].value = (
            "2: Channel 2")
        radio.set_settings(settings)
        radio.sync_out()
        base = 0x02501000
        self.assertEqual(serial.stored(base + 0x10, 32)[13:19], b"N0CALL")
        self.assertEqual(
            serial.stored(base + 0xA0, 32)[12:16].hex(), "14480000")
        self.assertEqual(serial.stored(base + 0x40, 16)[:2], b"\x01\x00")

        found["APRS: Station", "Signal path"].value = "X" * 30
        with self.assertRaisesRegex(self.errors.RadioError, "Signal path"):
            radio.set_settings(settings)

    def test_a_channel_made_digital_is_narrow(self):
        _serial, radio = self._read()
        memory = radio.get_memory(1)          # analog, 25K
        memory.mode = "DMR"
        radio.set_memory(memory)
        record = radio._channel_record(1)
        self.assertEqual((record[8] & 0x03, record[8] & 0x10), (1, 0))

    def test_changes_made_in_the_radio_are_kept(self):
        serial, radio = self._read()
        serial._put(self.cp.BASE, b"\x01" + bytes(15))   # key tone on
        memory = radio.get_memory(1)
        memory.name = "MINE"
        radio.set_memory(memory)
        radio.sync_out()
        self.assertEqual(serial.stored(self.cp.BASE, 16)[0], 1)

    def test_conflicting_or_added_channels_write_nothing(self):
        for conflict in ("bitmap", "name"):
            serial, radio = self._read()
            if conflict == "bitmap":
                serial._put(self.cp.CHANNEL_BITMAP, b"\xff\x01" + bytes(14))
            else:
                record = bytearray(_factory_record(0))
                record[0x23:0x28] = b"OTHER"
                serial._put(self.cp.channel_address(0), bytes(record))
            memory = radio.get_memory(1)
            memory.name = "MINE"
            radio.set_memory(memory)
            with self.assertRaisesRegex(self.errors.RadioError,
                                        "Nothing was written"):
                radio.sync_out()
            self.assertEqual(serial.writes, [], conflict)
            self.assertEqual(serial.log[-1], b"END")

    def test_backup_holds_the_radio_and_writing_it_back_restores_it(self):
        serial, radio = self._read()
        memory = radio.get_memory(1)
        memory.name = "CHANGED"
        radio.set_memory(memory)
        added = radio.get_memory(2).dupe()
        added.number = 12
        added.name = "ADDED"
        radio.set_memory(added)
        # A change made in the radio after the read belongs in the backup.
        boot = self.cp.BOOT_LINES[0]
        serial._put(boot, b"ON THE RADIO".ljust(16, b"\0"))
        before = dict(serial.memory)
        with tempfile.TemporaryDirectory() as folder:
            radio.newchirp_backup_path = os.path.join(folder, "backup.img")
            radio.sync_out()
            # Without CHIRP's metadata the app cannot open the file.
            self.assertIn(radio.MAGIC, Path(
                radio.newchirp_backup_path).read_bytes())
            written = dict(serial.memory)
            self.assertNotEqual(written, before)
            backup = self.d168(serial)
            backup.status_fn = None
            backup.load_mmap(radio.newchirp_backup_path)
            self.assertEqual(backup.get_memory(1).name, "Channel 1")
            self.assertTrue(backup.get_memory(12).empty)
            backup.sync_out()
        bitmap = self.cp.CHANNEL_BITMAP
        self.assertEqual(serial.stored(bitmap, 16),
                         b"".join([before[bitmap]]))
        first = self.cp.channel_address(0)
        self.assertEqual(serial.stored(first, 0x40),
                         b"".join(before[first + n] for n in range(0, 64, 16)))
        self.assertEqual(serial.stored(boot, 16), before[boot])

    def test_a_write_cut_off_anywhere_is_recovered_from_the_backup(self):
        def edited():
            serial, radio = self._read()
            # Zone "Home" has its third channel selected on side A.
            serial._put(self.cp.ZONE_SELECTED[0],
                        b"\x02\x00".ljust(16, b"\0"))
            radio.sync_in()
            serial.writes.clear()
            serial.log.clear()
            added = radio.get_memory(2).dupe()
            # Far enough that the channel bitmap changes in two blocks.
            added.number = 201
            radio.set_memory(added)
            radio.erase_memory(3)
            memory = radio.get_memory(1)
            memory.name = "CHANGED"
            radio.set_memory(memory)
            return serial, radio

        def holds(serial, before):
            return [a for a, data in before.items()
                    if serial.memory.get(a) != data]

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "backup.img")
            serial, radio = edited()
            before = dict(serial.memory)
            radio.sync_out()
            # Stop after each frame that changes something, bar the last.
            changing = []
            for n, frame in enumerate(serial.writes[:-1]):
                address = int.from_bytes(frame[1:5], "big")
                data = frame[6:-2]
                if address in before:
                    if before[address] != data:
                        changing.append(n)
                elif set(data) - {0, 0xFF}:
                    changing.append(n)
            self.assertGreater(len(changing), 3)
            for cut in changing:
                serial, radio = edited()
                radio.newchirp_backup_path = path
                serial.fail_after = cut + 1
                with self.assertRaisesRegex(self.errors.RadioError,
                                            "Writing stopped part way"):
                    radio.sync_out()
                serial.fail_after = None
                backup = self.d168(serial)
                backup.status_fn = None
                backup.load_mmap(path)
                backup.sync_out()
                self.assertEqual(holds(serial, before), [], "cut %i" % cut)

    def test_no_backup_means_nothing_is_written(self):
        serial, radio = self._read()
        memory = radio.get_memory(1)
        memory.name = "CHANGED"
        radio.set_memory(memory)
        radio.newchirp_backup_path = os.path.join(os.devnull, "backup.img")
        with self.assertRaisesRegex(self.errors.RadioError,
                                    "Nothing was written"):
            radio.sync_out()
        self.assertEqual(serial.writes, [])
        self.assertEqual(serial.log[-1], b"END")

    def test_an_erased_record_does_not_stop_the_read(self):
        serial = FakeD168Serial()
        serial._put(self.cp.channel_address(1), b"\xff" * 0x40)
        radio = self.d168(serial)
        radio.status_fn = None
        radio.sync_in()
        self.assertTrue(radio.get_memory(2).empty)
        self.assertEqual(radio.get_memory(3).name, "Channel 3")

    def test_saved_image_keeps_edits_and_reopens(self):
        serial, radio = self._read()
        memory = radio.get_memory(4)
        memory.name = "FILE EDIT"
        radio.set_memory(memory)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "d168.img"
            radio.save_mmap(str(path))
            reopened = self.d168(str(path))
        self.assertEqual(reopened.get_memory(4).name, "FILE EDIT")
        reopened.pipe = serial
        reopened.status_fn = None
        reopened.sync_out()
        self.assertIn(b"FILE EDIT",
                      serial.stored(self.cp.channel_address(3), 0x40))

    def test_image_from_an_earlier_newchirp_opens_but_is_not_written(self):
        module = sys.modules[self.d168.__module__]
        old = module._D578._SparseImage()
        old.set("channel_bitmap", 0, b"\x01" + bytes(0x1FF))
        old.set("zone_bitmap", 0, bytes(0x20))
        old.set("channels", 0, _factory_record(0))
        radio = self.d168(None)
        radio._mmap = module.memmap.MemoryMapBytes(old.packed())
        radio.process_mmap()
        self.assertEqual(radio.get_memory(1).name, "Channel 1")
        self.assertEqual(len(radio.get_settings()), 0)
        with self.assertRaisesRegex(self.errors.RadioError, "Read the radio"):
            radio.sync_out()

    def test_bridge_upload_path(self):
        serial, radio = self._read()
        items = [self.bridge.memory_json(radio.get_memory(n))
                 for n in range(1, 9)]
        items[0]["name"] = "BRIDGE"
        new_slot = dict(items[0], location=9, name="NEW")
        skipped, _adjusted, written = self.bridge.prepare_upload_channels(
            radio, items + [new_slot])
        self.assertEqual((written, skipped), (9, []))
        for location in range(10, 20):
            self.bridge.erase_memory_with_extras(radio, location)
        self.bridge.apply_mapping_payload(
            radio, self.bridge.mapping_payload(radio), range(1, 10))
        self.assertEqual(
            [m["editable"] for m in self.bridge.mapping_payload(radio)],
            [True])
        self.assertTrue(self.bridge.settings_payload(radio)["hasSettings"])
        radio.sync_out()
        self.assertIn(b"BRIDGE",
                      serial.stored(self.cp.channel_address(0), 0x40))
        self.assertEqual(radio.get_memory(9).name, "NEW")

    def test_bridge_keeps_the_options_of_a_new_channel(self):
        _serial, radio = self._read()
        item = self.bridge.memory_json(radio.get_memory(2))
        item.update(location=30, name="COPY")
        wanted = {"ptt_prohibit": "On", "tx_color_code": 9,
                  "tx_contact": "2: World", "time_slot": "2"}
        for field in item["extras"]:
            field["value"] = wanted.get(field["name"], field["value"])
        skipped, _adjusted, written = self.bridge.prepare_upload_channels(
            radio, [item])
        self.assertEqual((skipped, written), ([], 1))
        memory = radio.get_memory(30)
        for name, value in wanted.items():
            self.assertEqual(str(memory.extra[name].value), str(value), name)
        self.assertEqual(str(memory.extra["channel_type"].value), "D-Digital")

    def test_d168_and_d878_refuse_each_other(self):
        for radio_class, model, wanted in (
                (self.d168, b"D878UV2", "AT-D878UVII Plus"),
                (self.d878, b"D168UV", "AT-D168UV")):
            radio = radio_class(FakeD878Serial(model=model))
            radio.status_fn = None
            with self.assertRaisesRegex(
                    Exception, 'Choose the "AnyTone %s" model' % wanted):
                radio.sync_in()


if __name__ == "__main__":
    unittest.main()
