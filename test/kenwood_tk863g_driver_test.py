"""Offline tests for the experimental Kenwood TK-863G driver."""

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

MEM_SIZE = 0x8000
CHANNEL_OFFSET = 0x0320
IDENTITY_OFFSET = 0x5900
# Blocks KPG-76D 0x403a10 reads for the synthetic image (channel range 3-3).
CPS_BLOCKS = (
    [0, 1, 2, 3] + list(range(0x50, 0x54)) + list(range(0x58, 0x80))
)
MODEL = "Kenwood_TK-863G"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_tk863g",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _lbcd(value):
    digits = "%08i" % value
    return bytes(
        int(digits[index:index + 2], 16)
        for index in range(6, -1, -2)
    )


def _channel_record(number, rx, tx, name, tone=1738, wide=True):
    record = bytearray(b"\xFF" * 0x20)
    record[0] = number
    record[1:5] = _lbcd(rx // 10)
    record[5:9] = _lbcd(tx // 10)
    record[9:11] = bytes((0x35, 0x32))
    record[11:13] = struct.pack("<H", tone)
    record[13:15] = struct.pack("<H", tone)
    record[15:23] = name.encode("ascii").ljust(8, b" ")[:8]
    record[26] = 0xFE if wide else 0xF6
    record[27] = 0xFB if rx != tx else 0xDB
    return bytes(record)


def _synthetic_image():
    image = bytearray(b"\xFF" * MEM_SIZE)
    # Block 0 names the channel blocks (u16 at 0x5C and 0x5E) and byte 0x40
    # turns that range on, as in the owner's KPG-76D DAT.
    image[0x40] = 0x01
    image[0x5C:0x60] = b"\x03\x00\x03\x00"
    image[IDENTITY_OFFSET:IDENTITY_OFFSET + 7] = b"TK-863G"
    image[CHANNEL_OFFSET:CHANNEL_OFFSET + 0x20] = _channel_record(
        1,
        451_787_500,
        456_787_500,
        "REPEATER",
    )
    image[CHANNEL_OFFSET + 0x20:CHANNEL_OFFSET + 0x40] = _channel_record(
        2,
        451_787_500,
        451_787_500,
        "DIRECT",
    )
    return bytes(image)


def _dat_image():
    # KPG-76D 0x406d10: 0x40-byte header, radio image, 0x30-byte trailer.
    header = bytearray(b"\xFF" * 0x40)
    header[:6] = b"KPG76D"
    header[10:20] = b"V1.00M0863"
    trailer = b"\xEE" * 0x30
    return bytes(header) + _synthetic_image() + trailer


def _read_image(image):
    """What a KPG-76D-style read leaves: blocks it skips stay FF."""
    result = bytearray(b"\xFF" * MEM_SIZE)
    for block in CPS_BLOCKS:
        start = block * 0x100
        result[start:start + 0x100] = image[start:start + 0x100]
    return bytes(result)


class FakeKpg76Serial:
    def __init__(self, image, chunk_size=1024, corrupt_first=False,
                 session_delay=0.0, short_sessions=0):
        self.image = bytearray(image)
        # Number of 0x7C requests answered with only one byte (INBOX:1000).
        self.short_sessions = short_sessions
        # Seconds the radio takes to answer 0x7C; bytes are released only
        # when the read timeout in force is long enough to wait for them.
        self.session_delay = session_delay
        self._held = b""
        self.chunk_size = chunk_size
        self.corrupt_first = corrupt_first
        self.timeout = 1
        self.baudrate = 9600
        self.bytesize = 8
        self.parity = "N"
        self.stopbits = 2
        self.rtscts = False
        self.xonxoff = False
        self._rx = bytearray()
        self.writes = []
        self.addresses = []
        self.commands = []
        self._first_block = True

    @staticmethod
    def _tuning_record():
        payload = bytes(range(32))
        return b"N" + payload + bytes((sum(payload) & 0xFF,))

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        if data == b"PROGRAM":
            self._rx.extend(b"\x06")
        elif data == b"\x02":
            self._rx.extend(b"M0863\x06\xff\xf2")
        elif data == b"NRK":
            self._rx.extend(self._tuning_record())
        elif data == b"\x7c" and self.short_sessions:
            self.short_sessions -= 1
            self._rx.extend(b"\x12")
        elif data == b"\x7c":
            if self.session_delay:
                self._held = b"\x12\x34"
            else:
                self._rx.extend(b"\x12\x34")
        elif data == b"\x15":
            self._rx.extend(b"\x06")
        elif data == b"\x06":
            self._rx.extend(b"\x06")
        elif data == b"E":
            self._rx.extend(b"\x06")
        elif len(data) == 3 and data[:1] in (b"R", b"T"):
            # KPG-76D asks for a block number: 52 00 0D is block 0x0D.
            block = struct.unpack(">H", data[1:])[0]
            if block >= 0x80:
                raise AssertionError("byte address on the wire: %r" % data)
            address = block * 0x100
            self.addresses.append(address)
            self.commands.append(data[:1])
            payload = self.image[address:address + 0x100].ljust(
                0x100, b"\xFF"
            )
            checksum = sum(payload) & 0xFF
            if self.corrupt_first and self._first_block:
                checksum ^= 0xFF
                self._first_block = False
            self._rx.extend(b"W")
            self._rx.extend(payload)
            self._rx.extend(bytes((checksum,)))
        return len(data)

    def read(self, size=1):
        if self._held:
            if self.timeout < self.session_delay:
                return b""
            self._rx.extend(self._held)
            self._held = b""
        count = min(size, self.chunk_size, len(self._rx))
        data = bytes(self._rx[:count])
        del self._rx[:count]
        return data

    def flush(self):
        pass

    def reset_input_buffer(self):
        self._rx.clear()

    def close(self):
        pass


class KenwoodTK863GDriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = _load_bridge().load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_class = cls.directory.get_radio(MODEL)
        from chirp import memmap

        cls.memmap = memmap

    def _radio_from_image(self, image):
        radio = self.radio_class(FakeKpg76Serial(image))
        radio._mmap = self.memmap.MemoryMapBytes(bytes(image))
        radio.process_mmap()
        return radio

    def test_catalog_and_read_only_policy(self):
        self.assertEqual(
            self.radio_class.__name__, "KenwoodTK863GRadio"
        )
        prompts = self.radio_class.get_prompts()
        self.assertIn("experimental", prompts.experimental.lower())
        self.assertIn("read-only", prompts.experimental.lower())
        self.assertIn("KPG-76D", prompts.info)

        radio = self.radio_class(FakeKpg76Serial(_synthetic_image()))
        with self.assertRaisesRegex(Exception, "read-only"):
            radio.sync_out()
        with self.assertRaisesRegex(Exception, "disabled"):
            radio.set_memory(None)

    def test_oem_dat_is_unwrapped_and_channels_decode(self):
        self.assertTrue(self.radio_class.match_model(_dat_image(), "test.dat"))
        radio = self.radio_class(FakeKpg76Serial(_dat_image()))
        radio._mmap = self.memmap.MemoryMapBytes(_dat_image())
        radio.process_mmap()

        self.assertEqual(len(radio.get_mmap().get_packed()), MEM_SIZE)
        repeater = radio.get_memory(1)
        self.assertEqual(repeater.freq, 451_787_500)
        self.assertEqual(repeater.offset, 5_000_000)
        self.assertEqual(repeater.duplex, "+")
        self.assertEqual(repeater.name, "REPEATER")
        self.assertEqual(repeater.mode, "FM")
        self.assertEqual(repeater.tmode, "TSQL")
        self.assertEqual(repeater.ctone, 173.8)

        direct = radio.get_memory(2)
        self.assertEqual(direct.freq, 451_787_500)
        self.assertEqual(direct.offset, 0)
        self.assertEqual(direct.duplex, "")
        self.assertEqual(direct.name, "DIRECT")
        self.assertTrue(radio.get_memory(3).empty)

    def test_wrong_radio_identity_is_rejected(self):
        image = bytearray(_synthetic_image())
        image[IDENTITY_OFFSET:IDENTITY_OFFSET + 7] = b"TK-373G"
        radio = self.radio_class(FakeKpg76Serial(image))
        radio._mmap = self.memmap.MemoryMapBytes(bytes(image))
        with self.assertRaisesRegex(Exception, "TK-863G"):
            radio.process_mmap()

    def test_fragmented_read_asks_for_the_cps_blocks_by_number(self):
        """KPG-76D 0x403a10/0x402580: block numbers on the wire, only the
        blocks it reads, "T" for 0x50-0x53 (mailbox UID 1467)."""
        image = _synthetic_image()
        serial = FakeKpg76Serial(image, chunk_size=3)
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None

        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()

        self.assertEqual(radio.get_mmap().get_packed(), _read_image(image))
        self.assertEqual(
            serial.addresses, [b * 0x100 for b in CPS_BLOCKS]
        )
        self.assertIn(b"R\x00\x03", serial.writes)
        self.assertIn(b"T\x00\x50", serial.writes)
        self.assertIn(b"R\x00\x7f", serial.writes)
        self.assertNotIn(b"R\x0d\x00", serial.writes)
        self.assertEqual(
            [c for a, c in zip(serial.addresses, serial.commands)
             if 0x5000 <= a <= 0x5300],
            [b"T"] * 4,
        )
        self.assertEqual(serial.writes[0], b"PROGRAM")
        self.assertEqual(serial.writes[-1], b"E")
        self.assertEqual(radio.get_memory(1).name, "REPEATER")
        self.assertEqual(radio.get_memory(2).name, "DIRECT")

    def test_channel_range_off_reads_only_fixed_blocks(self):
        image = bytearray(_synthetic_image())
        image[0x40] = 0xFF
        serial = FakeKpg76Serial(bytes(image))
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None
        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()
        self.assertNotIn(0x300, serial.addresses)
        self.assertEqual(serial.addresses[:3], [0, 0x100, 0x200])

    def test_image_saved_by_an_earlier_build_is_moved_back(self):
        """Earlier builds took the DAT image from 0x70, 0x30 bytes late."""
        old = _synthetic_image()[0x30:] + b"\xEE" * 0x30
        self.assertTrue(self.radio_class.match_model(old, "old.img"))
        radio = self.radio_class(FakeKpg76Serial(old))
        radio._mmap = self.memmap.MemoryMapBytes(old)
        radio.process_mmap()
        self.assertEqual(radio.get_memory(1).name, "REPEATER")
        self.assertEqual(
            radio.get_mmap().get_packed()[0x30:],
            _synthetic_image()[0x30:],
        )

    def test_slow_memory_session_reply_gets_the_cps_timeout(self):
        """INBOX:943: no reply to 0x7C within the old 1 s window."""
        image = _synthetic_image()
        serial = FakeKpg76Serial(image, session_delay=2.0)
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None

        with mock.patch("time.sleep", return_value=None) as sleep:
            radio.sync_in()

        self.assertEqual(radio.get_mmap().get_packed(), _read_image(image))
        # No three-second idle before 0x7C: KPG-76D's 3000 is a timeout.
        self.assertNotIn(mock.call(3), sleep.call_args_list)
        self.assertEqual(serial.timeout, 1)
        self.assertEqual(serial.parity, "N")
        nrk = serial.writes.index(b"NRK")
        self.assertEqual(serial.writes[nrk + 1], b"\x7c")

    def test_short_memory_session_reply_is_retried_like_cps(self):
        """INBOX:1000: 1 of 2 bytes to 0x7C; KPG-76D offers Retry."""
        image = _synthetic_image()
        serial = FakeKpg76Serial(image, short_sessions=2)
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None

        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()

        self.assertEqual(radio.get_mmap().get_packed(), _read_image(image))
        self.assertEqual(serial.writes.count(b"\x7c"), 3)

    def test_memory_session_gives_up_after_three_tries_with_the_bytes(self):
        serial = FakeKpg76Serial(_synthetic_image(), short_sessions=99)
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None

        with mock.patch("time.sleep", return_value=None):
            with self.assertRaisesRegex(
                    Exception, r"1 of 2 bytes \(12\) while starting"):
                radio.sync_in()
        self.assertEqual(serial.writes.count(b"\x7c"), 3)

    def test_bad_block_checksum_is_retried(self):
        image = _synthetic_image()
        serial = FakeKpg76Serial(
            image, chunk_size=17, corrupt_first=True
        )
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None

        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()

        self.assertEqual(radio.get_mmap().get_packed(), _read_image(image))
        self.assertIn(b"\x15", serial.writes)
        self.assertEqual(serial.addresses.count(0), 2)

    def test_nak_answered_with_nak_asks_for_the_block_again(self):
        """Two TK-863G radios answered the checksum NAK at 0x0D00 with
        0x15 (mailbox UIDs 1190, 1339); a repeated read is harmless."""
        image = _synthetic_image()

        class NakNak(FakeKpg76Serial):
            def write(self, data):
                if bytes(data) == b"\x15":
                    self.writes.append(bytes(data))
                    self._rx.extend(b"\x15")
                    return len(data)
                return super().write(data)

        serial = NakNak(image, corrupt_first=True)
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None
        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()
        self.assertEqual(radio.get_mmap().get_packed(), _read_image(image))
        self.assertEqual(serial.addresses.count(0), 2)

    def test_block_that_never_checks_out_reports_its_data(self):
        image = _synthetic_image()

        class AlwaysBad(FakeKpg76Serial):
            def write(self, data):
                self._first_block = True
                return super().write(data)

        serial = AlwaysBad(image, corrupt_first=True)
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None
        with mock.patch("time.sleep", return_value=None):
            with self.assertRaisesRegex(
                    Exception,
                    r"0x0000 failed its checksum on every attempt "
                    r"\(received [0-9a-f]{2}, calculated .*"
                    r"Block data from the last attempt: ff"):
                radio.sync_in()
        self.assertEqual(serial.addresses.count(0), 3)


if __name__ == "__main__":
    unittest.main()
