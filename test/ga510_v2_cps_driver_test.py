"""Offline replay tests for the CPS-derived Radioddity GA-510 V2 transport."""

from collections import deque
import importlib.util
from pathlib import Path
import struct
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
FIXTURE = SOURCE / "tests/images/Radioddity_GA-510_V2.img"


def command_with_size(code, address, size):
    return bytes((code,)) + address.to_bytes(3, "little") + bytes((size,))


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_ga510_v2",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class FakeGA510V2Serial:
    BLOCK_ORDER = (2, 4, 6, 16, 24)
    def __init__(self, logical_image, layout=None, span=None):
        self.timeout = 0.25
        self.writes = []
        self.unlocked = False
        self.identity_reply = b"\x06DMR1702"
        self.answer_dmr1702 = True
        self.read_reply_code = 0x52
        self.read_reply_address_offset = 0
        self.responses = deque()
        self.logical = bytearray(logical_image)
        self.physical = bytearray(0x11000)
        self.span = span
        # layout: physical page index (1-6) -> logical block number, or a raw
        # descriptor byte given as ("raw", value) for a page holding no block.
        layout = layout or dict(enumerate(self.BLOCK_ORDER, start=1))
        for page_index, entry in layout.items():
            if isinstance(entry, tuple):
                self.physical[page_index * 0x1000 + 0xFFF] = entry[1]
        for page_index, block_number in layout.items():
            if isinstance(block_number, tuple):
                continue
            logical_start = self.BLOCK_ORDER.index(block_number)
            logical_start *= 0x1000
            physical_start = page_index * 0x1000
            self.physical[
                physical_start:physical_start + 0x1000
            ] = self.logical[
                logical_start:logical_start + 0x1000
            ]
            self.physical[physical_start + 0xFFF] = self._encode_page(
                block_number
            )

    @staticmethod
    def _encode_page(number):
        return ((number // 10) << 4) | (number % 10)

    def flush(self):
        pass

    def reset_input_buffer(self):
        self.responses.clear()

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        if data == b"PSEARCH":
            self._queue(b"\x06DMR1702")
        elif data == b"PASSSTA":
            self._queue(b"P\x00\x01")
        elif data == b"SYSINFO":
            self._queue(b"\x06")
        elif data == b"DMR1702":
            # A real V2 answers DMR1702 only after the memory unlock
            # (UID 1264: silent when it followed SYSINFO).
            if self.unlocked and self.answer_dmr1702:
                self._queue(b"\x06")
        elif data == b"\x02":
            self._queue(self.identity_reply)
        elif data == b"\x06":
            self._queue(b"\x06")
        elif data == b"\xFF\xFF\xFF\xFF\x0C":
            self.unlocked = True
        elif data[:1] == b"V":
            self._info_response(data)
        elif data[:1] == b"R":
            address = int.from_bytes(data[1:4], "little")
            size = data[4]
            self._record_read(address, size)
        elif data[:1] == b"W":
            address = int.from_bytes(data[1:4], "little")
            size = data[4]
            self.physical[address:address + size] = data[5:]
            self._queue(b"\x06")
        return len(data)

    def read(self, size):
        if not self.responses:
            return b""
        data = self.responses.popleft()
        if len(data) > size:
            self.responses.appendleft(data[size:])
            data = data[:size]
        return data

    def _queue(self, data):
        self.responses.extend(bytes((value,)) for value in data)

    def _record_read(self, address, size):
        if size == 1 and address & 0xFFF == 0xFFF:
            payload = bytes((self.physical[address],))
        else:
            payload = bytes(self.physical[address:address + size])
        self._queue(
            command_with_size(
                self.read_reply_code,
                address + self.read_reply_address_offset,
                size,
            )
            + payload
        )

    def _info_response(self, command):
        if command.endswith(b"\x0A\x0D"):
            size = 10
            payload = bytes(size)
        elif command == b"\x56\x00\x00\x00\x0A":
            size = 10
            payload = self._page_span_payload()
        else:
            raise AssertionError("Unexpected info command %s" % command.hex())
        self._queue(struct.pack(">BBB", 0x56, 0, size) + payload)

    def _page_span_payload(self):
        if self.span:
            return self.span
        return bytes.fromhex("00 01 00 18 00 00 00 00 00 00")


class GA510V2CPSDriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        directory = bridge.load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_class = directory.get_radio("Radioddity_GA-510_V2")
        cls.generic_class = directory.get_radio("Radioddity_GA-510")
        cls.driver = sys.modules[cls.radio_class.__module__]

        fixture_radio = cls.radio_class(None)
        fixture_radio.load_mmap(str(FIXTURE))
        cls.fixture_image = fixture_radio._mmap.get_packed().ljust(
            cls.driver.IMAGE_SIZE,
            b"\xFF",
        )

    def _radio(self):
        radio = self.radio_class(None)
        radio.status_fn = lambda _status: None
        return radio

    def test_cps_driver_replaces_the_stock_v2_entry(self):
        self.assertEqual(
            self.radio_class.__module__,
            "newchirp.drivers.newchirp_ga510_v2",
        )
        self.assertEqual(self.radio_class.BAUD_RATE, 57600)
        prompts = self.radio_class.get_prompts()
        self.assertIn("CPS v1.00.36", prompts.experimental)
        self.assertIn("GA-510 V2", prompts.info)

    def test_ten_character_names_fit(self):
        # Mailbox UID 1726: the radio stores 10-character names
        # ("Col. Hghts") in its 11-byte name field; stock CHIRP allows 8.
        radio = self._radio()
        radio.load_mmap(str(FIXTURE))
        self.assertEqual(radio.get_features().valid_name_length, 10)
        mem = radio.get_memory(1)
        mem.empty = False
        mem.freq = 444750000
        mem.name = "Col. Hghts"
        self.assertEqual(radio.validate_memory(mem), [])
        radio.set_memory(mem)
        self.assertEqual(radio.get_memory(1).name, "Col. Hghts")
        self.assertEqual(
            radio._memobj.names1[0].get_raw(), b"Col. Hghts\x00")

    def test_generic_entry_steers_a_v2_radio_to_the_cps_driver(self):
        pipe = FakeGA510V2Serial(self.fixture_image)
        detected = self.generic_class.detect_from_serial(pipe)
        self.assertIs(detected, self.radio_class)
        self.assertEqual(pipe.writes[0], b"PSEARCH")
        self.assertTrue(getattr(pipe, "_newchirp_ga510_ready"))

    def test_detection_uses_the_complete_cps_handshake(self):
        pipe = FakeGA510V2Serial(self.fixture_image)
        detected = self.radio_class.detect_from_serial(pipe)
        self.assertIs(detected, self.radio_class)
        self.assertEqual(
            pipe.writes[:9],
            [
                b"PSEARCH",
                b"PASSSTA",
                b"SYSINFO",
                b"\x56\x00\x00\x0A\x0D",
                b"\x06",
                b"\x56\x00\x10\x0A\x0D",
                b"\x06",
                b"\x56\x00\x20\x0A\x0D",
                b"\x06",
            ],
        )
        self.assertIn(b"\xFF\xFF\xFF\xFF\x0C", pipe.writes)
        self.assertTrue(getattr(pipe, "_newchirp_ga510_ready"))

    def test_identity_follow_up_of_ff_bytes_is_accepted(self):
        # Mailbox UID 1400: a radio that passed every earlier stage answered
        # the 02 identity follow-up with eight FF bytes.
        pipe = FakeGA510V2Serial(self.fixture_image)
        pipe.identity_reply = b"\xFF" * 8
        radio = self._radio()
        radio.pipe = pipe
        radio.sync_in()
        self.assertEqual(
            radio._mmap.get_packed()[:self.driver.IMAGE_SIZE],
            self.fixture_image[:self.driver.IMAGE_SIZE],
        )

    def test_w_framed_read_replies_are_accepted(self):
        # Mailbox UID 1672: the radio answered the descriptor read
        # 52 FF 1F 00 01 with 57 FF 1F 00 01 02.
        pipe = FakeGA510V2Serial(self.fixture_image)
        pipe.read_reply_code = 0x57
        radio = self._radio()
        radio.pipe = pipe
        radio.pipe.identity_reply = b"\xFF" * 8
        radio.sync_in()
        self.assertEqual(radio._mmap.get_packed(), self.fixture_image)
        reads = [write for write in pipe.writes if write[:1] == b"R"]
        # The fixture's memory-size reply is not a page range, so the
        # driver scans pages 1-16 like stock CHIRP.
        self.assertEqual(len(reads), 16 + 5 * 64)

    def test_generic_entry_reads_a_w_framed_radio(self):
        pipe = FakeGA510V2Serial(self.fixture_image)
        pipe.read_reply_code = 0x57
        detected = self.generic_class.detect_from_serial(pipe)
        self.assertIs(detected, self.radio_class)
        radio = detected(None)
        radio.status_fn = lambda _status: None
        radio.pipe = pipe
        radio.sync_in()
        self.assertEqual(radio._mmap.get_packed(), self.fixture_image)

    def test_read_reply_for_another_address_is_rejected(self):
        pipe = FakeGA510V2Serial(self.fixture_image)
        pipe.read_reply_code = 0x57
        pipe.read_reply_address_offset = 1
        radio = self._radio()
        radio.pipe = pipe
        with self.assertRaisesRegex(Exception, "mismatched read header"):
            radio.sync_in()

    def test_unknown_read_reply_code_is_rejected(self):
        pipe = FakeGA510V2Serial(self.fixture_image)
        pipe.read_reply_code = 0x58
        radio = self._radio()
        radio.pipe = pipe
        with self.assertRaisesRegex(Exception, "mismatched read header"):
            radio.sync_in()

    def test_generic_entry_reports_a_v2_failure_after_psearch(self):
        pipe = FakeGA510V2Serial(self.fixture_image)
        pipe.answer_dmr1702 = False
        with self.assertRaisesRegex(Exception, "DMR1702"):
            self.generic_class.detect_from_serial(pipe)
        self.assertNotIn(b"PROGROMBFHU", pipe.writes)

    def test_download_reassembles_all_five_memory_blocks(self):
        pipe = FakeGA510V2Serial(self.fixture_image)
        radio = self._radio()
        radio.pipe = pipe

        radio.sync_in()

        self.assertEqual(radio._mmap.get_packed(), self.fixture_image)
        self.assertFalse(radio.get_memory(1).empty)
        self.assertEqual(radio.get_memory(1).freq, 444_000_000)
        reads = [write for write in pipe.writes if write[:1] == b"R"]
        self.assertEqual(len(reads), 16 + 5 * 64)  # pages 1-16 (CHIRP)
        self.assertEqual(
            reads[0],
            command_with_size(0x52, 0x1FFF, 1),
        )

    def test_upload_writes_all_logical_blocks_to_mapped_pages(self):
        pipe = FakeGA510V2Serial(self.fixture_image)
        radio = self._radio()
        radio.pipe = pipe
        radio._mmap = self.driver.ga510.memmap.MemoryMapBytes(
            self.fixture_image
        )

        edited = bytearray(self.fixture_image)
        edited[0:16] = bytes.fromhex(
            "00 00 44 00 00 00 44 00 00 00 00 00 00 00 00 00"
        )
        edited[0xFFF] = 0x99
        radio._mmap = self.driver.ga510.memmap.MemoryMapBytes(bytes(edited))

        radio.sync_out()

        writes = [write for write in pipe.writes if write[:1] == b"W"]
        self.assertEqual(len(writes), 5 * 64)
        self.assertEqual(
            writes[0][:5],
            command_with_size(0x57, 0x1000, 0x40),
        )
        self.assertEqual(
            pipe.physical[0x1000:0x1010],
            edited[0:16],
        )
        self.assertEqual(pipe.physical[0x1FFF], 0x02)

    def test_undecodable_descriptor_keeps_later_pages_in_place(self):
        # A page whose descriptor is not BCD (0xA5 here) must not shift the
        # blocks after it onto the wrong physical page (field map, UID 1694).
        layout = {1: 2, 2: ("raw", 0xA5), 3: 4, 4: 6, 5: 16, 6: 24}
        pipe = FakeGA510V2Serial(self.fixture_image, layout)
        radio = self._radio()
        radio.pipe = pipe
        radio.sync_in()
        self.assertEqual(radio._mmap.get_packed(), self.fixture_image)

        pipe = FakeGA510V2Serial(self.fixture_image, layout)
        radio.pipe = pipe
        edited = bytearray(self.fixture_image)
        edited[0x1000:0x1010] = b"\x11" * 16  # logical block 4
        radio._mmap = self.driver.ga510.memmap.MemoryMapBytes(bytes(edited))
        radio.sync_out()
        self.assertEqual(pipe.physical[0x3000:0x3010], b"\x11" * 16)
        self.assertEqual(pipe.physical[0x2FFF], 0xA5)

    def test_scan_follows_the_memory_size_reply(self):
        # CPS v1.00.36: pages (start >> 12) .. (end >> 12) from the reply.
        span = bytes.fromhex("00 10 00 00 ff 6f 00 00 00 00")
        pipe = FakeGA510V2Serial(self.fixture_image, span=span)
        radio = self._radio()
        radio.pipe = pipe
        radio.sync_in()
        self.assertEqual(radio._mmap.get_packed(), self.fixture_image)
        descriptor_reads = [w for w in pipe.writes
                            if w[:1] == b"R" and w[4] == 1]
        self.assertEqual(
            [int.from_bytes(w[1:4], "little") for w in descriptor_reads],
            [0x1FFF, 0x2FFF, 0x3FFF, 0x4FFF, 0x5FFF, 0x6FFF])

    def test_block_on_a_later_page_is_found(self):
        layout = {1: 2, 2: 24, 3: 6, 4: ("raw", 0), 5: ("raw", 0), 6: 16,
                  9: 4}
        pipe = FakeGA510V2Serial(self.fixture_image, layout)
        radio = self._radio()
        radio.pipe = pipe
        radio.sync_in()
        self.assertEqual(radio._mmap.get_packed(), self.fixture_image)

    def test_missing_block_read_refuses_with_repair_advice(self):
        # Field map from mailbox UID 1694: 02 24 06 00 00 16, no block 4.
        from chirp import errors
        span = bytes.fromhex("00 10 00 00 ff 6f 00 00 00 00")
        layout = {1: 2, 2: 24, 3: 6, 4: ("raw", 0), 5: ("raw", 0), 6: 16}
        pipe = FakeGA510V2Serial(self.fixture_image, layout, span)
        radio = self._radio()
        radio.pipe = pipe
        with self.assertRaisesRegex(errors.RadioError,
                                    "no block 4.*Radioddity's GA-510 CPS"):
            radio.sync_in()

    def test_write_puts_a_missing_block_on_the_first_free_page(self):
        span = bytes.fromhex("00 10 00 00 ff 6f 00 00 00 00")
        layout = {1: 2, 2: 24, 3: 6, 4: ("raw", 0), 5: ("raw", 0), 6: 16}
        pipe = FakeGA510V2Serial(self.fixture_image, layout, span)
        radio = self._radio()
        radio.pipe = pipe
        radio._mmap = self.driver.ga510.memmap.MemoryMapBytes(
            self.fixture_image)
        radio.sync_out()
        writes = [w for w in pipe.writes if w[:1] == b"W"]
        claim = command_with_size(0x57, 0x4FFF, 1) + b"\x04"
        self.assertIn(claim, writes)
        self.assertLess(writes.index(claim),
                        writes.index(command_with_size(0x57, 0x4000, 0x40)
                                     + self.fixture_image[0x1000:0x1040]))
        self.assertEqual(pipe.physical[0x4000:0x4FFF],
                         self.fixture_image[0x1000:0x1FFF])
        self.assertEqual(pipe.physical[0x4FFF], 0x04)
        self.assertEqual(pipe.physical[0x5FFF], 0x00)

    def test_write_without_a_free_page_writes_nothing(self):
        from chirp import errors
        span = bytes.fromhex("00 10 00 00 ff 6f 00 00 00 00")
        layout = {1: 2, 2: 24, 3: 6, 4: ("raw", 0xA5), 5: ("raw", 0xFF),
                  6: 16}
        pipe = FakeGA510V2Serial(self.fixture_image, layout, span)
        radio = self._radio()
        radio.pipe = pipe
        radio._mmap = self.driver.ga510.memmap.MemoryMapBytes(
            self.fixture_image)
        with self.assertRaisesRegex(errors.RadioError, "Nothing was written"):
            radio.sync_out()
        self.assertFalse([w for w in pipe.writes if w[:1] == b"W"])


if __name__ == "__main__":
    unittest.main()
