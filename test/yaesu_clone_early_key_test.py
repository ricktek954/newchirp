"""A Yaesu clone read recovers when the radio's key was pressed too early.

2026-12-15 VX-5 report (mailbox UID 1477): the bridge opened COM1 about
5 s after the user confirmed the prompt. A key pressed in that gap sends
the ID block to a closed port, and the radio waits for its ACK.
"""

import importlib
import importlib.util
from pathlib import Path
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
VX5_IMAGE = SOURCE / "tests/images/Yaesu_VX-5.img"
ACK = b"\x06"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_yaesu_early_key",
        ROOT / "scripts/chirp_bridge.py",
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class _Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class _FakeVX5:
    """A radio in CLONE mode on a one-wire cable that echoes our bytes."""

    def __init__(self, image, blocks, clock, pressed_early=True,
                 echo=True):
        self.blocks = []
        pos = 0
        for length in blocks:
            self.blocks.append(image[pos:pos + length])
            pos += length
        self.clock = clock
        self.echo = echo
        self.out = bytearray()
        self.waiting = None  # index of the block awaiting an ACK
        self.writes = []
        if pressed_early:
            # Block 0 went to a closed port; the radio waits for the ACK.
            self.waiting = 0

    def press(self):
        if self.waiting is None:
            self.out += self.blocks[0]
            self.waiting = 0

    def read(self, size=1):
        if not self.out:
            self.clock.now += 0.25
            return b""
        data = bytes(self.out[:size])
        del self.out[:size]
        self.clock.now += 0.001
        return data

    def write(self, data):
        self.writes.append(bytes(data))
        if self.echo:
            self.out += data
        if data == ACK and self.waiting is not None:
            following = self.waiting + 1
            self.out += self.blocks[following]
            last = following == len(self.blocks) - 1
            self.waiting = None if last else following
        return len(data)

    def reset_input_buffer(self):
        self.out.clear()


class YaesuCloneEarlyKeyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.directory = bridge.load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.driver = importlib.import_module(
            "newchirp.drivers.newchirp_yaesu_clone"
        )
        cls.image = VX5_IMAGE.read_bytes()

    def setUp(self):
        self.clock = _Clock()
        self._saved_now = self.driver._now
        self.driver._now = self.clock

    def tearDown(self):
        self.driver._now = self._saved_now

    def _radio(self, pipe, on_status):
        radio_class = self.directory.get_radio("Yaesu_VX-5")
        radio = radio_class(pipe)
        radio.status_fn = on_status
        return radio

    def test_patch_is_installed(self):
        from chirp.drivers import yaesu_clone

        self.assertTrue(getattr(
            yaesu_clone._clone_in, "newchirp_release_waiting", False))

    def test_early_press_is_released_and_read_again(self):
        radio_class = self.directory.get_radio("Yaesu_VX-5")
        image = self.image[:radio_class._memsize]
        pipe = _FakeVX5(image, radio_class._block_lengths, self.clock)
        cues = []

        def on_status(status):
            if status.msg.startswith("Radio is ready - press"):
                cues.append(status.msg)
                pipe.press()

        radio = self._radio(pipe, on_status)
        radio.sync_in()

        self.assertEqual(
            cues,
            ["Radio is ready - press [VFO(DW)SC] on the radio now."],
        )
        self.assertEqual(
            radio.get_mmap().get_packed(), image)

    def test_radio_that_stays_silent_still_reports_no_response(self):
        radio_class = self.directory.get_radio("Yaesu_VX-5")
        image = self.image[:radio_class._memsize]
        pipe = _FakeVX5(image, radio_class._block_lengths, self.clock,
                        pressed_early=False)
        cues = []
        radio = self._radio(pipe, lambda status: cues.append(status.msg))

        from chirp import errors

        with self.assertRaises(errors.RadioNoResponse):
            radio.sync_in()
        ready = [cue for cue in cues if cue.startswith("Radio is ready")]
        self.assertEqual(len(ready), 1)
        self.assertIn("Nothing received yet", ready[0])
        self.assertGreater(self.clock.now, self.driver.LISTEN_AGAIN)
        # Upstream's ACK after the silent window, and nothing more.
        self.assertEqual(pipe.writes, [ACK])

    def test_key_pressed_after_the_first_window_is_still_read(self):
        # 2026-12-27 VX-8R report: one silent 15 s window, then failure.
        image = (SOURCE / "tests/images/Yaesu_VX-8R.img").read_bytes()
        radio_class = self.directory.get_radio("Yaesu_VX-8R")
        # The upstream test image was edited without updating its checksum.
        from chirp import memmap
        source = radio_class(None)
        source._mmap = memmap.MemoryMapBytes(image[:radio_class._memsize])
        source.update_checksums()
        image = source._mmap.get_packed()
        pipe = _FakeVX5(image, radio_class._block_lengths, self.clock,
                        pressed_early=False)
        press_at = []
        original_read = pipe.read

        def read(size=1):
            if press_at and self.clock.now >= press_at[0]:
                press_at.clear()
                pipe.press()
            return original_read(size)

        pipe.read = read

        def on_status(status):
            if "Nothing received yet" in status.msg:
                press_at.append(self.clock.now + 30)

        radio = radio_class(pipe)
        radio.status_fn = on_status
        radio.sync_in()

        self.assertEqual(radio.get_mmap().get_packed(), image)
        self.assertIs(radio.pipe, pipe)

    def test_vx8_failure_explains_what_the_display_means(self):
        from chirp import errors

        bridge = sys.modules["newchirp_chirp_bridge_yaesu_early_key"]
        exc = errors.RadioNoResponse()
        for echo in (True, False):
            trace = bridge.RADIO_TRACE = bridge.RadioCommunicationTrace()
            trace.begin(ACK)
            if echo:
                trace.received(ACK)
            message = bridge.bridge_error_message(
                exc, "download", "Yaesu_VX-8R", "COM5")
            self.assertIn("received nothing from the radio", message)
            self.assertIn("MIC/SP jack", message)
            self.assertIn("ERROR", message)
            self.assertEqual(
                "The cable on COM5 sent NewChirp's own data" in message,
                echo)
            self.assertIn("does not work", message)
        self.assertIn("into the DATA jack", bridge.bridge_error_message(
            exc, "download", "Yaesu_VX-8GE", "COM5"))

    def test_vx8_prompts_name_the_right_jack(self):
        for model, jack in (("VX-8R", "MIC/SP jack"),
                            ("VX-8DR", "MIC/SP jack"),
                            ("VX-8GE", "DATA jack")):
            prompts = self.directory.get_radio(
                "Yaesu_" + model).get_prompts()
            for text in (prompts.pre_download, prompts.pre_upload):
                self.assertIn(jack, text, model)
                self.assertEqual("2-wire" in text, model != "VX-8GE")
                other = ({"MIC/SP jack", "DATA jack"} - {jack}).pop()
                self.assertNotIn(other, text, model)

    def test_ready_cue_falls_back_without_a_named_key(self):
        class _Prompts:
            pre_download = "Press the button to send."

        class _Radio:
            def get_prompts(self):
                return _Prompts()

        self.assertEqual(
            self.driver._ready_cue(_Radio()),
            "Radio is ready - press the send key on the radio now.",
        )


if __name__ == "__main__":
    unittest.main()
