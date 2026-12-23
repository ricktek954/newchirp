"""A channel marked Skip must not stop a live Icom CI-V write.

IC-7300 report (mailbox UID 1670, Linux 1.0.99): the owner read the
memories, edited them and wrote 17 channels; the write stopped with
KeyError: 'skip' after the first CI-V 1A 00 exchanges. CHIRP's icomciv
set_memory sets memobj.skip = 0 for a Skip channel, and only the IC-7000 and
IC-7410 memory layouts have that field.
"""

import importlib.util
from pathlib import Path
import sys
import unittest

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_icomciv_skip", ROOT / "scripts/chirp_bridge.py"
    )
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


class FakeCIVRadio:
    """CI-V radio, by default behind an echoing interface.

    Memory reads (1A 00 + location) answer with the stored frame, or with
    the location and FF for an empty memory. Writes are stored and
    acknowledged with FB.
    """

    def __init__(self, address, location_bytes=2, echo=True):
        self.address = address
        self.echo = echo
        self.location_bytes = location_bytes
        self.memories = {}
        self.writes = []
        self.out = bytearray()
        self.timeout = 1
        self.baudrate = 19200

    def reset_input_buffer(self):
        self.out.clear()

    def write(self, raw):
        raw = bytes(raw)
        if self.echo:
            self.out += raw
        if raw[2] == self.address and raw[4:6] == b"\x1a\x00":
            body = raw[6:-1]
            reply = b"\xfe\xfe\xe0" + bytes([self.address])
            if len(body) <= self.location_bytes:
                data = self.memories.get(body, body + b"\xff")
                self.out += reply + b"\x1a\x00" + data + b"\xfd"
            else:
                self.writes.append(body)
                self.memories[body[:self.location_bytes]] = body
                self.out += reply + b"\xfb\xfd"
        return len(raw)

    def read(self, count):
        data = bytes(self.out[:count])
        del self.out[:count]
        return data

    def close(self):
        pass


class IcomCIVSkipCompatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(chirp_source()), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        from chirp import chirp_common
        from chirp.drivers import icomciv
        cls.chirp_common = chirp_common
        cls.icomciv = icomciv
        cls.compat = sys.modules[
            "newchirp.drivers.newchirp_icomciv_skip_compat"]

    def _memory(self, number, freq, mode, name, skip="S"):
        mem = self.chirp_common.Memory()
        mem.number = number
        mem.freq = freq
        mem.mode = mode
        mem.name = name
        mem.skip = skip
        return mem

    def _write_and_read(self, radio, pipe, mem):
        radio.set_memory(mem)
        self.assertEqual(len(pipe.writes), 1)
        return radio.get_memory(mem.number)

    def test_ic7300_writes_a_skip_channel(self):
        pipe = FakeCIVRadio(0x94)
        radio = self.directory.get_radio("Icom_IC-7300")(pipe)
        self.assertEqual(radio.get_features().valid_skips, [])
        mem = self._write_and_read(
            radio, pipe, self._memory(5, 14_074_000, "USB", "FT8"))
        self.assertEqual(mem.freq, 14_074_000)
        self.assertEqual(mem.mode, "USB")
        self.assertEqual(mem.name, "FT8")
        self.assertEqual(mem.skip, "")

    def test_ic7300_special_channel_with_skip(self):
        pipe = FakeCIVRadio(0x94)
        radio = self.directory.get_radio("Icom_IC-7300")(pipe)
        mem = self._memory(100, 7_074_000, "LSB", "P1")
        radio.set_memory(mem)
        self.assertEqual(pipe.writes[-1][:2], b"\x01\x00")
        self.assertEqual(radio.get_memory(100).freq, 7_074_000)

    def test_ic7610_writes_a_skip_channel(self):
        pipe = FakeCIVRadio(0x98)
        radio = self.directory.get_radio("Icom_IC-7610")(pipe)
        mem = self._write_and_read(
            radio, pipe, self._memory(7, 18_100_000, "CW", "CW"))
        self.assertEqual(mem.freq, 18_100_000)

    def test_ic9700_band_writes_a_skip_channel(self):
        # The IC-9700's USB CI-V port does not echo.
        pipe = FakeCIVRadio(0xA2, location_bytes=3, echo=False)
        parent = self.directory.get_radio("Icom_IC-9700")(pipe)
        band = parent.get_sub_devices()[0]
        mem = self._write_and_read(
            band, pipe, self._memory(3, 145_500_000, "FM", "2M"))
        self.assertEqual(mem.freq, 145_500_000)
        self.assertEqual(mem.skip, "")

    def test_ic7200_writes_a_skip_channel(self):
        pipe = FakeCIVRadio(0x76)
        radio = self.directory.get_radio("Icom_IC-7200")(pipe)
        mem = self._write_and_read(
            radio, pipe, self._memory(4, 3_573_000, "USB", ""))
        self.assertEqual(mem.freq, 3_573_000)

    def test_layouts_with_a_skip_field_keep_chirp_behaviour(self):
        # Only the IC-7000 and IC-7410 layouts store a skip flag.
        self.assertTrue(self.compat.frame_has_skip(
            self.icomciv.BankMemFrame))
        self.assertTrue(self.compat.frame_has_skip(
            self.icomciv.IC7410MemFrame))
        for name in ("IC7300MemFrame", "IC7610MemFrame", "IC9700MemFrame",
                     "MemFrame", "IC7400MemFrame", "IC910MemFrame"):
            self.assertFalse(
                self.compat.frame_has_skip(getattr(self.icomciv, name)), name)

        pipe = FakeCIVRadio(0x80)
        radio = self.directory.get_radio("Icom_IC-7410")(pipe)
        radio.set_memory(self._memory(2, 14_200_000, "USB", "SKIP"))
        frame = radio._classes["mem"]()
        frame.set_data(pipe.writes[-1])
        self.assertEqual(int(frame.get_obj().skip), 0)

    def test_bridge_upload_of_edited_channels_marked_skip(self):
        # The owner's path: read, edit (a CSV or the edit screen marks some
        # channels Skip although the IC-7300 has no scan skip), write.
        pipe = FakeCIVRadio(0x94)
        radio = self.directory.get_radio("Icom_IC-7300")(pipe)
        items = []
        for location in range(1, 18):
            items.append({
                "location": location, "name": "CH%02d" % location,
                "frequency": "%.6f" % (7.0 + location / 100.0),
                "offset": "0", "duplex": "", "tone": "", "txTone": 88.5,
                "rxTone": 88.5, "dtcs": 23, "dtcsPolarity": "NN",
                "rxDtcs": 23, "crossMode": "Tone->Tone", "mode": "LSB",
                "step": 5.0, "skip": "S" if location % 2 else "",
                "comment": "",
            })
        skipped, adjusted, written = self.bridge.prepare_upload_channels(
            radio, items)
        self.assertEqual(skipped, [])
        self.assertEqual(written, 17)
        self.assertEqual(len(pipe.writes), 17)
        flagged = {entry["location"] for entry in adjusted
                   if "skip" in entry["fields"]}
        self.assertEqual(flagged, set(range(1, 18, 2)))
        mem = radio.get_memory(9)
        self.assertEqual(mem.freq, 7_090_000)
        self.assertEqual(mem.name, "CH09")


if __name__ == "__main__":
    unittest.main()
