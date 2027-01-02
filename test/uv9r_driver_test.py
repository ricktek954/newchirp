"""Offline checks for the UV-9R write-acknowledgment retry."""

import importlib
import importlib.util
from pathlib import Path
import sys
import unittest


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_uv9r",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class UV9RDriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.directory = bridge.load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_class = cls.directory.get_radio("Baofeng_UV-9R")
        cls.driver = importlib.import_module(cls.radio_class.__module__)

    def test_newchirp_driver_replaces_bundled_uv9r(self):
        self.assertEqual(self.radio_class.__name__, "UV9R")
        self.assertEqual(
            self.radio_class.__module__,
            "newchirp.drivers.newchirp_uv9r",
        )

    def test_retry_resends_identical_write_block_until_ack(self):
        frame = b"X" + bytes.fromhex("000010") + b"\xAA" * 16
        replies = [
            self.driver.errors.RadioNoContactLikelyK1(),
            b"\x00",
            b"\x06",
        ]
        sends = []

        def send(_radio, data):
            sends.append(bytes(data))

        def receive(_radio, _amount):
            reply = replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply

        ack = self.driver._read_write_ack(
            object(),
            frame,
            send,
            receive,
        )

        self.assertEqual(ack, b"\x06")
        self.assertEqual(sends, [frame, frame])

    def test_failure_names_the_unacknowledged_block(self):
        frame = b"X" + bytes.fromhex("002000") + b"\xAA" * 16

        with self.assertRaisesRegex(
            Exception,
            r"write block 0x0020 after 3 attempts",
        ):
            self.driver._read_write_ack(
                object(),
                frame,
                lambda _radio, _data: None,
                lambda _radio, _amount: b"",
            )


class FakeRadio:
    """A WP970I-family radio on the other end of the cable.

    ``newer`` models the owner's V2 radio: the session ends once the last
    block is read, and a write must follow Baofeng's channel window (one
    channel block, its name block, the next channel), or it goes silent.
    """

    def __init__(self, magic, newer):
        self.magic = magic
        self.newer = newer
        self.memory = bytearray(b"\x11" * 0x2000)
        self.open = False
        self.last_read = None
        self.sessions = 0
        self.writes = []
        self.frames = []
        self.silent_at = None
        self.out = bytearray()
        self.timeout = 0
        self.baudrate = 0
        self.parity = "N"

    def read(self, amount):
        data = bytes(self.out[:amount])
        del self.out[:amount]
        return data

    def write(self, data):
        data = bytes(data)
        if data == self.magic:
            self.open, self.sessions, self.last_read = (
                True, self.sessions + 1, None)
            self.out += b"\x06"
        elif not self.open:
            return
        elif data == b"\x02":
            self.out += bytes.fromhex("aa307904000520dd")
        elif data == b"\x06":
            if self.newer and self.last_read == 0x1FC0:
                self.open = False
                return
            self.out += b"\x06"
        elif data[:1] == b"S":
            address = int.from_bytes(data[1:3], "big")
            self.last_read = address
            self.out += b"X" + data[1:4] + self.memory[
                address:address + data[3]]
        elif data[:2] == b"\x06X" or data[:1] == b"X":
            frame = data[1:] if data[:1] == b"\x06" else data
            address = int.from_bytes(frame[1:3], "big")
            if self.newer:
                count = len(self.writes)
                expected = count // 2 * 16 + (0x1000 if count % 2 else 0)
                empty = frame[4:5] == b"\xff"
                if (data[:1] != b"\x06" or address != expected
                        or frame[3] != (1 if empty else 16)
                        or address == self.silent_at):
                    self.open = False
                    return
            self.memory[address:address + frame[3]] = frame[4:4 + frame[3]]
            self.writes.append(address)
            self.frames.append(data)
            self.out += b"\x06"


class UV9RProUploadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.bridge = bridge
        cls.base = cls.directory.get_radio("Baofeng_BF-A58")
        cls.driver = importlib.import_module(cls.base.__module__)
        cls.driver.time = type("T", (), {"sleep": staticmethod(
            lambda _s: None)})
        cls.driver.baofeng_common.time = cls.driver.time

    def _upload(self, model, newer, silent_at=None, squelch=0x11):
        radio_class = self.directory.get_radio(model)
        pipe = self.pipe = FakeRadio(radio_class._magic[0], newer)
        pipe.silent_at = silent_at
        image = bytearray(b"\x11" * 0x2008)
        image[0x00:0x10] = b"\xff" * 16
        image[0x20:0x30] = b"\x22" * 16
        image[0x1000:0x1010] = b"\xff" * 16
        image[0x1020:0x1030] = b"PMR2" + b"\xff" * 12
        image[0x0E20] = squelch
        radio = radio_class(None)
        radio._mmap = self.driver.baofeng_common.memmap.MemoryMapBytes(
            bytes(image))
        radio.pipe = pipe
        radio.status_fn = lambda _status: None
        radio.sync_out()
        return pipe

    def test_newchirp_owns_the_pro_and_its_aliases(self):
        self.assertEqual(self.base.__module__,
                         "newchirp.drivers.newchirp_uv9r")
        aliases = self.bridge.alias_models(self.directory)
        for model in ("Baofeng_UV-9R_Pro", "Rugged_RH5X"):
            self.assertEqual(aliases[model][1], "Baofeng_BF-A58", model)

    def test_newer_radio_is_written_like_the_cps(self):
        """UIDs 1935 and 1996: 0x0000 taken, silent at 0x0010."""
        for model in ("Baofeng_BF-A58", "Baofeng_UV-9R"):
            pipe = self._upload(model, newer=True)
            self.assertEqual(len(pipe.writes), 256, model)
            self.assertEqual(pipe.writes[:4], [0x0000, 0x1000, 0x0010, 0x1010])
            self.assertEqual(pipe.writes[-2:], [0x07F0, 0x17F0])
            self.assertEqual(pipe.frames[0], bytes.fromhex("0658000001ff"))
            self.assertEqual(pipe.frames[1], bytes.fromhex("0658100001ff"))
            self.assertEqual(
                pipe.frames[4], bytes.fromhex("0658002010") + b"\x22" * 16)
            self.assertEqual(pipe.memory[0], 0xFF)
            self.assertEqual(pipe.memory[0x20:0x30], b"\x22" * 16)
            self.assertEqual(pipe.memory[0x1020:0x1024], b"PMR2")
            self.assertEqual(pipe.memory[0x1800:], b"\x11" * 0x800)

    def test_newer_radio_says_when_settings_were_not_written(self):
        with self.assertRaisesRegex(Exception, "settings were not"):
            self._upload("Baofeng_BF-A58", newer=True, squelch=3)
        self.assertEqual(len(self.pipe.writes), 256)
        self.assertEqual(self.pipe.memory[0x0E20], 0x11)

    def test_newer_radio_says_when_settings_could_not_be_checked(self):
        original = self.driver._read_settings
        self.driver._read_settings = lambda _radio: 1 / 0
        try:
            with self.assertRaisesRegex(Exception, "could not check"):
                self._upload("Baofeng_BF-A58", newer=True)
        finally:
            self.driver._read_settings = original

    def test_newer_radio_going_silent_stops_the_write(self):
        with self.assertRaisesRegex(Exception, "0x0010 .*already be written"):
            self._upload("Baofeng_BF-A58", newer=True, silent_at=0x0010)
        self.assertEqual(self.pipe.writes, [0x0000, 0x1000])
        with self.assertRaisesRegex(Exception, "Nothing was changed"):
            self._upload("Baofeng_BF-A58", newer=True, silent_at=0x0000)
        self.assertEqual(self.pipe.writes, [])

    def test_radio_that_answers_keeps_the_stock_upload(self):
        for model in ("Baofeng_BF-A58", "Baofeng_UV-9R"):
            pipe = self._upload(model, newer=False)
            self.assertEqual(pipe.sessions, 1, model)
            self.assertEqual(pipe.memory[0x20:0x30], b"\x22" * 16)
            self.assertEqual(pipe.writes[:3], [0x0000, 0x0010, 0x0020])
            self.assertTrue(all(f[:1] == b"X" for f in pipe.frames))


if __name__ == "__main__":
    unittest.main()
