"""Offline tests for the experimental Hiroyasu CQ-7373 driver.

OFFLINE ONLY. The simulated radio below is built from the static analysis
of Hiroyasu's CQ-7373 CPS v1.00 (docs/HIROYASU_CQ7373_PROTOCOL.md). It
proves framing, block order and the channel encoding the CPS uses; it is not
radio validation and says nothing about how a real CQ-7373 behaves.
"""

import importlib.util
from pathlib import Path
import sys
import unittest


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
sys.path.insert(0, str(ROOT / "scripts"))

MEMSIZE = 0xC000


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_cq7373", ROOT / "scripts/chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _address(number):
    return 0x3040 + (number - 1) * 0x20


def _record(rx, tx, name=b"", rx_tone=b"\xff\xff", tx_tone=b"\xff\xff",
            flags=0x0A, b13=0, b14=0):
    record = bytearray(b"\xff" * 0x20)
    record[0:4] = rx
    record[4:8] = tx
    record[8:10] = rx_tone
    record[10:12] = tx_tone
    record[12] = flags
    record[13] = b13
    record[14] = b14
    record[15] = 0
    record[16:21] = bytes(5)
    if name:
        record[21:31] = name.ljust(10, b"\x00")
    return record


def _radio_memory():
    """Synthetic memory shaped by the CPS's own encoders (not a dump)."""
    memory = bytearray(b"\xff" * 0x10000)
    memory[0x0300:0x0340] = bytes(range(0x40))
    memory[0x0340:0x0360] = b"\xff" * 0x20  # no passwords
    channels = {
        # 146.52000 simplex, high power, 25 kHz
        1: _record(bytes.fromhex("00206514"), bytes.fromhex("00206514"),
                   b"CALL"),
        # 145.31000 -0.6 MHz, TX 88.5, middle power, 12.5 kHz
        2: _record(bytes.fromhex("00105314"), bytes.fromhex("00104714"),
                   b"RPT", tx_tone=bytes.fromhex("8508"), flags=0x01),
        # 446.00000, DCS 023N RX / 754I TX, low, 20 kHz, busy lock, skip
        3: _record(bytes.fromhex("00006044"), bytes.fromhex("00006044"),
                   b"DCS", rx_tone=bytes.fromhex("2380"),
                   tx_tone=bytes.fromhex("54c7"), flags=0x44, b14=0x40),
        # 121.50000 airband, TX prohibited
        4: _record(bytes.fromhex("00001512"), bytes.fromhex("00001512"),
                   b"AIR", b13=0x80),
    }
    for number, record in channels.items():
        memory[_address(number):_address(number) + 0x20] = record
    return memory


class FakeCdcRadio(object):
    """Byte-stream stand-in for the radio's USB CDC port."""

    def __init__(self, memory=None, nak_at=None, silent=False):
        self.memory = memory if memory is not None else _radio_memory()
        self.pending = b""
        self.frames = []
        self.writes = []
        self.nak_at = nak_at
        self.silent = silent
        self.ended = False
        self.timeout = 0.05

    def write(self, data):
        data = bytes(data)
        self.frames.append(data)
        if self.silent:
            return
        if data == bytes([0x00, 0xFF, 0xFF, 0x00, 0x00, 0x00]):
            self.ended = True
            return
        command, address = data[0], data[3] | (data[4] << 8)
        assert data[1:3] == b"\xff\x00" and data[5] == 0x20
        if command == 0x52:
            assert len(data) == 6
            self.pending += (bytes([0x57]) + data[1:6]
                             + bytes(self.memory[address:address + 0x20]))
        elif command == 0x57:
            assert len(data) == 0x26
            self.writes.append(address)
            if address == self.nak_at:
                self.pending += b"\x15"
                return
            self.memory[address:address + 0x20] = data[6:]
            self.pending += b"\x06"

    def read(self, size=1):
        chunk, self.pending = self.pending[:size], self.pending[size:]
        return chunk

    def reset_input_buffer(self):
        self.pending = b""


class CQ7373Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio("Hiroyasu_CQ-7373")
        cls.module = sys.modules[cls.radio_class.__module__]
        cls.module.READ_TIMEOUT = 0.05
        cls.module.ACK_TIMEOUT = 0.05

    def _read(self, fake=None):
        fake = fake or FakeCdcRadio()
        radio = self.radio_class(fake)
        radio.status_fn = None
        radio.sync_in()
        return radio, fake

    def test_registration_and_prompts(self):
        from chirp import chirp_common

        cls = self.radio_class
        self.assertEqual((cls.VENDOR, cls.MODEL), ("Hiroyasu", "CQ-7373"))
        self.assertTrue(issubclass(cls, chirp_common.ExperimentalRadio))
        self.assertIsNone(getattr(cls, "NEWCHIRP_TRANSPORT", None))
        self.assertFalse(cls.WANTS_DTR)
        self.assertFalse(cls.WANTS_RTS)
        self.assertIn("not been tried on a radio",
                      cls.get_prompts().experimental)

    def test_block_plan_matches_cps(self):
        addresses = self.module.block_addresses()
        self.assertEqual(addresses[0], 0x0300)
        self.assertEqual(addresses[-1], 0xBFE0)
        self.assertNotIn(0x1F00, addresses)
        self.assertNotIn(0x2FE0, addresses)
        self.assertIn(0x1EE0, addresses)
        self.assertIn(0x3000, addresses)
        self.assertEqual(len(addresses), 224 + 1152)
        self.assertEqual(self.module.read_frame(0x3040).hex(),
                         "52ff00403020")

    def test_read_sequence_and_channels(self):
        radio, fake = self._read()
        self.assertEqual(fake.frames[0], bytes.fromhex("52ff00400320"))
        self.assertEqual(fake.frames[1], bytes.fromhex("52ff00000320"))
        self.assertFalse(fake.ended)  # the CPS sends no end frame after reads

        mem = radio.get_memory(1)
        self.assertEqual((mem.freq, mem.duplex, mem.name),
                         (146520000, "", "CALL"))
        self.assertEqual((mem.mode, str(mem.power)), ("FM", "High"))

        mem = radio.get_memory(2)
        self.assertEqual((mem.freq, mem.duplex, mem.offset),
                         (145310000, "-", 600000))
        self.assertEqual((mem.tmode, mem.rtone), ("Tone", 88.5))
        self.assertEqual((mem.mode, str(mem.power)), ("NFM", "Middle"))

        mem = radio.get_memory(3)
        self.assertEqual(mem.tmode, "Cross")
        self.assertEqual(mem.cross_mode, "DTCS->DTCS")
        self.assertEqual((mem.dtcs, mem.rx_dtcs, mem.dtcs_polarity),
                         (754, 23, "RN"))
        self.assertEqual((mem.mode, str(mem.power), mem.skip),
                         ("FM", "Low", "S"))
        extra = {s.get_name(): str(s.value) for s in mem.extra}
        self.assertEqual(extra["spacing"], "20 kHz")
        self.assertEqual(extra["busy_lock"], "True")

        mem = radio.get_memory(4)
        self.assertEqual((mem.freq, mem.duplex), (121500000, "off"))
        self.assertTrue(radio.get_memory(5).empty)

    def test_locked_radio_is_refused(self):
        from chirp import errors

        memory = _radio_memory()
        memory[0x0359] = 0xA5
        with self.assertRaises(errors.RadioError):
            self._read(FakeCdcRadio(memory))

    def test_bad_header_and_silence(self):
        from chirp import errors

        with self.assertRaises(errors.RadioError):
            self._read(FakeCdcRadio(silent=True))

        class Wrong(FakeCdcRadio):
            def write(self, data):
                super().write(data)
                if self.pending:
                    self.pending = b"\x57\xff\x01" + self.pending[3:]

        with self.assertRaises(errors.RadioError):
            self._read(Wrong())

    def test_edit_and_write_round_trip(self):
        from chirp import chirp_common

        radio, fake = self._read()
        mem = chirp_common.Memory()
        mem.number = 10
        mem.freq = 433500000
        mem.duplex = "+"
        mem.offset = 5000000
        mem.tmode = "TSQL"
        mem.ctone = 123.0
        mem.rtone = 123.0
        mem.mode = "NFM"
        mem.power = radio.get_features().valid_power_levels[0]
        mem.name = "UHF TEST"
        self.assertEqual(radio.validate_memory(mem), [])
        radio.set_memory(mem)
        radio.set_memory(chirp_common.Memory(number=1, empty=True))

        record = bytes(radio.get_mmap().get_packed()[
            _address(10):_address(10) + 0x20])
        self.assertEqual(record[0:4].hex(), "00003543")
        self.assertEqual(record[4:8].hex(), "00008543")
        self.assertEqual(record[8:12].hex(), "30123012")
        self.assertEqual(record[12], 0x00)  # low, 12.5 kHz
        self.assertEqual(record[21:31], b"UHF TEST\x00\x00")

        writer = FakeCdcRadio(_radio_memory())
        target = self.radio_class(writer)
        target.status_fn = None
        target._mmap = radio._mmap
        target.sync_out()
        self.assertEqual(writer.frames[0], bytes.fromhex("52ff00400320"))
        self.assertEqual(writer.writes, self.module.block_addresses())
        self.assertTrue(writer.ended)
        self.assertEqual(writer.frames[-1].hex(), "00ffff000000")

        check, _fake = self._read(FakeCdcRadio(writer.memory))
        mem = check.get_memory(10)
        self.assertEqual((mem.freq, mem.duplex, mem.offset, mem.tmode,
                          mem.ctone, mem.mode, mem.name),
                         (433500000, "+", 5000000, "TSQL", 123.0, "NFM",
                          "UHF TEST"))
        self.assertTrue(check.get_memory(1).empty)
        self.assertEqual(check.get_memory(3).dtcs, 754)

    def test_write_stops_on_refusal(self):
        from chirp import errors

        radio, _fake = self._read()
        writer = FakeCdcRadio(_radio_memory(), nak_at=0x0400)
        target = self.radio_class(writer)
        target.status_fn = None
        target._mmap = radio._mmap
        with self.assertRaises(errors.RadioError):
            target.sync_out()
        self.assertEqual(writer.writes[-1], 0x0400)
        self.assertFalse(writer.ended)

    def test_blank_image_is_not_written(self):
        from chirp import errors, memmap

        writer = FakeCdcRadio()
        radio = self.radio_class(None)
        radio._mmap = memmap.MemoryMapBytes(b"\xff" * MEMSIZE)
        radio.pipe = writer
        with self.assertRaises(errors.RadioError):
            radio.sync_out()
        self.assertEqual(writer.frames, [])

    def test_tone_codecs(self):
        m = self.module
        self.assertEqual(m.encode_tone("Tone", 254.1, "N").hex(), "4125")
        self.assertEqual(m.decode_tone(bytes.fromhex("4125")),
                         ("Tone", 254.1, "N"))
        self.assertEqual(m.encode_tone("DTCS", 23, "R").hex(), "23c0")
        self.assertEqual(m.decode_tone(b"\xff\xff"), ("", None, "N"))
        self.assertEqual(m.encode_tone("", None, "N"), b"\xff\xff")
        self.assertEqual(m.encode_freq(615995000).hex(), "00955961")
        self.assertEqual(m.decode_freq(bytes.fromhex("00008010")),
                         108000000)


if __name__ == "__main__":
    unittest.main()
