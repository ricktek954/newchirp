"""Offline replay tests for the CPS-derived KSUN UV-K60 Plus driver."""

from collections import deque
import importlib.util
from pathlib import Path
import struct
import sys
import unittest
from unittest import mock

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
IMAGE_SIZE = 0x2A00
CHANNEL_START = 0x10
NAME_START = 0x0D40
IN_USE_MAP = 0x1A00
SCAN_MAP = 0x1A20


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_uvk60plus",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


bridge = _load_bridge()
directory = bridge.load_chirp(
    str(SOURCE),
    str(PYTHON_VENDOR),
    str(ROOT / "drivers"),
)
driver = sys.modules["newchirp.drivers.newchirp_uvk60plus"]
driver.time.sleep = lambda *_args, **_kwargs: None
chirp_common = driver.chirp_common


def _bcd_frequency(frequency):
    digits = f"{frequency // 10:08d}"
    return bytes.fromhex(digits)[::-1]


def _bcd_tone(frequency):
    digits = f"{round(frequency * 10):04d}"
    return bytes.fromhex(digits)[::-1]


def _channel(rx, tx, rx_tone=None, tx_tone=None, options=b"\x00\x00\x20\x00"):
    record = bytearray(b"\xff" * 16)
    record[0:4] = _bcd_frequency(rx)
    record[4:8] = (
        b"\xff" * 4 if tx is None else _bcd_frequency(tx)
    )
    record[8:10] = (
        b"\xff\xff" if rx_tone is None else _bcd_tone(rx_tone)
    )
    record[10:12] = (
        b"\xff\xff" if tx_tone is None else _bcd_tone(tx_tone)
    )
    record[12:16] = options
    return bytes(record)


def _mark(image, base, number, value=True):
    index = number - 1
    if index >= 128:
        base += 0x10
        index -= 128
    if value:
        image[base + index // 8] |= 1 << (index % 8)
    else:
        image[base + index // 8] &= ~(1 << (index % 8)) & 0xFF


def _synthetic_image():
    image = bytearray(b"\xff" * IMAGE_SIZE)
    image[IN_USE_MAP:IN_USE_MAP + 0x40] = b"\x00" * 0x40
    image[NAME_START:NAME_START + 199 * 8] = b"\x00" * (199 * 8)
    image[0x1B40:0x1B60] = bytes.fromhex(
        "000000000000000000000000000000005087834350878343ffffffff00001000"
    )
    # Owner sample layout (UID 878): channel 1 a UK repeater with a
    # 118.8 Hz tone, channel 2 receive-only airband.
    image[CHANNEL_START:CHANNEL_START + 16] = _channel(
        438_387_500,
        430_787_500,
        tx_tone=118.8,
        options=b"\x00\x00\x29\x00",
    )
    image[CHANNEL_START + 16:CHANNEL_START + 32] = _channel(
        121_175_000,
        None,
        options=b"\x00\x00\x10\x01",
    )
    for number in (1, 2):
        _mark(image, IN_USE_MAP, number)
        _mark(image, SCAN_MAP, number)
    image[NAME_START:NAME_START + 8] = b"GB3DI\x00\x00\x00"
    image[NAME_START + 8:NAME_START + 16] = b"FFG1\x00\x00\x00\x00"
    # The radio's default label table at 0x2000 ("频道001", GBK) is not
    # the channel name.
    image[0x2000:0x2010] = b"\xc6\xb5\xb5\xc0" + b"001         "
    return bytes(image)


class FakeUVK60PlusSerial:
    def __init__(self, image=None, chunk_size=37, bad_at=None,
                 nak_at=None):
        self.image = bytearray(
            image if image is not None else _synthetic_image()
        )
        self.chunk_size = chunk_size
        self.bad_at = bad_at
        self.nak_at = nak_at
        self.timeout = 0.25
        self.baudrate = 9600
        self.bytesize = 8
        self.parity = "N"
        self.stopbits = 1
        self._rx = bytearray()
        self.writes = []
        self.addresses = []
        self.written = []

    def _queue(self, data):
        self._rx.extend(data)

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        if data == b"P{OJI}E":
            self._queue(b"\x06")
        elif data == b"\x02":
            self._queue(b"P31183\xff\xff")
        elif data == b"\x06":
            self._queue(b"\x06")
        elif len(data) == 4 and data[:1] == b"R":
            address = struct.unpack(">H", data[1:3])[0]
            length = data[3]
            self.addresses.append(address)
            payload = bytes(self.image[address:address + length])
            checksum = sum(payload) & 0xFF
            if address == self.bad_at:
                checksum ^= 0xFF
            self._queue(
                b"W"
                + data[1:4]
                + payload
                + bytes((checksum,))
            )
        elif len(data) == 37 and data[:1] == b"W":
            address = struct.unpack(">H", data[1:3])[0]
            if data[3] != 0x20:
                raise AssertionError("bad write length %r" % data[3])
            if sum(data[4:36]) & 0xFF != data[36]:
                raise AssertionError("bad write checksum at %04X" % address)
            self.written.append(address)
            if address == self.nak_at:
                self._queue(b"\x15")
                return len(data)
            self.image[address:address + 32] = data[4:36]
            self._queue(b"\x06")
        elif data != b"E":
            raise AssertionError(
                "Unexpected UV-K60 Plus command: %s" % data.hex()
            )
        return len(data)

    def read(self, size=1):
        count = min(size, self.chunk_size, len(self._rx))
        data = bytes(self._rx[:count])
        del self._rx[:count]
        return data

    def reset_input_buffer(self):
        self._rx.clear()

    def close(self):
        pass


EXPECTED_BLOCKS = (
    list(range(0x0000, 0x1F40, 0x20)) + list(range(0x2000, 0x2A00, 0x20))
)


class UVK60PlusDriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.radio_class = directory.get_radio("KSUN_UV-K60-Plus")

    def _radio(self, serial):
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None
        return radio

    def _loaded(self, image=None):
        image = image if image is not None else _synthetic_image()
        radio = self._radio(FakeUVK60PlusSerial(image))
        radio._mmap = driver.memmap.MemoryMapBytes(bytes(image))
        radio.process_mmap()
        return radio

    def test_registration_and_experimental_write_policy(self):
        self.assertEqual(self.radio_class.__name__, "KSUNUVK60Plus")
        self.assertEqual(
            self.radio_class.__module__,
            "newchirp.drivers.newchirp_uvk60plus",
        )
        self.assertFalse(
            getattr(self.radio_class, "NEWCHIRP_WRITE_DISABLED", False)
        )
        prompts = self.radio_class.get_prompts()
        self.assertIn("experimental", prompts.experimental.lower())
        self.assertTrue(prompts.pre_upload)
        features = self._loaded().get_features()
        self.assertEqual(features.memory_bounds, (1, 199))
        self.assertFalse(features.has_settings)

    def test_full_sparse_image_read_and_reassembly(self):
        image = _synthetic_image()
        serial = FakeUVK60PlusSerial(image, chunk_size=3)
        radio = self._radio(serial)

        radio.sync_in()

        self.assertEqual(radio.get_mmap().get_packed(), image)
        self.assertEqual(serial.writes[0], b"P{OJI}E")
        self.assertEqual(serial.writes[1], b"\x02")
        self.assertEqual(serial.addresses, EXPECTED_BLOCKS)
        self.assertEqual(serial.writes[-1], b"E")

    def test_channel_decode_uses_mh580_name_table_and_options(self):
        radio = self._loaded()

        repeater = radio.get_memory(1)
        self.assertEqual(repeater.freq, 438_387_500)
        self.assertEqual(repeater.duplex, "-")
        self.assertEqual(repeater.offset, 7_600_000)
        self.assertEqual(repeater.tmode, "Tone")
        self.assertEqual(repeater.rtone, 118.8)
        self.assertEqual(repeater.name, "GB3DI")
        self.assertEqual(repeater.mode, "NFM")
        self.assertEqual(str(repeater.power), "High")
        self.assertEqual(repeater.skip, "")

        receive_only = radio.get_memory(2)
        self.assertEqual(receive_only.freq, 121_175_000)
        self.assertEqual(receive_only.duplex, "off")
        self.assertEqual(receive_only.name, "FFG1")
        self.assertEqual(receive_only.mode, "FM")
        self.assertEqual(str(receive_only.power), "Mid")
        self.assertTrue(radio.get_memory(3).empty)
        self.assertTrue(radio.get_memory(199).empty)

    def test_dcs_decode(self):
        image = bytearray(_synthetic_image())
        record = bytearray(_channel(446_006_250, 446_006_250))
        record[8:10] = b"\x23\x80"      # RX D023N
        record[10:12] = b"\x54\xc7"     # TX D754I
        image[CHANNEL_START + 0x20:CHANNEL_START + 0x30] = record
        _mark(image, IN_USE_MAP, 3)
        memory = self._loaded(bytes(image)).get_memory(3)
        self.assertEqual(memory.tmode, "Cross")
        self.assertEqual(memory.cross_mode, "DTCS->DTCS")
        self.assertEqual(memory.dtcs, 754)
        self.assertEqual(memory.rx_dtcs, 23)
        self.assertEqual(memory.dtcs_polarity, "RN")

    def test_in_use_map_controls_visibility_and_scan_map_controls_skip(self):
        # 2026-11-21 owner read: records 1-97 present, in-use map marks
        # 1-83; MH-580 showed 83 and blanked records 84-97.
        image = bytearray(_synthetic_image())
        for number in range(1, 98):
            start = CHANNEL_START + (number - 1) * 16
            image[start:start + 16] = _channel(145_500_000, 145_500_000)
        for base in (IN_USE_MAP, SCAN_MAP):
            image[base:base + 16] = b"\xff" * 10 + b"\x07" + b"\x00" * 5
        radio = self._loaded(bytes(image))
        shown = [n for n in range(1, 200) if not radio.get_memory(n).empty]
        self.assertEqual(shown, list(range(1, 84)))

        # Clearing only the scan bit keeps the channel and marks it skip.
        image[SCAN_MAP + 10] = 0x03
        radio = self._loaded(bytes(image))
        self.assertFalse(radio.get_memory(83).empty)
        self.assertEqual(radio.get_memory(83).skip, "S")
        image[IN_USE_MAP + 10] = 0x03
        radio = self._loaded(bytes(image))
        self.assertTrue(radio.get_memory(83).empty)

    def test_new_channel_uses_mh580_defaults(self):
        radio = self._loaded()
        memory = chirp_common.Memory(150)
        memory.freq = 145_500_000
        memory.name = "CALL"
        memory.power = driver.POWER_LEVELS[2]
        memory.mode = "NFM"
        memory.tmode = "TSQL"
        memory.ctone = 88.5
        self.assertEqual(radio.validate_memory(memory), [])
        radio.set_memory(memory)

        mmap = radio.get_mmap()
        start = CHANNEL_START + 149 * 16
        self.assertEqual(
            mmap[start:start + 16].hex(),
            "00005514000055148508850800000800",
        )
        self.assertEqual(mmap[NAME_START + 149 * 8:NAME_START + 150 * 8],
                         b"CALL\x00\x00\x00\x00")
        # Channel 150 is bit 21 of the second map row.
        self.assertEqual(mmap[IN_USE_MAP + 0x10 + 2][0], 0x20)
        self.assertEqual(mmap[SCAN_MAP + 0x10 + 2][0], 0x20)

        back = radio.get_memory(150)
        self.assertEqual(back.freq, 145_500_000)
        self.assertEqual(back.tmode, "TSQL")
        self.assertEqual(back.ctone, 88.5)
        self.assertEqual(back.mode, "NFM")
        self.assertEqual(str(back.power), "Low")
        self.assertEqual(back.name, "CALL")

    def test_edit_preserves_unknown_option_bits(self):
        radio = self._loaded()
        memory = radio.get_memory(1)
        memory.mode = "FM"
        memory.power = driver.POWER_LEVELS[1]
        memory.skip = "S"
        memory.tmode = "Cross"
        memory.cross_mode = "Tone->DTCS"
        memory.rtone = 67.0
        memory.rx_dtcs = 645
        memory.dtcs_polarity = "NR"
        for setting in memory.extra:
            if setting.get_name() == "busy_lock":
                setting.value = True
            elif setting.get_name() == "ptt_id":
                setting.value = "EOT"
        radio.set_memory(memory)

        record = radio.get_mmap()[CHANNEL_START:CHANNEL_START + 16]
        self.assertEqual(record[8:10], b"\x45\xc6")   # RX D645I
        self.assertEqual(record[10:12], b"\x70\x06")  # TX 67.0
        self.assertEqual(record[13], 0x84)            # EOT + busy lock
        self.assertEqual(record[14], 0x11)            # mid, wide, bit 0 kept
        self.assertEqual(record[15], 0x00)
        self.assertFalse(radio.get_mmap()[SCAN_MAP][0] & 1)
        self.assertTrue(radio.get_mmap()[IN_USE_MAP][0] & 1)

    def test_delete_matches_mh580(self):
        radio = self._loaded()
        radio.set_memory(chirp_common.Memory(1, empty=True))
        mmap = radio.get_mmap()
        self.assertEqual(mmap[CHANNEL_START:CHANNEL_START + 16],
                         b"\xff" * 16)
        self.assertFalse(mmap[IN_USE_MAP][0] & 1)
        self.assertFalse(mmap[SCAN_MAP][0] & 1)
        self.assertTrue(radio.get_memory(1).empty)

    def test_validation_follows_mh580_limits(self):
        radio = self._loaded()
        memory = chirp_common.Memory(5)
        memory.freq = 145_500_000
        memory.duplex = "off"
        self.assertTrue(radio.validate_memory(memory))
        memory.duplex = "+"
        memory.offset = 400_000_000
        self.assertTrue(radio.validate_memory(memory))
        memory.duplex = "split"
        memory.offset = 435_000_000
        self.assertEqual(radio.validate_memory(memory), [])
        memory.freq = 600_000_000
        self.assertTrue(radio.validate_memory(memory))
        # Receive-only channels the radio already holds stay editable.
        receive_only = radio.get_memory(2)
        receive_only.name = "AIR"
        self.assertEqual(radio.validate_memory(receive_only), [])
        radio.set_memory(receive_only)
        self.assertEqual(
            radio.get_mmap()[CHANNEL_START + 0x14:CHANNEL_START + 0x18],
            b"\xff" * 4,
        )

    def test_write_follows_mh580_sequence(self):
        radio = self._loaded()
        memory = radio.get_memory(1)
        memory.freq = 439_000_000
        radio.set_memory(memory)
        expected = radio.get_mmap().get_packed()
        serial = FakeUVK60PlusSerial(_synthetic_image(), chunk_size=5)
        radio.pipe = serial

        radio.sync_out()

        self.assertEqual(serial.writes[:3], [b"P{OJI}E", b"\x02", b"\x06"])
        self.assertEqual(serial.writes[3], b"R\x1b\x40\x20")
        self.assertEqual(serial.written, EXPECTED_BLOCKS)
        self.assertEqual(serial.writes[-1], b"E")
        for frame in serial.writes[4:-1]:
            self.assertEqual(len(frame), 37)
        self.assertNotIn(0x1F40, serial.written)
        self.assertEqual(bytes(serial.image[:0x1F40]), expected[:0x1F40])
        self.assertEqual(bytes(serial.image[0x2000:]), expected[0x2000:])

    def test_write_stops_at_first_rejected_block_without_retry(self):
        radio = self._loaded()
        serial = FakeUVK60PlusSerial(_synthetic_image(), nak_at=0x0040)
        radio.pipe = serial
        with self.assertRaisesRegex(Exception, "rejected block 0x0040"):
            radio.sync_out()
        self.assertEqual(serial.written, [0x0000, 0x0020, 0x0040])
        self.assertNotIn(b"E", serial.writes)

    def test_write_refuses_image_from_another_radio(self):
        radio = self._loaded()
        other = bytearray(_synthetic_image())
        other[0x1B40:0x1B46] = b"123456"
        serial = FakeUVK60PlusSerial(bytes(other))
        radio.pipe = serial
        with self.assertRaisesRegex(Exception, "not read from"):
            radio.sync_out()
        self.assertEqual(serial.written, [])

    def test_bad_checksum_retries_same_page_then_fails(self):
        serial = FakeUVK60PlusSerial(bad_at=0x0060)
        radio = self._radio(serial)

        with self.assertRaisesRegex(Exception, "did not return block"):
            radio.sync_in()

        self.assertEqual(serial.addresses.count(0x0060), 3)


if __name__ == "__main__":
    unittest.main()
