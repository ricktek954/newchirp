"""Offline tests for the read-only QYT KT-780 Plus driver.

The fake radio answers as QYT's CPS expects (docs/QYT_KT780PLUS_PROTOCOL.md):
50-byte identification after the eight-byte handshake, then
06 58 AH AL 40 + 64 bytes for each 06 53 AH AL 40 read.
"""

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
VHF_MAGIC = bytes.fromhex("55 20 18 04 08 FF DC 02")
UHF_MAGIC = bytes.fromhex("55 20 17 05 19 FF DC 02")
# Moonraker's Metis software is QYT KT5500_CPS V22.08.12; its handshake is
# CHIRP's MSTRING_KT5000.
METIS_MAGIC = bytes.fromhex("55 20 21 01 23 FF DC 02")


def _bcd_le(value):
    digits = "%08d" % value
    return bytes(int(digits[i:i + 2], 16) for i in range(6, -1, -2))


def _image():
    image = bytearray(b"\xff" * 0x4000)
    # Channel 0: 146.520 simplex, TX tone 100.0 Hz, high power, wide
    record = bytearray(16)
    record[0:4] = _bcd_le(14652000)
    record[4:8] = _bcd_le(14652000)
    struct.pack_into("<HH", record, 8, 0xFFFF, 1000)
    record[12] = 0x00
    record[13] = 0x00
    record[14] = 0x00          # power 0 = High
    record[15] = 0x00          # bit 6 clear = FM (btech: set = NFM)
    image[0:16] = record
    image[0x1000:0x1006] = b"SIMPLX"
    return bytes(image)


class FakeKT780:
    def __init__(self, magic, image=None, ident_last=0x55):
        self.magic = magic
        self.image = image or _image()
        self.ident_last = ident_last
        self.rx = bytearray()
        self.writes = []
        self.timeout = 1
        self.baudrate = 9600
        self.parity = "N"

    def reset_input_buffer(self):
        self.rx.clear()

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        if data == self.magic:
            ident = bytearray(49)
            ident[0x30] = self.ident_last
            self.rx.extend(b"\x06" + bytes(ident))
        elif data[:2] == b"\x06S":
            address, length = struct.unpack(">HB", data[2:5])
            self.rx.extend(b"\x06X" + struct.pack(">HB", address, length)
                           + self.image[address:address + length])
        return len(data)

    def read(self, size):
        chunk, self.rx = bytes(self.rx[:size]), self.rx[size:]
        return chunk


class KT780PlusTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_chirp_bridge_kt780", ROOT / "scripts/chirp_bridge.py")
        bridge = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = bridge
        spec.loader.exec_module(bridge)
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.vhf = cls.directory.get_radio("QYT_KT-780_Plus_VHF")
        cls.uhf = cls.directory.get_radio("QYT_KT-780_Plus_UHF")
        cls.metis = cls.directory.get_radio("Moonraker_Metis")

    def _read(self, radio_class, serial):
        radio = radio_class(serial)
        radio.status_fn = lambda _status: None
        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()
        return radio

    def test_registered_read_only_with_cps_channel_counts(self):
        for radio_class, upper in ((self.vhf, 255), (self.uhf, 199)):
            with self.subTest(model=radio_class.MODEL):
                self.assertTrue(radio_class.NEWCHIRP_WRITE_DISABLED)
                features = radio_class(None).get_features()
                self.assertEqual(features.memory_bounds, (0, upper))
                self.assertEqual(features.valid_name_length, 6)
                self.assertFalse(features.has_settings)

    def test_read_uses_cps_handshake_and_64_byte_blocks(self):
        serial = FakeKT780(VHF_MAGIC)
        radio = self._read(self.vhf, serial)
        self.assertEqual(serial.writes[0], VHF_MAGIC)
        reads = [w for w in serial.writes if w[:2] == b"\x06S"]
        self.assertEqual(len(reads), 0x4000 // 0x40)
        self.assertEqual(reads[1], bytes.fromhex("06 53 00 40 40"))
        self.assertFalse([w for w in serial.writes if w[:2] == b"\x06X"])
        self.assertEqual(serial.writes[-1], b"\x06")
        self.assertEqual(radio.get_mmap().get_packed(), _image())
        self.assertIn("kt780plus_ident", radio.metadata)

    def test_decodes_btech_gmrs_layout(self):
        radio = self._read(self.vhf, FakeKT780(VHF_MAGIC))
        memory = radio.get_memory(0)
        self.assertEqual(
            (memory.freq, memory.duplex, memory.tmode, memory.rtone,
             memory.name, memory.mode, str(memory.power)),
            (146520000, "", "Tone", 100.0, "SIMPLX", "FM", "High"))
        self.assertTrue(radio.get_memory(1).empty)

    def test_uhf_uses_its_own_handshake(self):
        serial = FakeKT780(UHF_MAGIC)
        self._read(self.uhf, serial)
        self.assertEqual(serial.writes[0], UHF_MAGIC)
        silent = FakeKT780(UHF_MAGIC)
        with self.assertRaisesRegex(Exception, "did not answer"):
            self._read(self.vhf, silent)

    def test_refuses_bad_identification_and_writes(self):
        with self.assertRaisesRegex(Exception, "did not answer"):
            self._read(self.vhf, FakeKT780(VHF_MAGIC, ident_last=0x00))
        radio = self._read(self.vhf, FakeKT780(VHF_MAGIC))
        with self.assertRaisesRegex(Exception, "read-only"):
            radio.sync_out()
        with self.assertRaisesRegex(Exception, "read-only"):
            radio.set_memory(radio.get_memory(0))


class MoonrakerMetisTest(unittest.TestCase):
    setUpClass = classmethod(KT780PlusTest.setUpClass.__func__)
    _read = KT780PlusTest._read

    def test_metis_reads_with_kt5000_handshake_and_layout(self):
        self.assertTrue(self.metis.NEWCHIRP_WRITE_DISABLED)
        serial = FakeKT780(METIS_MAGIC)
        radio = self._read(self.metis, serial)
        self.assertEqual(serial.writes[0], METIS_MAGIC)
        self.assertEqual(len([w for w in serial.writes if w[:2] == b"\x06S"]),
                         0x4000 // 0x40)
        # The fake's identification has no KT-5000 "WP9114" fingerprint;
        # the KT5500 CPS does not require one, and neither does NewChirp.
        self.assertIn("metis_ident", radio.metadata)
        features = radio.get_features()
        self.assertEqual(features.memory_bounds, (0, 199))
        memory = radio.get_memory(0)
        self.assertEqual((memory.freq, memory.tmode, memory.rtone),
                         (146520000, "Tone", 100.0))
        self.assertTrue(memory.name.startswith("SIMPLX"))
        self.assertTrue(radio.get_memory(1).empty)
        with self.assertRaisesRegex(Exception, "read-only"):
            radio.sync_out()
        with self.assertRaisesRegex(Exception, "read-only"):
            radio.set_memory(memory)
        with self.assertRaisesRegex(Exception, "did not answer"):
            self._read(self.metis, FakeKT780(VHF_MAGIC))


if __name__ == "__main__":
    unittest.main()
