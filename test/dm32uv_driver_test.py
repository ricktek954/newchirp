"""Offline checks for NewChirp's DM-32UV handshake retries."""

from collections import deque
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
        "newchirp_chirp_bridge_dm32uv",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class _SequenceSerial:
    def __init__(self, responses):
        self.timeout = 0.5
        self.responses = deque(responses)
        self.writes = []

    def reset_input_buffer(self):
        pass

    def write(self, data):
        self.writes.append(bytes(data))

    def read(self, size):
        if not self.responses:
            return b""
        response = self.responses.popleft()
        return response[:size]


class _AnswerPerWriteSerial(_SequenceSerial):
    """Queues one canned answer per command, like a radio would."""

    def __init__(self, answers):
        super().__init__([])
        self.answers = deque(answers)

    def write(self, data):
        super().write(data)
        if self.answers:
            self.responses.append(self.answers.popleft())


class _RetryQueryLink:
    def __init__(self):
        self.attempt = 0
        self.commands = []

    def send(self, data):
        self.commands.append(data)
        self.attempt += 1

    def recv(self, size, timeout=0.5):
        if self.attempt == 1:
            return b"V"[:size]
        if size == 3:
            return b"V\x07\x05"[:size]
        return b"ABCED"[:size]


class DM32UVDriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.bridge = bridge
        cls.directory = bridge.load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_class = cls.directory.get_radio("Baofeng_DM-32UV")
        cls.driver = importlib.import_module(cls.radio_class.__module__)

    def test_newchirp_driver_replaces_bundled_dm32uv(self):
        self.assertEqual(self.radio_class.__name__, "DM32UV")
        self.assertEqual(
            self.radio_class.__module__,
            "newchirp.drivers.newchirp_dm32uv",
        )

    def test_upload_relabels_after_scan_and_reports_each_page(self):
        # 2026-11-21 report: the dialog sat on "Scanning flash pages" at ~18%
        # for most of a ~50 s write, and two working writes were cancelled.
        stock = sys.modules[self.radio_class.__mro__[1].__module__]
        driver = self.driver
        messages = []
        radio = self.radio_class(mock.Mock(timeout=None))
        radio.status_fn = lambda status: messages.append(status.msg)

        def fake_upload(radio_):
            status = mock.Mock(msg="Scanning flash pages", cur=0, max=10)
            stock._scan(None, 0, 0x2FFF, radio_, status)
            status.msg = "Cloning to radio"
            stock._write_page(None, 0x1000, b"", 0, 0x2FFF)
            stock._write_page(None, 0x2000, b"", 0, 0x2FFF)

        with mock.patch.object(driver, "_original_scan",
                               return_value=({}, [])), \
                mock.patch.object(driver, "_original_write_page"), \
                mock.patch.object(stock, "do_upload", fake_upload):
            radio.sync_out()

        self.assertEqual(messages[0], driver.WRITE_LABEL)
        self.assertEqual(
            messages[1:],
            [
                driver.WRITE_LABEL + " (memory page 1)",
                driver.WRITE_LABEL + " (memory page 2)",
            ],
        )
        self.assertEqual(driver._upload_progress, {})

    def test_download_scan_is_not_relabelled(self):
        stock = sys.modules[self.radio_class.__mro__[1].__module__]
        messages = []
        radio = self.radio_class(None)
        radio.status_fn = lambda status: messages.append(status.msg)
        status = mock.Mock(msg="Scanning flash pages")
        with mock.patch.object(self.driver, "_original_scan",
                               return_value=({}, [])):
            stock._scan(None, 0, 0x2FFF, radio, status)
        self.assertEqual(messages, [])

    def test_unreadable_tone_reads_as_none_and_is_kept_on_write(self):
        # 2026-11-22 report (firmware DM32.00.01.048): a tone of 0x3E08 made
        # the stock decoder produce 3e8 Hz and the whole read failed. The
        # CPS v1.60 tone list is CHIRP's 50 tones; OEM data stores BCD.
        from chirp import memmap

        image = (SOURCE / "tests/images/Baofeng_DM-32UV.img").read_bytes()
        radio = self.radio_class(memmap.MemoryMapBytes(image))
        number = next(
            n for n in range(1, 200)
            if not radio.get_memory(n).empty
            and radio.get_memory(n).mode != "DMR"
        )
        _mem = radio._chan(number)
        _mem.txtone = 0x3E08
        radio._forget()

        mem = radio.get_memory(number)
        self.assertEqual(mem.tmode, "")
        self.assertEqual(int(radio._chan(number).txtone), 0x3E08)

        mem.name = "EDITED"
        radio.set_memory(mem)
        self.assertEqual(int(radio._chan(number).txtone), 0x3E08)

        mem = radio.get_memory(number)
        mem.tmode = "Tone"
        mem.rtone = 100.0
        radio.set_memory(mem)
        self.assertEqual(int(radio._chan(number).txtone), 0x1000)

    def test_airband_is_accepted_only_as_receive_only(self):
        radio = self.radio_class(None)
        features = radio.get_features()
        self.assertIn((108_000_000, 136_000_000), features.valid_bands)

        from chirp import chirp_common

        memory = chirp_common.Memory()
        memory.number = 1
        memory.freq = 122_975_000
        memory.mode = "FM"
        memory.duplex = "off"
        memory.offset = 0
        receive_errors = [
            message
            for message in radio.validate_memory(memory)
            if isinstance(message, chirp_common.ValidationError)
        ]
        self.assertEqual(receive_errors, [])

        memory.duplex = ""
        transmit_errors = [
            message
            for message in radio.validate_memory(memory)
            if isinstance(message, chirp_common.ValidationError)
        ]
        self.assertTrue(
            any("receive-only" in str(message) for message in transmit_errors)
        )

    def test_passsta_retries_a_transient_bad_reply(self):
        serial = _SequenceSerial([b"\x06\x00\x00", b"P\x00\x00"])
        link = self.driver.baofeng_dm32uv._Link(serial)

        reply = link.xfer(b"PASSSTA", 3)

        self.assertEqual(reply, b"P\x00\x00")
        self.assertEqual(serial.writes, [b"PASSSTA", b"PASSSTA"])

    def test_link_keeps_newchirp_timeouts_on_any_chirp(self):
        stock = self.driver.baofeng_dm32uv
        if hasattr(stock, "LINK_TIMEOUT"):
            self.assertEqual(stock.LINK_TIMEOUT, self.driver.READ_TIMEOUT)
        serial = _SequenceSerial([b"\x06"])
        link = stock._Link(serial)
        self.assertEqual(link.recv(1), b"\x06")
        self.assertEqual(serial.timeout, self.driver.READ_TIMEOUT)
        self.assertEqual(
            self.driver._recv_with_deadline.__defaults__, (None,))

    def test_flash_read_retries_a_damaged_block(self):
        command = b"R\x00\x00\x02\x08\x00"
        good = b"W" + command[1:] + bytes(range(8))
        serial = _SequenceSerial([b"\xd7" + good[1:], good])
        link = self.driver.baofeng_dm32uv._Link(serial)

        with mock.patch.object(self.driver.time, "sleep"):
            data = link.read_block(0x020000, 8, timeout=0.05)

        self.assertEqual(data, bytes(range(8)))
        self.assertEqual(serial.writes, [command, command])

    def test_flash_read_gives_up_after_three_damaged_blocks(self):
        command = b"R\x00\x00\x02\x08\x00"
        bad = b"X" + command[1:] + bytes(8)
        serial = _SequenceSerial([bad] * 3)
        link = self.driver.baofeng_dm32uv._Link(serial)

        with mock.patch.object(self.driver.time, "sleep"):
            with self.assertRaisesRegex(Exception, "reading flash at 020000"):
                link.read_block(0x020000, 8, timeout=0.05)
        self.assertEqual(len(serial.writes), 3)

    def test_mid_page_stop_then_silence_reports_the_stop_not_the_cable(self):
        # Mailbox UIDs 1549/1550: intact header, short body, then nothing.
        command = b"R\x00\x20\x07\x08\x00"
        short = b"W" + command[1:] + bytes(5)
        serial = _SequenceSerial([short])
        link = self.driver.baofeng_dm32uv._Link(serial)

        with mock.patch.object(self.driver.time, "sleep"):
            with self.assertRaises(Exception) as caught:
                link.read_block(0x072000, 8, timeout=0.05)
        message = str(caught.exception)
        self.assertIn("stopped sending partway through flash page 072000", message)
        self.assertIn("5 of 8 bytes", message)
        self.assertNotIn("CH340", message)
        self.assertEqual(len(serial.writes), 2)

    def test_mid_page_stop_recovers_when_the_radio_answers_again(self):
        command = b"R\x00\x20\x07\x08\x00"
        good = b"W" + command[1:] + bytes(range(8))
        serial = _AnswerPerWriteSerial([good[:10], good])
        link = self.driver.baofeng_dm32uv._Link(serial)

        with mock.patch.object(self.driver.time, "sleep"):
            data = link.read_block(0x072000, 8, timeout=0.05)

        self.assertEqual(data, bytes(range(8)))

    def test_link_accumulates_fragmented_replies_without_changing_timeout(self):
        serial = _SequenceSerial([b"\x06", b"\x00", b"\x00"])
        link = self.driver.baofeng_dm32uv._Link(serial)

        reply = link.recv(3)

        self.assertEqual(reply, b"\x06\x00\x00")
        self.assertEqual(serial.timeout, 0.05)

    def test_passsta_failure_reports_the_reply_bytes(self):
        serial = _SequenceSerial([b"\x06\x00\x00"] * 3)
        link = self.driver.baofeng_dm32uv._Link(serial)

        with self.assertRaisesRegex(Exception, r"reply 060000"):
            link.xfer(b"PASSSTA", 3)

        self.assertEqual(len(serial.writes), 3)

    def test_sysinfo_retries_a_bad_one_byte_reply(self):
        serial = _SequenceSerial([b"\x15", b"\x06"])
        link = self.driver.baofeng_dm32uv._Link(serial)

        reply = link.xfer(b"SYSINFO", 1)

        self.assertEqual(reply, b"\x06")
        self.assertEqual(serial.writes, [b"SYSINFO", b"SYSINFO"])

    def test_sysinfo_failure_reports_the_reply_byte(self):
        serial = _SequenceSerial([b"\x15"] * 3)
        link = self.driver.baofeng_dm32uv._Link(serial)

        with self.assertRaisesRegex(Exception, r"reply 15"):
            link.xfer(b"SYSINFO", 1)

        self.assertEqual(len(serial.writes), 3)

    def test_trace_shows_handshake_response_bytes(self):
        trace = self.bridge.RadioCommunicationTrace()

        trace.begin(b"PASSSTA")
        trace.received(b"\x06\x00\x00")
        report = trace.format()

        self.assertIn("reply=06 00 00 (3 bytes)", report)

    def test_info_query_retries_fragmented_reply(self):
        link = _RetryQueryLink()

        response = self.driver.baofeng_dm32uv._Link.query_v(
            link,
            b"V\x00\x00\x00\x07",
        )

        self.assertEqual(response, b"ABCED")
        self.assertEqual(link.commands, [b"V\x00\x00\x00\x07"] * 2)


    def test_inserting_a_channel_shifts_analog_onto_dmr_slots(self):
        # 2026-11-21 report (mailbox INBOX:863): inserting a channel moves
        # each later channel one slot down, so an analog channel lands on a
        # slot that held a DMR one and its TX admit value is not in that
        # slot's list. The write must still keep every channel exactly.
        image = SOURCE / "tests/images/Baofeng_DM-32UV.img"
        source = self.radio_class(None)
        source.load_mmap(str(image))
        channels = [
            self.bridge.memory_json(source.get_memory(number))
            for number in range(1, source._count() + 1)
            if not source.get_memory(number).empty
        ]
        modes = [channel["mode"] for channel in channels]
        self.assertIn("DMR", modes)
        self.assertNotEqual(set(modes), {"DMR"})

        inserted = dict(channels[0], name="NEWCH", location=3)
        for channel in channels:
            if channel["location"] >= 3:
                channel["location"] += 1
        channels.append(inserted)
        channels.sort(key=lambda channel: channel["location"])

        radio = self.radio_class(None)
        radio.load_mmap(str(image))
        skipped, _adjusted, written = self.bridge.prepare_upload_channels(
            radio,
            channels,
        )

        self.assertEqual(skipped, [])
        self.assertEqual(written, len(channels))
        for channel in channels:
            self.assertEqual(
                self.bridge.memory_json(radio.get_memory(channel["location"])),
                self.bridge.memory_json(radio.get_memory(channel["location"]))
                | {key: channel[key] for key in channel},
                channel["location"],
            )

    def test_analog_channel_carrying_dmr_tx_admit_still_writes(self):
        # 2026-12-09 report (mailbox UID 1378): an analog FM channel kept
        # the DMR-only TX admit "Always" (copied from or changed from a DMR
        # channel) and the whole write stopped with "Always is not valid for
        # this setting". The write keeps the radio's TX admit instead.
        image = SOURCE / "tests/images/Baofeng_DM-32UV.img"
        radio = self.radio_class(None)
        radio.load_mmap(str(image))
        numbers = [
            n for n in range(1, radio._count() + 1)
            if not radio.get_memory(n).empty
        ]
        analog = next(n for n in numbers if radio.get_memory(n).mode != "DMR")
        digital = next(n for n in numbers if radio.get_memory(n).mode == "DMR")
        before = self.bridge.memory_json(radio.get_memory(analog))
        item = dict(
            self.bridge.memory_json(radio.get_memory(digital)),
            location=analog,
            name="W4AC",
            frequency=146.805,
            offset=0.6,
            duplex="-",
            mode=before["mode"],
        )

        skipped, adjusted, written = self.bridge.prepare_upload_channels(
            radio, [item]
        )

        self.assertEqual(skipped, [])
        self.assertEqual(written, 1)
        self.assertEqual(len(adjusted), 1)
        self.assertIn("TX admit", adjusted[0]["fields"])
        self.assertIn("Always", adjusted[0]["reason"])
        mem = radio.get_memory(analog)
        self.assertEqual(mem.name, "W4AC")
        self.assertEqual(mem.freq, 146_805_000)
        extras = {s.get_name(): str(s.value) for s in mem.extra}
        self.assertEqual(extras["tx_admit"], "Allow TX")

    def test_names_end_at_the_first_nul_like_the_radio(self):
        # Forum file drop 12 (2026-11-20): channel names stored as
        # "Channel 1\x00t Mode" showed the leftover "t Mode" text.
        radio = self.radio_class(None)
        radio.load_mmap(str(SOURCE / "tests/images/Baofeng_DM-32UV.img"))
        number = next(
            n for n in range(1, radio._count() + 1)
            if not radio.get_memory(n).empty
        )
        radio._chan(number).name.set_raw(b"Channel 1\x00t Mode")
        radio._forget()

        mem = radio.get_memory(number)
        self.assertEqual(mem.name, "Channel 1")
        self.assertEqual(radio._channel_names()[number], "Channel 1")

        radio.set_memory(mem)
        self.assertEqual(
            radio._chan(number).name.get_raw(),
            b"Channel 1" + b"\x00" * 7,
        )

    def test_zone_names_end_at_the_first_nul(self):
        radio = self.radio_class(None)
        radio.load_mmap(str(SOURCE / "tests/images/Baofeng_DM-32UV.img"))
        self.assertGreaterEqual(radio._zone_count(), 1)
        radio._zone(1).name.set_raw(b"Zone A\x00old name!")
        zone = radio.get_bank_model().get_mappings()[0]
        self.assertEqual(zone.get_name(), "Zone A")

if __name__ == "__main__":
    unittest.main()
