"""Offline checks for IC-7100 unknown-mode handling."""

import importlib
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest import mock

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_ic7100",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _bcd(value, width):
    digits = "%0*d" % (width * 2, value)
    return bytes(int(digits[i:i + 2], 16) for i in range(0, len(digits), 2))


def _record(bank, channel, freq_hz, mode, name="", length=114):
    """Build an IC-7100 1A 00 payload (manual p. 20-16 indexes 1-114)."""
    data = bytearray(114)
    data[0:1] = _bcd(bank, 1)
    data[1:3] = _bcd(channel, 2)
    data[4:9] = _bcd(freq_hz, 5)[::-1]
    data[9] = mode
    data[10] = 0x01
    data[14:17] = _bcd(885, 3)
    data[17:20] = _bcd(885, 3)
    data[27:35] = b"CQCQCQ  "
    data[35:43] = b"W5ABC  B"
    data[43:51] = b"W5ABC  G"
    data[51:98] = data[4:51]
    data[98:114] = name.encode("ascii").ljust(16)
    return bytes(data[:length])


class FakeIC7100:
    """Minimal IC-7100 CI-V responder (no echo) for 1A 00 reads/writes."""

    def __init__(self, records):
        self.records = dict(records)
        self.writes = []
        self.out = bytearray()
        self.timeout = 1
        self.baudrate = 19200
        self.reject_writes = False
        self.truncate_reads = 0  # next N channel reads come back cut off

    def write(self, raw):
        raw = bytes(raw)
        if raw[:6] != b"\xfe\xfe\x88\xe0\x1a\x00":
            return
        payload = raw[6:-1]
        key = payload[:3]
        if len(payload) == 3:
            data = self.records.get(key, key + b"\xff")
            if self.truncate_reads and data[-1:] != b"\xff":
                self.truncate_reads -= 1
                data = data[:90]
            self.out += b"\xfe\xfe\xe0\x88\x1a\x00" + data + b"\xfd"
            return
        self.writes.append(payload)
        if self.reject_writes:
            self.out += b"\xfe\xfe\xe0\x88\xfa\xfd"
            return
        self.records[key] = payload
        self.out += b"\xfe\xfe\xe0\x88\xfb\xfd"

    def read(self, count):
        chunk = bytes(self.out[:count])
        del self.out[:count]
        return chunk


class IcomIC7100DriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.directory = bridge.load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_class = cls.directory.get_radio("Icom_IC-7100")
        cls.driver = importlib.import_module(cls.radio_class.__module__)
        from chirp import chirp_common

        cls.chirp_common = chirp_common

    def test_newchirp_driver_replaces_stock_ic7100(self):
        self.assertEqual(self.radio_class.__name__, "NewChirpIcom7100")
        self.assertEqual(
            self.radio_class.__module__,
            "newchirp.drivers.newchirp_icom_ic7100",
        )

    def test_unknown_and_reserved_mode_values_fall_back_to_fm(self):
        modes = self.driver._FallbackModes(
            self.driver.icomciv.IcomCIVRadio._MODES
        )

        self.assertEqual(modes[0x85], "FM")
        self.assertEqual(modes.last_unknown_index, 0x85)
        self.assertEqual(modes[11], "FM")
        self.assertEqual(modes.last_unknown_index, 11)
        self.assertEqual(modes[5], "FM")
        self.assertIsNone(modes.last_unknown_index)

    def test_opaque_mode_is_marked_immutable_and_explained(self):
        memory = self.chirp_common.Memory()
        memory.number = 7
        memory.comment = "Factory channel"

        self.driver._mark_opaque_mode(memory, 0x85)

        self.assertEqual(memory.mode, "FM")
        self.assertIn("mode", memory.immutable)
        self.assertIn("0x85", memory.comment)
        self.assertIn("cannot be uploaded", memory.comment)

    def test_upload_is_blocked_before_write_for_unknown_mode(self):
        key = b"\x01\x00\x08"
        radio, pipe = self._radio({key: _record(1, 8, 145_500_000, 0x85)})
        memory = self.chirp_common.Memory()
        memory.number = 7
        memory.mode = "FM"

        with mock.patch.object(
            self.driver.icomciv.Icom7100Radio,
            "set_memory",
        ) as stock_write:
            with self.assertRaisesRegex(
                self.driver.errors.InvalidValueError,
                "unsupported CI-V mode 0x85",
            ):
                self.radio_class.set_memory(radio, memory)

        stock_write.assert_not_called()
        self.assertEqual(pipe.writes, [])

    def _radio(self, records):
        pipe = FakeIC7100(records)
        return self.radio_class(pipe), pipe

    def test_dv_mode_byte_0x17_decodes_as_dv(self):
        key = b"\x01\x00\x01"
        radio, _pipe = self._radio(
            {key: _record(1, 1, 145_670_000, 0x17, "DSTAR SIMPLEX")}
        )
        memory = radio.get_memory(0)
        self.assertEqual(memory.mode, "DV")
        self.assertEqual(memory.freq, 145_670_000)
        self.assertEqual(memory.name, "DSTAR SIMPLEX")
        self.assertNotIn("mode", memory.immutable)
        self.assertEqual(radio._MODES.index("DV"), 0x17)
        self.assertNotIn("0x18", memory.comment)

    def test_known_modes_keep_their_bytes(self):
        modes = self.driver.IC7100_MODES
        for index, name in enumerate(
            ["LSB", "USB", "AM", "CW", "RTTY", "FM", "WFM", "CWR", "RTTYR"]
        ):
            self.assertEqual(modes[index], name)
        self.assertIsNone(modes[0x18])
        self.assertEqual(modes.count("DV"), 1)

    def test_cut_off_reply_is_read_again(self):
        # Mailbox UID 1580: every IC-7100 record is 114 data bytes (121 on
        # the wire); 90-byte replies came from a shared virtual CI-V port.
        key = b"\x01\x00\x02"
        radio, pipe = self._radio(
            {key: _record(1, 2, 7_200_002, 0x17, "NAME2")})
        pipe.truncate_reads = 2
        memory = radio.get_memory(1)
        self.assertEqual((memory.mode, memory.freq, memory.name.strip()),
                         ("DV", 7_200_002, "NAME2"))

    def test_reply_that_stays_cut_off_stops_the_read(self):
        key = b"\x01\x00\x02"
        radio, pipe = self._radio(
            {key: _record(1, 2, 7_200_002, 0x17, "NAME2")})
        pipe.truncate_reads = 3
        with self.assertRaisesRegex(
                self.driver.errors.RadioError,
                "cut-off record for channel 2 .90 of 114.*VSPE"):
            radio.get_memory(1)

    def test_write_never_sends_a_record_rebuilt_from_a_cut_off_reply(self):
        key = b"\x01\x00\x05"
        radio, pipe = self._radio(
            {key: _record(1, 5, 438_010_000, 0x17, "REPEATER B")})
        memory = radio.get_memory(4)
        pipe.truncate_reads = 3
        with self.assertRaisesRegex(
                self.driver.errors.RadioError, "Nothing was written"):
            radio.set_memory(memory)
        self.assertEqual(pipe.writes, [])

    def test_unchanged_dv_channel_round_trips_byte_for_byte(self):
        key = b"\x01\x00\x05"
        original = _record(1, 5, 438_010_000, 0x17, "REPEATER B")
        radio, pipe = self._radio({key: original})
        memory = radio.get_memory(4)
        radio.set_memory(memory)
        self.assertEqual(pipe.writes, [original])

    def test_dv_edit_keeps_call_signs_and_tx_block(self):
        key = b"\x01\x00\x05"
        original = _record(1, 5, 438_010_000, 0x17, "REPEATER B")
        template = _record(1, 102, 0, 0x05, "")
        template = template[:27] + b"\x00" * 24 + template[51:]
        radio, pipe = self._radio(
            {key: original, b"\x01\x01\x02": template}
        )
        memory = radio.get_memory(4)
        memory.freq = 438_020_000
        memory.name = "NEW NAME"
        radio.set_memory(memory)
        written = pipe.writes[-1]
        self.assertEqual(written[9], 0x17)
        self.assertEqual(written[10], 0x01)
        self.assertEqual(written[27:51], original[27:51])
        self.assertEqual(written[51:98], original[51:98])
        self.assertEqual(written[98:114], b"NEW NAME".ljust(16))
        self.assertEqual(radio.get_memory(4).freq, 438_020_000)

    def test_dv_write_forces_fixed_filter_without_mutating_caller(self):
        key = b"\x01\x00\x06"
        radio, pipe = self._radio(
            {key: _record(1, 6, 14_074_000, 0x01, "FT8")}
        )
        radio._records_template = None
        memory = radio.get_memory(5)
        for setting in memory.extra:
            if setting.get_name() == "filter":
                setting.value.set_value("Narrow")
        memory.mode = "DV"
        pipe.records[b"\x01\x01\x02"] = _record(1, 102, 0, 0x05)
        radio.set_memory(memory)
        written = pipe.writes[-1]
        self.assertEqual(written[9], 0x17)
        self.assertEqual(written[10], 0x01)
        filters = [s for s in memory.extra if s.get_name() == "filter"]
        self.assertEqual(str(filters[0].value), "Narrow")

    def test_rejected_write_is_reported(self):
        key = b"\x01\x00\x07"
        radio, pipe = self._radio(
            {key: _record(1, 7, 145_500_000, 0x17, "SIMPLEX")}
        )
        memory = radio.get_memory(6)
        pipe.reject_writes = True
        with self.assertRaisesRegex(
            self.driver.errors.RadioError, "rejected"
        ):
            radio.set_memory(memory)


if __name__ == "__main__":
    unittest.main()
