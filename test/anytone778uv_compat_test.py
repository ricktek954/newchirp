"""Offline tests for the AnyTone 778UV family driver override."""

import importlib.util
from pathlib import Path
import sys
import unittest


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
IMAGE = SOURCE / "tests/images/AnyTone_778UV.img"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_anytone778uv",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class AnyTone778UVCompatTest(unittest.TestCase):
    """2026-12-06 report (mailbox UID 1289): channel 200 was marked in use
    but its record was all 0xFF, so every read said "Some channels couldn't
    be decoded" and the channel could not be written."""

    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(SOURCE),
            str(VENDOR),
            str(ROOT / "drivers"),
        )
        from chirp.drivers import anytone778uv

        cls.driver = anytone778uv

    def _radio_with_erased_used_channel(self, number):
        radio = self.directory.get_radio_by_image(str(IMAGE))
        record = radio._memobj.memory[number - 1]
        record.set_raw(b"\xff" * (record.size() // 8))
        status = radio._memobj.memory_status
        status.occupied_bitfield = self.driver.set_bitfield(
            status.occupied_bitfield, number - 1, True)
        return radio

    def _occupied(self, radio, number):
        return bool(self.driver.get_bitfield(
            radio._memobj.memory_status.occupied_bitfield, number - 1))

    def test_erased_record_marked_in_use_reads_as_empty(self):
        radio = self._radio_with_erased_used_channel(200)

        memory = radio.get_memory(200)

        self.assertTrue(memory.empty)
        self.assertEqual(memory.number, 200)

    def test_channel_list_has_no_undecoded_channel(self):
        radio = self._radio_with_erased_used_channel(200)

        channels, undecoded = self.bridge.list_channels(radio)[:2]

        self.assertEqual(undecoded, [])

    def test_next_write_clears_the_stale_in_use_bit(self):
        # Upload erases every unused slot; the erase clears the bit.
        radio = self._radio_with_erased_used_channel(200)
        self.assertTrue(self._occupied(radio, 200))

        radio.erase_memory(200)

        self.assertFalse(self._occupied(radio, 200))
        self.assertTrue(radio.get_memory(200).empty)

    def test_channel_can_be_programmed_again(self):
        from chirp import chirp_common

        radio = self._radio_with_erased_used_channel(200)
        memory = chirp_common.Memory()
        memory.number = 200
        memory.freq = 439_000_000
        memory.name = "RPT"
        radio.set_memory(memory)

        restored = radio.get_memory(200)
        self.assertFalse(restored.empty)
        self.assertEqual(restored.freq, 439_000_000)

    def test_other_damage_is_still_reported(self):
        # Only a fully erased record is treated as empty.
        from chirp import errors

        radio = self._radio_with_erased_used_channel(200)
        radio._memobj.memory[199].freq = 43900000
        with self.assertRaises(errors.UnsupportedToneError):
            radio.get_memory(200)


if __name__ == "__main__":
    unittest.main()


class _EchoingCable:
    """Echoes writes like the 778UV cable and answers PROGRAM / 0x02."""

    def __init__(self, stale=b""):
        self.buffer = bytearray(stale)
        self.resets = 0

    def reset_input_buffer(self):
        self.resets += 1
        self.buffer.clear()

    def write(self, data):
        self.buffer += data
        if data == b"PROGRAM":
            self.buffer += b"QX\x06"
        elif data == b"\x02":
            self.buffer += b"VERSION"

    def flush(self):
        pass

    def inWaiting(self):
        return len(self.buffer)

    def read(self, size=1):
        data = bytes(self.buffer[:size])
        del self.buffer[:size]
        return data


class AnyTone778UVHandshakeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        bridge.load_chirp(str(SOURCE), str(VENDOR), str(ROOT / "drivers"))
        from chirp.drivers import anytone778uv
        cls.driver = anytone778uv

    def test_stale_input_is_cleared_before_program(self):
        # Mailbox UID 1320: stale bytes ahead of the echoed PROGRAM.
        cable = _EchoingCable(stale=b"T^@^@^@^@^@^@^G^ST^")

        version = self.driver.enter_program_mode(cable)

        self.assertEqual(cable.resets, 1)
        self.assertEqual(version, b"VERSION")

    def test_stale_bytes_arriving_with_the_echo_are_ignored(self):
        cable = _EchoingCable()
        original = cable.write

        def write_with_late_noise(data):
            if data == b"PROGRAM":
                cable.buffer += b"T^@^ST^"
            original(data)

        cable.write = write_with_late_noise

        self.assertEqual(self.driver.enter_program_mode(cable), b"VERSION")

    def test_a_wrong_answer_is_still_refused(self):
        from chirp import errors

        cable = _EchoingCable()
        cable.write = lambda data: cable.buffer.extend(data + b"NO")

        with self.assertRaisesRegex(errors.RadioError, "No initial response"):
            self.driver.enter_program_mode(cable)

    def test_silent_radio_after_line_noise_is_retried(self):
        # Mailbox UID 1576: noise plus the echoed PROGRAM, no QX 06; the
        # radio answers the next PROGRAM.
        cable = _EchoingCable()
        original = cable.write
        calls = []

        def first_program_unanswered(data):
            if data == b"PROGRAM" and not calls:
                calls.append(data)
                cable.buffer += b"T^@^@^@^@^A^@^O^" + data
                return
            original(data)

        cable.write = first_program_unanswered

        self.assertEqual(self.driver.enter_program_mode(cable), b"VERSION")
        self.assertEqual(cable.resets, 2)

    def test_echo_only_says_the_radio_did_not_answer(self):
        # Mailbox UID 1578: the radio was hung; only the echo came back.
        from chirp import errors

        cable = _EchoingCable()
        writes = []

        def echo_only(data):
            writes.append(data)
            cable.buffer.extend(data)

        cable.write = echo_only

        with self.assertRaisesRegex(errors.RadioError, "did not answer"):
            self.driver.enter_program_mode(cable)
        self.assertEqual(writes, [b"PROGRAM"] * 3)
