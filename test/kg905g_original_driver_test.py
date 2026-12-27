"""Offline tests for the original Wouxun KG-905G driver (not the Plus)."""

import importlib.util
from pathlib import Path
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_kg905g_original",
        ROOT / "scripts/chirp_bridge.py",
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


bridge = _load_bridge()
directory = bridge.load_chirp(str(SOURCE), str(VENDOR), str(ROOT / "drivers"))

from chirp import chirp_common  # noqa: E402
from chirp import errors  # noqa: E402
from chirp import memmap  # noqa: E402

kg = sys.modules["newchirp.drivers.newchirp_kg905g_original"]
kg.time.sleep = lambda *_args, **_kwargs: None

# proof byte 1, proof byte 2, starting key
VECTOR = (0x04, 0x54, 0x5E)
LIMITS = bytes.fromhex("4000479040004790")  # 400-480 MHz both ways

# (channel, record, name) as Wouxun's default codeplug stores them.
FACTORY = (
    (1, "50622546506225460000000001080101", "10161b1c0001"),
    (17, "50627546506275460000000000080001", "10161b1c0008"),
    (33, "00502546005025460000000001080101", "10161b1c0105"),
    (49, "00502546005075460000000001080100", "1b191d240105"),
)


def _image():
    image = bytearray(b"\xff" * kg.MEM_SIZE)
    image[kg.VALID_BASE:kg.SCAN_BASE + kg.FLAG_BYTES] = bytes(64)
    for number, record, name in FACTORY:
        at = kg.CHANNEL_BASE + (number - 1) * 16
        image[at:at + 16] = bytes.fromhex(record)
        at = kg.NAME_BASE + (number - 1) * 6
        image[at:at + 6] = bytes.fromhex(name)
        kg._set_bit(image, kg.VALID_BASE, number - 1, True)
        kg._set_bit(image, kg.SCAN_BASE, number - 1, number != 49)
    image[0:16] = bytes.fromhex("000000400000004000000000010801ff")
    image[kg.MARKER_BASE:kg.LIMITS_BASE] = kg.MARKER
    image[kg.LIMITS_BASE:] = LIMITS
    return bytes(image)


def _radio(image=None, pipe=None):
    radio = kg.KG905GRadio(pipe)
    if image is not None:
        radio._mmap = memmap.MemoryMapBytes(bytes(image))
    return radio


def _memory(number, **fields):
    mem = chirp_common.Memory()
    mem.number = number
    mem.freq = 462562500
    mem.mode = "FM"
    mem.power = kg.POWER_HIGH
    for name, value in fields.items():
        setattr(mem, name, value)
    return mem


class FakeRadio:
    """Plays the radio's side of the CPS V3.0.4 session."""

    def __init__(self, image, limits=LIMITS, model=0x1E):
        self.memory = bytearray(image[:0x2000])
        self.limits = limits
        self.model = model
        self.out = bytearray()
        self.hellos = []
        self.reads = []
        self.writes = []
        self.ended = 0
        self.ignore_hellos = 0
        self.bad_proof = False
        self.refuse_at = None
        self.slip_at = None
        self.state = "idle"
        self.baudrate = self.timeout = 0
        self.dtr = self.rts = False

    def reset_input_buffer(self):
        self.out.clear()

    def read(self, size=1):
        data = bytes(self.out[:size])
        del self.out[:size]
        return data

    def write(self, data):
        data = bytes(data)
        if data in (kg.HELLO_READ, kg.HELLO_WRITE):
            self.hellos.append(data)
            if len(self.hellos) > self.ignore_hellos:
                self.state = "hello"
                self.writing = data == kg.HELLO_WRITE
                self.out += b"\x06"
        elif data == b"T":
            self.ended += 1
            self.state = "idle"
        elif self.state == "hello":
            assert len(data) == 16 and data[0] == 0xA5
            self.key = data[1] ^ data[3]
            first, self.second = kg.challenge_reply(data)
            if self.bad_proof:
                first ^= 1
            self.out += (
                b"\x50" + self.limits + bytes((first, 0, self.model))
            )
            self.state = "proof"
        elif self.state == "proof":
            assert data == b"\x06"
            self.out.append(self.second)
            self.state = "proved"
        elif self.state == "proved":
            assert data == b"\x06"
            self.out += b"\x06"
            self.state = "open"
        else:
            assert self.state == "open" and data[0] == 0x57
            plain = self._decrypt(data[1:])
            address = plain[1] << 8 | plain[2]
            assert plain[0] == 0 and plain[3] == 16
            if self.writing:
                assert len(data) == 21
                if address == self.refuse_at:
                    self.out += b"\x15"
                    return len(data)
                self.writes.append(address)
                self.memory[address:address + 16] = plain[4:]
                self.out += b"\x06"
            else:
                assert len(data) == 5
                self.reads.append(address)
                if address == self.slip_at:
                    self.key ^= 0x40
                self.out += b"W" + self._encrypt(
                    plain[:4] + self.memory[address:address + 16]
                )
        return len(data)

    def _decrypt(self, data):
        out = bytearray()
        for byte in data:
            out.append(byte ^ self.key)
            self.key = (self.key + byte) & 0xFF
        return bytes(out)

    def _encrypt(self, data):
        out = bytearray()
        for byte in data:
            out.append(byte ^ self.key)
            self.key = (self.key + out[-1]) & 0xFF
        return bytes(out)


class CodecTest(unittest.TestCase):
    def test_challenge_vector_from_cps_code(self):
        # Produced by running the CPS's own instructions (0x4D1CC9).
        challenge = bytes([0xA5] + [(i * 37 + 11) & 0xFF for i in range(15)])
        self.assertEqual(kg.challenge_reply(challenge), VECTOR[:2])
        self.assertEqual(kg.RollingKey(challenge).key, VECTOR[2])

    def test_rolling_key_round_trip_and_chaining(self):
        challenge = bytes(range(16))
        one, two = kg.RollingKey(challenge), kg.RollingKey(challenge)
        first = one.encrypt(b"\0\0\0\x10")
        second = one.encrypt(b"\0\0\0\x10")
        self.assertNotEqual(first, second)
        self.assertEqual(two.decrypt(first), b"\0\0\0\x10")
        self.assertEqual(two.decrypt(second), b"\0\0\0\x10")

    def test_limits(self):
        self.assertEqual(
            kg.decode_limits(LIMITS),
            ((400_000_000, 480_000_000), (400_000_000, 480_000_000)),
        )
        for bad in ("ff" * 8, "00" * 8, "4790400047904000"):
            with self.assertRaises(ValueError):
                kg.decode_limits(bytes.fromhex(bad))

    def test_tone_tables(self):
        self.assertEqual((len(kg.CTCSS), len(kg.DCS)), (50, 105))
        cases = {
            b"\x00\x00": ("", None, None),
            b"\x01\x01": ("Tone", 67.0, None),
            b"\x01\x32": ("Tone", 254.1, None),
            b"\x02\x01": ("DTCS", 23, "N"),
            b"\x02\x69": ("DTCS", 754, "N"),
            b"\x03\x01": ("DTCS", 23, "R"),
            b"\x03\x69": ("DTCS", 754, "R"),
        }
        for raw, spec in cases.items():
            self.assertEqual(kg._decode_tone(raw), spec)
            self.assertEqual(kg._encode_tone(spec), raw)
        # Hand-typed values: 100.5 Hz, D024N, D024I.
        self.assertEqual(kg._decode_tone(b"\x13\xed"), ("Tone", 100.5, None))
        self.assertEqual(kg._encode_tone(("Tone", 100.5, None)), b"\x13\xed")
        self.assertEqual(kg._decode_tone(b"\x80\x24"), ("DTCS", 24, "N"))
        self.assertEqual(kg._decode_tone(b"\xc0\x24"), ("DTCS", 24, "R"))


class MemoryTest(unittest.TestCase):
    def test_factory_channels(self):
        radio = _radio(_image())
        mem = radio.get_memory(1)
        self.assertEqual(
            (mem.freq, mem.duplex, mem.mode, str(mem.power), mem.skip,
             mem.name, mem.tmode),
            (462562500, "", "FM", "High", "", "GMRS01", ""),
        )
        mem = radio.get_memory(17)
        self.assertEqual(
            (mem.freq, mem.mode, str(mem.power), mem.name),
            (467562500, "NFM", "Low", "GMRS08"),
        )
        mem = radio.get_memory(49)
        self.assertEqual(
            (mem.freq, mem.duplex, mem.offset, mem.skip, mem.name),
            (462550000, "+", 5000000, "S", "RPT-15"),
        )
        self.assertTrue(radio.get_memory(2).empty)

    def test_unchanged_channels_round_trip_exactly(self):
        radio = _radio(_image())
        for number, _record, _name in FACTORY:
            radio.set_memory(radio.get_memory(number))
        self.assertEqual(radio._mmap.get_packed(), _image())

    def test_new_channel_matches_cps_bytes(self):
        radio = _radio(_image())
        radio.set_memory(_memory(2, freq=462587500, name="GMRS02"))
        self.assertEqual(
            radio._record(radio._mmap.get_packed(), 1).hex(),
            "50872546508725460000000001080101",
        )
        self.assertEqual(
            radio._mmap.get_packed()[kg.NAME_BASE + 6:kg.NAME_BASE + 12].hex(),
            "10161b1c0002",
        )

    def test_all_slots_and_bounds(self):
        radio = _radio(_image())
        for number in range(1, 257):
            radio.set_memory(_memory(number, name="C%i" % number))
        for number in range(1, 257):
            self.assertEqual(radio.get_memory(number).name, "C%i" % number)
        raw = radio._mmap.get_packed()
        self.assertEqual(raw[:0x100], _image()[:0x100])
        self.assertEqual(raw[0x1740:], _image()[0x1740:])
        for number in (0, 257):
            with self.assertRaises(errors.InvalidValueError):
                radio.get_memory(number)

    def test_delete(self):
        radio = _radio(_image())
        mem = chirp_common.Memory()
        mem.number, mem.empty = 1, True
        radio.set_memory(mem)
        raw = radio._mmap.get_packed()
        self.assertTrue(radio.get_memory(1).empty)
        self.assertEqual(raw[0x100:0x110], b"\xff" * 16)
        self.assertEqual((raw[kg.VALID_BASE], raw[kg.SCAN_BASE]), (0, 0))

    def test_unknown_bits_survive_an_edit(self):
        image = bytearray(_image())
        image[0x10C] = 0x81  # QT+DT mute, High
        image[0x10D] = 0x29  # call ID 5, busy lock on
        radio = _radio(image)
        mem = radio.get_memory(1)
        mem.power = kg.POWER_LOW
        mem.mode = "NFM"
        radio.set_memory(mem)
        record = radio._record(radio._mmap.get_packed(), 0)
        self.assertEqual(record[12:15], b"\x80\x29\x00")

    def test_hand_typed_dcs_is_kept(self):
        image = bytearray(_image())
        image[0x108:0x10C] = b"\x80\x24\x02\x01"
        radio = _radio(image)
        mem = radio.get_memory(1)
        self.assertEqual((mem.rx_dtcs, mem.dtcs), (24, 23))
        mem.name = "NEW"
        radio.set_memory(mem)
        self.assertEqual(
            radio._mmap.get_packed()[0x108:0x10C], b"\x80\x24\x02\x01"
        )

    def test_tones_each_side(self):
        radio = _radio(_image())
        radio.set_memory(_memory(2, tmode="Tone", rtone=100.0))
        record = radio._record(radio._mmap.get_packed(), 1)
        self.assertEqual(record[8:12], b"\x00\x00\x01\x0d")
        radio.set_memory(_memory(
            2, tmode="Cross", cross_mode="DTCS->Tone", dtcs=23, ctone=67.0,
            dtcs_polarity="RN",
        ))
        record = radio._record(radio._mmap.get_packed(), 1)
        self.assertEqual(record[8:12], b"\x01\x01\x03\x01")
        mem = radio.get_memory(2)
        self.assertEqual(
            (mem.cross_mode, mem.dtcs, mem.ctone, mem.dtcs_polarity),
            ("DTCS->Tone", 23, 67.0, "RN"),
        )

    def test_transmit_policy(self):
        radio = _radio(_image())
        for fields in (
            {"freq": 446000000},
            {"freq": 462562500, "duplex": "+", "offset": 600000},
            {"freq": 462562500, "duplex": "split", "offset": 446000000},
            {"freq": 399995000, "duplex": "off"},
            {"freq": 480000000, "duplex": "off"},
        ):
            with self.assertRaises(errors.InvalidValueError, msg=fields):
                radio.set_memory(_memory(2, **fields))
        self.assertEqual(radio._mmap.get_packed(), _image())
        radio.set_memory(_memory(2, freq=446000000, duplex="off"))
        self.assertEqual(
            radio._record(radio._mmap.get_packed(), 1)[:8].hex(),
            "0000604400000000",
        )
        self.assertEqual(radio.get_memory(2).duplex, "off")

    def test_low_power_channels_are_forced_low_and_narrow(self):
        radio = _radio(_image())
        radio.set_memory(_memory(2, freq=467712500))
        mem = radio.get_memory(2)
        self.assertEqual((mem.mode, str(mem.power)), ("NFM", "Low"))

    def test_names(self):
        radio = _radio(_image())
        radio.set_memory(_memory(2, name="base 1"))
        self.assertEqual(radio.get_memory(2).name, "BASE 1")
        for bad in ("TOOLONG", "A/B"):
            with self.assertRaises(errors.InvalidValueError):
                radio.set_memory(_memory(2, name=bad))
        radio.set_memory(_memory(2, name=""))
        self.assertEqual(radio.get_memory(2).name, "")

    def test_image_identity(self):
        self.assertTrue(kg.KG905GRadio.match_model(_image(), "a.img"))
        self.assertFalse(kg.KG905GRadio.match_model(b"\xff" * 0x1800, "a"))
        self.assertFalse(kg.KG905GRadio.match_model(_image()[:-1], "a"))
        plus = sys.modules["newchirp.drivers.newchirp_kg905g"]
        self.assertFalse(
            plus.KG905GPlusRadio.match_model(_image(), "a.img")
        )
        self.assertIs(
            directory.DRV_TO_RADIO["Wouxun_KG-905G"], kg.KG905GRadio
        )


class SessionTest(unittest.TestCase):
    def test_read(self):
        pipe = FakeRadio(_image())
        pipe.ignore_hellos = 2
        radio = _radio(pipe=pipe)
        radio.sync_in()
        self.assertEqual(radio._mmap.get_packed(), _image())
        self.assertEqual(pipe.reads, list(range(0, 0x17F0, 16)))
        self.assertEqual(
            (pipe.baudrate, pipe.dtr, pipe.rts, pipe.ended, pipe.writes),
            (9600, True, True, 1, []),
        )
        self.assertEqual(pipe.hellos, [kg.HELLO_READ] * 3)

    def test_write_sends_only_changed_channel_blocks(self):
        pipe = FakeRadio(_image())
        radio = _radio(_image(), pipe)
        radio.set_memory(_memory(2, freq=462587500, name="GMRS02"))
        radio.sync_out()
        self.assertEqual(pipe.hellos, [kg.HELLO_READ, kg.HELLO_WRITE])
        self.assertEqual(pipe.writes, [0x0110, 0x1100, 0x1700, 0x1720])
        self.assertEqual(pipe.ended, 2)
        self.assertEqual(
            bytes(pipe.memory[:0x17F0]), radio._mmap.get_packed()[:0x17F0]
        )

    def test_settings_changed_on_the_radio_are_left_alone(self):
        memory = bytearray(_image())
        memory[0x26] = 9
        pipe = FakeRadio(memory)
        radio = _radio(_image(), pipe)
        radio.sync_out()
        self.assertEqual((pipe.writes, pipe.hellos), ([], [kg.HELLO_READ]))

    def test_nothing_is_written_when_something_is_wrong(self):
        cases = {
            "silent": {"ignore_hellos": 99},
            "proof": {"bad_proof": True},
            "slip": {"slip_at": 0x0400},
            "model": {"model": 0x1D},
            "limits": {"limits": b"\xff" * 8},
            "narrow": {"limits": bytes.fromhex("4640465046404650")},
        }
        for name, change in cases.items():
            with self.subTest(name):
                pipe = FakeRadio(_image())
                for key, value in change.items():
                    setattr(pipe, key, value)
                radio = _radio(_image(), pipe)
                radio.set_memory(_memory(2, freq=462587500))
                clock = iter(range(0, 10000))
                original = kg.time.monotonic
                kg.time.monotonic = lambda: next(clock)
                try:
                    with self.assertRaises(errors.RadioError):
                        radio.sync_out()
                finally:
                    kg.time.monotonic = original
                self.assertEqual(pipe.writes, [])
                self.assertNotIn(kg.HELLO_WRITE, pipe.hellos)

    def test_a_refused_block_is_not_resent(self):
        pipe = FakeRadio(_image())
        pipe.refuse_at = 0x1100
        radio = _radio(_image(), pipe)
        radio.set_memory(_memory(2, name="X"))
        with self.assertRaisesRegex(errors.RadioError, "1100"):
            radio.sync_out()
        self.assertEqual(pipe.writes, [0x0110])
        self.assertEqual(pipe.ended, 2)

    def test_foreign_image_never_opens_the_port(self):
        pipe = FakeRadio(_image())
        radio = _radio(b"\xff" * kg.MEM_SIZE, pipe)
        with self.assertRaises(errors.InvalidDataError):
            radio.sync_out()
        self.assertEqual(pipe.hellos, [])


if __name__ == "__main__":
    unittest.main()
