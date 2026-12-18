"""Offline tests for the BTECH UV-PRO Bluetooth link override."""

import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_btech_uvpro",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _frame(cmd, body):
    return (bytes([0xFF, 0x01, 0x00, len(body)]) +
            struct.pack(">HH", 2, 0x8000 | cmd) + bytes(body))


# Status 0, vendor 1, product 2, hw 3, soft_ver 147, 30 channels.
DEV_INFO_REPLY = _frame(4, bytes([0, 1, 0, 2, 3, 0, 147, 0x04, 0x01, 30]))


class FakeLink:
    """Plays one scripted reply per request, like an SPP port."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.buffer = bytearray()
        self.written = []
        self.timeout = None

    def write(self, data):
        self.written.append(bytes(data))
        if self.replies:
            self.buffer += self.replies.pop(0)

    def read(self, count):
        data = bytes(self.buffer[:count])
        del self.buffer[:count]
        return data

    def reset_input_buffer(self):
        self.buffer.clear()

    def log(self, _message):
        pass


class BTECHUVPROCompatTest(unittest.TestCase):
    """2026-12-06 report (mailbox UID 1281): firmware 0.9.6 answered the
    first GET_DEV_INFO with "fe 00 00 00" and CHIRP's driver stopped with
    "Unexpected data from radio (cmd 4): fe 00"."""

    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.bridge.load_chirp(str(SOURCE), str(VENDOR), str(ROOT / "drivers"))
        from chirp.drivers import btech_uvpro
        from chirp import errors

        cls.driver = btech_uvpro
        cls.errors = errors

    def setUp(self):
        patcher = mock.patch("time.sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def _open(self, replies):
        link = FakeLink(replies)
        radio = self.driver.BTECHUVPRORadio(link)
        return radio, link

    def test_stray_bytes_before_the_reply_are_skipped(self):
        radio, link = self._open([b"\xfe\x00\x00\x00" + DEV_INFO_REPLY])

        self.assertEqual(radio.dev_info["soft_ver"], 147)
        self.assertEqual(radio.dev_info["channel_count"], 30)
        self.assertEqual(link.written[0], bytes.fromhex("ff01000100020004 03"
                                                        .replace(" ", "")))

    def test_a_lone_ff_in_the_noise_does_not_break_framing(self):
        radio, _ = self._open([b"\xfe\xff\x00\xff" + DEV_INFO_REPLY])

        self.assertEqual(radio.dev_info["soft_ver"], 147)

    def test_get_dev_info_is_resent_when_only_noise_arrives(self):
        radio, link = self._open([b"\xfe\x00\x00\x00", DEV_INFO_REPLY])

        self.assertEqual(radio.dev_info["soft_ver"], 147)
        dev_info_requests = [w for w in link.written if w[6:8] == b"\x00\x04"]
        self.assertEqual(len(dev_info_requests), 2)

    def test_waits_before_the_first_command(self):
        self._open([DEV_INFO_REPLY])

        self.sleep.assert_any_call(0.2)

    def test_gives_up_after_three_silent_attempts(self):
        with self.assertRaises(self.errors.RadioError) as caught:
            self._open([b"\xfe\x00\x00\x00"] * 3)

        self.assertIn("fe 00 00 00", str(caught.exception))
        self.assertIn("no reply", str(caught.exception))

    def test_an_error_status_is_not_retried(self):
        link_reply = _frame(4, bytes([1]))
        with self.assertRaises(self.errors.RadioError) as caught:
            self._open([link_reply, DEV_INFO_REPLY])

        self.assertIn("GET_DEV_INFO failed", str(caught.exception))

    def test_endless_noise_is_reported(self):
        with self.assertRaises(self.errors.RadioError) as caught:
            self._open([b"\xfe\x00" * 400] * 3)

        self.assertIn("Unexpected data from radio (cmd 4)",
                      str(caught.exception))



def _dev_info(soft_ver):
    return _frame(4, bytes([0, 1, 0, 2, 3, soft_ver >> 8, soft_ver & 0xFF,
                            0x04, 0x01, 30]))


class ChannelStoreLink(FakeLink):
    """Answers READ_RF_CH and WRITE_RF_CH from stored 25-byte records."""

    def __init__(self, dev_info, corrupt_writes=False, sets_sign=False):
        super().__init__([])
        self.dev_info = dev_info
        self.records = {n: bytes([n]) + bytes(24) for n in range(30)}
        self.corrupt_writes = corrupt_writes
        # Firmware 0.9.6 sets byte 13 bit 0x04 on every record it stores
        # (2026-12-13, mailbox UIDs 1450-1452).
        self.sets_sign = sets_sign

    def write(self, data):
        data = bytes(data)
        self.written.append(data)
        cmd = struct.unpack(">H", data[6:8])[0]
        body = data[8:]
        if cmd == 4:
            self.buffer += self.dev_info
        elif cmd == 13:
            self.buffer += _frame(13, bytes([0]) + self.records[body[0]])
        elif cmd == 14:
            stored = bytearray(body)
            if self.corrupt_writes:
                # Corrupt only the first write; the restore lands intact.
                self.corrupt_writes = False
                stored[-1] ^= 0xFF
            if self.sets_sign:
                stored[13] |= 0x04
            self.records[body[0]] = bytes(stored)
            self.buffer += _frame(14, bytes([0, body[0]]))
        else:
            self.buffer += _frame(cmd, bytes([1]))


class BTECHUVPROFirmwareWriteTest(unittest.TestCase):
    """2026-12-09 report (mailbox UID 1375): a soft_ver 150 (firmware 0.9.6)
    radio read fine, but every write stopped with "Writes refused: firmware
    soft_ver 150 is not the tested 147"."""

    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.bridge.load_chirp(str(SOURCE), str(VENDOR), str(ROOT / "drivers"))
        from chirp.drivers import btech_uvpro
        from chirp import errors

        cls.driver = btech_uvpro
        cls.errors = errors

    def setUp(self):
        patcher = mock.patch("time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def _memory(self, number):
        from chirp import chirp_common

        mem = chirp_common.Memory()
        mem.number = number
        mem.freq = 462550000
        mem.duplex = "+"
        mem.offset = 5000000
        mem.tmode = "Tone"
        mem.rtone = 141.3
        mem.name = "GMRS 15R"
        return mem

    def test_firmware_096_can_write_and_reads_back(self):
        link = ChannelStoreLink(_dev_info(150))
        radio = self.driver.BTECHUVPRORadio(link)
        self.assertEqual(radio.dev_info["soft_ver"], 150)

        radio.set_memory(self._memory(3))

        self.assertEqual(radio.get_memory(3).freq, 462550000)
        self.assertEqual(radio.get_memory(3).name, "GMRS 15R")
        writes = [w for w in link.written if w[6:8] == b"\x00\x0e"]
        self.assertEqual(len(writes), 1)

    def test_tested_firmware_093_still_writes(self):
        link = ChannelStoreLink(_dev_info(147))
        radio = self.driver.BTECHUVPRORadio(link)

        radio.set_memory(self._memory(1))

        self.assertEqual(radio.get_memory(1).freq, 462550000)

    def test_other_firmware_stays_blocked(self):
        link = ChannelStoreLink(_dev_info(149))
        radio = self.driver.BTECHUVPRORadio(link)

        with self.assertRaises(self.errors.RadioError) as caught:
            radio.set_memory(self._memory(1))

        self.assertIn("soft_ver 149", str(caught.exception))
        self.assertFalse([w for w in link.written if w[6:8] == b"\x00\x0e"])

    def test_a_bad_read_back_restores_the_original(self):
        link = ChannelStoreLink(_dev_info(150), corrupt_writes=True)
        radio = self.driver.BTECHUVPRORadio(link)
        original = link.records[4]

        with self.assertRaises(self.errors.RadioError) as caught:
            radio.set_memory(self._memory(5))

        self.assertIn("restored and verified", str(caught.exception))
        self.assertEqual(link.records[4], original)

    def test_erasing_an_empty_096_slot_writes_nothing(self):
        """2026-12-10 report (mailbox UID 1390): firmware 0.9.6 keeps bit
        0x04 of byte 13 on an empty channel. Erasing it wrote zeros, read
        the bit back and stopped with "Read-back mismatch on memory 0"."""
        link = ChannelStoreLink(_dev_info(150))
        link.records[0] = bytes(13) + bytes([0x04]) + bytes(11)
        radio = self.driver.BTECHUVPRORadio(link)
        self.assertTrue(radio.get_memory(1).empty)

        radio.erase_memory(1)

        self.assertFalse([w for w in link.written if w[6:8] == b"\x00\x0e"])
        self.assertEqual(link.records[0][13], 0x04)

    def test_erasing_a_used_slot_still_writes_and_verifies(self):
        link = ChannelStoreLink(_dev_info(150))
        radio = self.driver.BTECHUVPRORadio(link)
        radio.set_memory(self._memory(4))

        radio.erase_memory(4)

        self.assertTrue(radio.get_memory(4).empty)
        # Memory 4 is radio index 3; the erased record keeps that index.
        self.assertEqual(link.records[3], bytes([3]) + bytes(24))

    def test_096_radio_set_flag_does_not_fail_writes_or_erases(self):
        """2026-12-13 reports (mailbox UIDs 1450-1452): the radio set byte
        13 bit 0x04 on a written channel (sent 80, got 84) and on an erased
        occupied slot, and both stopped as "Read-back mismatch"."""
        link = ChannelStoreLink(_dev_info(150), sets_sign=True)
        radio = self.driver.BTECHUVPRORadio(link)

        radio.set_memory(self._memory(1))
        self.assertEqual(radio.get_memory(1).name, "GMRS 15R")
        self.assertEqual(link.records[0][13] & 0x04, 0x04)
        radio.erase_memory(1)
        self.assertTrue(radio.get_memory(1).empty)
        # Writing the same channel again is recognised as unchanged.
        radio.set_memory(self._memory(2))
        writes = len([w for w in link.written if w[6:8] == b"\x00\x0e"])
        radio.set_memory(self._memory(2))
        self.assertEqual(
            len([w for w in link.written if w[6:8] == b"\x00\x0e"]), writes)

    def test_other_byte_differences_still_fail_and_restore(self):
        link = ChannelStoreLink(_dev_info(150), corrupt_writes=True,
                                sets_sign=True)
        radio = self.driver.BTECHUVPRORadio(link)
        original = link.records[4]

        with self.assertRaises(self.errors.RadioError) as caught:
            radio.set_memory(self._memory(5))

        self.assertIn("Read-back mismatch", str(caught.exception))
        self.assertIn("restored and verified", str(caught.exception))
        self.assertEqual(link.records[4][:13], original[:13])

    def test_memory_outside_the_group_is_refused(self):
        radio = self.driver.BTECHUVPRORadio(ChannelStoreLink(_dev_info(150)))

        for number in (0, 31):
            with self.assertRaises(self.errors.RadioError):
                radio.set_memory(self._memory(number))


class BTECHUVPRONumberingTest(unittest.TestCase):
    """Ledger w-20261217-9a3f: the BTECH app numbers a group's channels
    1-30; CHIRP showed 0-29. Memory N is radio index N - 1 on the wire."""

    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.bridge.load_chirp(str(SOURCE), str(VENDOR), str(ROOT / "drivers"))
        from chirp.drivers import btech_uvpro
        from chirp import chirp_common, errors

        cls.driver = btech_uvpro
        cls.chirp_common = chirp_common
        cls.errors = errors

    def setUp(self):
        patcher = mock.patch("time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def _memory(self, number, freq=462550000, name="CH"):
        mem = self.chirp_common.Memory()
        mem.number = number
        mem.freq = freq
        mem.name = name
        return mem

    @staticmethod
    def _requests(link, cmd):
        return [w[8:] for w in link.written
                if struct.unpack(">H", w[6:8])[0] == cmd]

    def test_bounds_are_one_to_thirty(self):
        radio = self.driver.BTECHUVPRORadio(ChannelStoreLink(_dev_info(150)))
        self.assertEqual(radio.get_features().memory_bounds, (1, 30))

    def test_memory_one_reads_radio_index_zero(self):
        link = ChannelStoreLink(_dev_info(150))
        radio = self.driver.BTECHUVPRORadio(link)
        radio.set_memory(self._memory(1, freq=146520000, name="FIRST"))
        link.written.clear()
        radio._memcache.clear()

        mem = radio.get_memory(1)

        self.assertEqual(mem.number, 1)
        self.assertEqual(mem.freq, 146520000)
        self.assertEqual(self._requests(link, 13), [b"\x00"])

    def test_memory_one_writes_radio_index_zero(self):
        link = ChannelStoreLink(_dev_info(150))
        radio = self.driver.BTECHUVPRORadio(link)

        radio.set_memory(self._memory(1, name="FIRST"))

        writes = self._requests(link, 14)
        self.assertEqual(len(writes), 1)
        self.assertEqual(writes[0][0], 0)
        self.assertEqual(link.records[0][0], 0)
        self.assertEqual(radio.get_memory(1).name, "FIRST")
        # Nothing else on the radio moved.
        self.assertEqual(link.records[1], bytes([1]) + bytes(24))

    def test_memory_thirty_is_the_last_radio_index(self):
        link = ChannelStoreLink(_dev_info(150))
        radio = self.driver.BTECHUVPRORadio(link)

        radio.set_memory(self._memory(30, freq=446000000, name="LAST"))
        self.assertEqual(self._requests(link, 14)[0][0], 29)
        self.assertEqual(radio.get_memory(30).name, "LAST")

        radio.erase_memory(30)
        self.assertEqual(link.records[29], bytes([29]) + bytes(24))
        self.assertTrue(radio.get_memory(30).empty)

    def test_every_channel_round_trips(self):
        link = ChannelStoreLink(_dev_info(150), sets_sign=True)
        radio = self.driver.BTECHUVPRORadio(link)

        for number in range(1, 31):
            radio.set_memory(self._memory(
                number, freq=446000000 + number * 12500,
                name="CH%02i" % number))
        radio._memcache.clear()

        for number in range(1, 31):
            self.assertEqual(link.records[number - 1][0], number - 1)
            mem = radio.get_memory(number)
            self.assertEqual(mem.number, number)
            self.assertEqual(mem.name, "CH%02i" % number)
            self.assertEqual(mem.freq, 446000000 + number * 12500)

    def test_reads_outside_one_to_thirty_are_refused(self):
        link = ChannelStoreLink(_dev_info(150))
        radio = self.driver.BTECHUVPRORadio(link)
        link.written.clear()
        for number in (0, 31):
            with self.assertRaises(self.errors.RadioError):
                radio.get_memory(number)
        self.assertEqual(self._requests(link, 13), [])

    def test_errors_name_the_channel_shown(self):
        link = ChannelStoreLink(_dev_info(150), corrupt_writes=True)
        radio = self.driver.BTECHUVPRORadio(link)

        with self.assertRaises(self.errors.RadioError) as caught:
            radio.set_memory(self._memory(1))

        self.assertIn("memory 1:", str(caught.exception))


class BTECHUVPROSnapshotNumberingTest(unittest.TestCase):
    """Snapshots, Undo backups and tab restores saved before the change hold
    0-29. They must open with every channel in the same radio slot."""

    HEADER = (
        "Location,Name,Frequency,Duplex,Offset,Tone,rToneFreq,cToneFreq,"
        "DtcsCode,DtcsPolarity,RxDtcsCode,CrossMode,Mode,TStep,Skip,Power,"
        "Comment,URCALL,RPT1CALL,RPT2CALL,DVCODE\n"
    )

    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.bridge.load_chirp(str(SOURCE), str(VENDOR), str(ROOT / "drivers"))
        from chirp import directory

        cls.directory = directory

    @staticmethod
    def _row(location, name, freq):
        return ("%i,%s,%.6f,,0.000000,,88.5,88.5,023,NN,023,Tone->Tone,FM,"
                "5.00,,5.0W,,,,,\n" % (location, name, freq))

    def _open(self, text):
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / "BTECH_UV-PRO.img"
            image.write_text(text)
            radio = self.bridge.live_snapshot_radio(
                self.directory, "BTECH_UV-PRO", str(image))
            saved = Path(temp) / "again.img"
            radio.save_mmap(str(saved))
            return radio, saved.read_text()

    @staticmethod
    def _used(radio):
        return [(m.number, m.name) for m in radio.memories if not m.empty]

    def test_old_snapshot_moves_up_one(self):
        old = (self.HEADER + self._row(0, "FIRST", 146.52)
               + self._row(5, "MID", 146.55) + self._row(29, "LAST", 446.0))

        radio, saved = self._open(old)

        self.assertEqual(self._used(radio),
                         [(1, "FIRST"), (6, "MID"), (30, "LAST")])
        self.assertEqual(saved.splitlines()[0],
                         self.bridge.LIVE_SNAPSHOT_NUMBERING_MARKER)

    def test_new_snapshot_is_not_moved_again(self):
        radio, saved = self._open(self.HEADER + self._row(0, "FIRST", 146.52))

        again, resaved = self._open(saved)

        self.assertEqual(self._used(again), [(1, "FIRST")])
        self.assertEqual(resaved, saved)
        self.assertEqual(
            resaved.count(self.bridge.LIVE_SNAPSHOT_NUMBERING_MARKER), 1)

    def test_empty_snapshot_still_opens(self):
        radio, _ = self._open(self.HEADER)
        self.assertEqual(self._used(radio), [])
        self.assertEqual(radio.get_features().memory_bounds, (1, 30))


if __name__ == "__main__":
    unittest.main()
