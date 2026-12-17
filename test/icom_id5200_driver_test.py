"""Offline tests for the experimental, read-only Icom ID-5200 driver.

The images here are synthetic: they follow the CS-5200 1.02 layout recorded
in docs/ICOM_ID5200_PROTOCOL.md and contain no owner data.
"""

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
MODEL_ID = b"\x45\x37\x00\x01"
IMAGE_SIZE = 0x3F7C0
RECORD = 50
MEMORY_BASE = 0x51
CALL_BASE = 0xD729
GROUP_TABLE = 0x3A680
CHANNEL_NEXT = 0x3ADEC
GROUP_SLOT_EMPTY = 0x3B5BC
GROUP_HEAD = 0x3BAD0
SKIP_FLAGS = 0x3BD57
PSKIP_FLAGS = 0x3BDD4
EMPTY_FLAGS = 0x3BE51


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_icom_id5200",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _set_bit(image, base, index, value):
    mask = 1 << (index & 7)
    if value:
        image[base + (index >> 3)] |= mask
    else:
        image[base + (index >> 3)] &= ~mask & 0xFF


def _record(freq, offset=0, *, mode=0, duplex=0, step=0, squelch=0,
            code=0, rtone=8, ctone=8, dtcs=0, name=b"", calls=None):
    record = bytearray(RECORD)
    record[0:4] = freq.to_bytes(4, "little")
    record[4:8] = offset.to_bytes(4, "little")
    record[9] = (mode << 4) | duplex
    record[10] = step
    record[11] = squelch
    record[12] = code
    if calls is None:
        record[13] = rtone
        record[14] = ctone
        record[15] = dtcs
        record[16:18] = (228).to_bytes(2, "little")
    else:
        from chirp.drivers import icf

        for start, call in zip((13, 20, 27), calls):
            record[start:start + 7] = bytes(
                icf.warp_byte_size(call.ljust(8), 8, 7)
            )
    record[34:50] = name.ljust(16, b" ")
    return bytes(record)


def _blank_image():
    """A CS-5200-shaped image: no channels, one empty group chain."""
    image = bytearray(b"\xFF" * IMAGE_SIZE)
    image[-16:] = b"IcomCloneFormat3"
    for channel in range(1000):
        image[CHANNEL_NEXT + channel * 2:CHANNEL_NEXT + channel * 2 + 2] = (
            b"\xFF\xFF")
    for group in range(100):
        entry = GROUP_TABLE + group * 19
        image[entry] = group + 1 if group < 99 else 0xFF
        image[entry + 1:entry + 3] = b"\xFF\xFF"
        image[entry + 3:entry + 19] = b" " * 16
    image[GROUP_HEAD] = 0
    for call in range(4):
        start = CALL_BASE + call * RECORD
        freq = 146_520_000 if call < 2 else 446_000_000
        image[start:start + RECORD] = _record(freq, name=b"FM Call CH")
    return image


def _add_channel(image, channel, record, *, skip=""):
    start = MEMORY_BASE + channel * RECORD
    image[start:start + RECORD] = record
    _set_bit(image, EMPTY_FLAGS, channel, False)
    _set_bit(image, SKIP_FLAGS, channel, skip in ("S", "P"))
    _set_bit(image, PSKIP_FLAGS, channel, skip == "P")


def _link_group(image, position, group, channels, empty_slots=()):
    """Chain channels into a group; slots listed in empty_slots stay unused."""
    entry = GROUP_TABLE + group * 19
    image[entry + 1:entry + 3] = channels[0].to_bytes(2, "little")
    for current, following in zip(channels, channels[1:] + [0xFFFF]):
        image[CHANNEL_NEXT + current * 2:CHANNEL_NEXT + current * 2 + 2] = (
            following.to_bytes(2, "little"))
    bitmap = GROUP_SLOT_EMPTY + position * 13
    for slot in range(100):
        _set_bit(image, bitmap, slot, True)
    slot = 0
    for _channel in channels:
        while slot in empty_slots:
            slot += 1
        _set_bit(image, bitmap, slot, False)
        slot += 1


def _frame(source, destination, command, payload=b""):
    return (
        b"\xfe\xfe"
        + bytes((source, destination, command))
        + bytes(payload)
        + b"\xfd"
    )


def _model_payload():
    data = bytearray(49)
    data[:4] = MODEL_ID
    data[5] = 3
    data[6:22] = b"ID-5200 TEST    "
    data[35:49] = b"00000000000000"
    return bytes(data)


def _data_payload(address, data):
    prefix = struct.pack(">IB", address, len(data))
    checksum = (-sum(prefix + data)) & 0xFF
    raw = prefix + data + bytes((checksum,))
    escaped = bytearray()
    for byte in raw:
        if byte > 0xF9:
            escaped.extend((0xFF, byte & 0x0F))
        else:
            escaped.append(byte)
    return bytes(escaped)


class FakeIcomSerial:
    """Answers like the radio: wire data is the image with high bits flipped."""

    def __init__(self, image, model=MODEL_ID):
        self.wire = bytes(byte ^ 0x80 for byte in image)
        self.model = model
        self.timeout = 1
        self.baudrate = 9600
        self._rx = bytearray()
        self.writes = []

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        start = data.rfind(b"\xfe\xfe")
        if start < 0 or len(data) < start + 5:
            return len(data)
        command = data[start + 4]
        if command == 0xE0:
            payload = bytearray(_model_payload())
            payload[:4] = self.model
            self._rx.extend(_frame(0xEF, 0xEE, 0xE1, payload))
        elif command == 0xE2:
            for address in range(0, len(self.wire), 64):
                chunk = self.wire[address:address + 64]
                self._rx.extend(
                    _frame(0xEF, 0xEE, 0xE4, _data_payload(address, chunk))
                )
            self._rx.extend(_frame(0xEF, 0xEE, 0xE5, b"Icom Inc.8E"))
        return len(data)

    def read(self, size=1):
        if not self._rx:
            return b""
        data = bytes(self._rx[:size])
        del self._rx[:size]
        return data

    def flush(self):
        pass

    def reset_input_buffer(self):
        self._rx.clear()

    def close(self):
        pass


class IcomId5200DriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = _load_bridge().load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_class = cls.directory.get_radio("Icom_ID-5200")

    def _radio(self, image):
        from chirp import memmap

        radio = self.radio_class(None)
        radio._mmap = memmap.MemoryMapBytes(bytes(image))
        radio.process_mmap()
        return radio

    def test_registered_as_experimental_read_only(self):
        self.assertEqual(self.radio_class.__name__, "IcomID5200Radio")
        self.assertTrue(self.radio_class.NEWCHIRP_WRITE_DISABLED)
        self.assertFalse(self.radio_class._can_hispeed)
        self.assertEqual(self.radio_class.BAUD_RATE, 9600)
        prompts = self.radio_class.get_prompts()
        self.assertIn("experimental", prompts.experimental.lower())
        self.assertIn("read-only", prompts.pre_download)

    def test_download_checks_model_and_flips_high_bit(self):
        image = _blank_image()
        _add_channel(image, 0, _record(146_940_000, 600_000, duplex=2,
                                       name=b"REPEATER"))
        serial = FakeIcomSerial(image)
        radio = self.radio_class(serial)
        radio.status_fn = None

        radio.sync_in()

        self.assertEqual(radio._mmap.get_packed(), bytes(image))
        memory = radio.get_memory(0)
        self.assertEqual(memory.freq, 146_940_000)
        self.assertEqual(memory.name, "REPEATER")
        self.assertTrue(any(frame.find(b"\xe2" + MODEL_ID) > 0
                            for frame in serial.writes))
        self.assertFalse(any(b"\xfe\xfe\xee\xef\xe3" in frame
                             for frame in serial.writes))

    def test_download_refuses_other_model(self):
        serial = FakeIcomSerial(_blank_image(), model=b"\x34\x84\x00\x01")
        radio = self.radio_class(serial)
        radio.status_fn = None
        with self.assertRaisesRegex(Exception, "can't talk"):
            radio.sync_in()

    def test_unknown_image_size_or_marker_is_rejected(self):
        with self.assertRaisesRegex(Exception, "debug log"):
            self._radio(_blank_image()[:-64])
        image = _blank_image()
        image[-16:] = b"\x00" * 16
        with self.assertRaisesRegex(Exception, "IcomCloneFormat3"):
            self._radio(image)

    def test_analog_fields(self):
        image = _blank_image()
        # DUP+, TSQL 100.0 / 118.8, 12.5 kHz step, Skip.
        _add_channel(image, 0, _record(
            147_000_000, 600_000, duplex=2, step=0x05, squelch=2,
            rtone=12, ctone=17, name=b"TSQL"), skip="S")
        # DUP-, DTCS 2 (stored code 3), polarity TN-RR (stored 2), PSkip.
        _add_channel(image, 1, _record(
            442_100_000, 5_000_000, duplex=1, step=0x08, squelch=3,
            code=2, dtcs=4, name=b"DTCS"), skip="P")
        # TSQL-R is stored as 4, AM-N, Auto step, stale offset ignored.
        _add_channel(image, 2, _record(
            127_500_000, 600_000, mode=3, step=0x0E, squelch=4))
        # Cross Tone(T)/DTCS(R), FM-N.
        _add_channel(image, 3, _record(
            146_520_000, mode=1, squelch=7, rtone=8, dtcs=10, code=1))
        radio = self._radio(image)

        first = radio.get_memory(0)
        self.assertEqual((first.freq, first.duplex, first.offset),
                         (147_000_000, "+", 600_000))
        self.assertEqual(first.tuning_step, 12.5)
        self.assertEqual(first.tmode, "TSQL")
        self.assertEqual(first.rtone, 100.0)
        self.assertEqual(first.ctone, 118.8)
        self.assertEqual(first.skip, "S")
        self.assertEqual(first.mode, "FM")
        self.assertEqual(first.name, "TSQL")

        second = radio.get_memory(1)
        self.assertEqual((second.duplex, second.offset), ("-", 5_000_000))
        self.assertEqual(second.tuning_step, 25.0)
        self.assertEqual(second.tmode, "DTCS")
        self.assertEqual(second.dtcs, 32)
        self.assertEqual(second.dtcs_polarity, "NR")
        self.assertEqual(second.skip, "P")

        third = radio.get_memory(2)
        self.assertEqual(third.mode, "NAM")
        self.assertEqual(third.duplex, "")
        self.assertEqual(third.offset, 0)
        self.assertEqual(third.tmode, "")
        extras = {s.get_name(): str(s.value) for s in third.extra}
        self.assertEqual(extras["tuning_step_auto"], "Auto")

        fourth = radio.get_memory(3)
        self.assertEqual(fourth.mode, "NFM")
        self.assertEqual(fourth.tmode, "Cross")
        self.assertEqual(fourth.cross_mode, "Tone->DTCS")
        self.assertEqual(fourth.rtone, 88.5)
        self.assertEqual(fourth.dtcs, 54)
        self.assertEqual(fourth.dtcs_polarity, "RN")

    def test_dstar_fields(self):
        image = _blank_image()
        _add_channel(image, 5, _record(
            145_375_000, mode=4, step=0x05, squelch=2, code=12,
            name=b"DV SIMPLEX",
            calls=("CQCQCQ", "W1ABC  B", "W1ABC  G")))
        radio = self._radio(image)
        memory = radio.get_memory(5)
        self.assertEqual(memory.mode, "DV")
        self.assertEqual(memory.dv_urcall, "CQCQCQ")
        self.assertEqual(memory.dv_rpt1call, "W1ABC  B")
        self.assertEqual(memory.dv_rpt2call, "W1ABC  G")
        self.assertEqual(memory.dv_code, 12)
        extras = {s.get_name(): str(s.value) for s in memory.extra}
        self.assertEqual(extras["digital_squelch"], "CSQL")

    def test_empty_flags_and_call_channels(self):
        image = _blank_image()
        radio = self._radio(image)
        self.assertTrue(radio.get_memory(0).empty)
        self.assertTrue(radio.get_memory(999).empty)
        call = radio.get_memory("430-C2")
        self.assertEqual(call.freq, 446_000_000)
        self.assertEqual(call.name, "FM Call CH")
        self.assertEqual(radio.get_features().memory_bounds, (0, 999))

    def test_groups_follow_cs5200_chains_and_slot_bitmaps(self):
        image = _blank_image()
        for channel in (4, 9, 7):
            _add_channel(image, channel, _record(146_000_000 + channel))
        _link_group(image, 0, 0, [9, 4], empty_slots=(0,))
        _link_group(image, 1, 1, [7])
        image[GROUP_TABLE + 3:GROUP_TABLE + 19] = b"LOCAL RPTRS     "
        radio = self._radio(image)

        model = radio.get_bank_model()
        groups = model.get_mappings()
        self.assertEqual(groups[0].get_name(), "LOCAL RPTRS")
        self.assertEqual(groups[1].get_name(), "Group 01")
        self.assertEqual(
            [m.number for m in model.get_mapping_memories(groups[0])],
            [4, 9])
        nine = radio.get_memory(9)
        self.assertEqual(model.get_memory_index(nine, groups[0]), 1)
        four = radio.get_memory(4)
        self.assertEqual(model.get_memory_index(four, groups[0]), 2)
        seven = radio.get_memory(7)
        self.assertEqual(model.get_memory_mappings(seven)[0].get_index(),
                         "01")
        extras = {s.get_name(): str(s.value) for s in seven.extra}
        self.assertEqual((extras["group"], extras["group_channel"]),
                         ("01", "00"))

    def test_writes_are_refused(self):
        image = _blank_image()
        _add_channel(image, 0, _record(146_520_000))
        radio = self._radio(image)
        with self.assertRaisesRegex(Exception, "read-only"):
            radio.set_memory(radio.get_memory(0))
        radio.pipe = FakeIcomSerial(image)
        with self.assertRaisesRegex(Exception, "read-only"):
            radio.sync_out()
        self.assertEqual(radio.pipe.writes, [])

    def test_cs5200_icf_file_is_detected(self):
        image = _blank_image()
        _add_channel(image, 0, _record(146_520_000, name=b"ICF"))
        lines = ["45370001", "#Comment=", "#MapRev=3", "#EtcData=00008001"]
        for address in range(0, len(image), 32):
            lines.append("%08X20%s" % (
                address, image[address:address + 32].hex().upper()))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ID5200.icf"
            path.write_text("\r\n".join(lines) + "\r\n")
            radio = self.directory.get_radio_by_image(str(path))
        self.assertEqual(type(radio).__name__, "IcomID5200Radio")
        self.assertEqual(radio.get_memory(0).name, "ICF")


if __name__ == "__main__":
    unittest.main()
