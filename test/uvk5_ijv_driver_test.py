"""Offline tests for the read-only UV-K5 IJV firmware VN3.x profile.

Channel records are built with the layout in IJV's own CHIRP module
("IJV N3_60.py" in firmware_IJV_V3.60.zip, IJV_VAR = 0): 32-byte records
at 0x0500, name first, then freq/offset in 10 Hz units and the flag bytes.
"""

import importlib.util
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
MEM_SIZE = 0x2000


def _record(name, freq_hz, offset_hz=0, shift=0, rx=(0, 0), tx=(0, 0),
            modulation=0, bandwidth=0, power=2, step=6, scan=0, band=2,
            group=0, txlock=0):
    data = bytearray(32)
    data[:10] = name.encode().ljust(10, b"\x00")
    data[10:15] = bytes([0x12, 0x34, 0x56, 0x78, 0x9A])
    data[15] = (group << 4) | band
    struct.pack_into("<II", data, 16, freq_hz // 10, offset_hz // 10)
    data[24], data[25] = rx[1], tx[1]
    data[26] = (tx[0] << 4) | rx[0]
    data[27] = (txlock << 7) | (scan << 5) | (modulation << 2) | shift
    data[28] = (power << 5) | (bandwidth << 1)
    data[30] = (1 << 4) | step
    return bytes(data)


def _image():
    image = bytearray(b"\xff" * MEM_SIZE)

    def put(number, record):
        start = 0x0500 + (number - 1) * 32
        image[start:start + 32] = record

    # 443.350 +5 MHz, tone 100.0 (index 12) on TX only, high power
    put(1, _record("ANAV04V", 443_350_000, 5_000_000, 1, tx=(1, 12),
                   band=5))
    # 146.740 -600 kHz, TSQL 67.0 (index 0 both ways), narrow FM, low
    put(2, _record("MTCON", 146_740_000, 600_000, 2, rx=(1, 0), tx=(1, 0),
                   bandwidth=6, power=0, step=11, group=3))
    # 145.090 simplex, DCS 023 reverse RX / 023 normal TX, skipped
    put(3, _record("IHG", 145_090_000, rx=(3, 0), tx=(2, 0), scan=1))
    # TX disabled: offset equals freq with a minus shift
    put(4, _record("RX ONLY", 162_550_000, 162_550_000, 2, txlock=1))
    # 118.000 AM
    put(5, _record("TOWER", 118_000_000, modulation=1, band=1))
    # band nibble 0x0F marks an unused slot even with a frequency
    put(6, _record("GHOST", 145_000_000, band=0x0F))
    # Calibration lives at 0x1E00; fill it so it is never read as channels.
    image[0x1E00:0x2000] = bytes(range(256)) * 2
    return bytes(image)


class FakeIJVSerial:
    def __init__(self, firmware=b"V-N3.60"):
        from chirp.drivers import uvk5
        self.uvk5 = uvk5
        self.firmware = firmware
        self.image = _image()
        self.rx = bytearray()
        self.writes = []
        self.timeout = 0.5

    def _reply(self, body):
        return (b"\xab\xcd" + bytes([len(body) & 0xFF, len(body) >> 8])
                + self.uvk5.xorarr(body) + b"\x00\x00\xdc\xba")

    def write(self, data):
        data = bytes(data)
        body = self.uvk5.xorarr(data[4:-4])
        self.writes.append(body)
        if body[:2] == b"\x14\x05":
            self.rx.extend(self._reply(
                b"\x15\x05\x24\x00" + self.firmware.ljust(32, b"\x00")))
        elif body[:2] == b"\x1b\x05":
            offset, length = struct.unpack("<HB", body[4:7])
            payload = self.image[offset:offset + length].ljust(length, b"\xff")
            self.rx.extend(self._reply(
                b"\x1c\x05" + bytes([length + 4, 0])
                + struct.pack("<HBB", offset, length, 0) + payload))
        return len(data)

    def read(self, size):
        chunk, self.rx = bytes(self.rx[:size]), self.rx[size:]
        return chunk

    def log(self, _message):
        pass


class UVK5IJVTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_chirp_bridge_ijv", ROOT / "scripts/chirp_bridge.py")
        bridge = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = bridge
        spec.loader.exec_module(bridge)
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio("Quansheng_UV-K5_IJV_N3")

    def _read(self, serial):
        radio = self.radio_class(serial)
        radio.status_fn = None
        radio.sync_in()
        return radio

    def test_registered_read_only(self):
        self.assertTrue(self.radio_class.NEWCHIRP_WRITE_DISABLED)
        features = self.radio_class(None).get_features()
        self.assertEqual(features.memory_bounds, (1, 200))
        self.assertEqual(features.valid_name_length, 10)

    def test_decodes_channels_per_ijv_module(self):
        radio = self._read(FakeIJVSerial())
        first = radio.get_memory(1)
        self.assertEqual(
            (first.name, first.freq, first.duplex, first.offset, first.tmode,
             first.rtone, first.mode, str(first.power), first.tuning_step),
            ("ANAV04V", 443_350_000, "+", 5_000_000, "Tone", 100.0, "FM",
             "High", 5.0))

        second = radio.get_memory(2)
        self.assertEqual(
            (second.duplex, second.offset, second.tmode, second.ctone,
             second.mode, str(second.power), second.tuning_step),
            ("-", 600_000, "TSQL", 67.0, "NFM", "Low", 12.5))
        self.assertEqual(str(second.extra["bandwidth"].value), "N 10k")
        self.assertEqual(str(second.extra["group"].value), "4")
        self.assertEqual(str(second.extra["codesel"].value), "123456789A")

        third = radio.get_memory(3)
        self.assertEqual((third.tmode, third.dtcs, third.dtcs_polarity,
                          third.skip, third.duplex),
                         ("DTCS", 23, "NR", "S", ""))

        rx_only = radio.get_memory(4)
        self.assertEqual((rx_only.duplex, rx_only.offset), ("off", 0))
        self.assertEqual(str(rx_only.extra["txlock"].value), "On")

        tower = radio.get_memory(5)
        self.assertEqual((tower.freq, tower.mode), (118_000_000, "AM"))

        self.assertTrue(radio.get_memory(6).empty)
        self.assertTrue(radio.get_memory(7).empty)
        self.assertTrue(radio.get_memory(200).empty)

    def test_reads_8k_with_stock_transport_and_never_writes(self):
        serial = FakeIJVSerial()
        radio = self._read(serial)
        reads = [body for body in serial.writes if body[:2] == b"\x1b\x05"]
        self.assertEqual(len(reads), MEM_SIZE // 0x80)
        self.assertFalse([body for body in serial.writes
                          if body[:2] == b"\x1d\x05"])
        self.assertEqual(radio.metadata["uvk5_firmware"], "V-N3.60")
        with self.assertRaisesRegex(Exception, "not enabled"):
            radio.sync_out()
        with self.assertRaisesRegex(Exception, "read-only"):
            radio.set_memory(radio.get_memory(1))

    def test_refuses_other_firmware(self):
        for firmware, pattern in ((b"V-X3.60", "VX3 and VS3"),
                                  (b"V-S3.60", "VX3 and VS3"),
                                  (b"7.00.07", "only for IJV")):
            with self.subTest(firmware=firmware):
                with self.assertRaisesRegex(Exception, pattern):
                    self._read(FakeIJVSerial(firmware))

    def test_stock_uvk5_selection_routes_ijv_radio_here(self):
        uvk5 = self.directory.get_radio("Quansheng_UV-K5")
        self.assertIs(uvk5.detect_from_serial(FakeIJVSerial()),
                      self.radio_class)
        self.assertTrue(self.radio_class.k5_approve_firmware("V-N3.40"))
        self.assertFalse(self.radio_class.k5_approve_firmware("V-X3.60"))

    def test_image_from_ijv_chirp_module_opens_read_only(self):
        from chirp import chirp_common, memmap
        handle, path = tempfile.mkstemp(suffix=".img")
        os.close(handle)
        self.addCleanup(os.unlink, path)

        class IJVModuleRadio(chirp_common.CloneModeRadio):
            VENDOR = "Quansheng"
            MODEL = "UV-K5"
            VARIANT = "IJV_V3"

        module_radio = IJVModuleRadio(None)
        module_radio._mmap = memmap.MemoryMapBytes(_image())
        module_radio.save_mmap(path)

        radio = self.directory.get_radio_by_image(path)
        self.assertIsInstance(radio, self.radio_class)
        self.assertEqual(radio.get_memory(1).name, "ANAV04V")

    def test_refuses_image_from_other_firmware(self):
        from chirp import memmap
        radio = self.radio_class(None)
        radio.metadata = {"uvk5_firmware": "7.00.07"}
        radio._mmap = memmap.MemoryMapBytes(_image())
        with self.assertRaisesRegex(Exception, "only for IJV"):
            radio.process_mmap()
        radio.metadata = {"uvk5_firmware": "V-N3.60"}
        radio._mmap = memmap.MemoryMapBytes(_image()[:0x1000])
        with self.assertRaisesRegex(Exception, "IJV VN3.x image"):
            radio.process_mmap()


if __name__ == "__main__":
    unittest.main()
