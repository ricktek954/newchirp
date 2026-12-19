"""Offline tests for the AnyTone AT-D168UV driver and its controlled write."""

import importlib.util
from pathlib import Path
import sys
import unittest

from chirp_test_source import chirp_source

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anytone_d578uviii_driver_test as d578  # noqa: E402
from anytone_d878uvii_driver_test import CHANNEL_129, FakeD878Serial  # noqa: E402,E501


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
    record[0x21] = 0x00
    record[0x20] = 0x00
    record[0x23:0x33] = ("Channel %i" % (index + 1)).encode().ljust(16, b"\0")
    record[0x3F] = 0x0D
    return bytes(record)


class FakeD168Serial(FakeD878Serial):
    """The D878 fake (channels in banks 0 and 1) with a D168UV identity."""

    def __init__(self, model=b"D168UV"):
        super().__init__(model=model)
        self.log = []

    def write(self, data):
        self.log.append(bytes(data))
        return super().write(data)


class FactoryD168Serial(FakeD168Serial):
    """A factory-reset AT-D168UV: channels 1-8, no zones."""

    def __init__(self):
        super().__init__(model=b"D168UV")
        self.memory = {}
        bitmap = bytearray(0x200)
        bitmap[0] = 0xFF
        # Every 16-byte frame is stored: the fake returns FF for a
        # missing frame, which would mark channels 129+ as used.
        self._put(d578.CHANNEL_BITMAP, bitmap)
        self._put(d578.ZONE_BITMAP, bytes(0x20))
        for index in range(8):
            self._put(d578.CHANNEL_BANKS + index * 0x40,
                      _factory_record(index))
        self.writes = []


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
        from chirp import chirp_common, errors
        cls.chirp_common = chirp_common
        cls.errors = errors

    def _read(self, radio_class, serial):
        radio = radio_class(serial)
        radio.status_fn = None
        radio.sync_in()
        serial.writes.clear()
        if hasattr(serial, "log"):
            serial.log.clear()
        return radio

    def _factory(self):
        serial = FactoryD168Serial()
        return serial, self._read(self.d168, serial)

    def _written_addresses(self, serial):
        return [int.from_bytes(frame[1:5], "big") for frame in serial.writes]

    def test_registered_writable_and_experimental(self):
        self.assertEqual(self.d168.VENDOR, "AnyTone")
        self.assertEqual(self.d168.MODEL, "AT-D168UV")
        self.assertFalse(self.d168.NEWCHIRP_WRITE_DISABLED)
        self.assertEqual(self.d168.BAUD_RATE, 115200)
        self.assertIn("controlled", self.d168.get_prompts().experimental)
        features = self.d168(None).get_features()
        self.assertEqual(
            [str(level) for level in features.valid_power_levels],
            ["Low", "Mid", "High", "Turbo"],
        )
        self.assertEqual(features.memory_bounds[1], 4000)

    def test_session_and_channel_map_follow_the_d878_layout(self):
        radio = self._read(self.d168, FakeD168Serial())
        first = radio.get_memory(1)
        self.assertEqual((first.freq, first.name, first.mode),
                         (438_800_000, "Alabama", "DMR"))
        bank_two = radio.get_memory(129)
        self.assertEqual(radio._channel_address(129), CHANNEL_129)
        self.assertEqual((bank_two.freq, bank_two.name),
                         (145_500_000, "BANK TWO"))
        self.assertEqual(str(bank_two.power), "Turbo")
        zones = radio.get_bank_model().get_mappings()
        self.assertEqual(zones[0].get_name(), "Mississippi")
        self.assertEqual(radio._model_name, "D168UV")

    def test_factory_channels_show_the_cps_channel_types(self):
        _serial, radio = self._factory()
        types = [str(radio.get_memory(n).extra["channel_type"].value)
                 for n in range(1, 5)]
        self.assertEqual(types, ["A-Analog", "D-Digital", "A+D TX A",
                                 "D+A TX D"])
        first = radio.get_memory(1)
        self.assertEqual((first.mode, first.tmode, first.duplex,
                          str(first.power)), ("FM", "", "", "Turbo"))

    def test_unedited_channels_round_trip_byte_for_byte(self):
        _serial, radio = self._factory()
        before = bytes(radio._sparse.data)
        for number in range(1, 9):
            radio.set_memory(radio.get_memory(number))
        self.assertEqual(bytes(radio._sparse.data), before)

    def test_name_edit_writes_only_existing_channel_records(self):
        serial, radio = self._factory()
        memory = radio.get_memory(1)
        memory.name = "SIMPLEX"
        radio.set_memory(memory)
        radio.sync_out()
        expected = [
            d578.CHANNEL_BANKS + index * 0x40 + offset
            for index in range(8) for offset in range(0, 0x40, 0x10)
        ]
        self.assertEqual(self._written_addresses(serial), expected)
        # The radio's channel bitmap is read before the first write frame.
        first_write = next(i for i, frame in enumerate(serial.log)
                           if frame[:1] == b"W")
        self.assertIn(b"R" + d578.CHANNEL_BITMAP.to_bytes(4, "big") + b"\x10",
                      serial.log[:first_write])
        record = bytearray(_factory_record(0))
        record[0x23:0x33] = b"SIMPLEX".ljust(16, b"\0")
        stored = b"".join(serial.memory[d578.CHANNEL_BANKS + offset]
                          for offset in range(0, 0x40, 0x10))
        self.assertEqual(stored, bytes(record))
        self.assertEqual(serial.log[-1], b"END")

    def test_power_and_mixed_type_are_kept_on_edit(self):
        _serial, radio = self._factory()
        memory = radio.get_memory(3)          # A+D TX A
        memory.name = "MIXED"
        memory.power = radio.get_features().valid_power_levels[1]
        radio.set_memory(memory)
        record = radio._channel_record(3)
        self.assertEqual(record[8] & 0x03, 2)          # still A+D TX A
        self.assertEqual((record[8] >> 2) & 0x03, 1)   # Mid
        self.assertEqual(record[8] & 0x10, 0x10)       # still 25K
        self.assertEqual(str(radio.get_memory(3).power), "Mid")

    def test_frequency_and_tones_encode_like_the_cps(self):
        _serial, radio = self._factory()
        memory = radio.get_memory(5)
        memory.freq = 146_940_000
        memory.duplex = "-"
        memory.offset = 600_000
        memory.tmode = "TSQL"
        memory.rtone = 88.5
        memory.ctone = 100.0
        radio.set_memory(memory)
        record = radio._channel_record(5)
        self.assertEqual(record[0:8].hex(), "1469400000060000")
        self.assertEqual(record[8] >> 6, 2)
        self.assertEqual(record[9] & 0x0F, 0x05)       # CTCSS TX and RX
        self.assertEqual((record[0x0A], record[0x0B]), (13, 13))  # 100.0
        back = radio.get_memory(5)
        self.assertEqual((back.tmode, back.ctone, back.duplex, back.offset),
                         ("TSQL", 100.0, "-", 600_000))

    def test_dcs_polarity_is_tx_then_rx(self):
        _serial, radio = self._factory()
        memory = radio.get_memory(7)
        memory.tmode = "DTCS"
        memory.dtcs = 23
        memory.dtcs_polarity = "NR"
        radio.set_memory(memory)
        record = radio._channel_record(7)
        self.assertEqual(int.from_bytes(record[0x0C:0x0E], "little"), 0o23)
        self.assertEqual(int.from_bytes(record[0x0E:0x10], "little"),
                         0o23 + 512)
        self.assertEqual(radio.get_memory(7).dtcs_polarity, "NR")

    def test_add_and_delete_are_refused(self):
        _serial, radio = self._factory()
        new = self.chirp_common.Memory(9)
        new.freq = 446_000_000
        new.mode = "FM"
        with self.assertRaisesRegex(self.chirp_common.ImmutableValueError,
                                    "Adding channels"):
            radio.set_memory(new)
        with self.assertRaisesRegex(self.errors.RadioError, "Deleting"):
            radio.erase_memory(1)
        radio.erase_memory(9)                  # already empty: no-op
        self.assertTrue(radio._bitmap("channel_bitmap", 0))
        self.assertFalse(radio._bitmap("channel_bitmap", 8))

    def test_color_code_and_zones_are_read_only(self):
        _serial, radio = self._factory()
        memory = radio.get_memory(2)
        self.assertFalse(memory.extra["color_code"].value.get_mutable())
        payload = self.bridge.mapping_payload(radio)
        self.assertEqual([model["editable"] for model in payload], [False])

    def test_bitmap_mismatch_on_the_radio_writes_nothing(self):
        serial, radio = self._factory()
        bitmap = bytearray(serial.memory[d578.CHANNEL_BITMAP])
        bitmap[1] = 0x01                       # channel 9 added in the CPS
        serial._put(d578.CHANNEL_BITMAP, bitmap)
        with self.assertRaisesRegex(self.errors.RadioError,
                                    "Nothing was written"):
            radio.sync_out()
        self.assertEqual(serial.writes, [])
        self.assertEqual(serial.log[-1], b"END")

    def test_zone_change_is_refused_before_any_radio_io(self):
        serial = FakeD168Serial()
        radio = self._read(self.d168, serial)
        serial.log.clear()
        radio._set_zone_name(0, "Changed")
        with self.assertRaisesRegex(self.errors.RadioError, "zone names"):
            radio.sync_out()
        self.assertEqual(serial.log, [])

    def test_saved_image_reopens_and_writes(self):
        import tempfile
        serial, radio = self._factory()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "d168.img"
            radio.save_mmap(str(path))
            reopened = self.d168(str(path))
        self.assertEqual(reopened.get_memory(4).name, "Channel 4")
        memory = reopened.get_memory(4)
        memory.name = "FILE EDIT"
        reopened.set_memory(memory)
        reopened.pipe = serial
        reopened.status_fn = None
        reopened.sync_out()
        self.assertEqual(len(serial.writes), 32)

    def test_bridge_upload_path_edits_one_channel(self):
        serial, radio = self._factory()
        items = [self.bridge.memory_json(radio.get_memory(n))
                 for n in range(1, 9)]
        items[0]["name"] = "BRIDGE"
        new_slot = dict(items[1], location=9, name="NEW")
        skipped, _adjusted, written = self.bridge.prepare_upload_channels(
            radio, items + [new_slot])
        self.assertEqual(written, 8)
        self.assertEqual([entry["location"] for entry in skipped], [9])
        self.assertIn("Adding channels", skipped[0]["reason"])
        for location in range(9, 20):       # unused slots arrive as cleared
            self.bridge.erase_memory_with_extras(radio, location)
        self.bridge.apply_mapping_payload(
            radio, self.bridge.mapping_payload(radio), range(1, 9))
        radio.sync_out()
        self.assertEqual(len(serial.writes), 32)
        changed = [
            n for n in range(1, 9)
            if radio._channel_record(n) != _factory_record(n - 1)
        ]
        self.assertEqual(changed, [1])

    def test_d168_and_d878_refuse_each_other(self):
        with self.assertRaisesRegex(
                Exception, 'Choose the "AnyTone AT-D878UVII Plus" model'):
            self._read(self.d168, FakeD168Serial(model=b"D878UV2"))
        with self.assertRaisesRegex(
                Exception, 'Choose the "AnyTone AT-D168UV" model'):
            self._read(self.d878, FakeD168Serial(model=b"D168UV"))

    def test_channel_bank_addresses_match_qdmr(self):
        radio = self.d168(None)
        self.assertEqual(radio._channel_address(1), d578.CHANNEL_BANKS)
        self.assertEqual(radio._channel_address(4000),
                         d578.CHANNEL_BANKS + 31 * 0x40000 + 31 * 0x40)


if __name__ == "__main__":
    unittest.main()
