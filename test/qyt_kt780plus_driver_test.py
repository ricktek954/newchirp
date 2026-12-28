"""Offline tests for the QYT KT-780 Plus and Moonraker Metis drivers.

The fake radio answers as QYT's CPS expects (docs/QYT_KT780PLUS_PROTOCOL.md):
50-byte identification after the eight-byte handshake, then
06 58 AH AL 40 + 64 bytes for each 06 53 AH AL 40 read. For Metis writes
it answers 06 to each 16-byte write block, as the KT5500 CPS expects
(docs/MOONRAKER_METIS_PROTOCOL.md).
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


def _metis_image():
    image = bytearray(_image())
    # The owner's Metis read (mailbox UID 1253) stores "no tone" as 0000.
    image[8:10] = b"\x00\x00"
    image[0x3F70:0x3F76] = b"WP9114"
    return bytes(image)


class FakeKT780:
    def __init__(self, magic, image=None, ident_last=0x55, ident_byte=0,
                 ack_until=None, pre_ack=b""):
        self.magic = magic
        self.pre_ack = pre_ack
        self.image = image or _image()
        self.ident_last = ident_last
        self.ident_byte = ident_byte
        self.ack_until = ack_until
        self.written = bytearray(self.image)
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
            ident[0] = self.ident_byte
            ident[0x30] = self.ident_last
            self.rx.extend(b"\x06" + bytes(ident))
        elif data[:1] == b"X" or data[:2] == b"\x06X":
            frame = data[1:] if data[:1] == b"\x06" else data
            address, length = struct.unpack(">HB", frame[1:4])
            payload = frame[4:]
            assert length == len(payload) == 0x10, data.hex()
            self.rx.extend(self.pre_ack)
            if self.ack_until is not None and address >= self.ack_until:
                return len(data)
            self.written[address:address + length] = payload
            self.rx.extend(b"\x06")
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
        cls.d500 = cls.directory.get_radio("Zastone_D500")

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

    def _read_metis(self, serial=None):
        return self._read(
            self.metis, serial or FakeKT780(METIS_MAGIC, _metis_image()))

    def _write(self, radio, serial):
        radio.set_pipe(serial)
        with mock.patch("time.sleep", return_value=None):
            radio.sync_out()

    def test_metis_reads_with_kt5000_handshake_and_layout(self):
        self.assertFalse(self.metis.NEWCHIRP_WRITE_DISABLED)
        serial = FakeKT780(METIS_MAGIC, _metis_image())
        radio = self._read_metis(serial)
        self.assertEqual(serial.writes[0], METIS_MAGIC)
        self.assertEqual(len([w for w in serial.writes if w[:2] == b"\x06S"]),
                         0x4000 // 0x40)
        # The KT5500 CPS does not check an identification fingerprint, and
        # neither does the NewChirp read.
        self.assertIn("metis_ident", radio.metadata)
        features = radio.get_features()
        self.assertEqual(features.memory_bounds, (0, 199))
        self.assertFalse(features.has_settings)
        memory = radio.get_memory(0)
        self.assertEqual((memory.freq, memory.tmode, memory.rtone),
                         (146520000, "Tone", 100.0))
        self.assertTrue(memory.name.startswith("SIMPLX"))
        self.assertTrue(radio.get_memory(1).empty)
        with self.assertRaisesRegex(Exception, "did not answer"):
            self._read(self.metis, FakeKT780(VHF_MAGIC))

    def test_metis_power_values_match_cps_and_radio_menu(self):
        radio = self._read_metis()
        names = [str(level) for level in radio.get_features()
                 .valid_power_levels]
        self.assertEqual(names, ["High", "Low", "Mid"])
        memory = radio.get_memory(0)
        for raw, expected in ((0, "High"), (1, "Low"), (2, "Mid"),
                              (3, "High")):
            radio._memobj.memory[0].power = raw
            self.assertEqual(str(radio.get_memory(0).power), expected)
        memory.power = radio.get_features().valid_power_levels[2]
        radio.set_memory(memory)
        self.assertEqual(int(radio._memobj.memory[0].power), 2)

    def test_unchanged_channels_round_trip_byte_for_byte(self):
        radio = self._read_metis()
        before = radio.get_mmap().get_packed()
        for number in range(0, 200):
            radio.set_memory(radio.get_memory(number))
        self.assertEqual(radio.get_mmap().get_packed(), before)

    def test_metis_write_follows_kt5500_cps(self):
        radio = self._read_metis()
        memory = radio.get_memory(1)
        memory.freq = 433500000
        memory.name = "UHFSPX"
        radio.set_memory(memory)
        image = radio.get_mmap().get_packed()
        serial = FakeKT780(METIS_MAGIC, _metis_image())
        self._write(radio, serial)
        self.assertEqual(serial.writes[0], METIS_MAGIC)
        frames = serial.writes[1:]
        self.assertEqual(len(frames), 0x3100 // 0x10)
        # Every block carries the leading ACK, as CHIRP's KT-5000 upload
        # (a Metis answered 05 to the bare first block, UID 1583).
        for index, frame in enumerate(frames):
            self.assertEqual(frame[:5], b"\x06X" + struct.pack(
                ">HB", index * 0x10, 0x10))
            self.assertEqual(len(frame), 21)
        self.assertEqual(bytes(serial.written[:0x3100]), image[:0x3100])
        # Nothing above 0x30FF (band limits, fingerprint) is written.
        self.assertEqual(bytes(serial.written[0x3100:]),
                         _metis_image()[0x3100:])
        self.assertFalse([w for w in serial.writes if w[:2] == b"\x06S"])

    def test_write_accepts_05_before_the_ack(self):
        radio = self._read_metis()
        serial = FakeKT780(METIS_MAGIC, _metis_image(), pre_ack=b"\x05")
        self._write(radio, serial)
        self.assertEqual(len(serial.writes), 1 + 0x3100 // 0x10)

    def test_write_stops_on_05_without_ack(self):
        radio = self._read_metis()
        serial = FakeKT780(METIS_MAGIC, _metis_image(), pre_ack=b"\x05",
                           ack_until=0x0000)
        with mock.patch.object(
                sys.modules[self.metis.__module__], "WRITE_ACK_TIMEOUT", 0.05):
            with self.assertRaisesRegex(Exception, "block 0x0000 \\(reply 05\\)"):
                self._write(radio, serial)
        self.assertEqual(len(serial.writes), 2)

    def test_write_stops_at_first_missing_ack_without_retry(self):
        radio = self._read_metis()
        serial = FakeKT780(METIS_MAGIC, _metis_image(), ack_until=0x0200)
        with mock.patch.object(
                sys.modules[self.metis.__module__], "WRITE_ACK_TIMEOUT", 0.05):
            with self.assertRaisesRegex(Exception, "block 0x0200"):
                self._write(radio, serial)
        self.assertEqual(serial.writes[-1][:5],
                         b"\x06X" + struct.pack(">HB", 0x0200, 0x10))
        self.assertEqual(len(serial.writes), 1 + 0x200 // 0x10 + 1)

    def test_write_refuses_foreign_image_and_other_radio(self):
        radio = self._read_metis()
        radio._mmap[0x3F70] = b"X"
        serial = FakeKT780(METIS_MAGIC, _metis_image())
        with self.assertRaisesRegex(Exception, "does not look like"):
            self._write(radio, serial)
        self.assertEqual(serial.writes, [])

        radio = self._read_metis()
        other = FakeKT780(METIS_MAGIC, _metis_image(), ident_byte=0x01)
        with self.assertRaisesRegex(Exception, "identified itself"):
            self._write(radio, other)
        self.assertEqual(other.writes, [METIS_MAGIC])



D500_IDENT = bytes.fromhex(
    # An owner's radio (mailbox UID 1834); holds "D500" and "WP4214".
    "01030001070930013030443530302020010300010709300130305750343231340400"
    "000408003001040000040800300155")


def _d500_image():
    image = bytearray(_metis_image())
    image[0x3F70:0x3F76] = b"WP4214"
    return bytes(image)


class FakeD500(FakeKT780):
    def __init__(self, ident=D500_IDENT, **kwargs):
        super().__init__(METIS_MAGIC, _d500_image(), **kwargs)
        self.ident = ident

    def write(self, data):
        if bytes(data) == self.magic:
            self.writes.append(bytes(data))
            self.rx.extend(b"\x06" + self.ident)
            return len(data)
        return super().write(data)


class ZastoneD500Test(unittest.TestCase):
    setUpClass = classmethod(KT780PlusTest.setUpClass.__func__)
    _read = KT780PlusTest._read
    _write = MoonrakerMetisTest._write

    def test_d500_reads_without_the_kt5000_fingerprint(self):
        # Mailbox UID 1679: the D500 answered the KT-5000 magic with a
        # 50-byte identification that CHIRP rejected for lacking WP9114.
        self.assertFalse(self.d500.NEWCHIRP_WRITE_DISABLED)
        serial = FakeD500()
        radio = self._read(self.d500, serial)
        self.assertEqual(serial.writes[0], METIS_MAGIC)
        self.assertEqual(radio.metadata["d500_ident"], D500_IDENT.hex())
        self.assertEqual(radio.get_memory(0).freq, 146520000)
        self.assertEqual(radio.get_features().memory_bounds, (0, 199))
        with self.assertRaisesRegex(Exception, "did not answer"):
            self._read(self.d500, FakeKT780(METIS_MAGIC, ident_last=0x00))

    def test_d500_write_is_the_kt5500_write(self):
        radio = self._read(self.d500, FakeD500())
        before = radio.get_mmap().get_packed()
        radio.set_memory(radio.get_memory(0))
        self.assertEqual(radio.get_mmap().get_packed(), before)
        memory = radio.get_memory(1)
        memory.freq = 433500000
        memory.name = "UHFSPX"
        radio.set_memory(memory)
        serial = FakeD500()
        self._write(radio, serial)
        frames = serial.writes[1:]
        self.assertEqual(len(frames), 0x3100 // 0x10)
        for index, frame in enumerate(frames):
            self.assertEqual(frame[:5], b"\x06X" + struct.pack(
                ">HB", index * 0x10, 0x10))
        self.assertEqual(bytes(serial.written[:0x3100]),
                         radio.get_mmap().get_packed()[:0x3100])
        self.assertEqual(bytes(serial.written[0x3100:]),
                         _d500_image()[0x3100:])

    def test_d500_write_refuses_other_images_and_radios(self):
        # A Metis image, before anything is sent.
        radio = self._read(self.d500, FakeKT780(METIS_MAGIC, _metis_image()))
        serial = FakeD500()
        with self.assertRaisesRegex(Exception, "Zastone D500 read"):
            self._write(radio, serial)
        self.assertEqual(serial.writes, [])
        # A D500 image into a radio that does not identify as one, also when
        # the image carries no saved identification.
        for saved in (True, False):
            radio = self._read(self.d500, FakeD500())
            if not saved:
                radio.metadata = {}
                radio._metadata = {}
            other = FakeD500(ident=D500_IDENT.replace(b"WP4214", b"WP9114"))
            with self.assertRaisesRegex(Exception, "nothing was written"):
                self._write(radio, other)
            self.assertEqual(other.writes, [METIS_MAGIC])


if __name__ == "__main__":
    unittest.main()
