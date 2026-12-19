"""TD-H8/TD-H9 fourth-generation model check on read, mailbox UID 1556."""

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
        "newchirp_chirp_bridge_tdh8_detect", ROOT / "scripts/chirp_bridge.py"
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class FakeIdentPipe:
    """Answers the magic with 06, then the 02 query with an identity."""

    def __init__(self, identity, ack=b"\x06"):
        self.timeout = None
        self.written = []
        self._pending = bytearray()
        self._identity = identity
        self._ack = ack

    def write(self, data):
        self.written.append(bytes(data))
        if data == b"\x02":
            self._pending += self._identity
        elif len(self.written) == 1 or data == b"\x06":
            # Magic, then the second ack after the identity (as the
            # reported trace shows: 06, identity, 06).
            self._pending += self._ack

    def read(self, count):
        chunk = bytes(self._pending[:count])
        del self._pending[:count]
        return chunk


class TDH8FourthGenDetectTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge = _load_bridge()
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers")
        )
        cls.driver = importlib.import_module(
            "newchirp.drivers.newchirp_tdh8_serial"
        )
        from chirp import errors

        cls.errors = errors

    def test_matching_identity_returns_the_selected_profile(self):
        radio_class = self.driver.TIDRadioTDH9HAM
        pipe = FakeIdentPipe(b"TDH9\xff\xff\xffH")
        self.assertIs(radio_class.detect_from_serial(pipe), radio_class)

    def test_plain_td_h9_read_as_ham_names_the_right_model(self):
        # The reported radio answered TDH9\xff\xff\xffN with TD-H9-HAM
        # selected and stopped with a bare "Unsupported model".
        pipe = FakeIdentPipe(b"TDH9\xff\xff\xffN")
        with self.assertRaises(self.errors.RadioError) as caught:
            self.driver.TIDRadioTDH9HAM.detect_from_serial(pipe)
        message = str(caught.exception)
        self.assertIn("identifies as the TIDRADIO TD-H9,", message)
        self.assertIn("not the TD-H9-HAM", message)
        self.assertIn("Select TIDRADIO TD-H9, then read again", message)
        self.assertIn("The radio was not changed", message)
        self.assertNotIn("Unsupported model", message)

    def test_every_g4_profile_names_each_sibling(self):
        profiles = self.driver._TDH8FourthGenMixin.__subclasses__()
        self.assertEqual(len(profiles), 6)
        for selected in profiles:
            for actual in profiles:
                if actual is selected:
                    continue
                with self.subTest(selected=selected.MODEL,
                                  actual=actual.MODEL):
                    pipe = FakeIdentPipe(actual.ident_mode)
                    with self.assertRaises(self.errors.RadioError) as caught:
                        selected.detect_from_serial(pipe)
                    self.assertIn("Select %s %s" % (actual.VENDOR,
                                                     actual.MODEL),
                                  str(caught.exception))

    def test_unknown_identity_reports_both_identities(self):
        pipe = FakeIdentPipe(b"TDH7\xff\xff\xffN")
        with self.assertRaises(self.errors.RadioError) as caught:
            self.driver.TIDRadioTDH9.detect_from_serial(pipe)
        self.assertIn("received b'TDH7", str(caught.exception))

    def test_silent_radio_is_no_response(self):
        pipe = FakeIdentPipe(b"", ack=b"")
        with self.assertRaises(self.errors.RadioNoResponse):
            self.driver.TIDRadioTDH9.detect_from_serial(pipe)

    def test_write_message_is_unchanged(self):
        radio = self.driver.TIDRadioTDH9
        message = self.driver._model_mismatch_message(
            radio, b"TDH9\xff\xff\xffG")
        self.assertIn("Select TIDRADIO TD-H9-GMRS, read the radio again, "
                      "then write. Nothing was written.", message)


if __name__ == "__main__":
    unittest.main()
