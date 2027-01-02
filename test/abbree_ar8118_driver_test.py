"""Offline tests for the Abbree AR-8118 / IC-980Pro driver.

The simulated radio answers the way Abbree's SF-8118 CPS expects
(docs/ABBREE_AR8118_PROTOCOL.md). These tests prove the framing, block order
and channel encoding only; they are not radio validation.
"""

import importlib.util
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest
from unittest import mock


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
sys.path.insert(0, str(ROOT / "scripts"))

MEMSIZE = 0xC020


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_ar8118",
        ROOT / "scripts/chirp_bridge.py",
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _address(number):
    return 0x1000 + (number // 31) * 0x1000 + (number % 31) * 0x1A


def _record(rx, tx, name, flags=0x90, rx_word=0, tx_word=0, types=0):
    record = bytearray(0x1A)
    struct.pack_into("<IIHH", record, 0, rx, tx, rx_word, tx_word)
    record[13] = flags
    record[15] = types
    record[16:26] = name.encode().ljust(10, b"\x00")
    return record


def _radio_memory():
    """Radio memory shaped like the owner's GMRS AR-8118 read (UID 1184)."""
    memory = bytearray(b"\xff" * 0x10000)
    memory[0:0x20] = bytes(0x20)
    memory[0x1F] = 0xFF  # bits 248-255 are set on the real radio
    channels = {
        1: _record(462562500, 462562500, "Channel-01"),
        8: _record(467562500, 0, "Channel-08", flags=0xB0),
        23: _record(462550000, 467550000, "Channel-23", flags=0xB0,
                    tx_word=1413, types=0x40),  # TX 141.3
        31: _record(162400000, 0, "Channel-31"),
        40: _record(146520000, 146520000, "DCS", flags=0x20,
                    rx_word=0x2800 + 0o023, tx_word=0x2800 + 0o023,
                    types=0xF0),  # DCS 023 inverted both ways
    }
    for number, record in channels.items():
        memory[_address(number):_address(number) + 0x1A] = record
        memory[number >> 3] |= 1 << (number & 7)
    memory[0xA000:0xA060] = bytes(range(0x60))
    memory[0xB000:0xB0C0] = bytes((i * 7) & 0xFF for i in range(0xC0))
    struct.pack_into("<IIII", memory, 0xB048, 136000000, 174025000,
                     400000000, 475000000)
    memory[0xC000:0xC020] = b"\xff" * 0x20
    return memory


class FakeRadio(object):
    """Simulated ASER-471 HID interface (one reply report per command)."""

    output_length = 64

    def __init__(self, memory=None, nak_at=None, silent=False):
        self.memory = memory if memory is not None else _radio_memory()
        self.reports = []
        self.sent = []
        self.writes = []
        self.nak_at = nak_at
        self.silent = silent
        self.programming = False

    # HidTransport interface
    def write(self, payload):
        payload = bytes(payload)
        assert len(payload) <= self.output_length
        self.sent.append(payload)
        if self.silent:
            return
        if payload.startswith(b"PROGR81\xff"):
            self.programming = True
            self._reply(b"S")
            return
        if not self.programming:
            return
        command = payload[0]
        if command == 0x45:  # E
            self.programming = False
            return
        address = (payload[1] << 8) | payload[2]
        length = payload[3]
        if command == 0x52:
            self._reply(bytes([0x57]) + payload[1:4]
                        + bytes(self.memory[address:address + length]))
        elif command == 0x57:
            self.writes.append((address, bytes(payload[4:4 + length])))
            if address == self.nak_at:
                self._reply(b"\x15")
                return
            self.memory[address:address + length] = payload[4:4 + length]
            self._reply(b"\x06")

    def _reply(self, data):
        self.reports.append(data + bytes(64 - len(data)))

    def read_report(self, timeout=None):
        return self.reports.pop(0) if self.reports else None

    def discard_input(self):
        self.reports = []

    def close(self):
        pass


class AR8118Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio("Abbree_AR-8118")
        cls.module = sys.modules[cls.radio_class.__module__]

    def _read(self, fake=None):
        fake = fake or FakeRadio()
        radio = self.radio_class(fake)
        radio.status_fn = None
        radio.sync_in()
        return radio, fake

    def test_registration_alias_and_prompts(self):
        from chirp import chirp_common

        self.assertEqual(self.radio_class.VENDOR, "Abbree")
        self.assertEqual(self.radio_class.MODEL, "AR-8118")
        self.assertEqual(self.radio_class.NEWCHIRP_TRANSPORT, "usb_hid")
        self.assertFalse(getattr(self.radio_class,
                                 "NEWCHIRP_WRITE_DISABLED", False))
        aliases = [(a.VENDOR, a.MODEL) for a in self.radio_class.ALIASES]
        self.assertEqual(aliases, [("Hiroyasu", "IC-980Pro")])
        self.assertFalse(issubclass(self.radio_class,
                                   chirp_common.ExperimentalRadio))
        prompts = self.radio_class.get_prompts()
        self.assertFalse(getattr(prompts, "experimental", None))
        self.assertIn("ASER-471", prompts.info)

    def test_read_session_order(self):
        radio, fake = self._read()
        self.assertEqual(fake.sent[0], b"PROGR81\xff")
        reads = [(p[1] << 8 | p[2], p[3]) for p in fake.sent if p[0] == 0x52]
        # ID/password block, bitmap, VFOs, settings (12 blocks), channels.
        self.assertEqual(reads[:2], [(0xC000, 0x10), (0xC010, 0x10)])
        self.assertEqual(reads[2:4], [(0x0000, 0x10), (0x0010, 0x10)])
        self.assertEqual([a for a, _ in reads[4:10]],
                         list(range(0xA000, 0xA060, 0x10)))
        self.assertEqual([a for a, _ in reads[10:22]],
                         list(range(0xB000, 0xB0C0, 0x10)))
        self.assertEqual(reads[22:], [(_address(n), 0x1A)
                                      for n in (1, 8, 23, 31, 40)])
        self.assertEqual(fake.sent[-1], b"E")
        self.assertFalse(any(p[:1] in (b"\x02", b"\x06")
                             for p in fake.sent))
        self.assertEqual(len(radio.get_mmap().get_packed()), MEMSIZE)

    def test_decodes_channels(self):
        radio, _fake = self._read()
        first = radio.get_memory(1)
        self.assertEqual((first.freq, first.duplex), (462562500, ""))
        self.assertEqual((first.mode, str(first.power), first.skip),
                         ("FM", "Low", ""))
        self.assertEqual(first.name, "Channel-01")
        rx_only = radio.get_memory(8)
        self.assertEqual(rx_only.duplex, "off")
        self.assertEqual(str(rx_only.power), "High")
        repeater = radio.get_memory(23)
        self.assertEqual((repeater.duplex, repeater.offset), ("+", 5000000))
        self.assertEqual((repeater.tmode, repeater.rtone), ("Tone", 141.3))
        dcs = radio.get_memory(40)
        self.assertEqual((dcs.tmode, dcs.dtcs, dcs.dtcs_polarity),
                         ("DTCS", 23, "RR"))
        self.assertEqual(dcs.mode, "NFM")
        self.assertEqual(dcs.skip, "S")
        self.assertTrue(radio.get_memory(2).empty)

    def test_write_order_ack_and_no_id_block(self):
        radio, fake = self._read()
        mem = radio.get_memory(1)
        mem.name = "TEST"
        radio.set_memory(mem)
        before = bytes(fake.memory)
        fake.sent = []
        radio.sync_out()
        self.assertEqual(fake.sent[0], b"PROGR81\xff")
        reads = [(p[1] << 8 | p[2]) for p in fake.sent if p[0] == 0x52]
        self.assertEqual(reads, [0xC000, 0xC010])
        order = [address for address, _data in fake.writes]
        channels = [_address(n) for n in (1, 8, 23, 31, 40)]
        self.assertEqual(order[:5], channels)
        self.assertEqual(order[5:7], [0x0000, 0x0010])
        self.assertEqual(order[7:13], list(range(0xA000, 0xA060, 0x10)))
        self.assertEqual(order[13:], list(range(0xB000, 0xB0C0, 0x10)))
        self.assertFalse(any(a >= 0xC000 for a in order))
        self.assertEqual(fake.sent[-1], b"E")
        # Frames are "W" hi lo len + data in one report.
        frame = [p for p in fake.sent if p[0] == 0x57][0]
        self.assertEqual(frame[:4], bytes([0x57, 0x10, 0x1A, 0x1A]))
        after = bytes(fake.memory)
        record = after[_address(1):_address(1) + 0x1A]
        self.assertEqual(record[16:26], b"TEST\x00\x00\x00\x00\x00\x00")
        self.assertEqual(record[:16], before[_address(1):_address(1) + 16])
        # Only the CPS write stamp (0xB000-0xB005) and channel 1 changed.
        changed = [i for i in range(0x10000) if before[i] != after[i]]
        self.assertTrue(all(0xB000 <= i < 0xB006 or
                            _address(1) + 16 <= i < _address(1) + 26
                            for i in changed), [hex(i) for i in changed])
        self.assertEqual(after[0xB000:0xB002],
                         time.localtime().tm_year.to_bytes(2, "big"))

    def test_round_trip_new_channel_and_delete(self):
        from chirp import chirp_common

        radio, fake = self._read()
        mem = chirp_common.Memory()
        mem.number = 100
        mem.freq = 446006250
        mem.duplex = "split"
        mem.offset = 441006250
        mem.tmode = "Cross"
        mem.cross_mode = "Tone->DTCS"
        mem.rtone = 100.0
        mem.rx_dtcs = 754
        mem.mode = "NFM"
        mem.power = radio.get_features().valid_power_levels[1]
        mem.name = "SPLIT"
        self.assertEqual(radio.validate_memory(mem), [])
        radio.set_memory(mem)
        radio.set_memory(chirp_common.Memory(number=8, empty=True))
        fake.writes = []
        radio.sync_out()
        written = dict(fake.writes)
        self.assertIn(_address(100), written)
        self.assertNotIn(_address(8), written)
        again, _fake = self._read(FakeRadio(fake.memory))
        back = again.get_memory(100)
        self.assertEqual((back.freq, back.duplex, back.offset),
                         (446006250, "-", 5000000))
        self.assertEqual((back.tmode, back.cross_mode, back.rtone,
                          back.rx_dtcs),
                         ("Cross", "Tone->DTCS", 100.0, 754))
        self.assertEqual((back.mode, str(back.power), back.name),
                         ("NFM", "High", "SPLIT"))
        record = fake.memory[_address(100):_address(100) + 0x1A]
        self.assertEqual(struct.unpack_from("<HH", record, 8),
                         (0x2800 + 0o754, 1000))  # RX DCS, TX 100.0
        self.assertEqual(record[15], (2 << 4) | (1 << 6))
        self.assertTrue(again.get_memory(8).empty)
        # Bits above channel 240 stay as the radio had them.
        self.assertEqual(fake.memory[0x1F], 0xFF)

    def test_validation_limits(self):
        from chirp import chirp_common

        radio, _fake = self._read()
        for freq in (118300000, 175000000, 480000000, 146523000):
            mem = chirp_common.Memory(number=5)
            mem.freq = freq
            self.assertTrue(radio.validate_memory(mem), freq)
        for freq in (136000000, 174000000, 462562500, 470000000):
            mem = chirp_common.Memory(number=5)
            mem.freq = freq
            self.assertEqual(radio.validate_memory(mem), [], freq)

    def test_nak_stops_write(self):
        from chirp import errors

        radio, _fake = self._read()
        fake = FakeRadio(_radio_memory(), nak_at=0x0000)
        radio.set_pipe(fake)
        with self.assertRaises(errors.RadioError) as caught:
            radio.sync_out()
        self.assertIn("refused", str(caught.exception))
        self.assertEqual(fake.writes[-1][0], 0x0000)
        self.assertEqual(fake.sent[-1], b"E")

    def test_password_refused_before_any_write(self):
        from chirp import errors

        memory = _radio_memory()
        memory[0xC000] = 4
        with self.assertRaises(errors.RadioError):
            self._read(FakeRadio(memory))
        radio, _fake = self._read()
        fake = FakeRadio(memory)
        radio.set_pipe(fake)
        with self.assertRaises(errors.RadioError):
            radio.sync_out()
        self.assertEqual(fake.writes, [])

    def test_blank_image_is_not_written(self):
        from chirp import errors

        radio = self.radio_class(None)
        radio._mmap = self.module.memmap.MemoryMapBytes(b"\xff" * MEMSIZE)
        fake = FakeRadio()
        radio.set_pipe(fake)
        with self.assertRaises(errors.RadioError):
            radio.sync_out()
        self.assertEqual(fake.sent, [])

    def test_radio_with_opened_band_limits_can_be_written(self):
        """An owner's radio stores 110-300 / 300-590 MHz (UID 1789)."""
        memory = _radio_memory()
        limits = struct.pack("<IIII", 110000000, 299999900,
                             300000000, 590000000)
        memory[0xB048:0xB058] = limits
        radio, fake = self._read(FakeRadio(memory))
        radio.sync_out()
        self.assertTrue(fake.writes)
        self.assertEqual(bytes(fake.memory[0xB048:0xB058]), limits)
        plausible = self.module.band_limits_plausible
        for bad in (b"\xff" * 16, bytes(16),
                    struct.pack("<IIII", 174000000, 136000000,
                                400000000, 470000000)):
            image = bytearray(MEMSIZE)
            image[0xB048:0xB058] = bad
            self.assertFalse(plausible(image), bad)

    def test_gmrs_radio_with_equal_band_limits_can_be_written(self):
        """A GMRS radio stores 462.55-467.725 MHz twice (UID 1971)."""
        memory = _radio_memory()
        limits = struct.pack("<IIII", 462550000, 467725000,
                             462550000, 467725000)
        memory[0xB048:0xB058] = limits
        radio, fake = self._read(FakeRadio(memory))
        radio.sync_out()
        self.assertTrue(fake.writes)
        self.assertEqual(bytes(fake.memory[0xB048:0xB058]), limits)

    def test_silent_radio_retries_three_times(self):
        from chirp import errors

        fake = FakeRadio(silent=True)
        radio = self.radio_class(fake)
        radio.status_fn = None
        with self.assertRaises(errors.RadioError):
            radio.sync_in()
        self.assertEqual(fake.sent, [b"PROGR81\xff"] * 3)

    def _write_with_usb_failures(self, failures):
        """Write to a radio whose USB fails the first `failures` sends."""
        radio, _fake = self._read()

        class FailingRadio(FakeRadio):
            left = failures
            broken = False
            reopened = 0

            def write(self, payload):
                if self.left:
                    self.left -= 1
                    self.broken = True
                if self.broken:
                    raise OSError(71, "Protocol error")
                super().write(payload)

            def reopen(self):
                self.reopened += 1
                self.broken = False

        fake = FailingRadio(_radio_memory())
        radio.set_pipe(fake)
        sleeps = []
        with mock.patch.object(self.module.time, "sleep", sleeps.append):
            try:
                radio.sync_out()
                error = None
            except Exception as exc:
                error = exc
        return fake, sleeps, error

    def test_usb_failure_right_after_a_read_is_retried(self):
        for failures in (1, 3):
            fake, sleeps, error = self._write_with_usb_failures(failures)
            self.assertIsNone(error)
            self.assertEqual(fake.reopened, failures)
            self.assertEqual(sleeps, [0.5, 1.0, 2.0][:failures])
            self.assertTrue(fake.writes)
            self.assertEqual(fake.sent.count(b"PROGR81\xff"), 1)

    def test_lasting_usb_failure_asks_for_a_power_cycle(self):
        from chirp import errors

        fake, _sleeps, error = self._write_with_usb_failures(99)
        self.assertIsInstance(error, errors.RadioError)
        self.assertIn("Turn the radio off", str(error))
        self.assertEqual(fake.writes, [])

    def test_usb_failure_during_the_write_is_not_retried(self):
        radio, _fake = self._read()
        fake = FakeRadio(_radio_memory())
        send = fake.write

        def write(payload):
            if payload[:1] == b"W" and len(fake.writes) == 2:
                raise OSError(71, "Protocol error")
            send(payload)

        fake.write = write
        fake.reopen = mock.Mock()
        radio.set_pipe(fake)
        with self.assertRaises(Exception):
            radio.sync_out()
        self.assertEqual(len(fake.writes), 2)
        fake.reopen.assert_not_called()

    def test_web_programmer_image_loads_and_skips_unread_block(self):
        radio, _fake = self._read()
        image = bytearray(radio.get_mmap().get_packed())
        image[0xB0B0:0xB0C0] = b"\xff" * 0x10  # Web Programmer stops at B0AF
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "ar8118.img")
            radio._mmap = self.module.memmap.MemoryMapBytes(bytes(image))
            radio.save(path)
            loaded = self.directory.get_radio_by_image(path)
            self.assertEqual(loaded.MODEL, "AR-8118")
            self.assertEqual(loaded.get_memory(1).name, "Channel-01")
            fake = FakeRadio()
            loaded.set_pipe(fake)
            loaded.status_fn = None
            loaded.sync_out()
        order = [address for address, _data in fake.writes]
        self.assertNotIn(0xB0B0, order)
        self.assertIn(0xB0A0, order)

    # --- radio settings -------------------------------------------------

    @staticmethod
    def _settings_memory(newer=True):
        """Settings bytes in the shape a GMRS AR-8118 returns them."""
        memory = _radio_memory()
        for base, flags, mode in ((0xA000, 0xB0, 0), (0xA030, 0x90, 1)):
            memory[base:base + 0x30] = bytes(0x30)
            struct.pack_into("<II", memory, base, 146520000, 146520000)
            memory[base + 0x0D] = flags
            memory[base + 0x1E] = mode
            struct.pack_into("<I", memory, base + 0x1F, 12500)
        limits = bytes(memory[0xB048:0xB058])
        memory[0xB000:0xB0C0] = bytes(0xB6) + b"\xff" * 0x0A
        memory[0xB048:0xB058] = limits
        memory[0xB006:0xB00D] = b"WELCOME"
        struct.pack_into("<HBBH", memory, 0xB00E, 180, 5, 1, 0)
        memory[0xB014] = 0xFF
        memory[0xB018] = 1
        memory[0xB01B] = 4
        struct.pack_into("<H", memory, 0xB01D, 1500)
        memory[0xB01F] = memory[0xB026] = memory[0xB030] = 1
        memory[0xB038:0xB03C] = memory[0xB08C:0xB090] = b"TEST"
        struct.pack_into("<H", memory, 0xB0A4, 5)
        memory[0xB0A8] = 1
        if newer:
            memory[0xB0AA] = memory[0xB0B5] = 1
            memory[0xB0AB:0xB0B2] = b"WELCOME"
        return memory

    def _settings(self, radio):
        return {s.get_name(): s for s in radio._walk_settings(
            radio.get_settings())}

    def _edit(self, changes, memory=None):
        """(changed {address: byte}, radio) after editing settings."""
        radio, fake = self._read(
            FakeRadio(memory or self._settings_memory()))
        before = radio.get_mmap().get_packed()
        tree = radio.get_settings()
        items = {s.get_name(): s for s in radio._walk_settings(tree)}
        for name, value in changes.items():
            items[name].value = value
        radio.set_settings(tree)
        after = radio.get_mmap().get_packed()
        return ({i: after[i] for i in range(len(after))
                 if after[i] != before[i]}, radio, fake)

    def test_settings_decode(self):
        radio, _fake = self._read(FakeRadio(self._settings_memory()))
        self.assertTrue(radio.get_features().has_settings)
        values = {k: str(v.value) for k, v in self._settings(radio).items()}
        expected = {
            "squelch": "4", "tot": "180 seconds", "toa": "5 seconds",
            "apo": "Off", "ab_switch": "Auto", "power_on_mode": "On",
            "roger": "Off", "vox": "Off", "vox_delay": "1.5 seconds",
            "mic": "Hand microphone", "backlight": "Always on",
            "key_lock": "Manual", "language": "English",
            "scan_resume": "Carrier", "priority": "Off",
            "home": "Channel 5", "message_1": "WELCOME",
            "message_2": "TEST", "call_sign": "",
            "vfo_a_mode": "Frequency", "vfo_b_mode": "Channel",
            "vfo_a_step": "12.5 kHz", "vfo_a_power": "High",
            "vfo_b_power": "Low", "vfo_a_width": "Wide",
        }
        for name, value in expected.items():
            self.assertEqual(values[name], value, name)
        for name, value in (("key_beep", True), ("denoise", True),
                            ("menu", True), ("double_watch", False),
                            ("channel_names", True),
                            ("channel_lock", False)):
            self.assertEqual(
                bool(self._settings(radio)[name].value), value, name)

    def test_unchanged_settings_keep_every_byte(self):
        for memory in (self._settings_memory(), self._settings_memory(False),
                       _radio_memory()):
            changed, _radio, _fake = self._edit({}, memory)
            self.assertEqual(changed, {})

    def test_every_choice_writes_only_its_own_bytes(self):
        """Each list entry survives a round trip and touches one field."""
        from chirp.settings import RadioSettingValueBoolean
        from chirp.settings import RadioSettingValueList

        base = self._settings_memory()
        radio, _fake = self._read(FakeRadio(base))
        image = radio._image()
        for _group, _label, fields in radio._fields(image):
            for name, _text, _doc, kind, spec in fields:
                if kind == "text" or name == "channel_lock":
                    continue
                address = spec[0]
                size = 1 if kind == "bits" else struct.calcsize(spec[1])
                value = self._settings(radio)[name].value
                if isinstance(value, RadioSettingValueBoolean):
                    options = [False, True]
                else:
                    self.assertIsInstance(value, RadioSettingValueList)
                    options = value.get_options()
                    if len(options) > 20:
                        options = [options[0], options[1], options[-1]]
                for option in options:
                    changed, edited, _f = self._edit({name: option}, base)
                    self.assertTrue(
                        set(changed) <= set(range(address, address + size)),
                        (name, option, changed))
                    back = self._settings(edited)[name].value
                    self.assertEqual(str(back).strip(),
                                     str(option).strip(), name)
                    self.assertFalse(
                        set(changed) & set(range(0xB048, 0xB058)))

    def test_stored_values_follow_the_manufacturer_software(self):
        for name, option, expected in (
                ("tot", "270 seconds", {0xB00E: 0x0E, 0xB00F: 0x01}),
                ("apo", "12 hours", {0xB016: 0xD0, 0xB017: 0x02}),
                ("backlight", "20 seconds", {0xB014: 20}),
                ("roger", "3", {0xB086: 3}),
                ("vox_delay", "0.3 seconds", {0xB01D: 0x2C, 0xB01E: 0x01}),
                ("home", "Channel 240", {0xB0A4: 240}),
                ("vfo_a_step", "6.25 kHz", {0xA01F: 0x6A, 0xA020: 0x18}),
                ("vfo_a_power", "Low", {0xA00D: 0x90})):
            changed, _radio, _fake = self._edit({name: option})
            self.assertEqual(changed, expected, name)

    def test_power_on_text_updates_both_copies(self):
        changed, radio, _fake = self._edit({"message_1": "RICK TRUCK"})
        packed = radio.get_mmap().get_packed()
        self.assertEqual(packed[0xB006:0xB00E], b"RICK TRU")
        self.assertEqual(packed[0xB0AB:0xB0B5], b"RICK TRUCK")
        self.assertEqual(packed[0xB0B5:0xB0C0], b"\x01" + b"\xff" * 10)
        self.assertEqual(self._settings(radio)["message_1"].value.maxlength,
                         10)
        _changed, radio, _fake = self._edit({"message_2": "", "call_sign":
                                             "WXYZ1234"})
        packed = radio.get_mmap().get_packed()
        self.assertEqual(packed[0xB038:0xB048], bytes(8) + b"WXYZ1234")
        self.assertEqual(packed[0xB08C:0xB0A0], bytes(20))

    def test_text_refuses_what_the_manufacturer_software_refuses(self):
        from chirp.settings import InvalidValueError

        radio, _fake = self._read(FakeRadio(self._settings_memory()))
        items = self._settings(radio)
        for name, text in (("message_1", "HELLO WORLD"),
                           ("message_1", "HI!"), ("call_sign", "A{B")):
            with self.assertRaises(InvalidValueError):
                items[name].value = text

    def test_older_dual_band_layout(self):
        """8118.exe has an 8-character text and no power-on mode."""
        changed, radio, _fake = self._edit(
            {"message_1": "BASE"}, self._settings_memory(False))
        items = self._settings(radio)
        self.assertEqual(items["message_1"].value.maxlength, 8)
        self.assertNotIn("power_on_mode", items)
        self.assertTrue(set(changed) <= set(range(0xB006, 0xB00E)))

    def test_text_is_hidden_when_its_end_was_not_read(self):
        """A Web Programmer image of a newer radio stops at 0xB0AF."""
        memory = self._settings_memory()
        memory[0xB0B0:0xB0C0] = b"\xff" * 0x10
        changed, radio, _fake = self._edit({"squelch": "2"}, memory)
        items = self._settings(radio)
        self.assertNotIn("message_1", items)
        self.assertIn("message_2", items)
        self.assertEqual(changed, {0xB01B: 2})

    def test_unknown_values_are_shown_and_kept(self):
        memory = self._settings_memory()
        memory[0xB014] = 7
        changed, radio, _fake = self._edit({"squelch": "9"}, memory)
        self.assertEqual(changed, {0xB01B: 9})
        self.assertEqual(str(self._settings(radio)["backlight"].value),
                         "Radio value 7")

    def test_channel_lock_puts_both_sides_in_channel_mode(self):
        from chirp import errors

        changed, _radio, _fake = self._edit({"channel_lock": True})
        self.assertEqual(changed, {0xB025: 1, 0xA01E: 1})
        memory = self._settings_memory()
        memory[0:0x20] = bytes(0x20)
        with self.assertRaises(errors.InvalidValueError):
            self._edit({"channel_lock": True}, memory)

    def test_settings_reach_the_radio(self):
        _changed, radio, fake = self._edit({"squelch": "7", "roger": "2"})
        before = bytes(fake.memory)
        radio.sync_out()
        after = bytes(fake.memory)
        changed = {i for i in range(0x10000) if before[i] != after[i]}
        self.assertTrue({0xB01B, 0xB086} <= changed)
        self.assertTrue(changed - {0xB01B, 0xB086}
                        <= set(range(0xB000, 0xB006)))  # write time stamp
        again, _fake = self._read(FakeRadio(fake.memory))
        self.assertEqual(str(self._settings(again)["squelch"].value), "7")

    def test_bridge_settings_page(self):
        radio, _fake = self._read(FakeRadio(self._settings_memory()))
        payload = self.bridge.settings_payload(radio)
        self.assertTrue(payload["hasSettings"])
        self.assertEqual(
            [group["name"] for group in payload["settings"]],
            ["general", "audio", "display", "scan", "texts", "vfo_a",
             "vfo_b"])
        squelch = payload["settings"][0]["children"][0]
        tree = radio.get_settings()
        self.bridge.apply_setting_changes(
            tree, [{"id": squelch["id"], "value": "3"}])
        radio.set_settings(tree)
        self.assertEqual(radio.get_mmap().get_packed()[0xB01B], 3)

    def test_ic980pro_alias_is_selectable(self):
        models = self.bridge.live_models_by_vendor(self.directory)
        self.assertIn("Hiroyasu_IC-980Pro", models.get("Hiroyasu", []))
        self.assertIn("Abbree_AR-8118", models.get("Abbree", []))
        self.assertIs(
            self.bridge.get_radio_class(self.directory, "Hiroyasu_IC-980Pro"),
            self.radio_class)

    def test_bridge_selects_usb_hid_transport(self):
        fake = FakeRadio()
        with mock.patch("newchirp_usb_hid.HidTransport",
                        return_value=fake) as factory:
            radio = self.bridge.radio_for(
                self.directory, "Abbree_AR-8118", "usb-hid:ASER-471")
        factory.assert_called_once_with("usb-hid:ASER-471")
        radio.status_fn = lambda _status: None
        radio.sync_in()
        self.assertEqual(radio.get_memory(1).name, "Channel-01")


class HidTransportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import newchirp_usb_hid

        cls.hid = newchirp_usb_hid

    def test_output_report_length_from_descriptor(self):
        # Vendor page, 64-byte input and output reports, no report IDs.
        descriptor = bytes.fromhex(
            "0600ff 0901 a101 1500 26ff00 7508 9540 0901 8102"
            " 9540 0901 9102 c0".replace(" ", ""))
        self.assertEqual(self.hid.output_report_length(descriptor), 64)
        numbered = bytes.fromhex("8501 7508 9520 9102".replace(" ", ""))
        self.assertEqual(self.hid.output_report_length(numbered), 0)

    def test_pads_payload_and_rejects_oversize(self):
        class Backend(object):
            output_length = 64

            def __init__(self):
                self.reports = []

            def write_report(self, payload):
                self.reports.append(payload)

            def read_report(self, timeout):
                return None

            def close(self):
                pass

        backend = Backend()
        transport = self.hid.HidTransport("usb-hid:ASER-471", backend=backend)
        transport.write(b"R\xc0\x00\x10")
        self.assertEqual(backend.reports[0], b"R\xc0\x00\x10" + bytes(60))
        with self.assertRaises(self.hid.HidError):
            transport.write(bytes(65))
        self.assertIsNone(transport.read_report(0))

    def test_reopen_replaces_a_failed_backend(self):
        old = mock.Mock(output_length=64)
        old.close.side_effect = OSError(19, "No such device")
        new = mock.Mock(output_length=64)
        transport = self.hid.HidTransport("usb-hid:ASER-471", backend=old)
        with mock.patch.object(self.hid.HidTransport, "_open",
                               return_value=new) as opener:
            transport.reopen()
        opener.assert_called_once_with("ASER-471")
        transport.write(b"E")
        new.write_report.assert_called_once()

    def test_linux_access_error_points_to_the_right_steps(self):
        with mock.patch.object(self.hid.os, "open",
                               side_effect=PermissionError(13, "denied")):
            with self.assertRaises(self.hid.HidError) as caught:
                self.hid._LinuxHid({"path": "/dev/hidraw5",
                                    "outputLength": 64})
        message = str(caught.exception)
        self.assertIn("newchirp.net/faq#linux-usb-radio", message)
        self.assertIn("/dev/hidraw5", message)
        # The bridge turns this phrase into serial-port (dialout) advice.
        self.assertNotIn("permission denied", message.lower())

    def test_linux_packages_install_the_udev_rule(self):
        name = "70-newchirp-radios.rules"
        rule = (ROOT / "linux" / name).read_text()
        for product in self.hid.KNOWN_PRODUCTS:
            self.assertIn('ATTRS{product}=="%s"' % product, rule)
        self.assertIn('TAG+="uaccess"', rule)
        self.assertNotIn("MODE=", rule)
        for package in ("deb", "rpm", "pacman"):
            script = (ROOT / "scripts" / ("build_linux_%s.sh" % package))
            self.assertIn("usr/lib/udev/rules.d/" + name, script.read_text())

    def test_port_names_and_matching(self):
        self.assertEqual(self.hid.product_for("usb-hid:ASER-471"), "ASER-471")
        with self.assertRaises(self.hid.HidError):
            self.hid.product_for("/dev/ttyUSB0")
        self.assertTrue(self.hid._matches({"name": "ASER _HID ASER-471"},
                                          "ASER-471"))
        self.assertTrue(self.hid._matches({"name": "ASER-471"}, "ASER-471"))
        self.assertFalse(self.hid._matches({"name": "ASER-4710"},
                                           "ASER-471"))

    def test_list_devices_reports_known_interface(self):
        with mock.patch.object(self.hid, "_platform_devices", return_value=[
                {"name": "ASER _HID ASER-471", "path": "/dev/hidraw3",
                 "outputLength": 64},
                {"name": "Some Keyboard", "path": "/dev/hidraw0",
                 "outputLength": 1}]):
            devices = self.hid.list_devices()
        self.assertEqual([d["port"] for d in devices], ["usb-hid:ASER-471"])
        self.assertIn("IC-980Pro", devices[0]["deviceName"])
        with mock.patch.object(self.hid, "_platform_devices",
                               side_effect=OSError("boom")):
            self.assertEqual(self.hid.list_devices(), [])


if __name__ == "__main__":
    unittest.main()
