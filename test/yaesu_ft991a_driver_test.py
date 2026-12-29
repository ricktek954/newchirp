"""Offline tests for the Yaesu FT-991A live CAT driver."""

from collections import deque
import importlib.util
from pathlib import Path
import struct
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_ft991a",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _record_pairs(name=b"VK3REG      ", frequency=146_650_000):
    return {
        0x3249: 0x0500,
        0x324B: 0x0080,
        0x324D: 0x0000,
        0x324F: 0x0100,
        0x3251: 0x0350,
        0x3253: 0x0440,
        0x3255: 0x001E,
        0x3257: 0x0096,
        0x3259: 0x080D,
        0x325B: 0x0000,
        0x325D: 0x0540,
        0x328F: 0x0C00,
        0x3291: 0x0000,
        0x3293: 0x0000,
        0x3295: (frequency >> 16) & 0xFFFF,
        0x3297: frequency & 0xFFFF,
        0x3299: 0x0000,
        0x329B: 0x0000,
        0x329D: int.from_bytes(name[0:2], "big"),
        0x329F: int.from_bytes(name[2:4], "big"),
        0x32A1: int.from_bytes(name[4:6], "big"),
        0x32A3: int.from_bytes(name[6:8], "big"),
        0x32A5: int.from_bytes(name[8:10], "big"),
        0x32A7: int.from_bytes(name[10:12], "big"),
    }


class FakeFT991ASerial:
    def __init__(self, pairs=None, identity=b"ID0670;"):
        self.identity = identity
        self.pairs = dict(pairs or {})
        self.timeout = 0.35
        self.baudrate = 38400
        self.writes = []
        self.responses = deque()

    def write(self, data):
        self.writes.append(bytes(data))
        if data == b"ID;":
            self.responses.append(self.identity)
            return len(data)
        if data == b"AI0;":
            self.responses.append(b"AI0;")
            return len(data)
        body = data[:-2]
        if data[:3] == b"SPR" and len(data) == 7:
            if data[-2] != sum(body) & 0xFF:
                self.responses.append(b"?;")
                return len(data)
            address = struct.unpack(">H", data[3:5])[0]
            first, second = divmod(self.pairs.get(address, 0), 0x100)
            checksum = (sum(body) + first + second) & 0xFF
            self.responses.append(
                body + bytes((first, second, checksum)) + b";"
            )
            return len(data)
        if data[:3] == b"SPW" and len(data) == 9:
            if data[-2] != sum(body) & 0xFF:
                self.responses.append(b"?;")
                return len(data)
            address = struct.unpack(">H", data[3:5])[0]
            self.pairs[address] = data[5] << 8 | data[6]
            self.responses.append(b"A;")
            return len(data)
        self.responses.append(b"?;")
        return len(data)

    def read(self, size):
        if not self.responses:
            return b""
        response = self.responses[0]
        chunk = response[:size]
        if len(chunk) == len(response):
            self.responses.popleft()
        else:
            self.responses[0] = response[size:]
        return chunk

    def reset_input_buffer(self):
        self.responses.clear()

    def close(self):
        pass


class YaesuFT991ADriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.directory = bridge.load_chirp(
            str(SOURCE),
            str(VENDOR),
            str(ROOT / "drivers"),
        )
        cls.bridge = bridge
        cls.radio_class = cls.directory.get_radio("Yaesu_FT-991A")

    def _pairs(self):
        pairs = {0x3229: 0x0100, 0x3239: 0x0100}
        pairs.update(_record_pairs())
        return pairs

    def test_driver_is_registered_as_experimental_live_cat(self):
        from chirp import chirp_common

        self.assertTrue(issubclass(self.radio_class, chirp_common.LiveRadio))
        self.assertTrue(
            issubclass(self.radio_class, chirp_common.ExperimentalRadio)
        )
        self.assertEqual(self.radio_class.MODEL, "FT-991A")

    def test_identifies_ft991a_and_decodes_captured_channel(self):
        serial = FakeFT991ASerial(self._pairs())
        radio = self.radio_class(serial)

        memory = radio.get_memory(1)

        self.assertEqual(memory.freq, 146_650_000)
        self.assertEqual(memory.name, "VK3REG")
        self.assertEqual(memory.mode, "FM")
        self.assertEqual(memory.duplex, "")
        self.assertEqual(memory.tmode, "")

    def test_detection_asks_again_after_garbage_from_the_previous_rate(self):
        # Same detection loop as the FTX-1 (mailbox UID 1900): the probe at
        # the wrong rate made the radio refuse the first ID; at the right one.
        class BufferedCATSerial(FakeFT991ASerial):
            garbage = False

            def write(self, data):
                if self.baudrate != 9600:
                    self.garbage = True
                    return len(data)
                if self.garbage:
                    self.garbage = False
                    self.responses.append(b"?;")
                    return len(data)
                return super().write(data)

        saved = self.radio_class._detected_baud
        self.addCleanup(setattr, self.radio_class, "_detected_baud", saved)
        self.radio_class._detected_baud = None
        serial = BufferedCATSerial(self._pairs())
        self.radio_class.detect_from_serial(serial)
        self.assertEqual(serial.baudrate, 9600)

    def test_write_session_finds_the_cat_baud_itself(self):
        # The bridge detects only on reads; a write opens a fresh session at
        # 38400. A radio set to 4800 answered ID; with 4 garbled bytes
        # (2026-12-03 report), so the driver must probe the rates itself.
        class SlowCATSerial(FakeFT991ASerial):
            def write(self, data):
                if self.baudrate != 4800:
                    self.writes.append(bytes(data))
                    self.responses.append(b"\x00\xfe\x78\x7e")
                    return len(data)
                return super().write(data)

        saved = self.radio_class._detected_baud
        self.addCleanup(setattr, self.radio_class, "_detected_baud", saved)
        self.radio_class._detected_baud = None
        serial = SlowCATSerial(self._pairs())
        radio = self.radio_class(serial)
        self.assertEqual(serial.baudrate, 4800)
        self.assertEqual(radio.get_memory(1).freq, 146_650_000)

    def test_edit_preserves_unknown_neighbor_bytes(self):
        serial = FakeFT991ASerial(self._pairs())
        radio = self.radio_class(serial)
        memory = radio.get_memory(1)
        memory.freq = 147_000_000
        memory.name = "TEST"
        memory.mode = "USB"
        memory.skip = "S"
        memory.duplex = "+"
        memory.offset = 600_000

        radio.set_memory(memory)
        reread = radio.get_memory(1)

        self.assertEqual(reread.freq, 147_000_000)
        self.assertEqual(reread.name, "TEST")
        self.assertEqual(reread.mode, "USB")
        self.assertEqual(reread.skip, "S")
        self.assertEqual(reread.duplex, "+")
        self.assertEqual(reread.offset, 600_000)
        self.assertEqual(serial.pairs[0x3249], 0x0101)
        self.assertEqual(serial.pairs[0x324B], 0x2280)

    def test_radio_modes_use_chirp_names(self):
        # A DATA-USB channel stopped a read with "not in valid list"
        # (mailbox UID 1355): every radio mode must be a CHIRP name.
        expected = {
            0x00: "LSB", 0x01: "USB", 0x02: "CW", 0x03: "CWR",
            0x04: "AM", 0x05: "FM", 0x06: "RTTY", 0x07: "RTTYR",
            0x08: "DIG", 0x09: "DIG", 0x0A: "PKT", 0x0B: "DN",
        }
        for code, mode in expected.items():
            with self.subTest(code=code):
                pairs = self._pairs()
                pairs[0x3249] = code << 8
                radio = self.radio_class(FakeFT991ASerial(pairs))
                self.assertEqual(radio.get_memory(1).mode, mode)
        from chirp import chirp_common

        radio = self.radio_class(FakeFT991ASerial(self._pairs()))
        self.assertLessEqual(
            set(radio.get_features().valid_modes), set(chirp_common.MODES)
        )

    def test_data_write_keeps_the_channel_sideband(self):
        for code in (0x08, 0x09):
            with self.subTest(code=code):
                pairs = self._pairs()
                pairs[0x3249] = code << 8
                serial = FakeFT991ASerial(pairs)
                radio = self.radio_class(serial)
                memory = radio.get_memory(1)
                memory.name = "FT8"
                radio.set_memory(memory)
                self.assertEqual(serial.pairs[0x3249] >> 8, code)

        serial = FakeFT991ASerial(self._pairs())
        radio = self.radio_class(serial)
        memory = radio.get_memory(1)
        memory.mode = "DIG"
        radio.set_memory(memory)
        self.assertEqual(serial.pairs[0x3249] >> 8, 0x09)

    def test_headless_live_adapter_round_trips_known_fields(self):
        serial = FakeFT991ASerial(self._pairs())
        radio = self.radio_class(serial)
        adapter = self.bridge.headless_live_adapter(radio)
        adapter.status_fn = lambda _status: None

        adapter.sync_in()
        memory = adapter.get_memory(1)
        memory.freq = 145_500_000
        memory.name = "ADAPTER"
        adapter.set_memory(memory)
        adapter.sync_out()

        reread = radio.get_memory(1)
        self.assertEqual(reread.freq, 145_500_000)
        self.assertEqual(reread.name, "ADAPTER")

    def test_receive_only_and_60m_channels_are_writable(self):
        # Mailbox UIDs 1316 and 1319: a 462.6625 MHz GMRS channel was
        # refused as outside the transmit bands, and 5.3465 MHz as having
        # no tuning step. The radio stores any receive frequency in hertz.
        for frequency in (462_662_500, 5_346_500, 121_500_000):
            serial = FakeFT991ASerial(self._pairs())
            radio = self.radio_class(serial)
            memory = radio.get_memory(1)
            memory.freq = frequency
            memory.mode = "USB" if frequency < 30_000_000 else "FM"
            memory.duplex = ""

            radio.set_memory(memory)

            self.assertEqual(radio.get_memory(1).freq, frequency)

    def test_live_write_skips_a_channel_the_radio_cannot_hold(self):
        serial = FakeFT991ASerial(self._pairs())
        radio = self.radio_class(serial)
        adapter = self.bridge.headless_live_adapter(radio)
        adapter.status_fn = lambda _status: None
        adapter.sync_in()
        memory = adapter.get_memory(1)
        memory.freq = 145_500_000
        memory.name = "KEEP"
        adapter.set_memory(memory)
        outside = memory.dupe()
        outside.number = 2
        outside.freq = 900_000_000
        outside.name = "FAR"
        adapter.set_memory(outside)

        adapter.sync_out()

        self.assertEqual(radio.get_memory(1).name, "KEEP")
        self.assertTrue(radio.get_memory(2).empty)
        self.assertEqual(
            [(item["location"], item["skipped"])
             for item in adapter.delete_refused],
            [(2, True)],
        )
        self.assertIn("900", adapter.delete_refused[0]["reason"])

    def test_ctcss_uses_yaesu_tone_table(self):
        serial = FakeFT991ASerial(self._pairs())
        radio = self.radio_class(serial)
        memory = radio.get_memory(1)
        memory.tmode = "Tone"
        memory.rtone = 100.0

        radio.set_memory(memory)
        reread = radio.get_memory(1)

        self.assertEqual(reread.tmode, "Tone")
        self.assertEqual(reread.rtone, 100.0)
        self.assertEqual(serial.pairs[0x328F] >> 8, 12)

    def test_erase_only_clears_visibility(self):
        serial = FakeFT991ASerial(self._pairs())
        radio = self.radio_class(serial)

        radio.erase_memory(1)

        self.assertTrue(radio.get_memory(1).empty)
        self.assertEqual(serial.pairs[0x3249], 0x0500)

    def test_bad_spr_checksum_fails_closed(self):
        serial = FakeFT991ASerial(self._pairs())
        radio = self.radio_class(serial)
        original_write = serial.write

        def corrupt_write(data):
            result = original_write(data)
            if data[:3] == b"SPR" and serial.responses:
                response = bytearray(serial.responses.pop())
                response[7] ^= 0xFF
                serial.responses.append(bytes(response))
            return result

        serial.write = corrupt_write

        with self.assertRaisesRegex(Exception, "checksum mismatch"):
            radio.get_memory(1)


    # 2026-12-05 report (mailbox UID 1276/1278): an original FT-991 answered
    # ID0570 at 38400, the FT-991A driver ignored it, probed the slower
    # rates and reported garbled bytes as "not received at any baud rate".
    def test_ft991a_names_the_ft991_instead_of_probing_on(self):
        saved = self.radio_class._detected_baud
        self.addCleanup(setattr, self.radio_class, "_detected_baud", saved)
        self.radio_class._detected_baud = None
        serial = FakeFT991ASerial(self._pairs(), identity=b"ID0570;")

        with self.assertRaisesRegex(Exception, "identifies as Yaesu FT-991 ") as caught:
            self.radio_class(serial)

        self.assertIn("Choose Yaesu FT-991 in the radio list", str(caught.exception))
        self.assertEqual(serial.baudrate, 38400)
        self.assertEqual(serial.writes, [b"ID;"])
        self.assertIsNone(self.radio_class._detected_baud)


class YaesuFT991DriverTest(unittest.TestCase):
    """The non-A FT-991: same records, CAT identity 0570."""

    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.directory = bridge.load_chirp(
            str(SOURCE),
            str(VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_class = cls.directory.get_radio("Yaesu_FT-991")

    def setUp(self):
        saved = self.radio_class._detected_baud
        self.addCleanup(setattr, self.radio_class, "_detected_baud", saved)
        self.radio_class._detected_baud = None

    def _pairs(self):
        pairs = {0x3229: 0x0100, 0x3239: 0x0100}
        pairs.update(_record_pairs())
        return pairs

    def test_registered_as_its_own_experimental_model(self):
        from chirp import chirp_common

        self.assertEqual(self.radio_class.MODEL, "FT-991")
        self.assertEqual(self.radio_class.CAT_ID, "0570")
        self.assertTrue(
            issubclass(self.radio_class, chirp_common.ExperimentalRadio)
        )
        ft991a = self.directory.get_radio("Yaesu_FT-991A")
        self.assertIsNot(self.radio_class, ft991a)
        self.assertIn("FT-991 (CAT ID 0570)", self.radio_class.get_prompts().info)

    def test_reads_the_captured_ft991_channel(self):
        # The fixture record is from the CHIRP issue 2531 capture, which is
        # RT Systems programming an FT-991 that answered ID0570.
        serial = FakeFT991ASerial(self._pairs(), identity=b"ID0570;")
        radio = self.radio_class(serial)

        memory = radio.get_memory(1)

        self.assertEqual(serial.baudrate, 38400)
        self.assertEqual(memory.freq, 146_650_000)
        self.assertEqual(memory.name, "VK3REG")

    def test_write_preserves_unknown_neighbor_bytes(self):
        serial = FakeFT991ASerial(self._pairs(), identity=b"ID0570;")
        radio = self.radio_class(serial)
        memory = radio.get_memory(1)
        memory.freq = 147_000_000
        memory.name = "TEST"
        memory.duplex = "+"
        memory.offset = 600_000

        radio.set_memory(memory)
        reread = radio.get_memory(1)

        self.assertEqual((reread.freq, reread.name), (147_000_000, "TEST"))
        self.assertEqual((reread.duplex, reread.offset), ("+", 600_000))
        # Offsets 16-17 are not channel fields the driver edits.
        self.assertEqual(serial.pairs[0x3259], 0x080D)

    def test_ft991_names_the_ft991a_when_the_radio_is_an_a(self):
        serial = FakeFT991ASerial(self._pairs(), identity=b"ID0670;")
        with self.assertRaisesRegex(Exception, "Choose Yaesu FT-991A"):
            self.radio_class(serial)


if __name__ == "__main__":
    unittest.main()
