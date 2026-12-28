"""Offline tests for the CPS-derived Icom IC-V3500 driver."""

import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_icv3500", ROOT / "scripts/chirp_bridge.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


bridge = _load_bridge()
directory = bridge.load_chirp(str(SOURCE), str(VENDOR), str(ROOT / "drivers"))

from chirp import chirp_common, errors, memmap  # noqa: E402
from chirp.drivers import ic2300  # noqa: E402

v35 = sys.modules["newchirp.drivers.newchirp_icom_icv3500"]

# Settings block of the CS-V3500 factory default image, USA version.
FACTORY_SETTINGS = bytes.fromhex(
    "01000100000000000000000100000100"
    "00030001040002000001010101010101"
    "01010101000000090a140d0014090900"
).ljust(0x40, b"\xFF")
# Channel 0 of the CS-V3500 factory defaults, by sales region.
USA = bytes.fromhex("12727800202020202020080800000000")
EUROPE = bytes.fromhex("a05a600020202020202008080060c000")
IC2300_IMAGE = SOURCE / "tests/images/Icom_IC-2300H.img"


def factory_image(channel=USA):
    image = bytearray(b"\xFF" * v35.MEM_SIZE)
    image[0:16] = channel
    image[v35.CALL * 16:v35.CALL * 16 + 16] = channel
    image[0x1340:0x1410] = b"\x0A" + b"\x3A" * 207
    for bank in range(10):
        image[0x1480 + bank * 8:0x1488 + bank * 8] = b"      \x9E\xF0"
    image[0x14D0:0x14E0] = b" " * 16
    image[0x14E0:0x1660] = bytes(0x180)
    for base in (0x1660, 0x1740, 0x17C0, 0x1840):
        image[base:base + 0x40] = FACTORY_SETTINGS
    image[0x1880:0x1890] = b"\x01" + b"\xFF" * 7 + b"32510001"
    return image


def radio_for(image, pipe=None):
    radio = v35.ICV3500Radio(pipe)
    radio._mmap = memmap.MemoryMapBytes(bytes(image))
    radio.process_mmap()
    return radio


def packed(radio):
    return radio._mmap.get_packed()


def channel(number, freq, **values):
    mem = chirp_common.Memory()
    mem.number = number
    mem.freq = freq
    mem.mode = "FM"
    mem.tuning_step = 5.0
    mem.power = v35.POWER_LEVELS[0]
    for name, value in values.items():
        setattr(mem, name, value)
    return mem


def frame(source, target, command, payload=b""):
    return (b"\xFE\xFE" + bytes([source, target, command]) + payload +
            b"\xFD")


class FakeRadio:
    """An IC-V3500 on a CI-V style cable, optionally echoing."""

    def __init__(self, image, echo=False, result=b"\x00",
                 identity=b"\x32\x51\x00\x01"):
        self.image = bytearray(image)
        self.received = {}
        self.echo = echo
        self.result = result
        self.identity = identity
        self.timeout = 0.01
        self.baudrate = 0
        self.commands = []
        self.end = None
        self.rx = bytearray()

    def flush(self):
        pass

    def read(self, count):
        out = bytes(self.rx[:count])
        del self.rx[:count]
        return out

    def write(self, data):
        if self.echo:
            self.rx += data
        assert data[:4] == b"\xFE\xFE\xEE\xEF" and data[-1:] == b"\xFD"
        command, payload = data[4], data[5:-1]
        self.commands.append(command)
        if command == 0xE0:
            info = self.identity + b"\x00\x01" + b" " * 43
            self.rx += frame(0xEF, 0xEE, 0xE1, info)
        elif command == 0xE2:
            assert payload == b"\x32\x51\x00\x01"
            for at in range(0, len(self.image), 16):
                raw = struct.pack(">HB", at, 16) + self.image[at:at + 16]
                raw += bytes([-sum(raw) & 0xFF])
                self.rx += frame(0xEF, 0xEE, 0xE4, raw.hex().upper().encode())
            self.rx += frame(0xEF, 0xEE, 0xE5, b"Icom Inc.")
        elif command == 0xE4:
            raw = bytes.fromhex(payload.decode())
            assert sum(raw) & 0xFF == 0
            at, size = struct.unpack(">HB", raw[:3])
            self.received[at] = raw[3:3 + size]
        elif command == 0xE5:
            self.end = payload
            if self.result is not None:
                self.rx += frame(0xEF, 0xEE, 0xE6, self.result)
        return len(data)


class ICV3500Test(unittest.TestCase):
    def test_registered_with_features(self):
        cls = directory.get_radio("Icom_IC-V3500")
        self.assertIs(cls, v35.ICV3500Radio)
        self.assertTrue(cls.get_prompts().experimental)
        rf = radio_for(factory_image()).get_features()
        self.assertEqual(rf.memory_bounds, (0, 199))
        self.assertEqual(rf.valid_special_chans[-1], "Call")

    def test_factory_channels_use_5_and_6_25_khz_units(self):
        usa = radio_for(factory_image()).get_memory(0)
        self.assertEqual((usa.freq, usa.offset, usa.tuning_step),
                         (146010000, 600000, 5.0))
        europe = radio_for(factory_image(EUROPE)).get_memory(0)
        # 0x5AA0 x 6.25 kHz; the 25 kHz tuning step plays no part.
        self.assertEqual((europe.freq, europe.offset, europe.tuning_step),
                         (145000000, 600000, 25.0))

    def test_unchanged_channels_keep_every_byte(self):
        for record in (USA, EUROPE,
                       bytes.fromhex("a05a6000414243444546ff40c89ffcb900")[:16]):
            image = factory_image(record)
            radio = radio_for(image)
            for number in (0, "Call"):
                radio.set_memory(radio.get_memory(number))
            self.assertEqual(packed(radio), bytes(image))

    def test_channel_round_trip(self):
        radio = radio_for(factory_image())
        cases = [
            channel(1, 146520000, name="SIMPLX"),
            channel(2, 146940000, duplex="-", offset=600000, tmode="Tone",
                    rtone=100.0, name="RPT 1", skip="S"),
            channel(3, 145012500, tuning_step=12.5, mode="NFM", tmode="TSQL",
                    ctone=254.1, power=v35.POWER_LEVELS[1]),
            channel(4, 147000000, duplex="+", offset=606250, tmode="DTCS",
                    dtcs=754, dtcs_polarity="NR"),
            channel(5, 162550000, duplex="off", tuning_step=25.0),
            channel(6, 146000000, tmode="Cross", cross_mode="DTCS->", dtcs=23),
            channel(199, 173993750, tmode="DTCS-R", tuning_step=6.25,
                    power=v35.POWER_LEVELS[3]),
            channel(200, 144000000, extd_number="1A"),
        ]
        for mem in cases:
            self.assertEqual(radio.validate_memory(mem), [])
            radio.set_memory(mem)
            back = radio.get_memory(mem.extd_number or mem.number)
            for name in ("freq", "name", "duplex", "tmode", "mode", "skip",
                         "tuning_step", "power"):
                self.assertEqual(getattr(back, name), getattr(mem, name), name)
            if mem.duplex in ("-", "+"):
                self.assertEqual(back.offset, mem.offset)
        self.assertEqual(radio.get_memory(4).dtcs_polarity, "NR")
        self.assertEqual(radio.get_memory(3).ctone, 254.1)
        image = packed(radio)
        # 145.0125 MHz: 6.25 kHz units, FM-N, low power, 12.5 kHz step, TSQL.
        self.assertEqual(image[48:50], struct.pack("<H", 23202))
        self.assertEqual(image[61:63], bytes([0x32, 0x94 | 0x40]))
        # Tone mode 3 is transmit-only DTCS, 4 is DTCS both ways.
        self.assertEqual(image[6 * 16 + 13] & 15, 3)
        self.assertEqual(image[4 * 16 + 13] & 15, 4)

    def test_frequency_unit_choice_matches_cps(self):
        self.assertEqual(v35.frequency_units(146000000, 600000), (0, 0))
        self.assertEqual(v35.frequency_units(145012500, 600000), (1, 1))
        self.assertEqual(v35.frequency_units(145012500, 605000), (1, 0))
        self.assertEqual(v35.frequency_units(146010000, 606250), (0, 1))

    def test_validation(self):
        radio = radio_for(factory_image())
        for mem in (channel(1, 146001000), channel(1, 135995000),
                    channel(1, 146000000, duplex="+", offset=25000000)):
            self.assertTrue(radio.validate_memory(mem))

    def test_delete_matches_factory_empty_slot(self):
        image = factory_image()
        radio = radio_for(image)
        radio.set_memory(channel(9, 146520000, name="TEMP"))
        self.assertNotEqual(packed(radio), bytes(image))
        gone = chirp_common.Memory()
        gone.number = 9
        gone.empty = True
        radio.set_memory(gone)
        self.assertEqual(packed(radio), bytes(image))
        gone.number, gone.extd_number = v35.CALL, "Call"
        with self.assertRaises(errors.RadioError):
            radio.set_memory(gone)

    def test_new_named_channel_shows_its_name(self):
        radio = radio_for(factory_image())
        radio.set_memory(channel(10, 146520000, name="CALL"))
        self.assertEqual(packed(radio)[0x14E1], 0x04)
        mem = radio.get_memory(10)
        self.assertTrue(bool(mem.extra["show_name"].value))
        mem.extra["show_name"].value = False
        radio.set_memory(mem)
        self.assertEqual(packed(radio)[0x14E1], 0)

    def test_banks(self):
        radio = radio_for(factory_image())
        radio.set_memory(channel(7, 146520000))
        model = radio.get_bank_model()
        banks = model.get_mappings()
        model.add_memory_to_mapping(radio.get_memory(7), banks[2])
        banks[2].set_name("Local")
        self.assertEqual(packed(radio)[0x1347], 0x02)
        self.assertEqual(packed(radio)[0x1490:0x1498], b"LOCAL \x9E\xF0")
        self.assertEqual(banks[2].get_name(), "LOCAL")
        self.assertEqual(
            [m.number for m in model.get_mapping_memories(banks[2])], [7])

    def test_settings_positions(self):
        image = factory_image()
        radio = radio_for(image)
        settings = radio.get_settings()
        found = {}

        def walk(group):
            for item in group:
                if hasattr(item, "value") and item.get_name() not in found:
                    found[item.get_name()] = item
                else:
                    walk(item)
        walk(settings)
        self.assertEqual(str(found["dimmer"].value), "4 (bright)")
        self.assertEqual(str(found["mic_up"].value), "MIC-UP")
        self.assertEqual(len(found), len(v35.SETTING_FIELDS) + 1 + 16 + 11)
        radio.set_settings(settings)
        self.assertEqual(packed(radio), bytes(image))
        found["dimmer"].value = "2"
        found["emergency_channel"].value = "Call"
        found["dtmf_speed"].value = "300 ms"
        found["dtmf_1"].value = "12*#AD9"
        found["wx_channel"].value = 7
        found["comment"].value = "MY RADIO"
        radio.set_settings(settings)
        after = packed(radio)
        self.assertEqual(after[0x1671], 1)
        self.assertEqual(after[0x166D], 207)
        self.assertEqual([after[b + 7] for b in (0x1660, 0x1740, 0x17C0)],
                         [2, 2, 2])
        self.assertEqual(after[0x1570:0x1580].hex(),
                         "12efad90" + "00" * 11 + "07")
        self.assertEqual(after[0x1538], 6)
        self.assertEqual(after[0x14D0:0x14E0], b"MY RADIO        ")
        self.assertEqual(radio._dtmf_code(1), "12*#AD9")

    def test_read_and_write_with_and_without_echo(self):
        for echo in (False, True):
            pipe = FakeRadio(factory_image(), echo=echo)
            radio = v35.ICV3500Radio(pipe)
            radio.sync_in()
            self.assertEqual(packed(radio), bytes(factory_image()))
            radio.set_memory(channel(1, 146520000))
            radio.sync_out()
            sent = b"".join(pipe.received[at] for at in sorted(pipe.received))
            self.assertEqual(sent, packed(radio))
            self.assertEqual(len(pipe.received), 0xC5)
            self.assertEqual(pipe.end, b"Icom Inc.C5")
            self.assertEqual(pipe.baudrate, 9600)

    def test_write_refusals(self):
        with self.assertRaisesRegex(errors.RadioError, "rejected"):
            radio_for(factory_image(), FakeRadio(b"", result=b"\x01")
                      ).sync_out()
        pipe = FakeRadio(b"", identity=b"\x26\x98\x00\x01")
        with self.assertRaisesRegex(errors.RadioError, "Nothing was written"):
            radio_for(factory_image(), pipe).sync_out()
        self.assertEqual(pipe.commands, [0xE0])
        for image in (IC2300_IMAGE.read_bytes()[:v35.MEM_SIZE],
                      bytes(v35.MEM_SIZE)):
            pipe = FakeRadio(b"")
            with self.assertRaises(errors.RadioError):
                radio_for(image, pipe).sync_out()
            self.assertEqual(pipe.commands, [])

    def test_missing_confirmation_is_an_error(self):
        timeout, v35.RESULT_TIMEOUT = v35.RESULT_TIMEOUT, 0.1
        self.addCleanup(setattr, v35, "RESULT_TIMEOUT", timeout)
        with self.assertRaisesRegex(errors.RadioError, "did not confirm"):
            radio_for(factory_image(), FakeRadio(b"", result=None)).sync_out()

    def test_told_apart_from_ic2300h(self):
        other = IC2300_IMAGE.read_bytes()[:v35.MEM_SIZE]
        self.assertEqual(v35.settings_layout(other), "IC-2300H")
        self.assertEqual(v35.settings_layout(factory_image()), "IC-V3500")
        with self.assertRaisesRegex(errors.RadioError, "IC-2300H"):
            v35.ICV3500Radio(FakeRadio(other)).sync_in()
        with self.assertRaisesRegex(errors.RadioError, "IC-V3500"):
            pipe = FakeRadio(factory_image())
            upstream = ic2300.IC2300Radio(pipe)
            upstream._can_hispeed = False
            ic2300.IC2300Radio.is_hispeed, saved = classmethod(
                lambda cls: False), ic2300.IC2300Radio.__dict__.get(
                    "is_hispeed")
            try:
                upstream.sync_in()
            finally:
                if saved is None:
                    del ic2300.IC2300Radio.is_hispeed

    def test_files_open_as_the_right_model(self):
        other = IC2300_IMAGE.read_bytes()[:v35.MEM_SIZE]

        def icf_text(image):
            lines = ["32510001", "#Comment=", "#MapRev=1", "#EtcData=000000"]
            for at in range(0, len(image), 16):
                lines.append("%04X10%s" % (
                    at, bytes(image[at:at + 16]).hex().upper()))
            return "\r\n".join(lines).encode()

        with tempfile.TemporaryDirectory() as folder:
            for image, model in ((factory_image(), "IC-V3500"),
                                 (other, "IC-2300H")):
                for name, data in (("a.img", bytes(image)),
                                   ("a.icf", icf_text(image))):
                    path = Path(folder) / name
                    path.write_bytes(data)
                    radio = directory.get_radio_by_image(str(path))
                    self.assertEqual(radio.MODEL, model, name)
                    self.assertEqual(radio.get_memory(0).freq, 146010000)


if __name__ == "__main__":
    unittest.main()
