"""Offline IC-7110 and IC-705 CI-V tests against a simulated radio.

The simulator follows Icom's CI-V Reference Guides (IC-7110 p. 22, IC-705
p. 18). Nothing here is evidence from a physical radio.
"""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_ic7110", ROOT / "scripts/chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def lbcd(value, length):
    digits = "%0*d" % (length * 2, value)
    return bytes.fromhex(digits)[::-1]


def block(freq, mode=0x05, fil=1, data=0, dup_tone=0, dsql=0, rtone="000885",
          ctone="000885", pol=0, dtcs="0023", csql=0, offset=0,
          ur=b"CQCQCQ  ", r1=b" " * 8, r2=b" " * 8):
    result = (lbcd(freq, 5) + bytes([mode, fil, data, dup_tone, dsql])
              + bytes.fromhex(rtone + ctone) + bytes([pol])
              + bytes.fromhex(dtcs) + bytes([csql]) + lbcd(offset // 100, 3)
              + ur + r1 + r2)
    assert len(result) == 47
    return result


def record(group, channel, rx, tx=None, name="", split_select=0):
    return (bytes.fromhex("%04d%04d" % (group, channel))
            + bytes([split_select]) + rx + (tx or rx)
            + name.encode().ljust(16))


class FakeIC7110:
    """Answers command 1A 00 like the guide describes."""

    address = 0xBA

    def __init__(self, records=(), echo=False, limit=500, baud=None):
        self.memory = {bytes(item[:4]): bytes(item) for item in records}
        self.echo, self.limit, self.baud = echo, limit, baud
        self.baudrate, self.timeout = 115200, 0.25
        self.sent, self.output = [], b""
        self.noise = b""
        self.corrupt = None

    def reset_input_buffer(self):
        self.output = b""

    def read(self, size=1):
        result, self.output = self.output[:size], self.output[size:]
        return result

    def close(self):
        pass

    def write(self, data):
        data = bytes(data)
        if self.echo:
            self.output += data
        if self.baud and self.baudrate != self.baud:
            return len(data)
        assert data[:6] == bytes([0xFE, 0xFE, self.address, 0xE0, 0x1A, 0]), (
            data.hex())
        assert data[-1] == 0xFD
        payload = data[6:-1]
        self.output += self.noise
        address = payload[:4]
        if len(payload) == 4:
            stored = self.memory.get(address, address + b"\xff")
            self.output += (bytes([0xFE, 0xFE, 0xE0, self.address, 0x1A, 0])
                            + stored + b"\xfd")
            return len(data)
        self.sent.append(payload)
        ok = True
        if payload[4:] == b"\xff":
            ok = address[:2] != b"\x01\x00"
            if ok:
                self.memory.pop(address, None)
        elif len(payload) != 115 or (
                address not in self.memory
                and len(self.memory) >= self.limit):
            ok = False
        else:
            self.memory[address] = (
                self.corrupt(payload) if self.corrupt else payload)
        self.output += bytes([0xFE, 0xFE, 0xE0, self.address,
                              0xFB if ok else 0xFA, 0xFD])
        return len(data)


class FakeIC705(FakeIC7110):
    address = 0xA4


REPEATER = record(0, 0, block(
    146940000, dup_tone=0x11, rtone="001000", offset=600000),
    name="Repeater", split_select=2)
DSTAR = record(0, 1, block(
    445375000, mode=0x17, dup_tone=0x20, dsql=0x20, csql=0x42,
    offset=5000000, r1=b"W1AW   B", r2=b"W1AW   G"), name="D-STAR")
SPLIT = record(0, 2, block(14200000, mode=0x01, fil=2),
               block(14215000, mode=0x00, fil=3),
               name="DX split", split_select=0x10)
CROSS = record(0, 3, block(
    147000000, dup_tone=0x05, rtone="001318", pol=0x10, dtcs="0754"),
    name="Cross")
CHANNELS = [REPEATER, DSTAR, SPLIT, CROSS]


def extras(memory):
    return {item.get_name(): str(item.value) for item in memory.extra}


def set_extra(memory, name, value):
    for item in memory.extra:
        if item.get_name() == name:
            item.value = value
            return
    raise AssertionError(name)


class IC7110Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.bridge.LIVE_VERIFY_RETRY_DELAY = 0
        cls.directory = cls.bridge.load_chirp(
            str(chirp_source()), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio("Icom_IC-7110")

    def group(self, serial, index=0):
        return self.radio_class(serial).get_sub_devices()[index]

    def new_memory(self, radio, number=9, **values):
        memory = radio.get_memory(number)
        memory.empty = False
        memory.freq = 146520000
        memory.name = "Simplex"
        for key, value in values.items():
            setattr(memory, key, value)
        return memory

    # Reading

    def test_decodes_documented_fields(self):
        radio = self.group(FakeIC7110(CHANNELS))
        memory = radio.get_memory(0)
        self.assertEqual(
            (memory.freq, memory.name, memory.mode, memory.duplex,
             memory.offset, memory.tmode, memory.rtone),
            (146940000, "Repeater", "FM", "-", 600000, "Tone", 100.0))
        self.assertEqual(extras(memory)["select"], "Select 2")

        memory = radio.get_memory(1)
        self.assertEqual(
            (memory.freq, memory.mode, memory.duplex, memory.offset),
            (445375000, "DV", "+", 5000000))
        values = extras(memory)
        self.assertEqual(
            [values[key] for key in (
                "digital_squelch", "csql_code", "ur_call", "r1_call",
                "r2_call")],
            ["CSQL", "42", "CQCQCQ", "W1AW   B", "W1AW   G"])

        memory = radio.get_memory(2)
        self.assertEqual(
            (memory.freq, memory.mode, memory.duplex, memory.offset),
            (14200000, "USB", "split", 14215000))
        self.assertEqual(extras(memory)["filter"], "FIL2")

        memory = radio.get_memory(3)
        self.assertEqual(
            (memory.tmode, memory.cross_mode, memory.rtone, memory.dtcs,
             memory.dtcs_polarity),
            ("Cross", "Tone->DTCS", 131.8, 754, "RN"))
        self.assertTrue(radio.get_memory(4).empty)

    def test_groups_and_call_channels_have_their_own_addresses(self):
        serial = FakeIC7110([
            record(57, 99, block(50125000, mode=1), name="Six"),
            record(100, 3, block(446000000), name="Call")])
        groups = self.radio_class(serial).get_sub_devices()
        self.assertEqual(len(groups), 101)
        self.assertEqual(groups[57].VARIANT, "Group 57")
        self.assertEqual(groups[57].get_memory(99).name, "Six")
        self.assertEqual(groups[100].get_features().memory_bounds, (0, 3))
        self.assertEqual(groups[100].get_memory(3).name, "Call")

    def test_skips_echo_and_transceive_broadcasts(self):
        serial = FakeIC7110(CHANNELS, echo=True)
        serial.noise = bytes.fromhex("fefe00ba000000521401fd")
        self.assertEqual(self.group(serial).get_memory(0).name, "Repeater")

    def test_finds_the_remote_jack_speed(self):
        serial = FakeIC7110(CHANNELS, baud=9600)
        self.assertEqual(self.group(serial).get_memory(0).name, "Repeater")
        self.assertEqual(serial.baudrate, 9600)

    def test_silent_radio_explains_the_setup(self):
        with self.assertRaisesRegex(Exception, "Serial Port A.*BAh"):
            self.group(FakeIC7110(baud=1)).get_memory(0)

    def test_short_record_stops_the_read(self):
        serial = FakeIC7110([REPEATER[:-10]])
        with self.assertRaisesRegex(Exception, "105 bytes.*documents 115"):
            self.group(serial).get_memory(0)

    # Writing

    def test_unedited_channels_send_nothing(self):
        serial = FakeIC7110(CHANNELS)
        radio = self.group(serial)
        for number in range(10):
            radio.set_memory(radio.get_memory(number))
        self.assertEqual(serial.sent, [])

    def test_new_channel_matches_the_guide_byte_for_byte(self):
        serial = FakeIC7110()
        radio = self.group(serial, 12)
        radio.set_memory(self.new_memory(
            radio, 34, duplex="+", offset=600000, tmode="TSQL",
            ctone=123.0))
        self.assertEqual(serial.sent, [record(12, 34, block(
            146520000, dup_tone=0x22, ctone="001230", offset=600000),
            name="Simplex")])

    def test_every_channel_kind_survives_a_move(self):
        serial = FakeIC7110(CHANNELS)
        radio = self.group(serial)
        for number in (0, 1, 3):
            memory = radio.get_memory(number)
            memory.number = number + 50
            radio.set_memory(memory)
            source = serial.memory[bytes([0, 0, 0, number])]
            self.assertEqual(serial.sent[-1][4:], source[4:])

    def test_split_keeps_its_own_transmit_mode(self):
        serial = FakeIC7110(CHANNELS)
        radio = self.group(serial)
        memory = radio.get_memory(2)
        memory.offset = 14220000
        radio.set_memory(memory)
        self.assertEqual(serial.sent, [record(
            0, 2, block(14200000, mode=1, fil=2),
            block(14220000, mode=0, fil=3), "DX split", 0x10)])

    def test_overwriting_does_not_inherit_the_old_channel(self):
        serial = FakeIC7110(CHANNELS)
        radio = self.group(serial)
        memory = self.new_memory(radio, 9)
        memory.number = 1
        memory.extra = []
        radio.set_memory(memory)
        self.assertEqual(serial.sent, [
            record(0, 1, block(146520000, offset=600000), name="Simplex")])

    def test_clear_only_sends_for_used_slots(self):
        serial = FakeIC7110(CHANNELS)
        radio = self.group(serial)
        radio.erase_memory(0)
        radio.erase_memory(50)
        self.assertEqual(serial.sent, [bytes.fromhex("00000000ff")])
        self.assertTrue(radio.get_memory(0).empty)

    def test_call_channel_cannot_be_cleared(self):
        serial = FakeIC7110([record(100, 0, block(144010000), name="C1")])
        with self.assertRaises(Exception) as caught:
            self.group(serial, 100).erase_memory(0)
        self.assertTrue(caught.exception.newchirp_delete_refused)
        self.assertEqual(serial.sent, [])

    def test_full_radio_and_changed_readback_stop_the_write(self):
        serial = FakeIC7110(CHANNELS, limit=4)
        radio = self.group(serial)
        with self.assertRaisesRegex(Exception, "limit of 500"):
            radio.set_memory(self.new_memory(radio))

        serial = FakeIC7110()
        serial.corrupt = lambda data: data[:-1] + b"X"
        radio = self.group(serial)
        with self.assertRaisesRegex(Exception, "stored it differently"):
            radio.set_memory(self.new_memory(radio))

    def test_unknown_mode_is_never_rewritten(self):
        serial = FakeIC7110([record(0, 0, block(146520000, mode=0x12))])
        radio = self.group(serial)
        memory = radio.get_memory(0)
        radio.set_memory(memory)
        memory.name = "Edited"
        with self.assertRaisesRegex(Exception, "unknown mode 0x12"):
            radio.set_memory(memory)
        self.assertEqual(serial.sent, [])

    def test_validation_limits(self):
        radio = self.group(FakeIC7110())
        good = self.new_memory(radio, duplex="+", offset=5000000)
        self.assertEqual(radio.validate_memory(good), [])
        for values in ({"offset": 10000000}, {"offset": 12345}):
            bad = self.new_memory(radio, duplex="+", **values)
            self.assertTrue(radio.validate_memory(bad))
        self.assertTrue(radio.validate_memory(
            self.new_memory(radio, freq=250000000)))

    # IC-705: same record, address A4h, tone codes 0-3 only

    def group_705(self, serial, index=0):
        return self.directory.get_radio("Icom_IC-705")(
            serial).get_sub_devices()[index]

    def test_ic705_reads_and_writes_at_its_own_address(self):
        serial = FakeIC705([REPEATER, DSTAR, SPLIT], echo=True)
        radio = self.group_705(serial)
        self.assertEqual(radio.MODEL, "IC-705")
        self.assertEqual(radio.get_memory(0).name, "Repeater")
        self.assertEqual(extras(radio.get_memory(1))["r1_call"], "W1AW   B")
        for number in range(4):
            radio.set_memory(radio.get_memory(number))
        self.assertEqual(serial.sent, [])
        radio.set_memory(self.new_memory(
            radio, 34, duplex="-", offset=600000, tmode="DTCS", dtcs=754,
            dtcs_polarity="RN"))
        self.assertEqual(serial.sent, [record(0, 34, block(
            146520000, dup_tone=0x13, pol=0x10, dtcs="0754",
            offset=600000), name="Simplex")])

    def test_ic705_never_rewrites_or_sends_an_undocumented_tone(self):
        for code in (4, 7, 9):
            stored = record(0, 0, block(147000000, dup_tone=code),
                            name="Cross")
            serial = FakeIC705([stored])
            radio = self.group_705(serial)
            memory = radio.get_memory(0)
            self.assertIn("tone setting %i" % code, memory.comment)
            radio.set_memory(memory)
            memory.name = "Edited"
            with self.assertRaisesRegex(Exception, "unknown tone setting"):
                radio.set_memory(memory)
            self.assertEqual(serial.sent, [])
        self.assertFalse(radio.get_features().has_cross)
        self.assertNotIn("Cross", radio.get_features().valid_tmodes)
        with self.assertRaisesRegex(Exception, "cannot write Cross tones"):
            radio.set_memory(self.new_memory(
                radio, tmode="Cross", cross_mode="Tone->Tone"))
        self.assertEqual(serial.sent, [])

    def test_ic705_messages_name_the_right_radio(self):
        serial = FakeIC705(baud=1)
        with self.assertRaisesRegex(Exception, "IC-705.*Port A.*A4h") as got:
            self.group_705(serial).get_memory(0)
        prompts = self.directory.get_radio("Icom_IC-705").get_prompts()
        for text in (str(got.exception), prompts.experimental, prompts.info,
                     prompts.pre_download, prompts.pre_upload):
            self.assertNotIn("7110", text)

    def test_ic705_app_round_trip(self):
        serial = FakeIC705([REPEATER, DSTAR, SPLIT])
        read = self.run_bridge(
            serial, "download", "--model", "Icom_IC-705", "--port", "X",
            "--zone", "0")
        self.assertEqual(len(read["zones"]), 101)
        edited = read["channels"][0]
        edited["name"] = "Edited"
        with tempfile.TemporaryDirectory() as folder:
            channels = Path(folder) / "channels.json"
            channels.write_text(json.dumps([edited]))
            result = self.run_bridge(
                serial, "upload", "--model", "Icom_IC-705", "--port", "X",
                "--zone", "0", "--image", read["imagePath"],
                "--channels", str(channels))
        self.assertTrue(result["ok"])
        self.assertEqual(serial.sent, [REPEATER[:99] + b"Edited".ljust(16)])

    # Through the bridge, as the app does it

    def run_bridge(self, serial, *arguments):
        output = io.StringIO()
        argv = ["chirp_bridge.py", "--source", str(chirp_source()),
                "--vendor", str(PYTHON_VENDOR),
                "--newchirp-driver-dir", str(ROOT / "drivers"), *arguments]
        with mock.patch.object(self.bridge, "open_serial",
                               return_value=serial), \
                mock.patch.object(sys, "argv", argv), \
                contextlib.redirect_stdout(output), \
                contextlib.redirect_stderr(io.StringIO()) as log:
            code = self.bridge.main()
        self.assertFalse(code, log.getvalue())
        return json.loads(output.getvalue().strip().splitlines()[-1])

    def test_app_round_trip_keeps_edits_and_other_channels(self):
        serial = FakeIC7110(CHANNELS)
        read = self.run_bridge(
            serial, "download", "--model", "Icom_IC-7110", "--port", "X",
            "--zone", "0")
        self.assertEqual(len(read["zones"]), 101)
        self.assertEqual([item["name"] for item in read["channels"]],
                         ["Repeater", "D-STAR", "DX split", "Cross"])
        dstar = read["channels"][1]
        dstar["name"] = "Edited"
        for extra in dstar["extras"]:
            if extra["name"] == "r1_call":
                extra["value"] = "K1ABC  C"
        with tempfile.TemporaryDirectory() as folder:
            channels = Path(folder) / "channels.json"
            channels.write_text(json.dumps([dstar]))
            result = self.run_bridge(
                serial, "upload", "--model", "Icom_IC-7110", "--port", "X",
                "--zone", "0", "--image", read["imagePath"],
                "--channels", str(channels), "--cleared", "0")
        self.assertTrue(result["ok"])
        self.assertEqual(result["skipped"], [])
        stored = serial.memory[bytes([0, 0, 0, 1])]
        self.assertEqual(stored[99:].rstrip(), b"Edited")
        self.assertEqual(stored[36:44], b"K1ABC  C")
        self.assertNotIn(bytes(4), serial.memory)
        self.assertEqual(serial.memory[bytes([0, 0, 0, 2])], SPLIT)
        self.assertEqual(serial.memory[bytes([0, 0, 0, 3])], CROSS)
        self.assertEqual(len(serial.sent), 2)


if __name__ == "__main__":
    unittest.main()
