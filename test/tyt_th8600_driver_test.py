"""Offline tests for the experimental TYT TH-8600 driver.

The fake radio follows the TYT CPS protocol (docs/TH8600_PROTOCOL.md).
These are replay tests only; they do not count as hardware validation.
"""

from pathlib import Path
import importlib.util
import sys
import unittest


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"

IDENT_HEADER = bytes.fromhex("FEFEEFEEE126980000")
ACK = bytes.fromhex("FEFEEFEEE600FD")


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_th8600", ROOT / "scripts/chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _ident(password=False):
    body = b"1" * 20 + (b"45" if password else b"43") + b"4E\x00\x00"
    reply = IDENT_HEADER + body + b"\xFD"
    assert len(reply) == 36
    return reply


def _cps_checksum(address, data):
    total = (address >> 8) + (address & 0xFF) + 0x20 + sum(data)
    return (256 - (total & 0xFF)) & 0xFF


def _base_image():
    image = bytearray(b"\xFF" * 0x2400)
    image[0:0x10BC] = b"\x00" * 0x10BC
    image[0x1180:0x11A0] = b"\x00" * 0x20       # nothing valid
    image[0x11A0:0x11C0] = b"\xFF" * 0x20       # all scan
    # Band table: VHF 136-174, no 220, UHF 400-480 (10 Hz units).
    rows = [(13_600_000, 17_400_000), None, (40_000_000, 48_000_000)]
    for index, row in enumerate(rows):
        offset = 0x1680 + 16 * index
        if row is None:
            continue
        low, high = row
        image[offset:offset + 16] = b"".join(
            value.to_bytes(4, "little") for value in (low, high, low, high))
    # Settings: squelch 5 + sub-screen frequency, beep, display frequency.
    image[0x1160:0x1180] = (b"TH-8600     " + bytes([0x25, 0x80, 0x00, 0x04,
                            0x10, 0x00, 0x00, 0x00, 0x16, 0x93, 0x0F,
                            0x00, 0x00, 0x00]) + b"000000")
    image[0x1940:0x1960] = b"TH-8600".ljust(16) + b"VHF_UHF".ljust(16)
    image[0x1960:0x2158] = b" " * (0x2158 - 0x1960)
    # Calibration and the area above 0x22A0 hold radio-specific data.
    image[0x16B0:0x1940] = bytes(range(256)) * 2 + bytes(0x1940 - 0x16B0 - 512)
    image[0x22A0:0x2400] = b"\x19" * 27 + b"\xFF" * (0x2400 - 0x22A0 - 27)
    return image


class FakeTH8600:
    def __init__(self, memory, password=False, wrong_address=False):
        self.memory = bytearray(memory)
        self.password = password
        self.wrong_address = wrong_address
        self.pending = bytearray()
        self.written = []
        self.read_addresses = []
        self.commands = []
        self.baudrate = 9600

    def reset_input_buffer(self):
        self.pending.clear()

    def write(self, data):
        data = bytes(data)
        assert data[:4] == bytes.fromhex("FEFEEEEF"), data
        assert data[-1:] == b"\xFD", data
        code = data[4]
        self.commands.append(code)
        if code == 0xE0:
            self.pending += _ident(self.password)
        elif code in (0xE2, 0xE3, 0xE5):
            self.pending += ACK
        elif code == 0xEB:
            text = data[5:-1].decode("ascii")
            address, length = int(text[:4], 16), int(text[4:], 16)
            assert length == 0x20
            self.read_addresses.append(address)
            block = bytes(self.memory[address:address + 0x20])
            sent = address + 0x20 if self.wrong_address else address
            raw = bytes([sent >> 8, sent & 0xFF, 0x20]) + block
            raw += bytes([_cps_checksum(address, block)])
            self.pending += (bytes.fromhex("FEFEEFEEE4")
                             + raw.hex().upper().encode() + b"\xFD")
        elif code == 0xE4:
            raw = bytes.fromhex(data[5:-1].decode("ascii"))
            address = (raw[0] << 8) | raw[1]
            assert raw[2] == 0x20
            block = raw[3:35]
            assert raw[35] == _cps_checksum(address, block), hex(address)
            self.written.append(address)
            self.memory[address:address + 0x20] = block
            self.pending += ACK
        else:
            raise AssertionError("unexpected command %02X" % code)
        return len(data)

    def read(self, size):
        chunk = bytes(self.pending[:size])
        del self.pending[:size]
        return chunk


class TH8600DriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.bridge = bridge
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio("TYT_TH-8600")

    def _radio(self, image=None):
        from chirp import memmap
        return self.radio_class(memmap.MemoryMapBytes(
            bytes(image if image is not None else _base_image())))

    def _clone(self, fake):
        radio = self.radio_class(fake)
        radio.status_fn = lambda status: None
        return radio

    def test_registered_as_experimental_with_cps_serial_lines(self):
        from chirp import chirp_common
        self.assertTrue(issubclass(self.radio_class,
                                   chirp_common.ExperimentalRadio))
        self.assertEqual(self.radio_class.BAUD_RATE, 9600)
        self.assertTrue(self.radio_class.WANTS_DTR)
        self.assertTrue(self.radio_class.WANTS_RTS)
        self.assertTrue(self.radio_class.get_prompts().experimental)

    def test_read_uses_only_cps_ranges(self):
        image = _base_image()
        fake = FakeTH8600(image)
        radio = self._clone(fake)
        radio.sync_in()
        expected = (list(range(0x0000, 0x16C0, 0x20))
                    + list(range(0x1940, 0x22A0, 0x20)))
        self.assertEqual(fake.read_addresses, expected)
        self.assertEqual(len(expected), 257)
        self.assertEqual(fake.commands[:2], [0xE0, 0xE2])
        self.assertEqual(fake.commands[-1], 0xE5)
        packed = radio.get_mmap().get_packed()
        self.assertEqual(packed[0x0000:0x16C0], bytes(image[0x0000:0x16C0]))
        self.assertEqual(packed[0x1940:0x22A0], bytes(image[0x1940:0x22A0]))

    def test_write_never_touches_band_table_calibration_or_top(self):
        image = _base_image()
        radio = self._radio(image)
        fake = FakeTH8600(b"\x00" * 0x2400)
        writer = self._clone(fake)
        writer._mmap = radio.get_mmap()
        writer.process_mmap()
        writer.sync_out()
        expected = (list(range(0x0000, 0x1680, 0x20))
                    + list(range(0x1940, 0x22A0, 0x20)))
        self.assertEqual(fake.written, expected)
        self.assertEqual(len(expected), 255)
        for address in fake.written:
            self.assertFalse(0x1680 <= address < 0x1940, hex(address))
            self.assertLess(address, 0x22A0)
        self.assertEqual(fake.commands[:2], [0xE0, 0xE3])
        self.assertEqual(fake.commands[-1], 0xE5)

    def test_write_checksum_matches_cps_formula(self):
        module = sys.modules[self.radio_class.__module__]
        data = bytes(range(32))
        frame = module._write_frame(0x1160, data)
        raw = bytes.fromhex(frame[5:-1].decode())
        self.assertEqual(raw[:3], b"\x11\x60\x20")
        self.assertEqual(raw[-1], _cps_checksum(0x1160, data))
        # The CHIRP beta summed the data only; that is a different byte.
        self.assertNotEqual(raw[-1], (256 - sum(data)) & 0xFF)

    def test_programming_password_stops_before_any_write(self):
        from chirp import errors
        radio = self._radio()
        fake = FakeTH8600(b"\x00" * 0x2400, password=True)
        writer = self._clone(fake)
        writer._mmap = radio.get_mmap()
        writer.process_mmap()
        with self.assertRaisesRegex(errors.RadioError, "password"):
            writer.sync_out()
        self.assertEqual(fake.commands, [0xE0])
        self.assertEqual(fake.written, [])

    def test_wrong_block_address_is_a_hard_error(self):
        from chirp import errors
        fake = FakeTH8600(_base_image(), wrong_address=True)
        with self.assertRaisesRegex(errors.RadioError, "Asked for block"):
            self._clone(fake).sync_in()

    def test_image_without_band_table_is_not_written(self):
        from chirp import errors
        image = _base_image()
        image[0x1680:0x16B0] = b"\xFF" * 0x30
        radio = self._radio(image)
        fake = FakeTH8600(b"\x00" * 0x2400)
        writer = self._clone(fake)
        writer._mmap = radio.get_mmap()
        writer.process_mmap()
        with self.assertRaisesRegex(errors.RadioError, "band table"):
            writer.sync_out()
        self.assertEqual(fake.commands, [])

    def test_bands_come_from_the_radio_table(self):
        radio = self._radio()
        self.assertEqual(radio.get_features().valid_bands,
                         [(136_000_000, 174_000_001),
                          (400_000_000, 480_000_001)])
        image = _base_image()
        image[0x1690:0x16A0] = b"".join(
            value.to_bytes(4, "little")
            for value in (22_000_000, 26_000_000, 22_000_000, 26_000_000))
        self.assertIn((220_000_000, 260_000_001),
                      self._radio(image).get_features().valid_bands)

    def test_channel_round_trip_with_long_name_and_split(self):
        from chirp import chirp_common
        radio = self._radio()
        mem = chirp_common.Memory()
        mem.number = 7
        mem.freq = 146_940_000
        mem.duplex = "-"
        mem.offset = 600_000
        mem.tmode = "Tone"
        mem.rtone = 100.0
        mem.mode = "NFM"
        mem.power = radio.get_features().valid_power_levels[2]
        mem.tuning_step = 5.0
        mem.name = "W1ABC Repeater 1"
        mem.skip = "S"
        radio.set_memory(mem)
        back = radio.get_memory(7)
        self.assertFalse(back.empty)
        self.assertEqual(back.freq, 146_940_000)
        self.assertEqual((back.duplex, back.offset), ("-", 600_000))
        self.assertEqual((back.tmode, back.rtone), ("Tone", 100.0))
        self.assertEqual(back.mode, "NFM")
        self.assertEqual(str(back.power), "Low")
        self.assertEqual(back.tuning_step, 5.0)
        self.assertEqual(back.name, "W1ABC Repeater 1")
        self.assertEqual(back.skip, "S")
        packed = radio.get_mmap().get_packed()
        self.assertEqual(packed[7 * 21 + 15:7 * 21 + 21], b"W1ABC ")
        self.assertEqual(packed[0x1960 + 70:0x1960 + 80], b"Repeater 1")
        # A named channel shows its name (CPS display bit).
        self.assertTrue(packed[7 * 21 + 13] & 0x04)

    def test_reversed_rx_dcs_uses_tx_word_bit_14_not_the_scrambler(self):
        from chirp import chirp_common
        radio = self._radio()
        mem = chirp_common.Memory()
        mem.number = 3
        mem.freq = 446_000_000
        mem.tmode = "Cross"
        mem.cross_mode = "DTCS->DTCS"
        mem.dtcs = 23
        mem.rx_dtcs = 754
        mem.dtcs_polarity = "NR"
        radio.set_memory(mem)
        packed = radio.get_mmap().get_packed()
        rx_word = int.from_bytes(packed[3 * 21 + 8:3 * 21 + 10], "little")
        tx_word = int.from_bytes(packed[3 * 21 + 10:3 * 21 + 12], "little")
        self.assertEqual(rx_word, 0o754)          # scrambler stays off
        self.assertEqual(tx_word, 0o23 | 0x4000)  # RX inverted, TX normal
        back = radio.get_memory(3)
        self.assertEqual((back.tmode, back.cross_mode), ("Cross",
                                                         "DTCS->DTCS"))
        self.assertEqual((back.dtcs, back.rx_dtcs, back.dtcs_polarity),
                         (23, 754, "NR"))

    def test_edit_keeps_unmodelled_bits_and_mid_bandwidth(self):
        image = _base_image()
        record = bytearray(21)
        record[0:4] = (14_652_000).to_bytes(4, "little")
        record[4:8] = (14_652_000).to_bytes(4, "little")
        record[8:10] = (0x3000 | 0x0FFF).to_bytes(2, "little")  # scrambler 3
        record[10:12] = (0x1000 | 0x0FFF).to_bytes(2, "little")  # RX GPS
        record[12] = 0x10                        # Mid bandwidth, High
        record[13] = 0x01                        # TX GPS
        record[14] = 0x01                        # 5 kHz step
        record[15:21] = b"      "
        image[5 * 21:6 * 21] = record
        image[0x1180] |= 1 << 5
        radio = self._radio(image)
        mem = radio.get_memory(5)
        self.assertEqual(mem.mode, "FM")
        extras = {e.get_name(): str(e.value) for e in mem.extra}
        self.assertEqual(extras["mid_bandwidth"], "True")
        self.assertEqual(extras["scrambler"], "03")
        mem.freq = 146_550_000
        radio.set_memory(mem)
        packed = radio.get_mmap().get_packed()
        out = packed[5 * 21:6 * 21]
        self.assertEqual(int.from_bytes(out[0:4], "little"), 14_655_000)
        self.assertEqual(out[8:10], (0x3FFF).to_bytes(2, "little"))
        self.assertEqual(out[10:12], (0x1FFF).to_bytes(2, "little"))
        self.assertEqual(out[12], 0x10)
        self.assertEqual(out[13] & 0x01, 0x01)

    def test_new_channel_uses_cps_defaults_and_delete_sets_scan(self):
        from chirp import chirp_common
        image = _base_image()
        image[9 * 21:10 * 21] = b"\xAA" * 21       # stale data
        radio = self._radio(image)
        mem = chirp_common.Memory()
        mem.number = 9
        mem.freq = 462_562_500
        mem.tuning_step = 6.25
        radio.set_memory(mem)
        packed = radio.get_mmap().get_packed()
        out = packed[9 * 21:10 * 21]
        self.assertEqual(out[8:12], bytes.fromhex("FF0FFF0F"))
        self.assertEqual(out[12], 0x00)
        self.assertEqual(int.from_bytes(out[0:4], "little"), 46_256_250)
        self.assertEqual(radio.get_memory(9).tuning_step, 6.25)
        empty = chirp_common.Memory()
        empty.number = 9
        empty.empty = True
        radio.set_memory(empty)
        packed = radio.get_mmap().get_packed()
        self.assertFalse(packed[0x1180 + 1] & (1 << 1))
        self.assertTrue(packed[0x11A0 + 1] & (1 << 1))
        self.assertTrue(radio.get_memory(9).empty)

    def test_settings_round_trip(self):
        radio = self._radio()
        settings = radio.get_settings()
        basic = {e.get_name(): e for e in settings[0]}
        self.assertEqual(str(basic["squelch"].value), "5")
        self.assertEqual(str(basic["sub_screen"].value), "Frequency")
        basic["tot"].value = "5 min"
        settings[1]["intro_line1"].value = "My Mobile"
        radio.set_settings(settings)
        again = radio.get_settings()
        self.assertEqual(
            str({e.get_name(): e for e in again[0]}["tot"].value), "5 min")
        packed = radio.get_mmap().get_packed()
        self.assertEqual(packed[0x1940:0x1950], b"My Mobile".ljust(16))
        self.assertEqual(packed[0x1160:0x116C], b"MY MOBILE   ")


if __name__ == "__main__":
    unittest.main()
