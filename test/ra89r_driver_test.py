"""Offline tests for the CPS-derived Retevis RA89R driver.

These replay the transport recovered from the Retevis RA89R Programming
Software against a fake radio. They do not prove the driver works on a real
RA89R.
"""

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
        "newchirp_chirp_bridge_ra89r",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


bridge = _load_bridge()
directory = bridge.load_chirp(str(SOURCE), str(VENDOR), str(ROOT / "drivers"))

from chirp import chirp_common  # noqa: E402
from chirp import errors  # noqa: E402
from chirp import memmap  # noqa: E402

ra89r = sys.modules["newchirp.drivers.newchirp_ra89r"]
ra89r.time.sleep = lambda *_args, **_kwargs: None
ra89r.RESPONSE_TIMEOUT = 0.2

# Channel 1 of the vendor default image shipped with the CPS
# (DefaulFile.icf): 144.975 MHz simplex, no tones, High, Wide, "CH-01".
VENDOR_CHANNEL_1 = bytes.fromhex(
    "DC36DD00DC36DD00FF0FFF0F000403" + "43482D303120"
)


def _image():
    image = bytearray(b"\xFF" * ra89r.MEM_SIZE)
    image[ra89r.NAME_BASE:ra89r.NAME_BASE + 2000] = b" " * 2000
    image[ra89r.ACTIVE_BASE:ra89r.ACTIVE_BASE + 0x40] = bytes(0x40)
    image[ra89r.RADIO_NAME_BASE:ra89r.RADIO_NAME_BASE + 16] = (
        b"RA89_Plus".ljust(16, b" "))
    image[0:21] = VENDOR_CHANNEL_1
    image[ra89r.ACTIVE_BASE] = 0x01
    image[ra89r.SKIP_BASE] = 0x01
    return image


def _handshake_body(code=b"\x00\x00", kill=b"\x00\x00"):
    # 29 decoded bytes, the size of the CPS's 36-byte handshake reply.
    body = bytearray(b"RA89" + bytes(25))
    body[-6:-4] = code
    body[-4:-2] = kill
    return bytes(body)


class FakeRA89R:
    def __init__(self, image, code=b"\x00\x00", accept_code=True,
                 echo=False, fail_write_at=None):
        self.image = bytearray(image)
        self.code = code
        self.accept_code = accept_code
        self.echo = echo
        self.fail_write_at = fail_write_at
        self.baudrate = 9600
        self.timeout = 0.25
        self.dtr = False
        self.rts = False
        self.commands = []
        self.pending = bytearray()

    @property
    def in_waiting(self):
        return len(self.pending)

    def reset_input_buffer(self):
        self.pending.clear()

    def read(self, count):
        data = bytes(self.pending[:count])
        del self.pending[:count]
        return data

    def _reply(self, command, body):
        self.pending.extend(ra89r.encode_reply(command, body))

    def _ack(self):
        self._reply(ra89r.CMD_ACK, b"\x00")

    def write(self, frame):
        frame = bytes(frame)
        if self.echo:
            self.pending.extend(frame)
        command, body = ra89r.decode_host_frame(frame)
        self.commands.append((command, body))
        if command == ra89r.CMD_HANDSHAKE:
            assert body == b"RA89", body
            self._reply(ra89r.CMD_HANDSHAKE_REPLY,
                        _handshake_body(code=self.code))
        elif command == ra89r.CMD_CODE:
            if self.accept_code:
                self._ack()
            else:
                self._reply(ra89r.CMD_ACK, b"\x01")
        elif command in (ra89r.CMD_ENTER_READ, ra89r.CMD_ENTER_WRITE):
            assert body == bytes.fromhex("0000000000002F80"), body.hex()
            self._ack()
        elif command == ra89r.CMD_READ:
            address = int.from_bytes(body[:4], "big")
            length = int.from_bytes(body[4:6], "big")
            self._reply(ra89r.CMD_DATA_REPLY,
                        body + bytes(self.image[address:address + length]))
        elif command == ra89r.CMD_WRITE:
            address = int.from_bytes(body[:4], "big")
            length = int.from_bytes(body[4:6], "big")
            data = body[6:]
            assert len(data) == length
            if address == self.fail_write_at:
                return
            self.image[address:address + length] = data
            self._ack()
        elif command == ra89r.CMD_END:
            assert body == b"RA89"
            self._ack()
        else:
            raise AssertionError("unexpected command %02X" % command)


def _radio(image=None, pipe=None):
    radio = ra89r.NewChirpRA89RRadio(pipe)
    if image is not None:
        radio._mmap = memmap.MemoryMapBytes(bytes(image))
    return radio


def _memory(number, **fields):
    mem = chirp_common.Memory()
    mem.number = number
    mem.freq = 146_520_000
    mem.offset = 0
    mem.mode = "FM"
    mem.power = ra89r.POWER_LEVELS[0]
    for name, value in fields.items():
        setattr(mem, name, value)
    return mem


class FramingTest(unittest.TestCase):
    def test_every_byte_value_round_trips(self):
        body = bytes(range(256))
        frame = ra89r.encode_frame(ra89r.CMD_WRITE, body)
        self.assertNotIn(0xFD, frame[5:-1])
        self.assertEqual(ra89r.decode_host_frame(frame),
                         (ra89r.CMD_WRITE, body))

    def test_escape_matches_cps(self):
        # 0x7A + 0x80 = 0xFA, above 249: the CPS sends FF 0A.
        frame = ra89r.encode_frame(ra89r.CMD_WRITE, b"\x7A")
        self.assertEqual(frame, bytes.fromhex("FEFEEEEFE4FF0AFF0AFD"))

    def test_handshake_frame(self):
        self.assertEqual(
            ra89r.encode_frame(ra89r.CMD_HANDSHAKE, b"RA89"),
            bytes.fromhex("FEFEEEEFE0D2C1B8B984FD"),
        )

    def test_ack_is_eight_raw_bytes(self):
        self.assertEqual(
            ra89r.encode_reply(ra89r.CMD_ACK, b"\x00"),
            bytes.fromhex("FEFEEFEEE68080FD"),
        )

    def test_bad_checksum_is_rejected(self):
        frame = bytearray(ra89r.encode_reply(ra89r.CMD_ACK, b"\x00"))
        frame[-2] = 0x81
        with self.assertRaises(errors.RadioError):
            ra89r.decode_body(bytes(frame[5:-1]))


class TransportTest(unittest.TestCase):
    def test_download_reads_whole_image(self):
        source = _image()
        source[0x2F7F] = 0x5A
        pipe = FakeRA89R(source)
        radio = _radio(pipe=pipe)
        radio.sync_in()
        self.assertEqual(radio._packed(), bytes(source))
        self.assertTrue(pipe.dtr and pipe.rts)
        self.assertEqual(pipe.baudrate, 57600)
        commands = [command for command, _ in pipe.commands]
        self.assertEqual(commands[:2], [ra89r.CMD_HANDSHAKE,
                                        ra89r.CMD_ENTER_READ])
        self.assertEqual(commands[-1], ra89r.CMD_END)
        reads = [body for command, body in pipe.commands
                 if command == ra89r.CMD_READ]
        self.assertEqual(len(reads), 24)
        self.assertEqual(reads[-1], bytes.fromhex("00002E000180"))

    def test_download_ignores_one_wire_echo(self):
        pipe = FakeRA89R(_image(), echo=True)
        radio = _radio(pipe=pipe)
        radio.sync_in()
        self.assertEqual(radio._packed(), bytes(_image()))

    def test_open_code_is_sent_when_requested(self):
        pipe = FakeRA89R(_image(), code=b"\x34\x35")
        _radio(pipe=pipe).sync_in()
        self.assertIn((ra89r.CMD_CODE, b"\xFF\xFF\xFF\xFF"), pipe.commands)

    def test_password_protected_radio_is_explained(self):
        pipe = FakeRA89R(_image(), code=b"\x34\x35", accept_code=False)
        with self.assertRaisesRegex(errors.RadioError, "password"):
            _radio(pipe=pipe).sync_in()
        commands = [command for command, _ in pipe.commands]
        self.assertNotIn(ra89r.CMD_ENTER_READ, commands)

    def test_upload_writes_every_block_in_order(self):
        image = _image()
        image[0x2000] = 0x33
        pipe = FakeRA89R(bytes(ra89r.MEM_SIZE))
        _radio(image, pipe).sync_out()
        self.assertEqual(bytes(pipe.image), bytes(image))
        writes = [int.from_bytes(body[:4], "big")
                  for command, body in pipe.commands
                  if command == ra89r.CMD_WRITE]
        self.assertEqual(writes, list(range(0, 0x2F80, 0x200)))
        self.assertEqual(pipe.commands[1][0], ra89r.CMD_ENTER_WRITE)
        self.assertEqual(pipe.commands[-1][0], ra89r.CMD_END)

    def test_upload_stops_on_missing_ack(self):
        pipe = FakeRA89R(bytes(ra89r.MEM_SIZE), fail_write_at=0x400)
        with self.assertRaisesRegex(errors.RadioError,
                                    "write stopped at 0x0400"):
            _radio(_image(), pipe).sync_out()
        writes = [body for command, body in pipe.commands
                  if command == ra89r.CMD_WRITE]
        self.assertEqual(len(writes), 3)

    def test_upload_refuses_wrong_size_image(self):
        pipe = FakeRA89R(bytes(ra89r.MEM_SIZE))
        with self.assertRaises(errors.RadioError):
            _radio(bytes(0x22A0), pipe).sync_out()
        self.assertEqual(pipe.commands, [])


class ChannelTest(unittest.TestCase):
    def test_vendor_default_channel(self):
        mem = _radio(_image()).get_memory(1)
        self.assertFalse(mem.empty)
        self.assertEqual(mem.freq, 144_975_000)
        self.assertEqual(mem.duplex, "")
        self.assertEqual(mem.tmode, "")
        self.assertEqual(mem.name, "CH-01")
        self.assertEqual(mem.mode, "FM")
        self.assertEqual(str(mem.power), "High")
        self.assertEqual(mem.skip, "")
        self.assertTrue(_radio(_image()).get_memory(2).empty)

    def test_round_trip_fields(self):
        radio = _radio(_image())
        cases = [
            _memory(2, name="REPEATER", duplex="-", offset=600_000,
                    tmode="TSQL", rtone=100.0, ctone=100.0,
                    mode="NFM", power=ra89r.POWER_LEVELS[2], skip="S"),
            _memory(3, freq=146_000_000, duplex="split",
                    offset=446_000_000, tmode="DTCS", dtcs=23,
                    rx_dtcs=23, dtcs_polarity="RN"),
            _memory(4, freq=145_500_000, tmode="Cross",
                    cross_mode="Tone->DTCS", rtone=88.5, rx_dtcs=754,
                    dtcs_polarity="NR"),
            _memory(5, freq=162_550_000, duplex="off"),
        ]
        for mem in cases:
            radio.set_memory(mem)
            back = radio.get_memory(mem.number)
            for field in ("freq", "duplex", "offset", "tmode", "mode",
                          "skip", "name"):
                self.assertEqual(getattr(back, field), getattr(mem, field),
                                 (mem.number, field))
            self.assertEqual(str(back.power), str(mem.power))
            if mem.tmode in ("TSQL", "Tone"):
                self.assertEqual(back.ctone, mem.ctone)
            if mem.tmode == "DTCS":
                self.assertEqual(back.dtcs, mem.dtcs)
                self.assertEqual(back.dtcs_polarity, mem.dtcs_polarity)
            if mem.tmode == "Cross":
                self.assertEqual(back.cross_mode, mem.cross_mode)
                self.assertEqual(back.rtone, mem.rtone)
                self.assertEqual(back.rx_dtcs, mem.rx_dtcs)
                self.assertEqual(back.dtcs_polarity, mem.dtcs_polarity)

    def test_record_layout_matches_cps(self):
        radio = _radio(_image())
        radio.set_memory(_memory(
            7, freq=146_520_000, tmode="DTCS", dtcs=23, rx_dtcs=23,
            dtcs_polarity="RR", power=ra89r.POWER_LEVELS[1], mode="NFM",
            name="ABCDEFGH"))
        image = radio._packed()
        raw = image[6 * 21:7 * 21]
        self.assertEqual(raw[0:4], (14_652_000).to_bytes(4, "little"))
        self.assertEqual(raw[8:10], bytes.fromhex("1300"))  # 023 octal
        self.assertEqual(raw[10:12], bytes.fromhex("13C0"))  # both inverted
        self.assertEqual(raw[12], (1 << 6) | (2 << 4))  # Mid power, narrow
        self.assertEqual(raw[13] & 0x04, 0x04)  # name present
        self.assertEqual(raw[15:21], b"ABCDEF")
        name = ra89r.NAME_BASE + 6 * 10
        self.assertEqual(image[name:name + 10], b"GH" + b" " * 8)
        self.assertTrue(image[ra89r.ACTIVE_BASE] & 0x40)
        self.assertTrue(image[ra89r.SKIP_BASE] & 0x40)

    def test_unknown_bits_are_preserved(self):
        image = _image()
        image[12] |= 0x03
        image[13] |= 0xE0
        image[14] = 0xF3
        radio = _radio(image)
        mem = radio.get_memory(1)
        mem.freq = 145_000_000
        radio.set_memory(mem)
        raw = radio._packed()[0:21]
        self.assertEqual(raw[12] & 0x03, 0x03)
        self.assertEqual(raw[13] & 0xE0, 0xE0)
        self.assertEqual(raw[14], 0xF3)

    def test_delete_clears_active_bit_only(self):
        radio = _radio(_image())
        before = radio._packed()
        mem = chirp_common.Memory()
        mem.number = 1
        mem.empty = True
        radio.set_memory(mem)
        after = radio._packed()
        self.assertTrue(radio.get_memory(1).empty)
        self.assertEqual(after[0:21], before[0:21])
        self.assertEqual(after[ra89r.ACTIVE_BASE], 0)

    def test_settings_outside_channels_are_untouched(self):
        radio = _radio(_image())
        before = radio._packed()
        radio.set_memory(_memory(9, name="X"))
        after = radio._packed()
        for start, end in ((ra89r.BAND_BASE, ra89r.MEM_SIZE),):
            self.assertEqual(after[start:end], before[start:end])

    def test_driver_is_registered(self):
        cls = directory.get_radio("Retevis_RA89R")
        self.assertIs(cls, ra89r.NewChirpRA89RRadio)


if __name__ == "__main__":
    unittest.main()
