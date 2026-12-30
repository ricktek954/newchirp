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
    """A WP970I-family radio on the other end of the cable."""

    def __init__(self, magic, ends_after_last_block, wants_ack_prefix,
                 answers_the_prefix=False):
        self.magic = magic
        # The 06 ahead of a frame gets its own 06, the frame's comes late,
        # and anything sent before that is lost.
        self.double = answers_the_prefix
        self.late = False
        self.ends = ends_after_last_block
        self.prefix = wants_ack_prefix
        self.memory = bytearray(b"\x11" * 0x2000)
        self.open = False
        self.last_read = None
        self.sessions = 0
        self.writes = []
        self.out = bytearray()
        self.timeout = 0
        self.baudrate = 0
        self.parity = "N"

    def read(self, amount):
        if self.late and not self.out and self.timeout >= 0.1:
            self.late = False
            return b"\x06"
        data = bytes(self.out[:amount])
        del self.out[:amount]
        return data

    def write(self, data):
        data = bytes(data)
        if self.late:
            return
        if data == self.magic:
            self.open, self.sessions, self.last_read = (
                True, self.sessions + 1, None)
            self.out += b"\x06"
        elif not self.open:
            return
        elif data == b"\x02":
            self.out += bytes.fromhex("aa307904000520dd")
        elif data == b"\x06":
            if self.ends and self.last_read == 0x1FC0:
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
            if self.prefix and data[:1] != b"\x06":
                return
            address = int.from_bytes(frame[1:3], "big")
            self.memory[address:address + 16] = frame[4:20]
            self.writes.append((address, data[:1] == b"\x06"))
            self.out += b"\x06"
            self.late = self.double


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

    def _upload(self, model, **kwargs):
        radio_class = self.directory.get_radio(model)
        pipe = FakeRadio(radio_class._magic[0], **kwargs)
        image = bytearray(b"\x11" * 0x2008)
        image[0x20:0x30] = b"\x22" * 16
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

    def test_radio_that_ends_the_session_is_written_like_the_cps(self):
        for model in ("Baofeng_BF-A58", "Baofeng_UV-9R"):
            pipe = self._upload(model, ends_after_last_block=True,
                                wants_ack_prefix=True)
            self.assertEqual(pipe.sessions, 2, model)
            self.assertEqual(pipe.memory[0x20:0x30], b"\x22" * 16)
            self.assertTrue(all(prefixed for _a, prefixed in pipe.writes))
            addresses = [address for address, _p in pipe.writes]
            self.assertEqual(addresses[0], 0)
            self.assertEqual(len(addresses), len(set(addresses)))

    def test_radio_that_answers_the_prefix_and_the_frame(self):
        """An owner's V2 radio took block 0x0000 and was silent at 0x0010
        (mailbox UID 1935)."""
        pipe = self._upload("Baofeng_BF-A58", ends_after_last_block=True,
                            wants_ack_prefix=True, answers_the_prefix=True)
        self.assertEqual(pipe.memory[0x20:0x30], b"\x22" * 16)
        addresses = [address for address, _p in pipe.writes]
        self.assertEqual(addresses[:3], [0x0000, 0x0010, 0x0020])
        self.assertEqual(len(addresses), len(set(addresses)))

    def test_radio_that_answers_keeps_the_stock_upload(self):
        for model in ("Baofeng_BF-A58", "Baofeng_UV-9R"):
            pipe = self._upload(model, ends_after_last_block=False,
                                wants_ack_prefix=False)
            self.assertEqual(pipe.sessions, 1, model)
            self.assertEqual(pipe.memory[0x20:0x30], b"\x22" * 16)
            self.assertFalse(any(prefixed for _a, prefixed in pipe.writes))


if __name__ == "__main__":
    unittest.main()
