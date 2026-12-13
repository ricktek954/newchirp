"""Offline tests for the experimental Yaesu FTX-1 CAT driver."""

import importlib.util
from pathlib import Path
import re
import sys
import unittest


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_ftx1",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


# FTX-1 CAT reference: MR/MW P8 and CT P2 number the CTCSS modes differently.
MR_P8 = {"": "0", "TSQL": "1", "Tone": "2", "DTCS": "3"}
CT_P2 = {"": "0", "Tone": "1", "TSQL": "2", "DTCS": "3"}


class FakeFTX1Serial:
    def __init__(self, ack_ai=True):
        self.timeout = 0.35
        self.baudrate = 9600
        self._rx = bytearray()
        self.active = 1
        self.ack_ai = ack_ai
        self.reject_writes = False
        self.ignore_writes = False
        # CT and CN change only the main side's working state; AM stores it
        # in the selected memory (2026-12-12 report, mailbox UID 1442).
        self.working = None
        self.vfo_mode = False
        self.refuse_am_in_memory_mode = False
        self.commands = []
        self.memories = {
            1: {
                "freq": 146_940_000,
                "mode": "4",
                "shift": "2",
                "name": "146.94 RPT",
                "tmode": "TSQL",
                "ctcss": 22,
                "dcs": 0,
            },
            37: {
                "freq": 446_006_250,
                "mode": "B",
                "shift": "0",
                "name": "PMR 01",
                "tmode": "",
                "ctcss": 0,
                "dcs": 0,
            },
        }

    def _ack(self, text):
        self._rx.extend((text + ";").encode("ascii"))

    def _mr(self, number):
        record = self.memories.get(number)
        if record is None:
            self._ack("?")
            return
        self._ack(
            "MR%05i%09i+000000%s1%s00%s"
            % (
                number,
                record["freq"],
                record["mode"],
                MR_P8[record["tmode"]],
                record["shift"],
            )
        )

    def write(self, data):
        command = bytes(data).decode("ascii", errors="replace")
        self.commands.append(command)
        if command == "ID;":
            self._ack("ID0840")
        elif command == "AI0;":
            if self.ack_ai:
                self._ack("AI0")
        elif command == "MC0;":
            self._ack("MC0%05i" % self.active)
        elif re.fullmatch(r"MC0\d{5};", command):
            self.active = int(command[3:8])
            self.vfo_mode = False
            stored = self.memories.get(self.active)
            self.working = dict(stored) if stored else None
        elif command == "MA;":
            self.vfo_mode = True
            stored = self.memories.get(self.active)
            self.working = dict(stored) if stored else None
        elif command == "AM;":
            if self.working is None or (
                    self.refuse_am_in_memory_mode and not self.vfo_mode):
                self._ack("?")
            else:
                self.memories[self.active].update(
                    {key: self.working[key]
                     for key in ("tmode", "ctcss", "dcs")})
        elif re.fullmatch(r"MR\d{5};", command):
            self._mr(int(command[2:7]))
        elif re.fullmatch(r"MT\d{5};", command):
            number = int(command[2:7])
            record = self.memories.get(number)
            if record is None:
                self._ack("?")
            else:
                self._ack("MT%05i%s" % (number, record["name"]))
        elif re.fullmatch(r"CT0;", command):
            record = self.working or self.memories[self.active]
            self._ack("CT0%s" % CT_P2[record["tmode"]])
        elif re.fullmatch(r"CN0[01];", command):
            # CN reads take P1 and P2; the bare "CN0;" is refused.
            record = self.working or self.memories[self.active]
            key = "dcs" if command[3] == "1" else "ctcss"
            self._ack("CN0%s%03i" % (command[3], record[key]))
        elif re.fullmatch(r"CT0[0-3];", command):
            # Set commands are silent on a real FTX-1 (CAT reference).
            tmode = {v: k for k, v in CT_P2.items()}[command[3]]
            if self.working is not None:
                self.working["tmode"] = tmode
        elif re.fullmatch(r"CN0[01]\d{3};", command):
            key = "dcs" if command[3] == "1" else "ctcss"
            if self.working is not None:
                self.working[key] = int(command[4:7])
        elif re.fullmatch(r"MW\d{5}\d{9}[+-]\d{4}[01]{2}[0-9A-F]1[0-5]00[012];", command):
            number = int(command[2:7])
            # The radio refuses a zero frequency (mailbox UID 1308).
            if self.reject_writes or int(command[7:16]) == 0:
                self._ack("?")
                return len(data)
            if self.ignore_writes:
                return len(data)
            self.memories[number] = {
                "freq": int(command[7:16]),
                "mode": command[23],
                "shift": command[28],
                "name": self.memories.get(number, {}).get("name", ""),
                "tmode": {v: k for k, v in MR_P8.items()}[command[25]],
                "ctcss": 0,
                "dcs": 0,
            }
            if int(command[7:16]) == 0:
                del self.memories[number]
        elif re.fullmatch(r"MT\d{5}.{12};", command):
            number = int(command[2:7])
            if number in self.memories:
                self.memories[number]["name"] = command[7:-1].rstrip()
        else:
            self._ack("?")
        return len(data)

    @property
    def in_waiting(self):
        return len(self._rx)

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


class YaesuFTX1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_class = cls.directory.get_radio("Yaesu_FTX-1")

    def test_catalog_and_detection(self):
        serial = FakeFTX1Serial()
        self.assertIs(
            self.radio_class.detect_from_serial(serial),
            self.radio_class,
        )
        features = self.radio_class(serial).get_features()
        self.assertEqual(features.memory_bounds, (1, 999))
        self.assertEqual(features.valid_name_length, 12)

    def test_write_session_finds_the_cat_baud_itself(self):
        # Writes skip the bridge's detection; the driver probes ID; itself.
        class SlowCATSerial(FakeFTX1Serial):
            def write(self, data):
                if self.baudrate != 38400:
                    self.commands.append(bytes(data).decode("ascii", "replace"))
                    self._rx.extend(b"\x00\xfe\x78\x7e")
                    return len(data)
                return super().write(data)

        saved = self.radio_class._detected_baud
        self.addCleanup(setattr, self.radio_class, "_detected_baud", saved)
        self.radio_class._detected_baud = None
        serial = SlowCATSerial()
        self.radio_class(serial)
        self.assertEqual(serial.baudrate, 38400)

    def test_reads_frequencies_names_modes_and_tone(self):
        serial = FakeFTX1Serial()
        radio = self.radio_class(serial)
        first = radio.get_memory(1)
        self.assertEqual(first.freq, 146_940_000)
        self.assertEqual(first.name, "146.94 RPT")
        self.assertEqual(first.mode, "FM")
        self.assertEqual(first.duplex, "-")
        self.assertEqual(first.offset, 600_000)
        self.assertEqual(first.tmode, "TSQL")
        self.assertEqual(first.rtone, 141.3)
        self.assertEqual(first.ctone, 141.3)
        self.assertIn("MC0;", serial.commands)
        self.assertIn("MC000001;", serial.commands)
        self.assertNotIn("MC;", serial.commands)

        second = radio.get_memory(37)
        self.assertEqual(second.freq, 446_006_250)
        self.assertEqual(second.name, "PMR 01")
        self.assertEqual(second.mode, "NFM")
        self.assertFalse(second.empty)
        self.assertTrue(radio.get_memory(2).empty)

    def test_writes_memory_and_tag(self):
        serial = FakeFTX1Serial()
        radio = self.radio_class(serial)
        memory = radio.get_memory(37)
        memory.freq = 446_031_250
        memory.name = "PMR 06"
        memory.tmode = "Tone"
        memory.rtone = 123.0
        radio.set_memory(memory)

        stored = serial.memories[37]
        self.assertEqual(stored["freq"], 446_031_250)
        self.assertEqual(stored["name"], "PMR 06")
        self.assertEqual(stored["tmode"], "Tone")
        self.assertEqual(stored["ctcss"], 18)
        # MW P8 2 is "CTCSS ENC" (encode only); CT 1 is the same mode.
        self.assertIn("MW00037446031250+000000B12000;", serial.commands)
        self.assertIn("CT01;", serial.commands)

    def test_repeater_tones_round_trip(self):
        # Field report (1.0.82, mailbox UID 1206): three TSQL repeaters
        # read back with no tone. MW P8 had Tone and TSQL swapped, and the
        # read sent "CN0;", which the radio refuses (CN reads take P1 P2).
        serial = FakeFTX1Serial()
        radio = self.radio_class(serial)
        for number, freq, tmode, value in (
            (3, 146_940_000, "TSQL", 192.8),
            (4, 147_180_000, "Tone", 103.5),
            (5, 440_400_000, "DTCS", 23),
        ):
            memory = radio.get_memory(number)
            memory.empty = False
            memory.freq = freq
            memory.mode = "FM"
            memory.duplex = "+"
            memory.offset = 600_000
            memory.tmode = tmode
            if tmode == "DTCS":
                memory.dtcs = value
            else:
                memory.rtone = memory.ctone = value
            radio.set_memory(memory)
            again = radio.get_memory(number)
            self.assertEqual(again.tmode, tmode)
            if tmode == "DTCS":
                self.assertEqual(again.dtcs, value)
            else:
                self.assertEqual(again.rtone, value)
        self.assertIn("MW00003146940000+000000411001;", serial.commands)
        self.assertNotIn("CN0;", serial.commands)
        self.assertIn("CN00;", serial.commands)
        self.assertIn("CN01;", serial.commands)

    def test_tones_are_stored_with_am(self):
        # Field report (macOS 1.0.92, mailbox UID 1442): MC+CT+CN changed
        # only the working state, so 88.5, 100.0 and 192.8 all read back as
        # the radio's 100.0 default after a power cycle.
        for refuse in (False, True):
            serial = FakeFTX1Serial()
            serial.refuse_am_in_memory_mode = refuse
            radio = self.radio_class(serial)
            for number, freq, duplex, tone in (
                (1, 440_400_000, "+", 88.5),
                (2, 147_040_000, "+", 100.0),
                (3, 146_940_000, "-", 192.8),
            ):
                memory = radio.get_memory(number)
                memory.empty = False
                memory.freq = freq
                memory.mode = "FM"
                memory.duplex = duplex
                memory.tmode = "TSQL"
                memory.rtone = memory.ctone = tone
                memory.name = "RPT%i" % number
                radio.set_memory(memory)
            serial.working = None
            for number, tone in ((1, 88.5), (2, 100.0), (3, 192.8)):
                again = radio.get_memory(number)
                self.assertEqual((again.tmode, again.rtone), ("TSQL", tone))
                self.assertEqual(again.name, "RPT%i" % number)
            self.assertIn("AM;", serial.commands)
            self.assertEqual("MA;" in serial.commands, refuse)

    def test_tone_the_radio_does_not_keep_fails_the_write(self):
        class NoStore(FakeFTX1Serial):
            def write(self, data):
                if bytes(data) == b"AM;":
                    self.commands.append("AM;")
                    return len(data)
                return super().write(data)

        serial = NoStore()
        radio = self.radio_class(serial)
        memory = radio.get_memory(2)
        memory.empty = False
        memory.freq = 147_040_000
        memory.mode = "FM"
        memory.tmode = "Tone"
        memory.rtone = 127.3
        from chirp import errors

        with self.assertRaises(errors.RadioError) as raised:
            radio.set_memory(memory)
        self.assertIn("kept tone", str(raised.exception))

    def test_write_does_not_wait_for_set_answers(self):
        # Field report (1.0.79, mailbox UID 1107): ID answered, AI0 and MW
        # were silent, and NewChirp gave up on "No response to MW".
        serial = FakeFTX1Serial(ack_ai=False)
        radio = self.radio_class(serial)
        memory = radio.get_memory(2)
        memory.empty = False
        memory.freq = 7_000_000
        memory.mode = "LSB"
        memory.name = "40M"
        radio.set_memory(memory)
        self.assertEqual(serial.memories[2]["freq"], 7_000_000)
        self.assertEqual(serial.memories[2]["name"], "40M")
        self.assertIn("MW00002007000000+000000110000;", serial.commands)

    def test_repeater_offset_stays_out_of_clarifier_field(self):
        serial = FakeFTX1Serial()
        radio = self.radio_class(serial)
        memory = radio.get_memory(1)
        memory.freq = 146_760_000
        memory.duplex = "-"
        memory.offset = 600_000
        radio.set_memory(memory)
        writes = [c for c in serial.commands if c.startswith("MW")]
        self.assertEqual(writes, ["MW00001146760000+000000411002;"])
        again = radio.get_memory(1)
        self.assertEqual((again.freq, again.duplex, again.offset),
                         (146_760_000, "-", 600_000))

    def test_rejected_write_is_reported(self):
        serial = FakeFTX1Serial()
        radio = self.radio_class(serial)
        memory = radio.get_memory(37)
        memory.freq = 446_031_250
        serial.reject_writes = True
        with self.assertRaisesRegex(Exception, "rejected CAT command MW"):
            radio.set_memory(memory)
        serial.reject_writes = False
        serial.ignore_writes = True
        with self.assertRaisesRegex(Exception, "did not read back"):
            radio.set_memory(memory)

    def test_stored_channel_is_kept_and_reported_not_erased(self):
        # 2026-12-06 report (mailbox UID 1308): the radio answered "?;" to
        # MW with frequency 0 and the write stopped at the first empty CSV
        # slot. There is no CAT erase, so the channel stays and the error
        # is marked for the bridge to report.
        from chirp import errors

        serial = FakeFTX1Serial()
        radio = self.radio_class(serial)
        memory = radio.get_memory(37)
        memory.empty = True
        with self.assertRaises(errors.RadioError) as caught:
            radio.set_memory(memory)

        self.assertTrue(caught.exception.newchirp_delete_refused)
        self.assertEqual(caught.exception.channel_name, "PMR 01")
        self.assertIn("channel 37", str(caught.exception))
        self.assertFalse([c for c in serial.commands if c.startswith("MW")])
        self.assertEqual(radio.get_memory(37).freq, 446_006_250)

    def test_clearing_an_empty_slot_sends_nothing(self):
        serial = FakeFTX1Serial()
        radio = self.radio_class(serial)
        memory = radio.get_memory(38)
        self.assertTrue(memory.empty)
        radio.set_memory(memory)

        self.assertFalse([c for c in serial.commands if c.startswith("MW")])

    def test_live_write_continues_past_a_channel_it_cannot_erase(self):
        from chirp import chirp_common

        serial = FakeFTX1Serial()
        live = self.radio_class(serial)
        adapter = self.bridge.headless_live_adapter(live)
        adapter.status_fn = None
        adapter._features = live.get_features()
        adapter._features.memory_bounds = (36, 39)
        for number in range(36, 40):
            adapter.set_memory(chirp_common.Memory(number, empty=True))
        target = live.get_memory(37)
        target.number = 39
        target.name = "NEW"
        adapter.set_memory(target)

        adapter.sync_out()

        self.assertEqual([e["location"] for e in adapter.delete_refused],
                         [37])
        self.assertTrue(adapter.delete_refused[0]["deleteRefused"])
        self.assertEqual(serial.memories[39]["freq"], 446_006_250)

    def test_accepts_silent_ai0_after_valid_identification(self):
        radio = self.radio_class(FakeFTX1Serial(ack_ai=False))
        memory = radio.get_memory(37)
        self.assertEqual(memory.freq, 446_006_250)
        self.assertEqual(memory.name, "PMR 01")


if __name__ == "__main__":
    unittest.main()
