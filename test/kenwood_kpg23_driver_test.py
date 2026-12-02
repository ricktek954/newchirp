"""Offline tests for the experimental Kenwood TK-350 and TK-359 drivers."""

from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"

MEM_SIZE = 0x0E00
CHANNEL_SIZE = 16
RX_BASE = 0x4D18
TX_BASE = 0x6940


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_kpg23",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _frequency_word(frequency, base):
    steps = (frequency - 450_000_000) // 6_250
    return (base + steps) & 0xFFFF


def _channel(rx, tx, name):
    record = bytearray(b"\xFF" * CHANNEL_SIZE)
    record[0:2] = struct.pack("<H", _frequency_word(rx, RX_BASE))
    record[2:4] = struct.pack("<H", _frequency_word(tx, TX_BASE))
    record[8:12] = name.encode("ascii").ljust(4, b" ")[:4]
    return bytes(record)


def _synthetic_image():
    image = bytearray(b"\xFF" * MEM_SIZE)
    image[0:CHANNEL_SIZE] = _channel(
        451_787_500, 456_787_500, "RPT"
    )
    image[CHANNEL_SIZE:CHANNEL_SIZE * 2] = _channel(
        451_006_250, 451_006_250, "SIMP"
    )
    return bytes(image)


class FakeKpgSerial:
    """Radio as KPG-23D 1.01 was traced against (2026-11-26): it only
    answers at the CPS's 4800 8N2 when ``strict`` is set, sends a 6-byte
    identity and echoes the address in each W reply."""

    def __init__(self, image, chunk_size=128, identity=b"P350S\x00",
                 strict=False):
        self.image = bytes(image)
        self.identity = identity
        self.strict = strict
        self.dtr = True
        self.rts = True
        self.chunk_size = chunk_size
        self.timeout = 1
        self.baudrate = 9600
        self.bytesize = 8
        self.parity = "N"
        self.stopbits = 1
        self.rtscts = False
        self.xonxoff = False
        self._rx = bytearray()
        self.writes = []
        self.rts_during_writes = []
        self.addresses = []
        self.block_lengths = []
        self.written = []
        self.write_reply = b"\x06"

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        self.rts_during_writes.append(self.rts)
        if self.strict and (self.baudrate, self.stopbits) != (4800, 2):
            return len(data)  # wrong framing: the radio hears nothing
        if data == b"\x02":
            self._rx.extend(self.identity)
        elif data == b"\x06":
            self._rx.extend(b"\x06")
        elif data == b"E":
            self._rx.extend(b"\x06")
        elif len(data) == 132 and data[:1] == b"W":
            address = struct.unpack(">H", data[1:3])[0]
            self.written.append(address)
            offset = address - 0xF000
            image = bytearray(self.image)
            image[offset:offset + 128] = data[4:]
            self.image = bytes(image)
            self._rx.extend(self.write_reply)
        elif len(data) == 4 and data[:1] == b"R":
            address = struct.unpack(">H", data[1:3])[0]
            length = data[3]
            self.addresses.append(address)
            self.block_lengths.append(length)
            offset = address - 0xF000
            payload = self.image[offset:offset + length].ljust(
                length, b"\xff"
            )
            self._rx.extend(b"W" + data[1:3])
            self._rx.extend(bytes((length,)))
            self._rx.extend(payload)
        return len(data)

    def read(self, size=1):
        count = min(size, self.chunk_size, len(self._rx))
        data = bytes(self._rx[:count])
        del self._rx[:count]
        return data

    def reset_input_buffer(self):
        self._rx.clear()

    def flush(self):
        pass

    def close(self):
        pass


class FakeKpg32Serial:
    """TK-359 as KPG-32D 1.00 talks to it (2026-11-26 QEMU trace)."""

    def __init__(self, image, identity=bytes.fromhex("00 81 31 39 35 33 30 50"),
                 corrupt_first=False, fill_blank=False):
        self.image = bytes(image)
        self.fill_blank = fill_blank
        self.identity = identity
        self.corrupt_first = corrupt_first
        self.timeout = 1
        self.baudrate = 9600
        self.bytesize = 8
        self.parity = "N"
        self.stopbits = 1
        self.rtscts = False
        self.xonxoff = False
        self.dtr = False
        self.rts = True
        self._rx = bytearray()
        self.writes = []
        self.rts_during_writes = []
        self.offsets = []
        self.frames = []

    def _store(self, offset, data):
        image = bytearray(self.image.ljust(0x5400, b"\xff"))
        image[offset:offset + len(data)] = data
        self.image = bytes(image)

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        self.rts_during_writes.append(self.rts)
        if (self.baudrate, self.stopbits) != (9600, 2):
            return len(data)
        if data == b"PROGRAM":
            self._rx.extend(b"\x06")
        elif data == b"\x02":
            self._rx.extend(self.identity)
        elif data in (b"\x06", b"\x15", b"E", b"\x03"):
            self._rx.extend(b"\x06")
        elif len(data) == 6 and data[:1] == b"Z":
            offset = (((data[2] - 0xAC) & 0xFF) << 8) | data[3]
            self.frames.append(("Z", offset))
            self._store(offset, data[5:6] * data[4])
            self._rx.extend(b"\x06")
        elif len(data) == 134 and data[:1] == b"X":
            offset = (((data[2] - 0xAC) & 0xFF) << 8) | data[3]
            assert sum(data[5:133]) & 0xFF == data[133]
            self.frames.append(("X", offset))
            self._store(offset, data[5:133])
            self._rx.extend(b"\x06")
        elif len(data) == 5 and data[:1] == b"S":
            offset = (((data[2] - 0xAC) & 0xFF) << 8) | data[3]
            self.offsets.append(offset)
            length = data[4]
            payload = self.image[offset:offset + length].ljust(length, b"\xff")
            if self.fill_blank and payload == payload[:1] * length:
                # A real TK-359 answers a uniform block with Z + one byte
                # (2026-11-26 owner reports: "5a 03 ac 00 80" then "ff").
                self._rx.extend(b"Z" + data[1:] + payload[:1])
                return len(data)
            checksum = sum(payload) & 0xFF
            if self.corrupt_first:
                checksum ^= 0xFF
                self.corrupt_first = False
            self._rx.extend(b"X" + data[1:] + payload + bytes((checksum,)))
        return len(data)

    def read(self, size=1):
        count = min(size, len(self._rx))
        data = bytes(self._rx[:count])
        del self._rx[:count]
        return data

    def reset_input_buffer(self):
        self._rx.clear()

    def flush(self):
        pass


class KenwoodKPG23DriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.tk350 = cls.directory.get_radio("Kenwood_TK-350")
        cls.tk359 = cls.directory.get_radio("Kenwood_TK-359")
        cls.driver = sys.modules[cls.tk350.__module__]
        from chirp import memmap

        cls.memmap = memmap

    def _radio_from_image(self, radio_class, image):
        radio = radio_class(FakeKpgSerial(image))
        radio._mmap = self.memmap.MemoryMapBytes(bytes(image))
        radio.process_mmap()
        return radio

    def test_models_are_registered_and_writable_for_the_owner_test(self):
        for radio_class in (self.tk350, self.tk359):
            prompts = radio_class.get_prompts()
            self.assertIn("experimental", prompts.experimental.lower())
            # Both enabled for a controlled owner write/read-back.
            self.assertFalse(radio_class.NEWCHIRP_WRITE_DISABLED)
            self.assertIn("backup", prompts.experimental)
            self.assertIn("off and on", prompts.pre_upload)
            self.assertIn("Read this radio first", prompts.pre_upload)
        self.assertIn("frequencies", self.tk359.get_prompts().experimental)

    def test_tk350_channel_layout_and_frequency_decode(self):
        radio = self._radio_from_image(self.tk350, _synthetic_image())
        repeater = radio.get_memory(1)
        self.assertEqual(repeater.freq, 451_787_500)
        self.assertEqual(repeater.offset, 5_000_000)
        self.assertEqual(repeater.duplex, "+")
        self.assertEqual(repeater.name, "RPT")

        simplex = radio.get_memory(2)
        self.assertEqual(simplex.freq, 451_006_250)
        self.assertEqual(simplex.offset, 0)
        self.assertEqual(simplex.duplex, "")
        self.assertEqual(simplex.name, "SIMP")
        self.assertTrue(radio.get_memory(3).empty)

    def test_fragmented_reads_cover_full_image_and_preserve_bytes(self):
        image = _synthetic_image()
        serial = FakeKpgSerial(image, chunk_size=3)
        radio = self.tk350(serial)
        radio.status_fn = lambda _status: None

        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()

        self.assertEqual(radio.get_mmap().get_packed(), image)
        self.assertEqual(serial.addresses[0], 0xF000)
        self.assertEqual(serial.addresses[1], 0xF080)
        self.assertEqual(serial.addresses[-1], 0xF000 + 0x0D80)
        self.assertEqual(serial.writes[0], b"\x02")
        # KPG-23D ends after the last block's ACK; it sends no exit command.
        self.assertEqual(serial.writes[-1], b"\x06")
        self.assertNotIn(b"E", serial.writes)

    def test_identity_request_is_retried_when_radio_enters_pc_mode_late(self):
        class SlowIdentitySerial(FakeKpgSerial):
            def __init__(self, image):
                super().__init__(image)
                self.identity_requests = 0

            def write(self, data):
                if bytes(data) == b"\x02":
                    self.identity_requests += 1
                    self.writes.append(bytes(data))
                    if self.identity_requests >= 2:
                        self._rx.extend(self.identity)
                    return len(data)
                return super().write(data)

        serial = SlowIdentitySerial(_synthetic_image())
        radio = self.tk350(serial)
        radio.status_fn = lambda _status: None

        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()

        self.assertEqual(serial.identity_requests, 2)
        self.assertEqual(serial.writes[-1], b"\x06")

    def test_tk350_session_matches_kpg23d_trace(self):
        """KPG-23D 1.01 in QEMU: 4800 8N2, DTR/RTS never raised, 6-byte
        identity, 28 blocks from 0xF000, no exit command (2026-11-26)."""
        image = _synthetic_image()
        serial = FakeKpgSerial(image, strict=True)
        radio = self.tk350(serial)
        radio.status_fn = lambda _status: None

        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()

        self.assertEqual((serial.baudrate, serial.bytesize, serial.parity,
                          serial.stopbits), (4800, 8, "N", 2))
        # KPG-23D sends through BIOS INT 14h AH=01 and receives with AH=02:
        # DTR stays raised, RTS is raised only while a byte is sent.
        self.assertTrue(serial.dtr)
        self.assertFalse(serial.rts)
        self.assertTrue(all(serial.rts_during_writes))
        self.assertEqual(self.tk350.BAUD_RATE, 4800)
        self.assertTrue(self.tk350.WANTS_DTR)
        self.assertFalse(self.tk350.WANTS_RTS)
        self.assertEqual(radio.get_mmap().get_packed(), image)
        self.assertEqual(len(serial.addresses), 28)
        self.assertEqual(serial.addresses[-1], 0xFD80)

    def test_tk350_reads_whatever_identity_the_radio_sends(self):
        # KPG-23D read a simulated radio that sent "P250S" without
        # complaint; it does not check the identity before reading.
        serial = FakeKpgSerial(_synthetic_image(), identity=b"P250S\x00")
        radio = self.tk350(serial)
        radio.status_fn = lambda _status: None
        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()
        self.assertEqual(len(serial.addresses), 28)

    def test_tk350_rejects_a_z_fill_reply_like_kpg23d(self):
        class ZSerial(FakeKpgSerial):
            def write(self, data):
                if len(data) == 4 and data[:1] == b"R":
                    self.writes.append(bytes(data))
                    self._rx.extend(b"Z" + bytes(data[1:]))
                    return len(data)
                return super().write(data)

        radio = self.tk350(ZSerial(_synthetic_image()))
        radio.status_fn = lambda _status: None
        with mock.patch("time.sleep", return_value=None):
            with self.assertRaisesRegex(Exception, "0xF000"):
                radio.sync_in()

    def test_tk359_session_matches_kpg32d_trace(self):
        image = bytes((i * 7) & 0xFF for i in range(0x53FF))
        serial = FakeKpg32Serial(image)
        radio = self.tk359(serial)
        radio.status_fn = lambda _status: None
        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()

        self.assertEqual((serial.baudrate, serial.stopbits), (9600, 2))
        self.assertEqual(serial.writes[0], b"PROGRAM")
        self.assertEqual(serial.writes[1], b"\x02")
        self.assertEqual(serial.writes[-1], b"E")
        self.assertTrue(all(serial.rts_during_writes))
        self.assertTrue(serial.dtr)
        self.assertFalse(serial.rts)
        # Every 0x80 block except 0x0400-0x04FF, which KPG-32D never reads.
        self.assertNotIn(0x0400, serial.offsets)
        self.assertNotIn(0x0480, serial.offsets)
        self.assertEqual(serial.offsets[0], 0x0000)
        self.assertEqual(serial.offsets[-1], 0x5380)
        got = radio.get_mmap().get_packed()
        self.assertEqual(len(got), 0x53FF)
        self.assertEqual(got[:0x400], image[:0x400])
        self.assertEqual(got[0x500:], image[0x500:])
        self.assertEqual(got[0x400:0x500], b"\xff" * 0x100)

    def test_tk359_wire_address_is_base_plus_offset_without_carry(self):
        serial = FakeKpg32Serial(bytes(0x53FF))
        radio = self.tk359(serial)
        radio.status_fn = lambda _status: None
        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()
        requests = [w for w in serial.writes if w[:1] == b"S"]
        self.assertEqual(requests[0], bytes.fromhex("53 03 ac 00 80"))
        self.assertEqual(requests[-1], bytes.fromhex("53 03 ff 80 80"))

    def test_tk359_bad_checksum_is_naked_and_retried(self):
        serial = FakeKpg32Serial(bytes(0x53FF), corrupt_first=True)
        radio = self.tk359(serial)
        radio.status_fn = lambda _status: None
        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()
        self.assertIn(b"\x15", serial.writes)
        self.assertEqual(serial.offsets.count(0), 2)

    def test_tk359_rejects_other_identities_like_kpg32d(self):
        for identity, message in (
                (bytes.fromhex("00 81 31 39 35 32 30 50"), "TK-259"),
                (b"P359S\x00\xe2\x00", "not a TK-259/TK-359")):
            serial = FakeKpg32Serial(bytes(0x53FF), identity=identity)
            radio = self.tk359(serial)
            radio.status_fn = lambda _status: None
            with mock.patch("time.sleep", return_value=None):
                with self.assertRaisesRegex(Exception, message):
                    radio.sync_in()
            self.assertIn(b"\x15", serial.writes)

    def test_short_block_is_retried_then_fails(self):
        class ShortSerial(FakeKpgSerial):
            def write(self, data):
                if len(data) == 4 and data[:1] == b"R":
                    self.writes.append(bytes(data))
                    self._rx.extend(b"W\x00\x00")
                    return len(data)
                return super().write(data)

        radio = self.tk350(ShortSerial(_synthetic_image()))
        radio.status_fn = lambda _status: None
        with mock.patch("time.sleep", return_value=None):
            with self.assertRaisesRegex(Exception, "0xF000"):
                radio.sync_in()

    # Records saved by the OEM programmers in QEMU with known frequencies
    # typed in (2026-11-26); see docs/KPG23_PROTOCOL.md.
    TK350_U1F_CH1 = bytes.fromhex("5a53ffffb8cbffff20203120ffe0ffff")   # RX 460.0125
    TK350_U1F_CH2 = bytes.fromhex("f254ffffb8cbffff20203220ffe0ffff")   # RX 462.5625
    TK350_U4F_TEST1 = bytes.fromhex("28394055ffffffffffffffffffffffff")  # 418.1 / 418.0 (400-430)
    TK359_CH1 = bytes.fromhex(
        "ffffef1f82f0ffff22a0801fffffffff" "ffff20312001ffffffffffffffffffff")  # 460.0125 / 465.000
    TK359_CH2 = bytes.fromhex(
        "ffffef1cb0f0ffff1cb0801fffffffff" "ffff20322001ffffffffffffffffffff")  # 455.5 simplex

    def test_tk350_decodes_kpg23d_saved_records_in_any_uhf_band(self):
        image = bytearray(b"\xFF" * MEM_SIZE)
        image[0:16] = self.TK350_U1F_CH1
        image[16:32] = self.TK350_U1F_CH2
        image[32:48] = self.TK350_U4F_TEST1
        image[0x0D00:0x0D05] = b"P3504"
        radio = self._radio_from_image(self.tk350, image)
        self.assertEqual(radio.get_memory(1).freq, 460_012_500)
        self.assertEqual(radio.get_memory(1).name, "1")
        self.assertEqual(radio.get_memory(2).freq, 462_562_500)
        low = radio.get_memory(3)
        self.assertFalse(low.empty, "400-430 MHz channels must not be hidden")
        self.assertEqual(low.freq, 418_100_000)
        self.assertEqual((low.duplex, low.offset), ("-", 100_000))
        # KPG-23D leaves erased slots as FF words with an E0 option byte.
        self.assertTrue(radio.get_memory(4).empty)

    def test_tk359_decodes_kpg32d_channel_records(self):
        image = bytearray(b"\xFF" * 0x53FF)
        image[0x3400:0x3420] = self.TK359_CH1
        image[0x3420:0x3440] = self.TK359_CH2
        radio = self._radio_from_image(self.tk359, image)
        first = radio.get_memory(1)
        self.assertEqual(first.freq, 460_012_500)
        self.assertEqual((first.duplex, first.offset), ("+", 4_987_500))
        self.assertEqual(first.name, "1")
        second = radio.get_memory(2)
        self.assertEqual((second.freq, second.duplex), (455_500_000, ""))
        self.assertTrue(radio.get_memory(3).empty)
        self.assertTrue(radio.get_memory(250).empty)

    # Records from an owner's TK-359 read (mailbox UID 1054, 2026-11-27).
    TK359_REAL = {
        1: "04a4ff1fd8d504a423e8001fffffffffff45534c430420f90ff1ffffffffffff",
        4: "04a4ff1fd8d504a423e8801fffffffffff4e45504f0320f90ff5ffffffffffff",
        5: "8fffff1ff0f08fff1ff0801fffffffffff32204843 0220f90ff6ffffffffffff",
        13: "04a4ff1fd8d504a423e8001fffffffffffff432f480420f91ff3ffffffffffff",
    }

    def test_tk359_real_radio_names_read_last_character_first(self):
        image = bytearray(b"\xFF" * 0x53FF)
        for number, record in self.TK359_REAL.items():
            offset = 0x3400 + (number - 1) * 0x20
            image[offset:offset + 0x20] = bytes.fromhex(record.replace(" ", ""))
        radio = self._radio_from_image(self.tk359, image)
        self.assertEqual(radio.get_memory(1).name, "CLSE")
        self.assertEqual(radio.get_memory(4).name, "OPEN")
        self.assertEqual(radio.get_memory(5).name, "CH 2")
        self.assertEqual(radio.get_memory(13).name, "H/C")
        self.assertEqual(radio.get_memory(5).freq, 460_700_000)
        self.assertEqual(radio.get_memory(5).duplex, "")
        self.assertEqual(radio.get_memory(4).duplex, "+")
        self.assertEqual(radio.get_memory(4).offset, 6_500_000)
        # Flag 0x00 TX word 0x23E8 is 467.050 at 6.25 kHz, like channel 4.
        self.assertEqual(radio.get_memory(1).duplex, "+")
        self.assertEqual(radio.get_memory(1).offset, 6_500_000)

    # Second owner TK-359 (mailbox UID 1093): KPG test-channel pairs.
    TK359_REAL_2 = {
        5: "05ea6f1f747505ea1f740010ff342c31353530484301ffffffffffffffffffff",
        19: "05eaef1f907505ea1f80001fffffffffff3931484301ffffffffffffffffffff",
        20: "05eaff19507505ea1940001fffffffffff3032484301ffffffffffffffffffff",
        21: "05eaef25b07505ea25c0001fffffffffff3132484301ffffffffffffffffffff",
    }

    def test_tk359_flag_bit7_clear_is_still_6_25_khz(self):
        image = bytearray(b"\xFF" * 0x53FF)
        for number, record in self.TK359_REAL_2.items():
            offset = 0x3400 + (number - 1) * 0x20
            image[offset:offset + 0x20] = bytes.fromhex(record.replace(" ", ""))
        radio = self._radio_from_image(self.tk359, image)
        self.assertEqual(radio.get_memory(5).freq, 459_925_000)
        self.assertEqual(radio.get_memory(5).name, "CH05")
        for number, rx, tx in ((19, 460_100_000, 460_000_000),
                               (20, 450_100_000, 450_000_000),
                               (21, 469_900_000, 470_000_000)):
            memory = radio.get_memory(number)
            self.assertEqual(memory.freq, rx, number)
            self.assertEqual(memory.freq + (memory.offset if memory.duplex == "+"
                             else -memory.offset), tx, number)

    def test_tk359_frequency_flags(self):
        decode = self.tk359._kpg32_frequency
        self.assertEqual(decode(0x81, 0x1F90, True), 460_100_000)   # test freq 1
        # Flag bit 7 clear is still 6.25 kHz on real radios (UIDs 1054/1093).
        self.assertEqual(decode(0x00, 0x23E8, False), 467_050_000)
        self.assertEqual(decode(0x6F, 0x1F74, True), 459_925_000)
        self.assertEqual(decode(0x80, 0xFDC0, False), 406_000_000)  # below bit 16

    def test_tk359_accepts_z_fill_blocks_like_kpg32d(self):
        image = bytearray(b"\xFF" * 0x53FF)
        image[0x3400:0x3420] = self.TK359_CH1
        serial = FakeKpg32Serial(image, fill_blank=True)
        radio = self.tk359(serial)
        radio.status_fn = lambda _status: None
        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()
        got = radio.get_mmap().get_packed()
        self.assertEqual(got, bytes(image))
        self.assertEqual(serial.offsets.count(0), 1, "no retries")
        self.assertEqual(radio.get_memory(1).freq, 460_012_500)

    # --- writes (KPG-23D / KPG-32D write sessions traced 2026-11-26) ---

    def _tk350_image(self):
        image = bytearray(b"\xFF" * MEM_SIZE)
        image[0:16] = self.TK350_U1F_CH1
        image[16:32] = self.TK350_U1F_CH2
        image[0x0D00:0x0D06] = b"P3501\x01"
        image[0x0C00:0x0C10] = bytes(range(16))   # alignment area
        return bytes(image)

    def _writable(self, radio):
        radio.NEWCHIRP_WRITE_DISABLED = False
        radio.status_fn = lambda _status: None
        return radio

    def _tk350_records(self, *records):
        image = bytearray(self._tk350_image())
        image[0:CHANNEL_SIZE * 2] = b"\xFF" * (CHANNEL_SIZE * 2)
        for number, record in enumerate(records, 1):
            image[(number - 1) * CHANNEL_SIZE:number * CHANNEL_SIZE] = (
                bytes.fromhex(record))
        return self._radio_from_image(self.tk350, bytes(image))

    def test_tk350_step_bits_match_kpg23d_display(self):
        # Records loaded into KPG-23D 1.01 (QEMU, 2026-11-27) and read off
        # its channel screen: byte 13 bit 5 = RX 6.25 kHz, bit 6 = TX.
        radio = self._tk350_records(
            "5a534069ffffffff20204120ffe0ffff",   # 460.01250 450.00000
            "5a534069ffffffff20204220ffa0ffff",   # 460.01250 360.00000
            "5a534069ffffffff20204320ffc0ffff",   # 377.02000 450.00000
            "5a534069ffffffff20204420ff80ffff",   # 377.02000 360.00000
            # Owner's ch114 as first read (mailbox UID 1055 history):
            "6c7b8ea4ffffffff4f323020ff80ffff",   # 428.31000 435.91000
            # ... after the 1.0.76 edit wrote 6.25 kHz words (UID 1056):
            "9a40c25cffffffff34393920ff80ffff",   # 353.02000 344.01000
            "9a40c25cffffffff34393920ffe0ffff",   # 430.01250 430.01250
        )
        expected = [(460_012_500, 450_000_000), (460_012_500, 360_000_000),
                    (377_020_000, 450_000_000), (377_020_000, 360_000_000),
                    (428_310_000, 435_910_000), (353_020_000, 344_010_000),
                    (430_012_500, 430_012_500)]
        for number, (rx, tx) in enumerate(expected, 1):
            memory = radio.get_memory(number)
            shown_tx = memory.freq + {"+": 1, "-": -1, "": 0}[
                memory.duplex] * memory.offset
            self.assertEqual((memory.freq, shown_tx), (rx, tx), number)

    def test_tk350_edit_sets_the_step_bits_the_frequency_needs(self):
        radio = self._tk350_records(
            "6c7b8ea4ffffffff4f323020ff80ffff",   # 5 kHz both, 428.31/435.91
            "78420000ffffffff53553136ffe0ffff",   # 6.25 kHz both
        )
        radio.get_memory(2)  # decodes
        # 430.0125 only fits 6.25 kHz: both bits get set (the owner's bug).
        memory = radio.get_memory(1)
        memory.freq, memory.duplex, memory.offset = 430_012_500, "", 0
        radio.set_memory(memory)
        record = radio._mmap.get_packed()[0:16]
        self.assertEqual(record[13], 0xE0)
        self.assertEqual(record[0:4].hex(), "9a40c25c")
        self.assertEqual(radio.get_memory(1).freq, 430_012_500)
        # 428.310 only fits 5 kHz: both bits cleared, other bits kept.
        memory = radio.get_memory(1)
        memory.freq, memory.duplex, memory.offset = (
            428_310_000, "+", 7_600_000)
        radio.set_memory(memory)
        record = radio._mmap.get_packed()[0:16]
        self.assertEqual(record[13], 0x80)
        self.assertEqual(record[0:4].hex(), "6c7b8ea4")
        # 433.000 fits both: a 5 kHz channel stays 5 kHz.
        memory = radio.get_memory(1)
        memory.freq, memory.duplex, memory.offset = 433_000_000, "", 0
        radio.set_memory(memory)
        record = radio._mmap.get_packed()[0:16]
        self.assertEqual(record[13], 0x80)
        self.assertEqual(radio.get_memory(1).freq, 433_000_000)
        # A frequency fitting neither step is refused.
        memory.freq = 433_001_000
        with self.assertRaisesRegex(Exception, "5 or 6.25 kHz"):
            radio.set_memory(memory)

    def test_tk350_tones_decode_from_kpg23d_values(self):
        image = bytearray(b"\xFF" * MEM_SIZE)
        base = bytearray(self.TK350_U1F_CH1)
        cases = {
            1: ("e8c3", "e8c3"),   # SAMPLE.V1B: QT 100.0 / 100.0
            2: ("55c4", "55c4"),   # VARFF.V1B: 110.9 / 110.9
            3: ("ffff", "02c3"),   # encode only, 77.0 (owner's ch1 list)
            4: ("e8c3", "55c4"),   # decode 100.0, encode 110.9
            5: ("b8cb", "ffff"),   # 300.0: not a standard tone
        }
        for number, (decode, encode) in cases.items():
            record = bytearray(base)
            record[4:6] = bytes.fromhex(decode)
            record[6:8] = bytes.fromhex(encode)
            record[2:4] = record[0:2]   # give it a TX word
            image[(number - 1) * 16:number * 16] = record
        radio = self._radio_from_image(self.tk350, image)
        one = radio.get_memory(1)
        self.assertEqual((one.tmode, one.ctone), ("TSQL", 100.0))
        self.assertEqual((radio.get_memory(2).tmode, radio.get_memory(2).ctone),
                         ("TSQL", 110.9))
        three = radio.get_memory(3)
        self.assertEqual((three.tmode, three.rtone), ("Tone", 77.0))
        four = radio.get_memory(4)
        self.assertEqual((four.tmode, four.cross_mode, four.rtone, four.ctone),
                         ("Cross", "Tone->Tone", 110.9, 100.0))
        self.assertEqual(radio.get_memory(5).tmode, "")

        # Frequency edits keep the tone bytes exactly.
        three.freq = 433_025_000
        radio.set_memory(three)
        self.assertEqual(radio.get_mmap().get_packed()[36:40],
                         bytes.fromhex("ffff02c3"))
        self.assertEqual(radio.get_memory(3).rtone, 77.0)

        # Tone edits write 0xC000 | Hz x 10 (little-endian), decode at +4 and
        # encode at +6, in the same form as the KPG-23D-saved values above.
        three.rtone = 88.5
        radio.set_memory(three)
        self.assertEqual(radio.get_mmap().get_packed()[36:40],
                         bytes.fromhex("ffff75c3"))   # 885 = 0x375
        three = radio.get_memory(3)
        three.tmode, three.ctone = "TSQL", 100.0
        radio.set_memory(three)
        self.assertEqual(radio.get_mmap().get_packed()[36:40],
                         bytes.fromhex("e8c3e8c3"))   # same as SAMPLE.V1B
        three = radio.get_memory(3)
        three.tmode, three.cross_mode, three.ctone = "Cross", "->Tone", 110.9
        radio.set_memory(three)
        self.assertEqual(radio.get_mmap().get_packed()[36:40],
                         bytes.fromhex("55c4ffff"))
        three = radio.get_memory(3)
        three.tmode = ""
        radio.set_memory(three)
        self.assertEqual(radio.get_mmap().get_packed()[36:40],
                         bytes.fromhex("ffffffff"))
        self.assertEqual(radio.get_memory(3).tmode, "")

        # An undecoded QT value (here 300.0) survives a frequency-only edit.
        five = radio.get_memory(5)
        five.freq = 433_050_000
        radio.set_memory(five)
        self.assertEqual(radio.get_mmap().get_packed()[68:72],
                         bytes.fromhex("b8cbffff"))
        five = radio.get_memory(5)
        five.tmode, five.cross_mode = "DTCS", "Tone->Tone"
        with self.assertRaisesRegex(Exception, "CTCSS tones only"):
            radio.set_memory(five)

    def test_tk350_write_matches_kpg23d_trace(self):
        image = self._tk350_image()
        serial = FakeKpgSerial(image, identity=b"P3501\x01", strict=True)
        radio = self._writable(self.tk350(serial))
        radio._mmap = self.memmap.MemoryMapBytes(image)
        radio.process_mmap()
        memory = radio.get_memory(1)
        memory.freq = 461_000_000
        memory.name = "RPT"
        radio.set_memory(memory)
        with mock.patch("time.sleep", return_value=None):
            radio.sync_out()
        self.assertEqual(serial.writes[:2], [b"\x02", b"\x06"])
        expected = [0xF000 + n * 0x80 for n in range(28)
                    if not 0xFC00 <= 0xF000 + n * 0x80 < 0xFD00]
        self.assertEqual(serial.written, expected)
        self.assertEqual(len(serial.written), 26)
        self.assertEqual(serial.writes[-1][:1], b"W", "no exit command")
        self.assertEqual(serial.image[0x0C00:0x0C10], bytes(range(16)))
        written = self._radio_from_image(self.tk350, serial.image)
        self.assertEqual(written.get_memory(1).freq, 461_000_000)
        self.assertEqual(written.get_memory(1).name, "RPT")
        self.assertEqual(written.get_memory(2).freq, 462_562_500)

    def test_tk350_write_refuses_a_different_model_or_band(self):
        serial = FakeKpgSerial(self._tk350_image(), identity=b"P3504\x01")
        radio = self._writable(self.tk350(serial))
        radio._mmap = self.memmap.MemoryMapBytes(self._tk350_image())
        with mock.patch("time.sleep", return_value=None):
            with self.assertRaisesRegex(Exception, "P3504.*P3501"):
                radio.sync_out()
        self.assertEqual(serial.written, [])

    def test_tk350_write_waits_for_the_identity_ack(self):
        class NoIdentityAck(FakeKpgSerial):
            def write(self, data):
                if bytes(data) == b"\x06":
                    self.writes.append(bytes(data))
                    return 1
                return super().write(data)

        serial = NoIdentityAck(self._tk350_image(), identity=b"P3501\x01")
        radio = self._writable(self.tk350(serial))
        radio._mmap = self.memmap.MemoryMapBytes(self._tk350_image())
        with mock.patch.object(self.driver, "WRITE_REPLY_TIMEOUT", 0.05), \
                mock.patch("time.sleep", return_value=None):
            with self.assertRaisesRegex(Exception, "identity"):
                radio.sync_out()
        self.assertEqual(serial.written, [])

    def test_tk350_write_stops_on_a_refused_block(self):
        serial = FakeKpgSerial(self._tk350_image(), identity=b"P3501\x01")
        serial.write_reply = b"\x15"
        radio = self._writable(self.tk350(serial))
        radio._mmap = self.memmap.MemoryMapBytes(self._tk350_image())
        with mock.patch("time.sleep", return_value=None):
            with self.assertRaisesRegex(Exception, "0xF000"):
                radio.sync_out()
        self.assertEqual(serial.written, [0xF000])

    def test_tk350_edits_are_limited_and_round_trip(self):
        radio = self._radio_from_image(self.tk350, self._tk350_image())
        # A blank TX word is KPG-23D's empty Transmit column.
        self.assertEqual(radio.get_memory(1).duplex, "off")
        memory = radio.get_memory(2)
        memory.duplex = "+"
        memory.offset = 5_000_000
        radio.set_memory(memory)
        again = radio.get_memory(2)
        self.assertEqual((again.duplex, again.offset), ("+", 5_000_000))
        for duplex in ("+", "-"):
            memory.duplex = duplex
            memory.offset = 1_600_000
            radio.set_memory(memory)
            again = radio.get_memory(2)
            self.assertEqual((again.duplex, again.offset), (duplex, 1_600_000))
        memory = radio.get_memory(2)
        empty = radio.get_memory(5)
        empty.empty = False
        empty.freq = 460_000_000
        with self.assertRaisesRegex(Exception, "existing channels"):
            radio.set_memory(empty)
        memory.freq = 460_001_000
        with self.assertRaisesRegex(Exception, "6.25 kHz"):
            radio.set_memory(memory)

    def _tk359_radio_after_read(self, fill_blank=True):
        image = bytearray(b"\xFF" * 0x53FF)
        image[0x0500:0x0508] = bytes.fromhex("00 81 31 39 35 33 30 50")
        image[0x3400:0x3420] = self.TK359_CH1
        image[0x3420:0x3440] = self.TK359_CH2
        image[0x5390:0x5394] = b"TAIL"
        serial = FakeKpg32Serial(bytes(image) + b"\x5a", fill_blank=fill_blank)
        radio = self._writable(self.tk359(serial))
        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()
        serial.writes.clear()
        serial.frames.clear()
        return radio, serial

    def test_tk359_write_sends_only_changed_blocks_like_kpg32d(self):
        radio, serial = self._tk359_radio_after_read()
        memory = radio.get_memory(2)
        memory.freq = 456_000_000
        radio.set_memory(memory)
        with mock.patch("time.sleep", return_value=None):
            radio.sync_out()
        self.assertEqual(serial.frames, [("X", 0x3400)])
        index = serial.writes.index(next(w for w in serial.writes if w[:1] == b"X"))
        self.assertEqual(serial.writes[index + 1], b"\x03", "commit after X")
        self.assertEqual(serial.writes[-1], b"E")
        reread = self._radio_from_image(self.tk359, serial.image[:0x53FF])
        self.assertEqual(reread.get_memory(2).freq, 456_000_000)
        self.assertEqual(reread.get_memory(1).freq, 460_012_500)

    def test_tk359_uniform_block_goes_as_z_and_tail_byte_is_kept(self):
        radio, serial = self._tk359_radio_after_read()
        self.assertEqual(radio._metadata["newchirp_kpg32_tail"], "5a")
        with mock.patch("time.sleep", return_value=None):
            self.driver._kpg32_open(radio)
            self.driver._kpg32_write_block(radio, 0x0000, b"\xff" * 128)
        self.assertEqual(serial.writes[-1], bytes.fromhex("5a 03 ac 00 80 ff"))
        changed = self.driver._kpg32_changed_blocks(
            radio, radio.get_mmap().get_packed()[:0x5390] + b"tail"
            + radio.get_mmap().get_packed()[0x5394:])
        self.assertEqual([offset for offset, _ in changed], [0x5380])
        self.assertEqual(changed[0][1][-1], 0x5A)

    def test_tk359_write_needs_a_read_from_this_version(self):
        image = bytearray(b"\xFF" * 0x53FF)
        image[0x3400:0x3420] = self.TK359_CH1
        radio = self._writable(self._radio_from_image(self.tk359, image))
        with self.assertRaisesRegex(Exception, "Read the radio"):
            radio.sync_out()

    def test_tk359_write_with_nothing_changed_never_contacts_the_radio(self):
        # Mailbox UIDs 1196/1197: the app reported finished writes that
        # never reached the radio; the driver now says nothing was sent.
        radio, serial = self._tk359_radio_after_read()
        with mock.patch("time.sleep", return_value=None):
            radio.sync_out()
        self.assertEqual(serial.writes, [])
        self.assertEqual(radio._newchirp_blocks_written, 0)
        memory = radio.get_memory(2)
        memory.freq = 456_000_000
        radio.set_memory(memory)
        with mock.patch("time.sleep", return_value=None):
            radio.sync_out()
        self.assertEqual(radio._newchirp_blocks_written, 1)

    def test_tk359_keeps_the_469_9_470_0_test_pair(self):
        # A real TK-359 holds 469.900 RX / 470.000 TX (mailbox UID 1196);
        # CHIRP refused the TX as out of range, so the channel was skipped.
        radio, _serial = self._tk359_radio_after_read()
        memory = radio.get_memory(2)
        memory.freq = 469_900_000
        memory.duplex = "+"
        memory.offset = 100_000
        self.assertEqual(radio.validate_memory(memory), [])
        radio.set_memory(memory)
        memory = radio.get_memory(2)
        self.assertEqual((memory.freq, memory.duplex, memory.offset),
                         (469_900_000, "+", 100_000))

    def test_bridge_reports_nothing_written_and_a_refused_delete(self):
        radio, serial = self._tk359_radio_after_read()
        serial.close = lambda: None
        keep = self.bridge.memory_json(radio.get_memory(1))
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / "radio.img"
            channels = Path(temp) / "channels.json"
            radio.save_mmap(str(image))
            channels.write_text(json.dumps([keep]), encoding="utf-8")
            arguments = [
                "chirp_bridge.py",
                "--source", str(SOURCE),
                "--vendor", str(PYTHON_VENDOR),
                "--newchirp-driver-dir", str(ROOT / "drivers"),
                "upload",
                "--model", "Kenwood_TK-359",
                "--port", "COM_TEST",
                "--image", str(image),
                "--channels", str(channels),
                # Channel 2 was deleted in the app; 3-250 are unused slots.
                "--cleared", ",".join(str(n) for n in range(2, 251)),
            ]
            with (
                mock.patch.object(sys, "argv", arguments),
                mock.patch.object(
                    self.bridge, "open_serial", return_value=serial),
                mock.patch("time.sleep", return_value=None),
                redirect_stdout(io.StringIO()) as output,
            ):
                self.bridge.main()
        result = json.loads(output.getvalue().strip().splitlines()[-1])
        self.assertTrue(result["nothingWritten"])
        self.assertEqual(serial.writes, [])
        self.assertEqual(
            [(entry["location"], entry.get("deleteRefused"))
             for entry in result["skipped"]],
            [(2, True)])
        self.assertIn("deleting", result["skipped"][0]["reason"])

    def test_tk359_rejects_renames_and_tx_off_until_confirmed(self):
        radio, _serial = self._tk359_radio_after_read()
        memory = radio.get_memory(1)
        memory.name = "NEW"
        with self.assertRaisesRegex(Exception, "Renaming"):
            radio.set_memory(memory)
        memory = radio.get_memory(1)
        memory.duplex = "off"
        with self.assertRaisesRegex(Exception, "TX off"):
            radio.set_memory(memory)


if __name__ == "__main__":
    unittest.main()
