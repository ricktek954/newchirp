"""Offline tests for the experimental Icom IC-41S driver."""

import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
MODEL_ID = b"\x29\x28\x00\x00"
SETTINGS_SIGNATURE = bytes.fromhex(
    "500f0102464543100000000000000000"
)


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_icom_ic41s",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _record(rx_hz, tx_hz, name, flags=0x58, tones=(0x8000, 0x8000)):
    return (
        struct.pack(">IIHH", rx_hz, tx_hz, tones[0], tones[1])
        + name.encode("ascii").ljust(8, b" ")
        + struct.pack("<H", flags)
    )


def _image(records, include_zones=True, size=0x7D80):
    image = bytearray(size)
    start = 0x240 if include_zones else 0x178
    cursor = start
    for record in records:
        image[cursor:cursor + len(record)] = record
        cursor += len(record)
    image[cursor:cursor + len(SETTINGS_SIGNATURE)] = SETTINGS_SIGNATURE
    return bytes(image)


def _frame(source, destination, command, payload=b""):
    return (
        b"\xfe\xfe"
        + bytes((source, destination, command))
        + payload
        + b"\xfd"
    )


# The owner's radio's E1 identify payload, verbatim from the CS-41S
# serial capture (mailbox UID 1269). It reports 29 28 01 00, not the
# 29 28 00 00 that CS-41S sends in E0; NewChirp 1.0.90 got the same reply
# and then stopped on CHIRP's exact model check (UID 1353).
RADIO_E1_PAYLOAD = bytes.fromhex(
    "292801005000"
) + b"IC-41S 15092011 Icom Aust       " + bytes.fromhex(
    "100101"
) + b"0B6F550058E3" + bytes.fromhex(
    "070000042040000100"
) + b"197CEA8E00000000" + bytes(6)


def _model_payload():
    return RADIO_E1_PAYLOAD


def _legacy_data_payload(address, data):
    prefix = struct.pack(">HB", address, len(data))
    checksum = (-sum(prefix + data)) & 0xFF
    raw = prefix + data + bytes((checksum,))
    return raw.hex().upper().encode("ascii")


def _commands(writes):
    """Command bytes of written frames, ignoring the CS-41S FE fill."""
    commands = []
    for data in writes:
        frame = data.lstrip(b"\xfe")
        if len(frame) > 2:
            commands.append(frame[2])
    return commands


class FakeLegacyIcomSerial:
    def __init__(self, image):
        self.image = bytes(image)
        self.timeout = 1
        self.baudrate = 9600
        self._rx = bytearray()
        self.writes = []

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        # The radio skips extra FE bytes ahead of a frame (CS-41S sends 12).
        frame = data
        while frame.startswith(b"\xfe\xfe\xfe"):
            frame = frame[1:]
        if len(frame) < 5 or frame[:2] != b"\xfe\xfe":
            return len(data)
        command = frame[4]
        if command == 0xE0:
            self._rx.extend(_frame(0xEF, 0xEE, 0xE1, _model_payload()))
        elif command == 0xE2:
            for address in range(0, len(self.image), 16):
                chunk = self.image[address:address + 16]
                self._rx.extend(
                    _frame(
                        0xEF,
                        0xEE,
                        0xE4,
                        _legacy_data_payload(address, chunk),
                    )
                )
            self._rx.extend(_frame(0xEF, 0xEE, 0xE5, b"Icom Inc."))
        elif command == 0xE5:
            self._rx.extend(_frame(0xEF, 0xEE, 0xE6, b"\x00"))
        return len(data)

    def read(self, size=1):
        data = bytes(self._rx[:size])
        del self._rx[:size]
        return data

    def flush(self):
        pass

    def reset_input_buffer(self):
        self._rx.clear()

    def close(self):
        pass


class FakeIC41SWriteSerial:
    """Answers like the radio in the CS-41S write capture (UID 1297).

    The cable echoes every byte. E3 gets FB, every eighth E4 gets FB and
    E5 gets E6 <status>. The written records are kept by address.
    """

    def __init__(self, ack_clone_in=True, result=0x00, stop_after=None,
                 nak_after=None):
        self.timeout = 0.05
        self.baudrate = 9600
        self._rx = bytearray()
        self.writes = []
        self.sent = []  # (baud, bytes) for each write
        self.records = {}
        self.end_payload = None
        self.ack_clone_in = ack_clone_in
        self.result = result
        self.stop_after = stop_after
        self.nak_after = nak_after
        self._since_ack = 0

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        self.sent.append((self.baudrate, data))
        self._rx.extend(data)  # cable echo
        frame = data.lstrip(b"\xfe")
        if len(frame) < 3:
            return len(data)
        command = frame[2]
        payload = frame[3:-1]
        if command == 0xE0:
            self._rx.extend(_frame(0xEF, 0xEE, 0xE1, _model_payload()))
        elif command == 0xE3 and self.ack_clone_in:
            self._rx.append(0xFB)
        elif command == 0xE4:
            raw = bytes.fromhex(payload.decode("ascii"))
            address, size = struct.unpack(">HB", raw[:3])
            self.records[address] = raw[3:3 + size]
            self._since_ack += 1
            if self.nak_after is not None and \
                    len(self.records) >= self.nak_after:
                self._rx.append(0xFA)
                return len(data)
            if self.stop_after is not None and \
                    len(self.records) >= self.stop_after:
                return len(data)
            if self._since_ack == 8:
                self._since_ack = 0
                self._rx.append(0xFB)
        elif command == 0xE5:
            self.end_payload = payload
            self._rx.extend(_frame(0xEF, 0xEE, 0xE6, bytes((self.result,))))
        return len(data)

    def read(self, size=1):
        data = bytes(self._rx[:size])
        del self._rx[:size]
        return data

    def flush(self):
        pass

    def reset_input_buffer(self):
        self._rx.clear()

    def close(self):
        pass


class IcomIC41SDriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = _load_bridge().load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_class = cls.directory.get_radio("Icom_IC-41S")
        cls.driver = sys.modules[cls.radio_class.__module__]

    def _radio(self, records, include_zones=True):
        from chirp import memmap

        radio = self.radio_class(None)
        radio._mmap = memmap.MemoryMapBytes(
            _image(records, include_zones=include_zones)
        )
        radio.process_mmap()
        return radio

    def _radio_from_image(self, image):
        from chirp import memmap

        radio = self.radio_class(None)
        radio._mmap = memmap.MemoryMapBytes(image)
        radio.process_mmap()
        return radio

    def test_driver_is_registered_as_experimental_and_writable(self):
        self.assertEqual(self.radio_class.__name__, "IcomIC41SRadio")
        self.assertEqual(self.radio_class.get_model(), MODEL_ID)
        # The radio clones 0x0000-0x197F (owner captures, UIDs 1269/1271).
        self.assertEqual(self.radio_class._ranges, [(0, 0x1980, 16)])
        # Write follows the CS-41S capture (UID 1297) and EX2928E.exe.
        self.assertFalse(getattr(
            self.radio_class, "NEWCHIRP_WRITE_DISABLED", False))
        self.assertFalse(self.radio_class._can_hispeed)
        self.assertFalse(self.radio_class._raw_frames)
        prompts = self.radio_class.get_prompts()
        self.assertIn("experimental", prompts.experimental.lower())
        self.assertIn("not yet been confirmed", prompts.experimental)
        self.assertIn("alignment block", prompts.pre_upload)

    def test_serial_lines_and_wait_match_the_cs41s_capture(self):
        # CS-41S capture (UIDs 1269, 1271): SET_RTS, CLR_DTR, and the E1
        # identify reply begins ~320 ms after the E0 request.
        self.assertFalse(self.radio_class.WANTS_DTR)
        self.assertTrue(self.radio_class.WANTS_RTS)
        bridge = _load_bridge()
        self.assertGreaterEqual(
            bridge.serial_read_timeout(self.radio_class), 0.5
        )

        opened = {}

        class FakeSerial:
            def __init__(self, **kwargs):
                opened.update(kwargs)

            def open(self):
                opened["dtr"] = self.dtr
                opened["rts"] = self.rts

        import serial

        original = serial.Serial
        serial.Serial = FakeSerial
        try:
            bridge.open_serial(self.radio_class, "COM3")
        finally:
            serial.Serial = original
        self.assertIs(opened["dtr"], False)
        self.assertIs(opened["rts"], True)
        self.assertEqual(opened["timeout"], 1.0)
        self.assertEqual(opened["baudrate"], 9600)

    def test_reads_cps_channel_records_and_split_frequencies(self):
        radio = self._radio(
            [
                _record(
                    476425000,
                    477175000,
                    "CB-R01",
                    flags=0x70,
                ),
                _record(476450000, 476450000, "CALL"),
            ]
        )

        first = radio.get_memory(1)
        self.assertFalse(first.empty)
        self.assertEqual(first.freq, 476425000)
        self.assertEqual(first.duplex, "split")
        self.assertEqual(first.offset, 477175000)
        self.assertEqual(first.name, "CB-R01")

        second = radio.get_memory(2)
        self.assertEqual(second.freq, 476450000)
        self.assertEqual(second.duplex, "")
        self.assertEqual(second.offset, 0)
        self.assertEqual(second.name, "CALL")
        self.assertEqual(radio.get_features().memory_bounds, (1, 2))

    def test_reads_12_5_khz_uhf_cb_channels_exactly(self):
        """A real read stopped decoding channels 49-93 at 476.4375 MHz with
        "Unable to correct rounded frequency" (mailbox UID 1383). The
        radio stores whole hertz; the frequency is used as stored."""
        radio = self._radio(
            [
                _record(476437500, 476437500, ""),
                _record(476437500, 477187500, "CB-R41", flags=0x70),
                _record(477412500, 477412500, ""),
            ]
        )

        self.assertEqual(radio.get_memory(1).freq, 476437500)
        second = radio.get_memory(2)
        self.assertEqual(second.freq, 476437500)
        self.assertEqual(second.offset, 477187500)
        self.assertEqual(second.name, "CB-R41")
        self.assertEqual(radio.get_memory(3).freq, 477412500)

    def test_reads_image_without_zone_table(self):
        radio = self._radio(
            [_record(476500000, 476500000, "DIRECT")],
            include_zones=False,
        )
        self.assertEqual(radio._channel_start, 0x178)
        self.assertEqual(radio.get_memory(1).name, "DIRECT")

    def test_set_memory_updates_only_proven_channel_fields(self):
        from chirp import chirp_common

        radio = self._radio(
            [_record(476425000, 476425000, "OLD", tones=(0x8123, 0x8456))]
        )
        memory = chirp_common.Memory()
        memory.number = 1
        memory.freq = 476450000
        memory.duplex = "split"
        memory.offset = 477200000
        memory.mode = "FM"
        memory.name = "NEW"

        radio.set_memory(memory)

        restored = radio.get_memory(1)
        self.assertEqual(restored.freq, 476450000)
        self.assertEqual(restored.duplex, "split")
        self.assertEqual(restored.offset, 477200000)
        self.assertEqual(restored.name, "NEW")

        offset = radio._channel_start
        raw = radio._mmap[offset:offset + 22]
        self.assertEqual(raw[8:10], bytes.fromhex("8123"))
        self.assertEqual(raw[10:12], bytes.fromhex("8456"))
        self.assertEqual(struct.unpack("<H", raw[20:22])[0], 0x78)

    def test_empty_channel_preserves_count_and_disables_duplex(self):
        from chirp import chirp_common

        radio = self._radio(
            [_record(476425000, 477175000, "RPTR", flags=0xF0)]
        )
        memory = chirp_common.Memory()
        memory.number = 1
        memory.empty = True

        radio.set_memory(memory)

        self.assertTrue(radio.get_memory(1).empty)
        raw = radio._mmap[radio._channel_start:radio._channel_start + 22]
        self.assertEqual(struct.unpack(">I", raw[0:4])[0], 0)
        self.assertEqual(struct.unpack("<H", raw[20:22])[0], 0x90)

    def test_scan_skip_and_tx_inhibit_from_owner_backup(self):
        """Owner's CS-41S backup (mailbox UID 1479): bit 0x10 clear on the
        skipped emergency channels; TX top bit set on data channels 22/23."""
        radio = self._radio(
            [
                _record(476525000, 476525000, "", flags=0x48),
                _record(476525000, 477275000, "CB-R05", flags=0x60),
                _record(476950000, 0x80000000 | 476950000, "", flags=0x58),
                _record(476425000, 477175000, "CB-R01", flags=0x70),
            ]
        )
        before = radio._mmap.get_packed()

        skipped = radio.get_memory(1)
        self.assertEqual((skipped.skip, skipped.duplex), ("S", ""))
        self.assertEqual(radio.get_memory(2).skip, "S")
        data = radio.get_memory(3)
        self.assertEqual((data.duplex, data.skip, data.mode),
                         ("off", "", "NFM"))
        repeater = radio.get_memory(4)
        self.assertEqual((repeater.duplex, repeater.skip),
                         ("split", ""))

        for number in range(1, 5):
            radio.set_memory(radio.get_memory(number))
        self.assertEqual(radio._mmap.get_packed(), before)

    def test_scan_groups_follow_the_owner_test_and_move_with_channels(self):
        """Owner's IC-41S test (mailbox UID 1624): slots 91-93 are channel
        78 (Group + Priority), 79 (Priority) and 80 (no scan group); every
        other channel is in Open, Group and Priority. The CS-41S backup holds
        that as three bitmaps after the settings signature."""
        records = [_record(460000000 + 25000 * i, 460000000 + 25000 * i, "")
                   for i in range(96)]
        image = bytearray(_image(records))
        settings = image.find(SETTINGS_SIGNATURE)
        for offset, byte11 in ((0x20, 0xC7), (0x32, 0xE7), (0x44, 0xF7)):
            bitmap = bytearray(b"\xFF" * 16)
            bitmap[11] = byte11
            image[settings + offset:settings + offset + 16] = bitmap
        radio = self._radio_from_image(bytes(image))

        def groups(number):
            mem = radio.get_memory(number)
            return tuple(bool(mem.extra[key].value) for key in
                         ("scan_open", "scan_group", "scan_priority"))

        self.assertEqual(groups(90), (True, True, True))
        self.assertEqual(groups(91), (False, True, True))
        self.assertEqual(groups(92), (False, False, True))
        self.assertEqual(groups(93), (False, False, False))

        before = radio._mmap.get_packed()
        for number in range(1, 97):
            radio.set_memory(radio.get_memory(number))
        self.assertEqual(radio._mmap.get_packed(), before)

        # Inserting three channels shifts 91-93 to 94-96; their groups go
        # with them instead of staying on the old slot numbers.
        moved = [radio.get_memory(n) for n in (91, 92, 93)]
        for memory, number in zip(moved, (94, 95, 96)):
            memory.number = number
            radio.set_memory(memory)
        self.assertEqual(groups(94), (False, True, True))
        self.assertEqual(groups(95), (False, False, True))
        self.assertEqual(groups(96), (False, False, False))

        # A new channel with no scan-group values joins all three groups.
        fresh = radio.get_memory(91)
        fresh.extra = None
        radio.set_memory(fresh)
        self.assertEqual(groups(91), (True, True, True))

    def test_tx_off_and_skip_are_written(self):
        radio = self._radio([_record(476950000, 476950000, "DATA")])
        memory = radio.get_memory(1)
        memory.duplex = "off"
        memory.skip = "S"
        radio.set_memory(memory)

        raw = radio._mmap[radio._channel_start:radio._channel_start + 22]
        self.assertEqual(struct.unpack(">I", raw[4:8])[0],
                         0x80000000 | 476950000)
        # 0x20 shows the name "DATA"; it is not a duplex flag.
        self.assertEqual(struct.unpack("<H", raw[20:22])[0], 0x68)

        # Transmit can be turned back on for an ordinary channel.
        memory.freq = 476425000
        memory.duplex = ""
        memory.skip = ""
        radio.set_memory(memory)
        raw = radio._mmap[radio._channel_start:radio._channel_start + 22]
        self.assertEqual(struct.unpack(">I", raw[4:8])[0], 476425000)
        self.assertEqual(struct.unpack("<H", raw[20:22])[0], 0x78)

    def test_the_name_flag_follows_the_name(self):
        """Mailbox UID 1934: a write cleared 0x20 on named simplex channels
        and the radio stopped showing their names. The records are the ones
        in the owner's CS-41S backup (UID 1904)."""
        records = [
            _record(476425000, 476425000, "CB01Si", flags=0x78),
            _record(476425000, 477175000, "CB-R01", flags=0x70),
            _record(476525000, 477275000, "CB-R05", flags=0x60),
            _record(476500000, 476500000, "", flags=0x58),
            _record(476950000, 0x80000000 | 476950000, "", flags=0x48),
            _record(477400000, 477400000, "ROAD", flags=0x78),
        ]
        radio = self._radio(records)
        before = radio._mmap.get_packed()
        for number in range(1, len(records) + 1):
            radio.set_memory(radio.get_memory(number))
        after = radio._mmap.get_packed()
        size = 22 * len(records)
        start = radio._channel_start
        self.assertEqual(after[start:start + size], before[start:start + size])

        def flags(number):
            at = start + 22 * (number - 1) + 20
            return radio._mmap[at:at + 1][0]

        # A radio an older version wrote to: the text is there, the flag not.
        radio = self._radio([_record(476425000, 476425000, "CB01Si")])
        memory = radio.get_memory(1)
        self.assertEqual(memory.name, "CB01Si")
        radio.set_memory(memory)
        self.assertEqual(flags(1), 0x78)
        memory.name = ""
        radio.set_memory(memory)
        self.assertEqual(flags(1), 0x58)

        # An unnamed repeater is still a repeater.
        radio = self._radio([_record(476425000, 477175000, "", flags=0x50)])
        memory = radio.get_memory(1)
        self.assertEqual((memory.duplex, memory.offset), ("split", 477175000))
        radio.set_memory(memory)
        self.assertEqual(flags(1), 0x50)

    def test_transmit_stays_inhibited_on_channels_22_23_and_61_to_63(self):
        from chirp import chirp_common

        for freq, channel in [(476950000, "22"), (476975000, "23"),
                              (476937500, "61"), (476962500, "62"),
                              (476987500, "63")]:
            with self.subTest(channel=channel):
                radio = self._radio([_record(476425000, 476425000, "CH")])
                memory = radio.get_memory(1)
                memory.freq = freq
                memory.duplex = ""
                warnings = [p for p in radio.validate_memory(memory)
                            if isinstance(p, chirp_common.ValidationWarning)]
                self.assertTrue(any("channel %s" % channel in str(w)
                                    for w in warnings), warnings)
                radio.set_memory(memory)
                raw = radio._mmap[
                    radio._channel_start:radio._channel_start + 22]
                self.assertEqual(struct.unpack(">I", raw[4:8])[0],
                                 0x80000000 | freq)
                self.assertEqual(radio.get_memory(1).duplex, "off")

        # A repeater input split onto a forbidden channel is inhibited too.
        radio = self._radio([_record(476425000, 476425000, "CH")])
        memory = radio.get_memory(1)
        memory.duplex = "split"
        memory.offset = 476962500
        radio.set_memory(memory)
        raw = radio._mmap[radio._channel_start:radio._channel_start + 22]
        self.assertTrue(struct.unpack(">I", raw[4:8])[0] & 0x80000000)

        # Receive-only entries on those frequencies raise no warning.
        memory = radio.get_memory(1)
        memory.freq = 476950000
        memory.duplex = "off"
        self.assertFalse([p for p in radio.validate_memory(memory)
                          if "not allowed" in str(p)])

    def test_rejects_setting_out_of_band_frequency(self):
        from chirp import chirp_common, errors

        radio = self._radio([_record(476425000, 476425000, "TEST")])
        memory = chirp_common.Memory()
        memory.number = 1
        memory.freq = 146520000
        memory.mode = "FM"

        with self.assertRaises(errors.RadioError):
            radio.set_memory(memory)

    def test_icf_model_header_matches(self):
        self.assertTrue(
            self.radio_class.match_model(b"29280000\r\n", "radio.icf")
        )
        self.assertTrue(
            self.radio_class.match_model(b"29280000\r\n", "radio.ics")
        )
        self.assertFalse(
            self.radio_class.match_model(b"29290000\r\n", "radio.icf")
        )

    def test_icf_round_trip_preserves_channel_count_and_edit(self):
        radio = self._radio(
            [_record(476425000, 477175000, "BEFORE", flags=0x70)]
        )
        memory = radio.get_memory(1)
        memory.name = "AFTER"
        memory.offset = 477250000
        radio.set_memory(memory)

        with tempfile.NamedTemporaryFile(suffix=".icf") as output:
            radio.save_mmap(output.name)
            restored = self.radio_class(None)
            restored.load_mmap(output.name)

        restored_memory = restored.get_memory(1)
        self.assertEqual(restored.get_features().memory_bounds, (1, 1))
        self.assertEqual(restored_memory.name, "AFTER")
        self.assertEqual(restored_memory.duplex, "split")
        self.assertEqual(restored_memory.offset, 477250000)

    def test_initial_cps_extension_round_trips_as_icom_data(self):
        radio = self._radio(
            [_record(476425000, 476425000, "INITIAL")],
            include_zones=False,
        )

        with tempfile.NamedTemporaryFile(suffix=".ics") as output:
            radio.save_mmap(output.name)
            restored = self.radio_class(None)
            restored.load_mmap(output.name)

        self.assertEqual(restored.get_features().memory_bounds, (1, 1))
        self.assertEqual(restored.get_memory(1).name, "INITIAL")

    def test_clone_download_uses_legacy_icf_frames(self):
        image = _image(
            [_record(476425000, 477175000, "CLONE", flags=0x70)],
            size=0x1980)
        serial = FakeLegacyIcomSerial(image)
        radio = self.radio_class(serial)
        radio.status_fn = None

        radio.sync_in()

        memory = radio.get_memory(1)
        self.assertEqual(memory.freq, 476425000)
        self.assertEqual(memory.offset, 477175000)
        self.assertEqual(memory.name, "CLONE")
        commands = _commands(serial.writes)
        self.assertEqual(commands[:2], [0xE0, 0xE2])

    def test_download_accepts_the_radios_0x1980_byte_clone(self):
        # Both owner captures: the radio sends 408 16-byte E4 frames
        # (0x0000-0x197F) and then E5; CHIRP trims the image to that size.
        # The driver used to reject anything but the 0x7D80 CPS file size.
        image = _image(
            [_record(476425000, 476425000, "RADIO")], size=0x1980)
        serial = FakeLegacyIcomSerial(image)
        radio = self.radio_class(serial)
        radio.status_fn = None

        radio.sync_in()

        self.assertEqual(len(radio.get_mmap().get_packed()), 0x1980)
        self.assertEqual(radio.get_memory(1).name, "RADIO")

    def test_rejects_an_image_of_another_size(self):
        from chirp import errors, memmap

        radio = self.radio_class(None)
        radio._mmap = memmap.MemoryMapBytes(
            _image([_record(476425000, 476425000, "SHORT")], size=0x1000))
        with self.assertRaises(errors.InvalidDataError):
            radio.process_mmap()

    def test_requests_match_cs41s_identify_and_fill(self):
        # CS-41S Rev. 1.3 (Ghidra 2026-12-01): 12 FE bytes, then
        # FE FE EE EF E0 29 28 00 00 FD; E2 gets the same fill and model.
        image = _image([_record(476425000, 476425000, "CLONE")], size=0x1980)
        serial = FakeLegacyIcomSerial(image)
        radio = self.radio_class(serial)
        radio.status_fn = None

        radio.sync_in()

        fill = b"\xfe" * 12
        self.assertEqual(
            serial.writes[0],
            fill + bytes.fromhex("fefeeeefe029280000fd"))
        self.assertTrue(serial.writes[1].startswith(
            fill + bytes.fromhex("fefeeeefe2")))
        # E2 carries the model words the radio reported, as CS-41S ADJ
        # does at 9600 (capture UID 1271: E2 29 28 01 00).
        self.assertTrue(serial.writes[1].endswith(
            bytes.fromhex("29280100fd")))

    def test_radio_reporting_its_revision_is_read(self):
        """UID 1353: the radio answered E1 29 28 01 00 and NewChirp
        stopped with "I can't talk to this model"."""
        image = _image([_record(476425000, 476425000, "OWNER")], size=0x1980)
        radio = self.radio_class(FakeLegacyIcomSerial(image))
        radio.status_fn = None
        radio.sync_in()
        self.assertEqual(radio.get_memory(1).name, "OWNER")

    def test_another_icom_model_is_refused(self):
        from chirp import errors

        global RADIO_E1_PAYLOAD
        saved = RADIO_E1_PAYLOAD
        RADIO_E1_PAYLOAD = bytes.fromhex("33220001") + saved[4:]
        self.addCleanup(globals().__setitem__, "RADIO_E1_PAYLOAD", saved)
        image = _image([_record(476425000, 476425000, "OTHER")], size=0x1980)
        serial = FakeLegacyIcomSerial(image)
        radio = self.radio_class(serial)
        radio.status_fn = None
        with self.assertRaisesRegex(errors.RadioError,
                                    "did not identify as an IC-41S"):
            radio.sync_in()
        self.assertNotIn(0xE2, _commands(serial.writes))

    def test_upload_data_frames_have_no_extra_fill(self):
        serial = FakeIC41SWriteSerial()
        self._writer(serial).sync_out()

        for data in serial.writes:
            if len(data) > 4 and data[4] in (0xE4, 0xE5):
                self.assertTrue(data.startswith(b"\xfe\xfe\xee"))

    def test_edited_channel_is_written(self):
        from chirp import chirp_common

        serial = FakeIC41SWriteSerial()
        radio = self._writer(serial)
        memory = chirp_common.Memory()
        memory.number = 1
        memory.freq = 476450000
        memory.mode = "FM"
        memory.name = "UPLOAD"
        radio.set_memory(memory)

        radio.sync_out()

        written = b"".join(serial.records[a] for a in sorted(serial.records))
        self.assertEqual(written,
                         radio.get_mmap().get_packed()[0x0100:0x1980])
        self.assertIn(b"UPLOAD", written)

    def _writer(self, serial, image=None):
        from chirp import memmap

        radio = self.radio_class(serial)
        radio.status_fn = None
        radio._mmap = memmap.MemoryMapBytes(image or _image(
            [_record(476425000, 477175000, "SPLIT", flags=0x70)],
            size=0x1980))
        radio.process_mmap()
        return radio

    def test_write_sends_0x0100_to_0x197f_like_cs41s(self):
        # CS-41S capture (UID 1297): E3, 392 records 0x0100-0x197F in
        # groups of eight (FB after each), then E5 "Icom Inc.88" -> E6 00.
        image = bytearray(_image(
            [_record(476425000, 477175000, "SPLIT", flags=0x70)],
            size=0x1980))
        image[0:0x100] = bytes(range(256))  # alignment block
        serial = FakeIC41SWriteSerial()
        radio = self._writer(serial, bytes(image))

        radio.sync_out()

        self.assertEqual(sorted(serial.records),
                         list(range(0x0100, 0x1980, 16)))
        for address, data in serial.records.items():
            self.assertEqual(data, bytes(image[address:address + 16]))
        self.assertEqual(serial.end_payload, b"Icom Inc.88")
        commands = _commands(serial.writes)
        self.assertEqual(commands[:5], [0xE0, 0xE8, 0xE8, 0xE8, 0xE3])
        self.assertEqual(commands[-1], 0xE5)
        e3 = [d for d in serial.writes if _commands([d]) == [0xE3]][0]
        self.assertEqual(e3, b"\xfe" * 14 + bytes.fromhex(
            "eeefe329280000fd"))

    def test_write_preamble_matches_cs41s_byte_for_byte(self):
        # cs41WRITE.txt (UID 1297) port sessions 9-11 hold the high-speed
        # variant; the normal-speed one is FUN_00432f38 in EX2928E.exe:
        # 01 '2' '7' at 38400, 55 '0' '1' at 9600, 01 '2' '7' at 38400,
        # then E3 at 9600 with 12 FE of fill.
        serial = FakeIC41SWriteSerial()
        self._writer(serial).sync_out()

        e8 = [(baud, data) for baud, data in serial.sent
              if _commands([data]) == [0xE8]]
        self.assertEqual(e8, [
            (38400, b"\xfe" * 20 + bytes.fromhex(
                "eeefe8292800000132 37fd".replace(" ", ""))),
            (9600, bytes.fromhex("fefeeeefe829280000553031fd")),
            (38400, b"\xfe" * 20 + bytes.fromhex(
                "eeefe82928000001 3237fd".replace(" ", ""))),
        ])
        # Nothing but the preamble leaves at 38400.
        for baud, data in serial.sent:
            if _commands([data]) != [0xE8]:
                self.assertEqual(baud, 9600)
        self.assertEqual(serial.baudrate, 9600)
        # Never the ADJ program's alignment form (model words 2928 0100).
        for data in serial.writes:
            self.assertNotIn(bytes.fromhex("e829280100"), data)

    def test_end_frame_carries_the_frame_count(self):
        # EX2928E.exe formats the E5 suffix from its E4 frame counter:
        # 392 frames written -> 88, the radio's 408 frames read -> 98.
        self.assertEqual(self.driver._end_frame(392), b"Icom Inc.88")
        self.assertEqual(self.driver._end_frame(408), b"Icom Inc.98")

    def test_refused_data_group_stops_the_write(self):
        from chirp import errors

        serial = FakeIC41SWriteSerial(nak_after=8)
        radio = self._writer(serial)
        with mock.patch.object(self.driver, "ACK_TIMEOUT", 0.05):
            with self.assertRaises(errors.RadioError) as caught:
                radio.sync_out()

        self.assertIn("refused the data", str(caught.exception))
        self.assertEqual(len(serial.records), 8)
        self.assertNotIn(0xE5, _commands(serial.writes))

    def test_write_never_sends_the_alignment_block(self):
        serial = FakeIC41SWriteSerial()
        self._writer(serial).sync_out()

        self.assertFalse([a for a in serial.records if a < 0x0100])

    def test_unanswered_clone_in_writes_nothing(self):
        from chirp import errors

        serial = FakeIC41SWriteSerial(ack_clone_in=False)
        radio = self._writer(serial)
        with mock.patch.object(self.driver, "ACK_TIMEOUT", 0.05):
            with self.assertRaises(errors.RadioError) as caught:
                radio.sync_out()

        self.assertIn("nothing was written", str(caught.exception))
        self.assertEqual(serial.records, {})

    def test_missing_group_ack_stops_the_write(self):
        from chirp import errors

        serial = FakeIC41SWriteSerial(stop_after=16)
        radio = self._writer(serial)
        with mock.patch.object(self.driver, "ACK_TIMEOUT", 0.05):
            with self.assertRaises(errors.RadioError) as caught:
                radio.sync_out()

        self.assertIn("0x01F0", str(caught.exception))
        self.assertEqual(len(serial.records), 16)

    def test_rejected_clone_result_is_reported(self):
        from chirp import errors

        serial = FakeIC41SWriteSerial(result=0x01)
        with self.assertRaises(errors.RadioError) as caught:
            self._writer(serial).sync_out()

        self.assertIn("rejected", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
