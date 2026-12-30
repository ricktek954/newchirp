"""Offline tests for the CPS-derived KSUN UV125D driver."""

from collections import deque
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
        "newchirp_chirp_bridge_uv125d", ROOT / "scripts/chirp_bridge.py"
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

uv = sys.modules["newchirp.drivers.newchirp_ksun_uv125d"]

TUNING = 0x02
# Settings bytes set by the CPS for a new file (0x4232E6-0x4235A6).
SETTINGS = {
    0x40: 4, 0x41: 6, 0x42: 0, 0x43: 0x3F, 0x44: 8, 0x45: 0x84, 0x46: 0xA6,
    0x47: 0, 0x48: 0, 0x49: 0, 0x4A: 2, 0x4B: 4, 0x4C: 4, 0x4D: 0, 0x4E: 0,
    0x4F: 0x14, 0x50: 1, 0x51: 2, 0x52: 3, 0x53: 4, 0x54: 5, 0x55: 6,
    0x5C: 6, 0x5D: 5, 0x5E: 0,
}


def blank_image():
    image = bytearray(uv.MEM_SIZE)
    for number in range(1, uv.CHANNEL_COUNT + 1):
        start = uv.channel_offset(number)
        image[start:start + 24] = uv.EMPTY_RECORD
        start = uv.name_offset(number)
        image[start:start + 10] = b"\xFF" * 10
    for offset, value in SETTINGS.items():
        image[uv.SETTINGS_BASE + offset] = value
    for zone in range(10):
        start = uv.SETTINGS_BASE + 0x200 + zone * 16
        image[start:start + 12] = (b"Zone %d" % (zone + 1)).ljust(12, b"\0")
    for index, marker in enumerate(uv.MARKERS):
        image[index * 0x1000 + 0xFFF] = marker
    return image


def radio_for(image):
    radio = uv.KSUNUV125D(None)
    radio._mmap = memmap.MemoryMapBytes(bytes(image))
    radio.process_mmap()
    return radio


def channel(number, freq, **values):
    mem = chirp_common.Memory()
    mem.number, mem.freq, mem.mode = number, freq, "FM"
    mem.power = uv.POWER_LEVELS[2]
    for name, value in values.items():
        setattr(mem, name, value)
    return mem


class FakeRadio:
    """A UV125D as its CPS talks to it, with the pages out of order."""

    FIRST = 1
    LAST = 0x18

    def __init__(self, image, skip=(), locked=0, chunk=0x40):
        self.timeout = 0.05
        self.replies = deque()
        self.unlocked = self.identified = False
        self.locked = locked
        self.version = b"UV8F-000000" + (b"1" if chunk == 0x40 else b"2")
        self.identity_ok = True
        self.fail_write_at = None
        self.writes = []
        self.commands = []
        self.flash = bytearray(b"\xA5" * (0x1000 * (self.LAST + 1)))
        self.where = {}
        markers = [m for m in uv.MARKERS if m not in skip]
        for page, marker in zip(range(self.LAST, 0, -1), markers):
            index = uv.MARKERS.index(marker)
            self.where[marker] = page
            self.flash[page * 0x1000:(page + 1) * 0x1000] = image[
                index * 0x1000:(index + 1) * 0x1000
            ]
        self.where[TUNING] = 3
        self.flash[0x3FFF] = TUNING

    def reset_input_buffer(self):
        self.replies.clear()

    def flush(self):
        pass

    def read(self, size):
        return bytes(self.replies.popleft()
                     for _ in range(min(size, len(self.replies))))

    def write(self, data):
        data = bytes(data)
        self.commands.append(data)
        reply = b""
        if data == b"PSEARCH":
            reply = b"\x06UV8F000"
        elif data == b"PASSSTA":
            reply = b"P" + bytes(
                0xA5 if self.locked == n else 0 for n in (1, 2)
            )
        elif data == b"SYSINFO":
            reply = b"\x06"
        elif data[:1] == b"\x56" and data[3:] == b"\x0A\x0D":
            reply = b"\x56\x00\x0A" + b"0123456789"
        elif data == b"\x56\0\0\0\x04":
            reply = b"\x56\x04" + bytes((len(self.version),)) + self.version
        elif data == b"\x56\0\0\0\x0A":
            span = (self.FIRST << 12).to_bytes(4, "little") + (
                (self.LAST << 12) | 0xFFF
            ).to_bytes(4, "little")
            reply = b"\x56\x0A\x08" + span
        elif data == b"\xFF\xFF\xFF\xFF\x0C":
            self.unlocked = True
        elif data == b"PROGRUV":
            self.identified = self.unlocked and self.identity_ok
            reply = b"\x06" if self.identified else b""
        elif data == b"\x02":
            reply = b"\xFF" * 8
        elif data == b"\x06":
            reply = b"\x06"
        elif data[:1] == b"R" and self.identified:
            address, size = int.from_bytes(data[1:4], "little"), data[4]
            reply = data + self.flash[address:address + size]
        elif data[:1] == b"W" and self.identified:
            address = int.from_bytes(data[1:4], "little")
            assert len(data) == data[4] + 5
            if address == self.fail_write_at:
                reply = b"\x15"
            else:
                self.writes.append((address, data[5:]))
                self.flash[address:address + data[4]] = data[5:]
                reply = b"\x06"
        self.replies.extend(reply)
        return len(data)


class LayoutTest(unittest.TestCase):
    def test_channel_and_name_addresses_match_the_cps(self):
        # CPS image addresses, less the 0x3000 the driver leaves out.
        for number, record, name in (
            (1, 0x3040, 0x9000), (167, 0x3FD0, 0x9722), (168, 0x4000, 0x972D),
            (337, 0x4FD8, 0x9E70), (338, 0x5000, 0x9E7B),
            (372, 0x5330, 0x9FF1), (373, 0x5348, 0xA000),
            (1000, 0x8E40, 0xBAF5),
        ):
            self.assertEqual(uv.channel_offset(number) + 0x3000, record)
            self.assertEqual(uv.name_offset(number) + 0x3000, name)

    def test_no_channel_or_name_touches_a_marker_or_a_neighbour(self):
        used = set()
        for number in range(1, 1001):
            for start, size in (
                (uv.channel_offset(number), 24), (uv.name_offset(number), 10),
            ):
                span = set(range(start, start + size))
                self.assertFalse(span & used)
                self.assertFalse(any(a % 0x1000 == 0xFFF for a in span))
                used |= span

    def test_registered_and_detected(self):
        self.assertIs(directory.DRV_TO_RADIO["KSUN_UV125D"], uv.KSUNUV125D)
        self.assertTrue(uv.KSUNUV125D.match_model(bytes(blank_image()), "x"))
        self.assertFalse(uv.KSUNUV125D.match_model(bytes(uv.MEM_SIZE), "x"))


class ChannelTest(unittest.TestCase):
    def test_repeater_record_bytes(self):
        radio = radio_for(blank_image())
        radio.set_memory(channel(
            1, 145_500_000, name="GB3AB", duplex="-", offset=600_000,
            tmode="Tone", rtone=88.5,
        ))
        self.assertEqual(
            radio._record(1).hex(),
            "00005514" "00004914" "ffff" "8508" "0a" "00" "01" "00" "00"
            + "00" * 7,
        )
        mem = radio.get_memory(1)
        self.assertEqual(
            (mem.freq, mem.duplex, mem.offset, mem.tmode, mem.rtone, mem.name,
             mem.mode, str(mem.power), mem.skip),
            (145_500_000, "-", 600_000, "Tone", 88.5, "GB3AB", "FM", "High",
             ""),
        )

    def test_tones_round_trip(self):
        radio = radio_for(blank_image())
        for values in (
            dict(tmode="TSQL", ctone=254.1),
            dict(tmode="DTCS", dtcs=754, dtcs_polarity="NR"),
            dict(tmode="Cross", cross_mode="Tone->DTCS", rtone=67.0,
                 rx_dtcs=23, dtcs_polarity="NN"),
            dict(tmode="Cross", cross_mode="DTCS->Tone", dtcs=23,
                 ctone=100.0, dtcs_polarity="RN"),
            dict(tmode="Cross", cross_mode="->DTCS", rx_dtcs=31),
        ):
            radio.set_memory(channel(700, 433_000_000, **values))
            mem = radio.get_memory(700)
            for name, value in values.items():
                self.assertEqual(getattr(mem, name), value, (values, name))
        radio.set_memory(channel(700, 433_000_000, tmode="DTCS", dtcs=23,
                                 dtcs_polarity="NR"))
        # RX inverted at +8, TX normal at +10, as D023I and D023N.
        self.assertEqual(radio._record(700)[8:12].hex(), "23c02380")

    def test_every_channel_resaves_byte_for_byte(self):
        image = blank_image()
        samples = [
            bytes.fromhex("00505514 00904914 ffff 8508 e6 74 0e 21 05"),
            bytes.fromhex("00003243 00003243 54c7 5487 05 02 00 12 0f"),
            bytes.fromhex("00505014 ffffffff ffff ffff 88 00 01 00 00"),
            bytes.fromhex("00501811 ffffffff ffff ffff 0a 00 00 00 00"),
            # 3 is not a value the CPS writes; it must still be kept.
            bytes.fromhex("00505514 00505514 99ff 0000 3f 6f 7d ff ff"),
        ]
        for number in range(1, 1001):
            start = uv.channel_offset(number)
            sample = samples[number % len(samples)]
            image[start:start + 24] = sample + bytes(range(1, 8))
            start = uv.name_offset(number)
            image[start:start + 10] = (b"CH%d" % number).ljust(10, b"\0")
        radio = radio_for(image)
        for number in range(1, 1001):
            before = radio._record(number)
            radio.set_memory(radio.get_memory(number))
            self.assertEqual(radio._record(number), before, number)

    def test_receive_only(self):
        radio = radio_for(blank_image())
        radio.set_memory(channel(1, 118_500_000, duplex="off"))
        self.assertEqual(radio._record(1)[:8].hex(), "00008511ffffffff")
        radio.set_memory(channel(2, 446_000_000, duplex="off"))
        self.assertEqual(radio._record(2)[4:8].hex(), "00006044")
        self.assertEqual(radio._record(2)[12], 0x8A)
        self.assertEqual(radio.get_memory(2).duplex, "off")
        radio.set_memory(channel(2, 446_000_000))
        self.assertEqual(radio._record(2)[12], 0x0A)

    def test_limits(self):
        radio = radio_for(blank_image())
        for mem in (
            channel(1, 107_000_000, duplex="off"),
            channel(1, 118_500_000),
            channel(1, 561_000_000),
            channel(1, 145_501_000),
            channel(1, 145_500_000, duplex="split", offset=130_000_000),
        ):
            with self.assertRaises(errors.InvalidValueError):
                radio.set_memory(mem)
            self.assertTrue(any(
                isinstance(message, chirp_common.ValidationError)
                for message in radio.validate_memory(mem)
            ))
        self.assertTrue(radio.get_memory(1).empty)
        with self.assertRaises(errors.InvalidValueError):
            radio.set_memory(channel(1, 145_500_000, name="ELEVEN CHAR"))

    def test_extras_and_erase(self):
        radio = radio_for(blank_image())
        radio.set_memory(channel(5, 145_500_000, skip="S"))
        mem = radio.get_memory(5)
        for name, value in (
            ("fm_width", "Middle"), ("ptt_id", "Start and end"),
            ("busy_lock", True), ("scrambler", "Scrambler 2"),
            ("compander", True), ("tx_option", "Talk around"),
            ("hopping", True),
        ):
            mem.extra[name].value = value
        radio.set_memory(mem)
        self.assertEqual(radio._record(5)[12:15].hex(), "765202")
        mem.empty = True
        radio.set_memory(mem)
        self.assertEqual(radio._record(5), uv.EMPTY_RECORD)


class SettingsTest(unittest.TestCase):
    def _settings(self, radio):
        return {s.get_name(): s for g in radio.get_settings() for s in g}

    def test_cps_defaults(self):
        found = self._settings(radio_for(blank_image()))
        for name, value in (
            ("timeout", "60 seconds"), ("vox_delay", "1.1 seconds"),
            ("save", "1:3"), ("squelch_a", "4"), ("language", "English"),
            ("backlight_time", "8 seconds"), ("menu_exit", "20 seconds"),
            ("p1_short", "Monitor"), ("tk_long", "Scrambler"),
            ("brightness", "3"), ("zone_10", "Zone 10"), ("beep", "On"),
        ):
            self.assertEqual(str(found[name].value).rstrip(), value, name)
        total = sum(len(items) for _t, items in uv.SETTING_GROUPS) + 12
        self.assertEqual(len(found), total)

    def test_save_unchanged_keeps_every_byte(self):
        image = blank_image()
        image[0x9000:0x9100] = bytes((n * 37) & 0xFF for n in range(256))
        radio = radio_for(image)
        radio.set_settings(radio.get_settings())
        self.assertEqual(radio._packed(), bytes(image))

    def test_each_setting_changes_only_its_own_bits(self):
        items = {i[0]: i for _t, group in uv.SETTING_GROUPS for i in group}
        for name, (_n, _l, offset, options, shift, mask) in items.items():
            radio = radio_for(blank_image())
            before = radio._packed()
            settings = radio.get_settings()
            setting = next(
                s for g in settings for s in g if s.get_name() == name
            )
            target = next(o for o in options if o != str(setting.value))
            setting.value = target
            radio.set_settings(settings)
            after = radio._packed()
            changed = [i for i in range(len(after)) if after[i] != before[i]]
            self.assertEqual(changed, [0x9000 + offset], name)
            self.assertFalse(
                (after[changed[0]] ^ before[changed[0]]) & ~(mask << shift)
            )
            self.assertEqual(
                str(self._settings(radio)[name].value), target, name
            )


class CloneTest(unittest.TestCase):
    def _radio(self, pipe, image=None):
        radio = uv.KSUNUV125D(None)
        radio.pipe = pipe
        radio.status_fn = lambda _status: None
        if image is not None:
            radio._mmap = memmap.MemoryMapBytes(bytes(image))
        return radio

    def test_read_then_write_one_channel(self):
        for chunk in (0x40, 0x80):
            image = blank_image()
            pipe = FakeRadio(image, chunk=chunk)
            flash = bytes(pipe.flash)
            radio = self._radio(pipe)
            radio.sync_in()
            self.assertEqual(radio._packed(), bytes(image))
            self.assertEqual(pipe.writes, [])

            radio.set_memory(channel(400, 145_500_000, name="TEST"))
            radio.sync_out()
            self.assertTrue(all(len(d) == chunk for _a, d in pipe.writes))
            changed = {
                i for i in range(len(flash)) if flash[i] != pipe.flash[i]
            }
            record = pipe.where[0x18] * 0x1000 + uv.channel_offset(400) % 0x1000
            name = pipe.where[0x25] * 0x1000 + uv.name_offset(400) % 0x1000
            self.assertTrue(changed <= set(range(record, record + 24))
                            | set(range(name, name + 10)))
            # Neither the tuning page nor a page without a known marker.
            written = {address >> 12 for address, _data in pipe.writes}
            self.assertEqual(
                written, {pipe.where[marker] for marker in uv.MARKERS}
            )
            self.assertNotIn(pipe.where[TUNING], written)

    def test_optional_page_missing_is_never_written(self):
        pipe = FakeRadio(blank_image(), skip=(0x07,))
        radio = self._radio(pipe)
        radio.sync_in()
        radio.sync_out()
        self.assertEqual(len({a >> 12 for a, _d in pipe.writes}), 12)

    def test_missing_channel_page_stops_before_writing(self):
        pipe = FakeRadio(blank_image(), skip=(0x19,))
        for action in ("sync_in", "sync_out"):
            with self.assertRaisesRegex(errors.RadioError, "missing 19"):
                getattr(self._radio(pipe, blank_image()), action)()
        self.assertEqual(pipe.writes, [])

    def test_radio_without_its_last_channel_pages(self):
        """An owner's radio with 33 channels had no 1A and 1B (UID 1905)."""
        full = blank_image()
        pipe = FakeRadio(full, skip=(0x1A, 0x1B))
        radio = self._radio(pipe)
        radio.sync_in()
        self.assertEqual(radio.get_features().memory_bounds, (1, 677))
        self.assertTrue(uv.KSUNUV125D.match_model(radio._packed(), "x"))
        radio.set_memory(channel(677, 145_500_000, name="LAST"))
        for number in (678, 1000):
            with self.assertRaisesRegex(errors.InvalidValueError, "1 and 677"):
                radio.set_memory(channel(number, 145_500_000))
        radio.sync_out()
        self.assertEqual(
            {address >> 12 for address, _data in pipe.writes},
            {pipe.where[m] for m in uv.MARKERS if m not in (0x1A, 0x1B)},
        )
        again = self._radio(pipe)
        again.sync_in()
        self.assertEqual(again.get_memory(677).name, "LAST")

        # A file from a radio with every page is refused before a write.
        pipe = FakeRadio(full, skip=(0x1A, 0x1B))
        with self.assertRaisesRegex(errors.RadioError, "missing 1A, 1B"):
            self._radio(pipe, full).sync_out()
        self.assertEqual(pipe.writes, [])

    def test_name_pages_limit_the_channels_too(self):
        self.assertEqual(uv.usable_channels(uv.MARKERS), 1000)
        self.assertEqual(
            uv.usable_channels(set(uv.MARKERS) - {0x25, 0x26}), 372)
        self.assertEqual(uv.missing_markers({0x16, 0x24, 0x04}), [])
        self.assertEqual(uv.missing_markers({0x17, 0x24}), [0x04, 0x16])

    def test_password_lock_is_respected(self):
        # Reply byte 1 is the write lock, byte 2 the read lock.
        pipe = FakeRadio(blank_image(), locked=2)
        with self.assertRaisesRegex(errors.RadioError, "read lock"):
            self._radio(pipe).sync_in()
        pipe = FakeRadio(blank_image(), locked=1)
        with self.assertRaisesRegex(errors.RadioError, "write lock"):
            self._radio(pipe, blank_image()).sync_out()
        self.assertNotIn(b"PASWORD", pipe.commands)
        self.assertEqual(pipe.writes, [])

    def test_wrong_radio_is_refused(self):
        pipe = FakeRadio(blank_image())
        pipe.identity_ok = False
        with self.assertRaisesRegex(errors.RadioError, "did not identify"):
            self._radio(pipe, blank_image()).sync_out()
        self.assertEqual(pipe.writes, [])

    def test_write_error_stops_without_a_retry(self):
        pipe = FakeRadio(blank_image())
        pipe.fail_write_at = pipe.where[0x17] * 0x1000 + 0x80
        with self.assertRaisesRegex(errors.RadioError, "was busy"):
            self._radio(pipe, blank_image()).sync_out()
        self.assertEqual(len(pipe.writes), 64 + 2)


if __name__ == "__main__":
    unittest.main()
