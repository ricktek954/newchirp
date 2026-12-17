"""Offline tests for the experimental Radtel RT-950 driver."""

from collections import deque
from pathlib import Path
import importlib.util
import sys
import unittest
from unittest import mock


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = (
    ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
)


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_rt950",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _frequency_bytes(frequency):
    tens = frequency // 10
    parts = (
        (tens // 1_000_000) % 100,
        (tens // 10_000) % 100,
        (tens // 100) % 100,
        tens % 100,
    )
    return bytes(
        ((part // 10) << 4) | (part % 10)
        for part in reversed(parts)
    )


def _record(rx, tx, *, rx_tone=b"\x00\x00", tx_tone=b"\x00\x00",
            name=b"", power=0, flags=0x04):
    record = bytearray(32)
    record[0:4] = _frequency_bytes(rx)
    record[4:8] = _frequency_bytes(tx)
    record[8:10] = rx_tone
    record[10:12] = tx_tone
    record[14] = power
    record[15] = flags
    record[20:32] = name.ljust(12, b"\x00")[:12]
    return bytes(record)


def _scramble(payload, symbol):
    out = bytearray(payload)
    for index, value in enumerate(out):
        key = symbol[index % 4]
        if key != 0x20 and value not in (0, 0xFF, key, key ^ 0xFF):
            out[index] ^= key
    return bytes(out)


class FakeRT950Serial:
    """A base RT-950 with the CPS 1.3.0 address spaces (0x52/0x57 and
    0x54/0x58). Written blocks are descrambled and stored, so a later read
    session returns what was written."""

    def __init__(self, memory, aprs=None):
        self.memory = bytearray(memory) + bytearray(
            b"\xff" * max(0, 0x10000 - len(memory)))
        self.aprs = bytearray(aprs or b"\xff" * 0x80)
        self.responses = deque()
        self.writes = []
        self.ack_handshake = True
        self.model = b"BT-9000"
        self.max_read_size = 7
        self.encryption_symbol = b"\x20" * 4
        self.withhold_acks = set()     # addresses whose write gets no ACK
        self.drop_writes = set()       # addresses ACKed but not stored
        self.sessions = 0
        self.silent_after_sessions = None

    def reset_input_buffer(self):
        self.responses.clear()

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        if data == b"PROGRAMBT9000U":
            self.sessions += 1
            silent = (self.silent_after_sessions is not None
                      and self.sessions > self.silent_after_sessions)
            ok = self.ack_handshake and not silent
            self.responses.append(b"\x06" if ok else b"")
        elif data == b"F":
            self.responses.append(b"\x00" * 16)
        elif data == b"M":
            self.responses.append(self.model.ljust(12, b"\x00"))
        elif data[:4] == b"SEND":
            compat = sys.modules[
                "newchirp.drivers.newchirp_rt950"
            ]
            index = (
                (data[4] - 32) * 2 + 1
                if data[4] & 0x20
                else (data[4] - 16) * 2
            ) + 1
            self.encryption_symbol = compat.SEND_SYMBOLS[
                data[4 + index]
            ].encode("ascii")
            self.responses.append(b"\x06")
        elif len(data) == 4 and data[0] in (0x52, 0x54):
            address = (data[1] << 8) | data[2]
            length = data[3]
            store = self.memory if data[0] == 0x52 else self.aprs
            payload = store[address:address + length]
            self.responses.append(
                b"W" + data[1:] + _scramble(payload, self.encryption_symbol)
            )
        elif len(data) == 132 and data[0] in (0x57, 0x58):
            address = (data[1] << 8) | data[2]
            if address in self.withhold_acks and data[0] == 0x57:
                return
            if not (address in self.drop_writes and data[0] == 0x57):
                store = self.memory if data[0] == 0x57 else self.aprs
                store[address:address + 128] = _scramble(
                    data[4:], self.encryption_symbol)
            self.responses.append(b"\x06")

    def read(self, size):
        result = bytearray()
        while self.responses and len(result) < size:
            chunk = self.responses[0]
            take = min(
                size - len(result),
                len(chunk),
                self.max_read_size,
            )
            result.extend(chunk[:take])
            if take == len(chunk):
                self.responses.popleft()
            else:
                self.responses[0] = chunk[take:]
        return bytes(result)


class RT950DriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.directory = bridge.load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_class = cls.directory.get_radio("Radtel_RT-950")

    def _radio_from_memory(self, memory):
        from chirp import memmap

        return self.radio_class(memmap.MemoryMapBytes(bytes(memory)))

    def test_catalog_and_write_policy(self):
        self.assertEqual(
            self.directory.get_radio("Radtel_RT-950"),
            self.radio_class,
        )
        self.assertEqual(self.radio_class.BAUD_RATE, 115200)
        self.assertEqual(self.radio_class.READ_TIMEOUT, 3.5)
        self.assertFalse(self.radio_class.HARDWARE_FLOW)
        self.assertFalse(self.radio_class.XON_XOFF)
        self.assertFalse(self.radio_class.NEWCHIRP_WRITE_DISABLED)
        self.assertEqual(self.radio_class._memsize, 0xC180)
        prompts = self.radio_class.get_prompts()
        self.assertIn("not yet", prompts.experimental)
        self.assertIn("backup", prompts.pre_upload)

        # Images saved before writes existed lack the APRS block: they
        # decode, but neither edits nor uploads are accepted, and the
        # upload is refused before a byte reaches the radio.
        from chirp import errors

        serial = FakeRT950Serial(b"\xff" * 0xC100)
        radio = self._radio_from_memory(b"\xff" * 0xC100)
        radio.pipe = serial
        radio.status_fn = lambda _status: None
        with self.assertRaisesRegex(errors.RadioError, "Read the radio"):
            radio.sync_out()
        with self.assertRaisesRegex(errors.RadioError, "Read the radio"):
            radio.set_memory(radio.get_memory(1))
        self.assertEqual(serial.writes, [])

    def test_open_serial_matches_the_cps_flow_control(self):
        bridge = sys.modules["newchirp_chirp_bridge_rt950"]
        import serial

        handle = mock.MagicMock()
        with mock.patch.object(
            serial, "Serial", return_value=handle
        ) as serial_class:
            self.assertIs(
                bridge.open_serial(self.radio_class, "/dev/fake-rt950"),
                handle,
            )

        self.assertFalse(serial_class.call_args.kwargs["rtscts"])
        self.assertFalse(serial_class.call_args.kwargs["xonxoff"])
        self.assertEqual(serial_class.call_args.kwargs["baudrate"], 115200)
        self.assertTrue(handle.rts)
        self.assertTrue(handle.dtr)
        handle.open.assert_called_once_with()

    def test_protocol_downloads_only_the_cps_memory_ranges(self):
        memory = bytearray(b"\xff" * 0xC100)
        memory[0:32] = _record(146_520_000, 146_520_000, name=b"TEST")
        memory[0xC0FC:0xC100] = b"LAST"
        serial = FakeRT950Serial(memory, b"APRS" + b"\xff" * 124)
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None

        radio.sync_in()

        reads = [write for write in serial.writes
                 if len(write) == 4 and write[:1] in (b"R", b"T")]
        # ReadRadioData: 248 0x52 blocks through 0xC0FF, then APRS with
        # 0x54 at 0x0000.
        self.assertEqual(len(reads), 249)
        self.assertEqual(reads[0], b"R\x00\x00\x80")
        self.assertEqual(reads[239], b"R\x77\x80\x80")
        self.assertEqual(reads[240], b"R\x80\x00\x80")
        self.assertEqual(reads[247], b"R\xc0\x80\x80")
        self.assertEqual(reads[-1], b"T\x00\x00\x80")
        self.assertEqual(serial.writes[-1], b"E")
        send_writes = [
            write for write in serial.writes
            if write.startswith(b"SEND")
        ]
        self.assertEqual(len(send_writes), 1)
        self.assertEqual(len(send_writes[0]), 25)
        self.assertEqual(radio._mmap.get(0, 4), _frequency_bytes(146_520_000))
        self.assertEqual(radio._mmap.get(0x7800, 4), b"\xff" * 4)
        self.assertEqual(radio._mmap.get(0xC0FC, 4), b"LAST")
        self.assertEqual(len(radio._mmap.get_packed()), 0xC180)
        self.assertEqual(radio._mmap.get(0xC100, 4), b"APRS")

    def test_protocol_rejects_a_different_model(self):
        serial = FakeRT950Serial(b"\xff" * 0xC100)
        serial.model = b"BT-9001"
        radio = self.radio_class(serial)
        from chirp import errors

        with self.assertRaisesRegex(
            errors.RadioError,
            "radio reported b'BT-9001'",
        ):
            radio.sync_in()

        self.assertEqual(serial.writes.count(b"PROGRAMBT9000U"), 1)
        self.assertNotIn(b"E", serial.writes)
        self.assertFalse(
            [write for write in serial.writes if write[:1] == b"R"]
        )

    def test_protocol_accepts_the_rt950_model_alias(self):
        memory = bytearray(b"\xff" * 0xC100)
        memory[0:32] = _record(146_520_000, 146_520_000, name=b"ALIAS")
        serial = FakeRT950Serial(memory)
        serial.model = b"RT-950"
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None

        radio.sync_in()

        self.assertEqual(radio.get_memory(1).name, "ALIAS")
        self.assertEqual(serial.writes.count(b"PROGRAMBT9000U"), 1)

    def test_channel_layout_and_tone_decoding(self):
        ctc_tone = (1000).to_bytes(2, "little")
        memory = bytearray(b"\xff" * 0xC100)
        memory[0:32] = _record(
            146_520_000,
            146_520_000,
            rx_tone=ctc_tone,
            tx_tone=ctc_tone,
            name=b"LOCAL",
        )
        # CPS DCS table index 106 is D023I (DCS 023, reversed).
        memory[32:64] = _record(
            446_006_250,
            446_006_250,
            tx_tone=b"\x6a\x00",
            name=b"DCS",
            power=1,
            flags=0x44,
        )
        memory[64:96] = _record(
            118_100_000,
            118_100_000,
            name=b"AIR",
            power=2,
            flags=0x45,
        )

        radio = self._radio_from_memory(memory)
        first = radio.get_memory(1)
        self.assertEqual(first.freq, 146_520_000)
        self.assertEqual(first.duplex, "")
        self.assertEqual(first.mode, "FM")
        self.assertEqual(first.tmode, "TSQL")
        self.assertEqual(first.ctone, 100.0)
        self.assertEqual(first.power, "High")
        self.assertEqual(first.skip, "")
        self.assertEqual(first.name, "LOCAL")

        second = radio.get_memory(2)
        self.assertEqual(second.freq, 446_006_250)
        self.assertEqual(second.mode, "NFM")
        self.assertEqual(second.tmode, "Cross")
        self.assertEqual(second.cross_mode, "DTCS->")
        self.assertEqual(second.dtcs, 23)
        self.assertEqual(second.dtcs_polarity, "RN")
        self.assertEqual(second.power, "Middle")
        self.assertEqual(second.name, "DCS")

        third = radio.get_memory(3)
        self.assertEqual(third.mode, "NAM")
        self.assertEqual(third.power, "Low")
        self.assertEqual(third.name, "AIR")
        self.assertTrue(radio.get_memory(960).empty)

    def test_tone_words_follow_the_cps_rules(self):
        # BT-9000_CPS GetQTInfo_HexToStr: high byte 0 = DCS index; else CTCSS
        # with low byte 0x00/0xFF = OFF. 2026-11-23 report: channel 26 held
        # 0x5750 ("2235.2" in the CPS) and stopped the whole read.
        module = sys.modules[self.radio_class.__module__]
        decode = module._decode_tone
        self.assertEqual(decode(bytes.fromhex("7503")), ("Tone", 88.5, None))
        self.assertEqual(decode(bytes.fromhex("5057")), (None, None, None))
        self.assertEqual(decode(bytes.fromhex("0008")), (None, None, None))
        self.assertEqual(decode(bytes.fromhex("ff08")), (None, None, None))
        self.assertEqual(decode(bytes.fromhex("ffff")), (None, None, None))
        self.assertEqual(decode(bytes.fromhex("0000")), (None, None, None))
        self.assertEqual(decode(bytes.fromhex("0100")), ("DTCS", 23, "N"))

    def test_receive_only_and_damaged_records_do_not_abort_decode(self):
        """2026-11-18 RT-950 Pro report: "Invalid packed frequency 0xff"
        rejected the whole image because one channel's TX field was 0xFF."""
        memory = bytearray(b"\xff" * 0xC100)
        memory[0:32] = _record(462_562_500, 462_562_500, name=b"GMRS1")
        rx_only = bytearray(_record(162_550_000, 162_550_000, name=b"WX"))
        rx_only[4:8] = b"\xff" * 4
        memory[32:64] = rx_only
        damaged = bytearray(_record(146_520_000, 146_520_000, name=b"BAD"))
        damaged[0:4] = bytes.fromhex("aa752546")
        memory[64:96] = damaged
        memory[96:128] = _record(147_000_000, 147_600_000, name=b"RPT")

        radio = self._radio_from_memory(memory)
        self.assertIn("off", radio.get_features().valid_duplexes)
        self.assertEqual(radio.get_memory(1).name, "GMRS1")
        weather = radio.get_memory(2)
        self.assertEqual((weather.freq, weather.duplex), (162_550_000, "off"))
        self.assertTrue(radio.get_memory(3).empty)
        repeater = radio.get_memory(4)
        self.assertEqual((repeater.duplex, repeater.offset), ("+", 600_000))

    def test_frequency_uses_the_cps_little_endian_byte_order(self):
        memory = bytearray(b"\xff" * 0xC100)
        memory[0:8] = bytes.fromhex("0075254600757546")

        radio = self._radio_from_memory(memory)
        channel = radio.get_memory(1)

        self.assertEqual(channel.freq, 462_575_000)
        self.assertEqual(channel.duplex, "+")
        self.assertEqual(channel.offset, 5_000_000)

    def test_channel_fields_have_explanations(self):
        memory = bytearray(b"\xff" * 0xC100)
        memory[0:32] = _record(146_520_000, 146_520_000)
        radio = self._radio_from_memory(memory)

        docs = {
            setting.get_name(): setting.__doc__
            for setting in radio.get_memory(1).extra
        }

        self.assertIn("already busy", docs["bcl"])
        self.assertIn("voice-inversion", docs["scramble"])
        self.assertIn("frequency-hopping", docs["hopping"])


    # -- writes (CPS 1.3.0 WriteRadioData) --------------------------------

    def setUp(self):
        module = sys.modules.get("newchirp.drivers.newchirp_rt950")
        if module is not None:
            patcher = mock.patch.object(module, "POST_WRITE_SETTLE", 0)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _radio_memory(self):
        memory = bytearray(b"\xff" * 0xC100)
        record = bytearray(_record(462_575_000, 467_575_000, name=b"GMRS"))
        record[15] |= 0x02          # as the CPS always writes it
        memory[0:32] = record
        memory[959 * 32:960 * 32] = _record(146_520_000, 146_520_000,
                                            name=b"LAST960")
        memory[0x8000:0x8010] = bytes(range(16))          # VFO
        memory[0x9000:0x9010] = bytes(range(16, 32))      # settings
        memory[0xA17C:0xA180] = b"DTMF"
        memory[0xB000:0xB004] = b"MODU"
        memory[0xC000:0xC008] = b"ZONE A\xff\xff"
        return memory

    def _read_radio(self, serial):
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None
        radio.sync_in()
        serial.writes.clear()
        return radio

    def test_write_follows_the_cps_block_order_and_reads_back(self):
        memory = self._radio_memory()
        serial = FakeRT950Serial(memory, b"APRS" + b"\xff" * 124)
        radio = self._read_radio(serial)

        mem = radio.get_memory(2)
        mem.empty = False
        mem.freq = 146_520_000
        mem.name = "SIMPLEX"
        radio.set_memory(mem)
        radio.sync_out()

        frames = [w for w in serial.writes if len(w) == 132]
        self.assertEqual(len(frames), 249)
        self.assertEqual(frames[0][:4], b"W\x00\x00\x80")
        self.assertEqual(frames[239][:4], b"W\x77\x80\x80")
        self.assertEqual(frames[240][:4], b"W\x80\x00\x80")
        self.assertEqual(frames[241][:4], b"W\x90\x00\x80")
        self.assertEqual(frames[245][:4], b"W\xb0\x00\x80")
        self.assertEqual(frames[247][:4], b"W\xc0\x80\x80")
        self.assertEqual(frames[-1][:4], b"X\x00\x00\x80")
        # No block is ever sent twice.
        self.assertEqual(len({f[:4] for f in frames}), 249)
        # Write session: handshake, 249 frames, E. Then a new session
        # reads the 240 channel blocks back and ends with E.
        last_frame = max(i for i, w in enumerate(serial.writes)
                         if len(w) == 132)
        self.assertEqual(serial.writes[last_frame + 1], b"E")
        self.assertEqual(serial.writes.count(b"PROGRAMBT9000U"), 2)
        readback = [w for w in serial.writes[last_frame:]
                    if len(w) == 4 and w[:1] == b"R"]
        self.assertEqual(len(readback), 240)
        self.assertEqual(serial.writes[-1], b"E")

        # The radio holds the edit; every other block is unchanged.
        expected = bytearray(memory)
        expected[32:64] = radio._mmap.get(32, 32)
        self.assertEqual(bytes(serial.memory[:0xC100]), bytes(expected))
        self.assertEqual(serial.aprs[:4], b"APRS")
        stored = serial.memory[32:64]
        self.assertEqual(stored[0:4], bytes.fromhex("00206514"))
        self.assertEqual(stored[15] & 0x02, 0x02)

    def test_write_refuses_the_rt950_pro_model_code(self):
        from chirp import errors

        serial = FakeRT950Serial(self._radio_memory())
        radio = self._read_radio(serial)
        serial.model = b"RT-950"

        with self.assertRaisesRegex(errors.RadioError, "RT-950 Pro"):
            radio.sync_out()
        self.assertFalse([w for w in serial.writes if len(w) == 132])
        self.assertFalse([w for w in serial.writes if w[:4] == b"SEND"])

    def test_missing_ack_stops_without_resend_or_end(self):
        from chirp import errors

        module = sys.modules["newchirp.drivers.newchirp_rt950"]
        serial = FakeRT950Serial(self._radio_memory())
        radio = self._read_radio(serial)
        serial.withhold_acks.add(0x0100)

        with mock.patch.object(module, "WRITE_ACK_TIMEOUT", 0.05):
            with self.assertRaisesRegex(errors.RadioNoResponse,
                                        "0x0100.*partly written"):
                radio.sync_out()
        frames = [w for w in serial.writes if len(w) == 132]
        self.assertEqual(len(frames), 3)          # 0x0000, 0x0080, 0x0100
        self.assertNotIn(b"E", serial.writes)
        self.assertEqual(serial.writes.count(b"PROGRAMBT9000U"), 1)

    def test_readback_reports_channels_the_radio_did_not_store(self):
        from chirp import errors

        serial = FakeRT950Serial(self._radio_memory())
        radio = self._read_radio(serial)
        mem = radio.get_memory(5)
        mem.empty = False
        mem.freq = 446_006_250
        radio.set_memory(mem)
        serial.drop_writes.add(0x0080)            # channels 5-8

        with self.assertRaisesRegex(errors.RadioError,
                                    "differs on channel 5\\."):
            radio.sync_out()
        self.assertEqual(serial.writes[-1], b"E")

    def test_readback_that_cannot_start_is_reported(self):
        from chirp import errors

        serial = FakeRT950Serial(self._radio_memory())
        radio = self._read_radio(serial)
        serial.silent_after_sessions = serial.sessions + 1

        with self.assertRaisesRegex(errors.RadioError,
                                    "acknowledged every block"):
            radio.sync_out()
        self.assertEqual(
            len([w for w in serial.writes if len(w) == 132]), 249)

    def test_encoder_matches_the_cps_record_rules(self):
        from chirp import chirp_common

        module = sys.modules["newchirp.drivers.newchirp_rt950"]
        radio = self._radio_from_memory(b"\xff" * 0xC180)
        mem = chirp_common.Memory()
        mem.number = 2
        mem.freq = 462_562_500
        mem.duplex = "off"
        mem.tmode = "Cross"
        mem.cross_mode = "DTCS->Tone"
        mem.dtcs = 754
        mem.dtcs_polarity = "RN"
        mem.ctone = 141.3
        mem.mode = "NAM"
        mem.power = "Middle"
        mem.skip = "S"
        mem.name = "频道A"
        mem.extra = radio.get_memory(2).extra
        for setting in mem.extra:
            if setting.get_name() == "scramble":
                setting.value = "Scramble 3"
            elif setting.get_name() == "ptt_id":
                setting.value = "EOT"
            elif setting.get_name() == "signalling_group":
                setting.value = "15"
            elif setting.get_name() == "fhss_code":
                setting.value = "1A2B3C"

        record = module.encode_channel(mem)
        self.assertEqual(record[0:4], bytes.fromhex("50622546"))
        self.assertEqual(record[4:8], b"\xff" * 4)         # TX off
        self.assertEqual(record[8:10], bytes((0x85, 0x05)))  # RX 141.3
        self.assertEqual(record[10:12], bytes((210, 0)))     # TX D754I
        self.assertEqual(record[12], 14)                     # group 15
        self.assertEqual(record[13], 2)                      # EOT
        self.assertEqual(record[14], (3 << 4) | 1)           # scr 3, Middle
        # Narrow AM, no scan, and bit 1 always set by CPS 1.3.0.
        self.assertEqual(record[15], 0x40 | 0x02 | 0x01)
        self.assertEqual(record[16:20], bytes((0x3C, 0x2B, 0x1A, 0xA0)))
        self.assertEqual(record[20:25], "频道A".encode("gb2312"))
        self.assertEqual(record[25:32], b"\xff" * 7)

        mem.empty = True
        self.assertEqual(module.encode_channel(mem), b"\xff" * 32)

    def test_unedited_channels_keep_their_original_bytes(self):
        """The app re-sends every channel; one CHIRP cannot represent fully
        (out-of-list tone 0x5750, bit 1 clear) must reach the radio as it
        was read, while an edited one is re-encoded."""
        bridge = sys.modules["newchirp_chirp_bridge_rt950"]
        memory = self._radio_memory()
        odd = bytearray(_record(146_940_000, 146_340_000, name=b"ODD"))
        odd[8:10] = bytes.fromhex("5057")
        odd[12] = 0xF3
        memory[64:96] = odd
        serial = FakeRT950Serial(memory, b"APRS" + b"\xff" * 124)
        radio = self._read_radio(serial)

        items = [bridge.memory_json(radio.get_memory(n))
                 for n in range(1, 961) if not radio.get_memory(n).empty]
        skipped, adjusted, written = bridge.prepare_upload_channels(
            radio, items)
        self.assertEqual((skipped, adjusted, written), ([], [], len(items)))
        radio.sync_out()
        self.assertEqual(bytes(serial.memory[:0xC100]),
                         bytes(memory[:0xC100]))


if __name__ == "__main__":
    unittest.main()
