"""Offline checks for the Baofeng AR-152 Pro profile (mailbox UIDs 1642/1643).

Expected values come from Baofeng's BF-UVs Pro CPS v1.4.7 (model AR152)
and the owner's communication trace, not from CHIRP. The fake radio is an
offline model of that CPS sequence; it is not hardware evidence.
"""

import importlib
import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
UV28_IMAGE = SOURCE / "tests/images/Baofeng_UV-28Plus.img"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_ar152pro",
        ROOT / "scripts/chirp_bridge.py",
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class _FakeAR152Pro:
    """Answers like the CPS expects an AR-152 Pro to: M -> b"AR152"."""

    def __init__(self, module, memory, encrsym):
        self.module = module
        self.memory = memory
        self.encrsym = encrsym
        self.timeout = 1.5
        self.writes = []
        self.pending = b""

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        if data == b"PROGRAMCOLORPROU":
            self.pending += b"\x06"
        elif data == b"F":
            # BCD band limits as in the owner's 16-byte reply length.
            self.pending += bytes.fromhex(
                "01 36 01 74 04 00 05 20 02 00 02 60 03 50 03 90")
        elif data == b"M":
            self.pending += b"AR152"
        elif data.startswith(b"SEND") and len(data) == 25:
            self.pending += b"\x06"
        elif data[:1] == b"R" and len(data) == 4:
            addr = struct.unpack(">H", data[1:3])[0]
            length = data[3]
            offset = self._offset(addr)
            block = self.memory[offset:offset + length]
            self.pending += data + self.module._crypt(self.encrsym, block)
        elif data[:1] == b"W":
            raise AssertionError("the AR-152 Pro profile must not write")

    def _offset(self, addr):
        radio = self.module.UV17ProGPS
        base = 0
        for start, size in zip(radio.MEM_STARTS, radio.MEM_SIZES):
            if start <= addr < start + size:
                return base + addr - start
            base += size
        raise AssertionError("read outside the CPS map: 0x%04x" % addr)

    def log(self, message):
        pass

    def read(self, size):
        data, self.pending = self.pending[:size], self.pending[size:]
        return data


class BaofengAR152ProTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio("Baofeng_AR-152Pro")
        cls.module = importlib.import_module("chirp.drivers.baofeng_uv17Pro")
        image = cls.bridge.radio_from_image(
            cls.directory, "Baofeng_UV-28Plus", str(UV28_IMAGE))
        cls.memory = image.get_mmap().get_packed()[
            :cls.module.UV17ProGPS.MEM_TOTAL]

    def _fake(self, radio_class):
        return _FakeAR152Pro(self.module, bytes(self.memory),
                             radio_class._encrsym)

    def test_registered_as_newchirp_driver_with_abbree_alias(self):
        self.assertEqual(self.radio_class.__module__,
                         "newchirp.drivers.newchirp_baofeng_ar152pro")
        self.assertEqual([(a.VENDOR, a.MODEL) for a in
                          self.radio_class.ALIASES],
                         [("Abbree", "AR-152 Pro")])
        self.assertTrue(self.radio_class.NEWCHIRP_WRITE_DISABLED)
        self.assertIn("not yet been confirmed",
                      self.radio_class.get_prompts().experimental)

    def test_handshake_matches_the_cps(self):
        self.assertEqual(self.radio_class._idents, [b"PROGRAMCOLORPROU"])
        self.assertEqual(self.radio_class.BAUD_RATE, 115200)
        self.assertEqual([(m[:1], n) for m, n in self.radio_class._magics],
                         [(b"F", 16), (b"M", 5), (b"S", 1)])
        self.assertEqual(self.radio_class._magics[2],
                         self.module.UV17ProGPS._magics[2])

    def test_stock_uv28plus_fails_like_the_owner_report(self):
        # UIDs 1642/1643: F 16 bytes, then M 5 bytes -> "not the amount".
        serial = self._fake(self.module.UV28Plus)
        radio = self.module.UV28Plus(serial)
        with self.assertRaisesRegex(Exception, "not the amount of data"):
            radio.sync_in()
        self.assertEqual(serial.writes[:3],
                         [b"PROGRAMCOLORPROU", b"F", b"M"])

    def test_full_read_over_fake_serial(self):
        serial = self._fake(self.radio_class)
        radio = self.radio_class(serial)
        radio.sync_in()
        self.assertEqual(serial.writes[:3],
                         [b"PROGRAMCOLORPROU", b"F", b"M"])
        self.assertEqual(len(serial.writes[3]), 25)
        self.assertEqual(
            radio.get_mmap().get_packed()[:len(self.memory)],
            self.memory)
        reads = [w for w in serial.writes if w[:1] == b"R"]
        self.assertEqual(len(reads), len(self.memory) // 0x40)
        uv28 = self.bridge.radio_from_image(
            self.directory, "Baofeng_UV-28Plus", str(UV28_IMAGE))
        for number in (1, 2, 1000):
            with self.subTest(channel=number):
                self.assertEqual(
                    self.bridge.memory_json(radio.get_memory(number)),
                    self.bridge.memory_json(uv28.get_memory(number)))

    def test_write_is_refused_before_any_byte(self):
        serial = self._fake(self.radio_class)
        radio = self.radio_class(serial)
        radio.sync_in()
        sent = len(serial.writes)
        with self.assertRaisesRegex(Exception, "not enabled yet"):
            radio.sync_out()
        self.assertEqual(len(serial.writes), sent)

    def test_saved_image_reopens_as_ar152pro(self):
        serial = self._fake(self.radio_class)
        radio = self.radio_class(serial)
        radio.sync_in()
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / "Baofeng_AR-152Pro.img"
            radio.save(str(image))
            reopened = self.directory.get_radio_by_image(str(image))
        self.assertIsInstance(reopened, self.radio_class)


if __name__ == "__main__":
    unittest.main()
