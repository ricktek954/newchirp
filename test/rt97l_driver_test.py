"""Offline tests for the experimental Retevis RT97L and RT97L GMRS drivers.

The fake radio follows the serial state machine recovered from the official
Retevis programmers (RT97L.exe FUN_0040bd40 and its OnTimer handler); see
docs/RT97L_PROTOCOL.md. These are replay-style tests only and say nothing
about physical hardware.
"""

from collections import deque
from pathlib import Path
import importlib.util
import sys
import unittest


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
MAGIC = b"PHOGR\x92\x25"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_rt97l",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _bcd_le(frequency):
    value = frequency // 10
    out = bytearray()
    for _ in range(4):
        pair = value % 100
        out.append((pair // 10) << 4 | pair % 10)
        value //= 100
    return bytes(out)


def _record(rx, tx, dec=b"\xff\xff", enc=b"\xff\xff", flags=0x38,
            tail=b"\x00\x00\x00"):
    return _bcd_le(rx) + _bcd_le(tx) + dec + enc + bytes((flags,)) + tail


def _oem_default_image():
    """The GMRS programmer's built-in defaults (RT97L.exe FUN_0040b2d0).

    Channels 1-8: 467.5500-467.7250 RX / 462.x TX, 136.5 Hz, High, Wide.
    Channels 9-16 repeat the list with Narrow bandwidth, as the manual's
    frequency table shows.
    """
    image = bytearray()
    for index in range(16):
        step = (index % 8) * 25_000
        flags = 0x38 if index < 8 else 0x28
        image += _record(467_550_000 + step, 462_550_000 + step,
                         b"\x55\x05", b"\x55\x05", flags)
    # Repeater menu settings in the spare bytes (default values).
    image[0x2D:0x30] = b"\x0d\x02\x04"
    image[0x3D:0x40] = b"\x00\x05\x02"
    image[0x6D:0x70] = b"\x09\x03\x00"
    image[0x7D:0x80] = b"\x01\x01\x01"
    image[0x8D:0x8F] = b"\x01\x01"
    return image


class FakeRT97L:
    """Serial double that answers like the traced RT97L firmware."""

    def __init__(self, memory, ignore_magic=0):
        self.memory = bytearray(memory)
        self.responses = deque()
        self.writes = []
        self.identity = b"P3\x01\x02\x03\x04\x05\xff"
        self.ignore_magic = ignore_magic
        self.state = "idle"
        self.ended = False
        self.timeout = 0.25
        self.nak_write_at = None
        self.purges = 0

    def reset_input_buffer(self):
        self.purges += 1
        self.responses.clear()

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        if data == MAGIC:
            if self.ignore_magic:
                self.ignore_magic -= 1
                return
            self.state = "magic"
            self.responses.append(b"\x06")
        elif data == b"\x02" and self.state == "magic":
            self.state = "identified"
            self.responses.append(self.identity)
        elif data == b"\x06":
            self.responses.append(b"\x06")
        elif data[:1] == b"R" and len(data) == 4:
            address = (data[1] << 8) | data[2]
            self.responses.append(
                b"W" + data[1:] + bytes(self.memory[address:address + data[3]])
            )
        elif data[:1] == b"W" and len(data) == 20:
            address = (data[1] << 8) | data[2]
            if address == self.nak_write_at:
                return
            self.memory[address:address + 16] = data[4:]
            self.responses.append(b"\x06")
        elif data == b"E":
            self.ended = True

    def read(self, size):
        result = bytearray()
        while self.responses and len(result) < size:
            chunk = self.responses[0]
            take = min(size - len(result), len(chunk), 7)
            result.extend(chunk[:take])
            if take == len(chunk):
                self.responses.popleft()
            else:
                self.responses[0] = chunk[take:]
        return bytes(result)


class RT97LDriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.directory = bridge.load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.gmrs_class = cls.directory.get_radio("Retevis_RT97L_GMRS")
        cls.custom_class = cls.directory.get_radio("Retevis_RT97L")

    def _radio(self, cls, memory):
        from chirp import memmap
        return cls(memmap.MemoryMapBytes(bytes(memory)))

    def _serial_radio(self, cls, serial):
        radio = cls(serial)
        radio.status_fn = lambda _status: None
        radio.MAGIC_ACK_TIMEOUT = 0.05
        radio.RESPONSE_TIMEOUT = 0.05
        return radio

    # -- catalog and policy ------------------------------------------------

    def test_catalog_and_policies(self):
        for cls in (self.gmrs_class, self.custom_class):
            self.assertEqual(cls.VENDOR, "Retevis")
            self.assertEqual(cls.BAUD_RATE, 9600)
            self.assertTrue(cls.WANTS_DTR)
            self.assertTrue(cls.WANTS_RTS)
        # The GMRS model's core read/write was confirmed on a repeater
        # (2026-12-19, mailbox UID 1562); the Custom model is still read-only.
        self.assertFalse(self.gmrs_class.get_prompts().experimental)
        self.assertTrue(self.custom_class.get_prompts().experimental)
        self.assertEqual(self.gmrs_class.MODEL, "RT97L GMRS")
        self.assertFalse(
            getattr(self.gmrs_class, "NEWCHIRP_WRITE_DISABLED", False))
        self.assertTrue(self.custom_class.NEWCHIRP_WRITE_DISABLED)

        from chirp import errors
        radio = self._radio(self.custom_class, _oem_default_image())
        with self.assertRaises(errors.RadioError):
            radio.sync_out()
        with self.assertRaises(errors.RadioError):
            radio.set_memory(radio.get_memory(1))

    # -- transport -----------------------------------------------------------

    def test_read_follows_the_oem_sequence(self):
        image = _oem_default_image()
        serial = FakeRT97L(image)
        radio = self._serial_radio(self.gmrs_class, serial)

        radio.sync_in()

        expected = [MAGIC, b"\x02", b"\x06", b"R\x00\x00\x20"]
        for address in range(0x20, 0x100, 0x20):
            expected += [bytes((0x52, 0, address, 0x20)), b"\x06"]
        expected += [b"\x06", b"E"]
        # After the first block the next request follows without an ACK;
        # every later block is acknowledged, and the last ACK precedes E.
        self.assertEqual(serial.writes[:4], expected[:4])
        self.assertEqual(serial.writes[4], b"R\x00\x20\x20")
        self.assertEqual(serial.writes[5], b"\x06")
        self.assertEqual(serial.writes[-2:], [b"\x06", b"E"])
        self.assertEqual(
            [w for w in serial.writes if w[:1] == b"R"],
            [bytes((0x52, 0, a, 0x20)) for a in range(0, 0x100, 0x20)],
        )
        self.assertTrue(serial.ended)
        self.assertEqual(radio._mmap.get(0, 0x100), bytes(image))

    def test_magic_is_resent_like_the_oem_timer(self):
        serial = FakeRT97L(_oem_default_image(), ignore_magic=2)
        radio = self._serial_radio(self.gmrs_class, serial)

        radio.sync_in()

        self.assertEqual(serial.writes[:3], [MAGIC, MAGIC, MAGIC])
        self.assertEqual(serial.writes[3], b"\x02")

    def test_silent_radio_fails_after_six_requests(self):
        serial = FakeRT97L(_oem_default_image(), ignore_magic=99)
        radio = self._serial_radio(self.gmrs_class, serial)
        from chirp import errors

        with self.assertRaises(errors.RadioNoResponse) as raised:
            radio.sync_in()

        self.assertEqual(serial.writes, [MAGIC] * 6)
        self.assertIn("did not answer the programming request",
                      str(raised.exception))

    def test_a_different_device_is_rejected(self):
        serial = FakeRT97L(_oem_default_image())
        serial.identity = b"X3\x01\x02\x03\x04\x05\xff"
        radio = self._serial_radio(self.gmrs_class, serial)
        from chirp import errors

        with self.assertRaises(errors.RadioError):
            radio.sync_in()
        self.assertFalse([w for w in serial.writes if w[:1] == b"R"])

    # -- channel decode --------------------------------------------------------

    def test_oem_default_channels_decode(self):
        radio = self._radio(self.gmrs_class, _oem_default_image())

        first = radio.get_memory(1)
        self.assertFalse(first.empty)
        self.assertEqual(first.freq, 467_550_000)
        self.assertEqual(first.duplex, "-")
        self.assertEqual(first.offset, 5_000_000)
        self.assertEqual(first.tmode, "TSQL")
        self.assertEqual(first.ctone, 136.5)
        self.assertEqual(str(first.power), "High")
        self.assertEqual(first.mode, "FM")
        self.assertEqual(first.skip, "S")

        ninth = radio.get_memory(9)
        self.assertEqual(ninth.freq, 467_550_000)
        self.assertEqual(ninth.mode, "NFM")
        self.assertEqual(radio.get_memory(16).freq, 467_725_000)

    def test_tone_and_flag_vectors(self):
        image = _oem_default_image()
        # 77.0 Hz is stored as 770 = 0x0302; D023N as 0o23 with marker 0x28;
        # D754I as 0o754 = 0x1EC with bit 8 and the inverted bit.
        image[0:16] = _record(467_600_000, 462_600_000,
                              dec=b"\x13\x28", enc=b"\x02\x03", flags=0x08)
        image[0x10:0x20] = _record(467_600_000, 467_600_000,
                                   dec=b"\xec\xa9", enc=b"\xec\xa9")
        image[0x4E] = 0x02  # channel 2 scan add
        radio = self._radio(self.gmrs_class, image)

        first = radio.get_memory(1)
        self.assertEqual(first.tmode, "Cross")
        self.assertEqual(first.cross_mode, "Tone->DTCS")
        self.assertEqual(first.rtone, 77.0)
        self.assertEqual(first.rx_dtcs, 23)
        self.assertEqual(str(first.power), "Low")
        self.assertEqual(first.mode, "NFM")

        second = radio.get_memory(2)
        self.assertEqual(second.tmode, "DTCS")
        self.assertEqual(second.dtcs, 754)
        self.assertEqual(second.dtcs_polarity, "RR")
        self.assertEqual(second.duplex, "")
        self.assertEqual(second.skip, "")

    def test_empty_and_receive_only_channels(self):
        image = _oem_default_image()
        image[0:12] = b"\xff" * 12
        image[0x10:0x18] = _bcd_le(467_600_000) + b"\x00" * 4
        image[0x20:0x24] = b"\x00" * 4
        radio = self._radio(self.gmrs_class, image)

        self.assertTrue(radio.get_memory(1).empty)
        self.assertEqual(radio.get_memory(2).duplex, "off")
        self.assertTrue(radio.get_memory(3).empty)

    def test_custom_layout_uses_its_own_scan_bits(self):
        image = _oem_default_image()
        image[0x3E] = 0x01
        image[0x4E] = 0x00
        radio = self._radio(self.custom_class, image)
        self.assertEqual(radio.get_memory(1).skip, "")
        self.assertEqual(radio.get_memory(2).skip, "S")

    # -- channel encode ------------------------------------------------------

    def test_set_memory_round_trips_and_keeps_settings(self):
        from chirp import chirp_common

        image = _oem_default_image()
        image[0xC0 + 12] = 0x35  # channel 13 byte: flags plus a setting
        image[0x0D:0x10] = b"123"
        radio = self._radio(self.gmrs_class, image)

        mem = radio.get_memory(13)
        mem.freq = 467_700_000
        mem.duplex = "-"
        mem.offset = 5_000_000
        mem.tmode = "Cross"
        mem.cross_mode = "DTCS->Tone"
        mem.dtcs = 754
        mem.dtcs_polarity = "RN"
        mem.ctone = 100.0
        mem.power = chirp_common.PowerLevel("Low", watts=5)
        mem.mode = "NFM"
        mem.skip = ""
        radio.set_memory(mem)

        raw = radio._mmap.get(0xC0, 16)
        self.assertEqual(raw[0:4], b"\x00\x00\x77\x46")
        self.assertEqual(raw[4:8], b"\x00\x00\x27\x46")
        self.assertEqual(raw[8:10], b"\xe8\x03")       # RX 100.0 Hz
        self.assertEqual(raw[10:12], b"\xec\xa9")      # TX D754I
        self.assertEqual(raw[12], 0x05)                # setting nibble kept
        self.assertEqual(raw[13:16], image[0xCD:0xD0])
        self.assertEqual(radio._mmap.get(0x4F, 1), b"\x10")
        self.assertEqual(radio._mmap.get(0x0D, 3), b"123")

        again = radio.get_memory(13)
        self.assertEqual(again.cross_mode, "DTCS->Tone")
        self.assertEqual(again.dtcs, 754)
        self.assertEqual(again.ctone, 100.0)
        self.assertEqual(str(again.power), "Low")
        self.assertEqual(again.mode, "NFM")
        self.assertEqual(again.skip, "")

    def test_delete_matches_the_oem_programmer(self):
        from chirp import chirp_common

        image = _oem_default_image()
        image[0x4E] = 0xFF
        radio = self._radio(self.gmrs_class, image)
        mem = chirp_common.Memory()
        mem.number = 3
        mem.empty = True
        radio.set_memory(mem)

        raw = radio._mmap.get(0x20, 16)
        self.assertEqual(raw[0:12], b"\xff" * 12)
        self.assertEqual(raw[12:16], bytes(image[0x2C:0x30]))
        self.assertEqual(radio._mmap.get(0x4E, 1), b"\xfb")
        self.assertTrue(radio.get_memory(3).empty)

        mem = chirp_common.Memory()
        mem.number = 3
        mem.freq = 467_600_000
        mem.mode = "FM"
        radio.set_memory(mem)
        raw = radio._mmap.get(0x20, 16)
        self.assertEqual(raw[4:8], raw[0:4])
        self.assertEqual(raw[8:12], b"\xff" * 4)
        self.assertEqual(raw[12] & 0x30, 0x30)

    # -- upload ------------------------------------------------------------------

    def test_upload_follows_the_oem_sequence_and_keeps_password(self):
        radio_memory = _oem_default_image()
        radio_memory[0x0D:0x10] = b"246"
        radio_memory[0x1D:0x20] = b"802"
        serial = FakeRT97L(radio_memory)

        image = _oem_default_image()
        image[0:4] = _bcd_le(467_675_000)
        image[0x0D:0x10] = b"\x00\x00\x00"
        radio = self._serial_radio(self.gmrs_class, serial)
        from chirp import memmap
        radio._mmap = memmap.MemoryMapBytes(bytes(image))

        radio.sync_out()

        writes = serial.writes
        self.assertEqual(writes[:4], [MAGIC, b"\x02", b"\x06",
                                      b"R\x00\x00\x20"])
        frames = writes[4:-1]
        self.assertEqual(len(frames), 16)
        for index, frame in enumerate(frames):
            self.assertEqual(frame[:4], bytes((0x57, 0, index * 16, 0x10)))
            self.assertEqual(len(frame), 20)
        self.assertEqual(writes[-1], b"E")

        expected = bytearray(image)
        expected[0x0D:0x10] = b"246"
        expected[0x1D:0x20] = b"802"
        self.assertEqual(bytes(serial.memory), bytes(expected))
        self.assertEqual(radio._mmap.get(0, 0x100), bytes(expected))

    def test_upload_stops_without_retry_when_a_record_is_not_acknowledged(self):
        serial = FakeRT97L(_oem_default_image())
        serial.nak_write_at = 0x30
        radio = self._serial_radio(self.gmrs_class, serial)
        from chirp import errors, memmap
        radio._mmap = memmap.MemoryMapBytes(bytes(_oem_default_image()))

        with self.assertRaises(errors.RadioError) as raised:
            radio.sync_out()

        self.assertIn("stopped at 0x0030", str(raised.exception))
        frames = [w for w in serial.writes if w[:1] == b"W"]
        self.assertEqual(len(frames), 4)
        self.assertEqual(serial.writes[-1], b"E")


if __name__ == "__main__":
    unittest.main()
