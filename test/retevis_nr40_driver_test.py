"""Offline tests for the read-only Retevis NR40 driver.

The fake radio answers RDTP frames the way RetevisCps Client V1.3.8 expects
(docs/RETEVIS_NR40_PROTOCOL.md). Channel records are built with a port of
the CPS's own encoder, ChannelUtil.GetNewWriteChannelInfo, so the decode is
checked against the OEM field packing. This is E2 (synthetic) evidence only.
"""

import importlib.util
from pathlib import Path
import struct
import sys
import unittest
from unittest import mock

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
READ_TYPES = [3, 4, 5, 6, 7, 8, 9, 11, 13, 20, 30, 32, 33, 34, 35, 36, 37]


def crc(data):
    value = 0
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = (value >> 1) ^ 0xA001 if value & 1 else value >> 1
    return value


def frame(frame_type, code, index, count, payload):
    body = (b"RDTP\x01" + b"\x00" * 7
            + struct.pack("<HBBHH", len(payload) + 6, frame_type, code,
                          index, count) + payload)
    return body + struct.pack("<H", crc(body)) + b"\xff"


def channel(name, rx, tx, ch_type=0, power=2, wide=0, rx_tone=(0, 0),
            tx_tone=(0, 0), tx_prohibit=False, color=1, slot=0, contact=1,
            rx_group=1, scan=1):
    """ChannelUtil.GetNewWriteChannelInfo for the fields NewChirp shows."""
    rec = bytearray(64)
    rec[0:16] = name.encode("ascii").ljust(16, b"\x00")
    struct.pack_into("<II", rec, 16, round(rx * 100000), round(tx * 100000))
    rec[31] = scan
    rec[32] = (ch_type & 3) | (power << 2)                 # CH_FLAG1
    rec[33] = 0x02 if tx_prohibit else 0                   # CH_FLAG2
    rec[34] = rx_tone[0] & 3                               # CH_FLAG3
    rec[35] = (tx_tone[0] & 3) | (1 << 6)                  # CH_FLAG4, sql 1
    rec[36] = (wide & 3) << 6                              # CH_FLAG5
    struct.pack_into("<HH", rec, 40, rx_tone[1], tx_tone[1])
    rec[51] = color & 0x0F                                 # CH_FLAG6
    rec[52] = (slot & 1) << 6                              # CH_FLAG7
    rec[53] = 1
    struct.pack_into("<H", rec, 56, contact & 0xFFFF)
    rec[59] = (contact >> 16) & 7
    rec[62] = rx_group
    return bytes(rec)


def channel_region(channels):
    bitmap = bytearray(b"\xff" * 64)
    records = bytearray(256 * 64)
    for slot, record in channels.items():
        bitmap[slot // 8] &= ~(1 << (slot % 8)) & 0xFF
        records[slot * 64:(slot + 1) * 64] = record
    return bytes(bitmap + records)          # ChannelDataNewPageLen 16448


def default_channels():
    return {
        0: channel("CH D1", 462.575, 462.575, ch_type=1, color=5, slot=1),
        1: channel("RPT", 462.55, 467.55, wide=1,
                   rx_tone=(1, 1000), tx_tone=(1, 1000)),
        2: channel("CC A5", 467.6388, 462.77775,
                   rx_tone=(1, 1995), tx_tone=(1, 1995)),
        4: channel("DCS", 446.1, 446.1, power=0,
                   rx_tone=(3, 0o23), tx_tone=(2, 0o754)),
        5: channel("RX ONLY", 462.6, 462.6, tx_prohibit=True),
    }


class FakeNR40:
    def __init__(self, regions=None, model=b"NR40", pwd_flag=0, silent=False,
                 drop_first=False):
        self.regions = regions or {
            3: b"NR40".ljust(16, b"\x00") + b"V2.01.07BB".ljust(52, b"\x00"),
            4: bytes([1, 1, 0, 1, 1, 0x17, 0, 0, 0, 0]),
            8: channel_region(default_channels()),
        }
        self.model = model
        self.pwd_flag = pwd_flag
        self.silent = silent
        self.drop_first = drop_first
        self.rx = bytearray()
        self.writes = []
        self.timeout = 1
        self.baudrate = 9600

    def reset_input_buffer(self):
        self.rx.clear()

    def write(self, data):
        data = bytes(data)
        self.writes.append(data)
        if self.silent:
            return len(data)
        assert data[:12] == b"RDTP\x01" + b"\x00" * 7
        assert struct.unpack("<H", data[-3:-1])[0] == crc(data[:-3])
        length, ftype, code, _index, _count = struct.unpack_from(
            "<HBBHH", data, 12)
        payload = data[20:20 + length - 6]
        if ftype == 0 and code == 0:
            if self.drop_first:
                self.drop_first = False
                return len(data)
            body = (b"\x01" if self.pwd_flag else self.model.ljust(32, b"\0"))
            self.rx.extend(frame(0, 1, 0, 1, body))
        elif code == 2:
            page = struct.unpack("<H", payload)[0]
            region = self.regions.get(ftype, bytes(16))
            count = max(1, -(-len(region) // 1024))
            chunk = region[page * 1024:(page + 1) * 1024]
            self.rx.extend(frame(ftype, 3, page, count, chunk))
        return len(data)

    def read(self, size):
        chunk, self.rx = bytes(self.rx[:size]), self.rx[size:]
        return chunk


class RetevisNR40Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_chirp_bridge_nr40", ROOT / "scripts/chirp_bridge.py")
        bridge = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = bridge
        spec.loader.exec_module(bridge)
        cls.directory = bridge.load_chirp(
            str(SOURCE), str(PYTHON_VENDOR), str(ROOT / "drivers"))
        cls.radio_class = cls.directory.get_radio("Retevis_NR40")

    def _read(self, serial):
        radio = self.radio_class(serial)
        radio.status_fn = lambda _status: None
        with mock.patch("time.sleep", return_value=None):
            radio.sync_in()
        return radio

    def test_registered_read_only(self):
        self.assertTrue(self.radio_class.NEWCHIRP_WRITE_DISABLED)
        self.assertTrue(self.radio_class.get_prompts().experimental)
        rf = self.radio_class(None).get_features()
        self.assertEqual(rf.memory_bounds, (1, 128))
        self.assertIn("DMR", rf.valid_modes)
        self.assertEqual(self.radio_class.BAUD_RATE, 115200)

    def test_handshake_and_read_sequence_match_cps(self):
        serial = FakeNR40()
        radio = self._read(serial)
        self.assertEqual(serial.baudrate, 115200)
        hs = serial.writes[0]
        # "RDTP" 01 00*7, len 47, type 0 code 0, index 0, count 1,
        # 32 zero bytes, 00 (read) + 8 password bytes.
        # Hex string NR40Cps.StartHandshake builds for an empty password.
        self.assertEqual(hs.hex(), "5244545001000000000000002f00"
                         "00000000" "0100" + "00" * 41 + "2dc8ff")
        reads = [w for w in serial.writes if w[15] == 2]
        types = []
        for w in reads:
            if w[14] not in types:
                types.append(w[14])
        self.assertEqual(types, READ_TYPES)
        # GetStepReadStr(3, 0): len 8, type 3, code 2, page 0.
        self.assertEqual(reads[0].hex(),
                         "52445450010000000000000008000302000001000000a34bff")
        channel_pages = [w for w in reads if w[14] == 8]
        self.assertEqual(len(channel_pages), 17)
        self.assertEqual(
            [struct.unpack("<H", w[20:22])[0] for w in channel_pages],
            list(range(17)))
        # Exit/reboot: type 111, code 0, payload 00 00.
        self.assertEqual(serial.writes[-1][14:22],
                         bytes([0x6F, 0, 0, 0, 1, 0, 0, 0]))
        # Nothing but the handshake, reads and exit is ever sent.
        self.assertEqual(len(serial.writes), 1 + len(reads) + 1)
        self.assertEqual(
            radio.metadata["nr40_region_lengths"]["ChannelData"], 16448)
        data = radio.get_mmap().get_packed()
        self.assertEqual(data[14:18], b"NR40")
        self.assertEqual(data[1200:1200 + 16448],
                         channel_region(default_channels()))

    def test_decodes_cps_channel_fields(self):
        radio = self._read(FakeNR40())
        mem = radio.get_memory(1)
        self.assertEqual((mem.name, mem.freq, mem.duplex, mem.mode,
                          str(mem.power)),
                         ("CH D1", 462575000, "", "DMR", "High"))
        extra = {s.get_name(): str(s.value) for s in mem.extra}
        self.assertEqual((extra["chtype"], extra["colorcode"],
                          extra["timeslot"], extra["txcontact"]),
                         ("Digital", "5", "TS2", "1"))

        mem = radio.get_memory(2)
        self.assertEqual((mem.freq, mem.duplex, mem.offset, mem.mode,
                          mem.tmode, mem.ctone),
                         (462550000, "+", 5000000, "FM", "TSQL", 100.0))

        mem = radio.get_memory(3)
        self.assertEqual((mem.freq, mem.duplex, mem.offset, mem.mode,
                          mem.tmode, mem.ctone),
                         (467638800, "-", 4861050, "NFM", "TSQL", 199.5))

        self.assertTrue(radio.get_memory(4).empty)
        mem = radio.get_memory(5)
        self.assertEqual((mem.tmode, mem.cross_mode, mem.dtcs, mem.rx_dtcs,
                          mem.dtcs_polarity, str(mem.power)),
                         ("Cross", "DTCS->DTCS", 754, 23, "NR", "Low"))
        self.assertEqual(radio.get_memory(6).duplex, "off")
        self.assertTrue(radio.get_memory(128).empty)

    def test_retries_handshake_and_rejects_wrong_radio(self):
        serial = FakeNR40(drop_first=True)
        self._read(serial)
        self.assertEqual(serial.writes[0], serial.writes[1])
        with self.assertRaisesRegex(Exception, "not as a Retevis NR40"):
            self._read(FakeNR40(model=b"NR630"))
        with self.assertRaisesRegex(Exception, "read password"):
            self._read(FakeNR40(pwd_flag=1))

    def test_no_answer_is_reported(self):
        with mock.patch.object(
                sys.modules[self.radio_class.__module__],
                "HANDSHAKE_TIMEOUT", 0.01):
            serial = FakeNR40(silent=True)
            with self.assertRaisesRegex(Exception, "did not answer"):
                self._read(serial)
        self.assertEqual(len(serial.writes), 15)

    def test_refuses_writes(self):
        radio = self._read(FakeNR40())
        with self.assertRaisesRegex(Exception, "read-only"):
            radio.sync_out()
        with self.assertRaisesRegex(Exception, "read-only"):
            radio.set_memory(radio.get_memory(1))


if __name__ == "__main__":
    unittest.main()
