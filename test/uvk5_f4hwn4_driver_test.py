"""Offline protocol and image checks for Quansheng UV-K5 F4HWN v4.x support.

Synthetic EEPROM images only; the layout comes from F4HWN's own CHIRP module
(uvk5_egzumer_f4hwn_ver_4_3_0.py) and the v4.3 firmware source.
"""

import importlib
from pathlib import Path
import struct
import sys
import unittest


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from uvk1_f4hwn_driver_test import (  # noqa: E402
    _F4HWNFakeRadio,
    _load_bridge,
)


class UVK5F4HWN4DriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.uvk5 = importlib.import_module("chirp.drivers.uvk5")
        cls.driver = importlib.import_module(
            "newchirp.drivers.newchirp_uvk5_f4hwn4"
        )
        cls.k1 = importlib.import_module("newchirp.drivers.newchirp_uvk5")

    def _image(self, wide=True, dtmf=False):
        from chirp import bitwise, memmap

        data = bytearray(b"\xff" * self.driver.MEM_SIZE)
        # Calibration and F4HWN settings bytes get recognisable values.
        for address in range(self.driver.CAL_START, self.driver.MEM_SIZE):
            data[address] = address & 0xFF
        image = memmap.MemoryMapBytes(bytes(data))
        parsed = bitwise.parse(self.driver.MEM_FORMAT, image)
        parsed.BUILD_OPTIONS.set_raw(b"\x00\x00")
        parsed.BUILD_OPTIONS.ENABLE_WIDE_RX = 1 if wide else 0
        parsed.BUILD_OPTIONS.ENABLE_DTMF_CALLING = 1 if dtmf else 0

        first = parsed.channel[0]
        first.set_raw(b"\x00" * 16)
        first.freq = 14_652_000
        first.step = self.driver.STEPS.index(12.5)
        first.txpower = 0b111
        parsed.channelname[0].set_raw(b"CALL      " + b"\x00" * 6)
        parsed.ch_attr[0].set_raw(b"\x00")
        parsed.ch_attr[0].band = 2
        parsed.ch_attr[0].scanlists = 1

        repeater = parsed.channel[1]
        repeater.set_raw(b"\x00" * 16)
        repeater.freq = 43_910_000
        repeater.offset = 760_000
        repeater.offsetDir = self.driver.OFFSET_MINUS
        repeater.modulation = 0
        repeater.bandwidth = 1
        repeater.txcodeflag = 1
        repeater.txcode = self.uvk5.CTCSS_TONES.index(88.5)
        repeater.rxcodeflag = 3
        repeater.rxcode = self.uvk5.DTCS_CODES.index(23)
        repeater.txpower = 0b010
        repeater.step = self.driver.STEPS.index(25.0)
        parsed.channelname[1].set_raw(b"RPT 439   " + b"\x00" * 6)
        parsed.ch_attr[1].set_raw(b"\x00")
        parsed.ch_attr[1].band = 5
        parsed.ch_attr[1].compander = 3
        parsed.ch_attr[1].scanlists = 6

        # Raw demodulator channel (ModulationMode_t RAW = 4).
        raw = parsed.channel[2]
        raw.set_raw(b"\x00" * 16)
        raw.freq = 14_400_000
        raw.modulation = 4
        parsed.channelname[2].set_raw(b"RAW       " + b"\x00" * 6)
        parsed.ch_attr[2].set_raw(b"\x02")

        # A record left behind by the firmware's delete (band 7).
        stale = parsed.channel[3]
        stale.set_raw(b"\x00" * 16)
        stale.freq = 14_500_000
        parsed.ch_attr[3].set_raw(b"\x07")

        # F3 VFO A (channel index 204).
        vfo = parsed.channel[204]
        vfo.set_raw(b"\x00" * 16)
        vfo.freq = 14_550_000
        vfo.step = self.driver.STEPS.index(12.5)
        parsed.ch_attr[202].set_raw(b"\x02")
        return bytes(image.get_packed())

    def _radio(self, fake):
        radio = self.driver.QuanshengUVK5F4HWN4(fake)
        radio.status_fn = lambda _status: None
        return radio

    def _read(self, firmware="F4HWN v4.3", **image_options):
        fake = _F4HWNFakeRadio(self._image(**image_options), firmware)
        radio = self._radio(fake)
        radio.sync_in()
        return radio, fake

    def test_model_is_registered_and_detected(self):
        radio_class = self.directory.get_radio("Quansheng_UV-K5_F4HWN_4.x")
        self.assertIs(radio_class, self.driver.QuanshengUVK5F4HWN4)
        self.assertEqual(radio_class.MODEL, "UV-K5 (F4HWN 4.x)")

        stock = self.directory.get_radio("Quansheng_UV-K5")
        for firmware in ("F4HWN v4.3", "F4HWN v4.0", "F4HWN v4.3.2"):
            fake = _F4HWNFakeRadio(self._image(), firmware)
            self.assertIs(stock.detect_from_serial(fake), radio_class)
        egzumer = _F4HWNFakeRadio(self._image(), "EGZUMER v0.22")
        self.assertIsNot(stock.detect_from_serial(egzumer), radio_class)

    def test_uvk1_selection_routes_the_v4_3_port(self):
        stock_k1 = self.directory.get_radio("Quansheng_UV-K1")
        fake = _F4HWNFakeRadio(self._image(), "F4HWN v4.3.2")
        self.assertIs(
            stock_k1.detect_from_serial(fake),
            self.driver.QuanshengUVK5F4HWN4,
        )

    def test_uvk1_f4hwn6_profile_names_this_profile_for_v4(self):
        fake = _F4HWNFakeRadio(self._image(), "F4HWN v4.3")
        radio = self.k1.QuanshengUVK1F4HWN63(fake)
        radio.status_fn = lambda _status: None
        with self.assertRaisesRegex(Exception, r"UV-K5 \(F4HWN 4.x\)"):
            radio.sync_in()
        self.assertEqual(fake.read_requests, [])

    def test_features(self):
        radio, _fake = self._read()
        features = radio.get_features()
        self.assertEqual(features.memory_bounds, (1, 200))
        self.assertEqual(len(features.valid_special_chans), 14)
        self.assertEqual(features.valid_special_chans[4], "F3(137M-174M)A")
        self.assertEqual(features.valid_modes,
                         ["FM", "NFM", "AM", "NAM", "USB"])
        self.assertIn((470_000_000, 1_300_000_001), features.valid_bands)
        self.assertFalse(features.has_settings)

        narrow, _fake = self._read(wide=False)
        self.assertIn((470_000_000, 600_000_001),
                      narrow.get_features().valid_bands)

    def test_download_reads_whole_eeprom_and_decodes(self):
        radio, fake = self._read()
        self.assertEqual(
            fake.read_requests,
            [(address, 0x80) for address in range(0, 0x2000, 0x80)],
        )
        self.assertEqual(radio.metadata["f4hwn_firmware"], "F4HWN v4.3")

        first = radio.get_memory(1)
        self.assertEqual(first.name, "CALL")
        self.assertEqual(first.freq, 146_520_000)
        self.assertEqual(first.mode, "FM")
        self.assertEqual(first.duplex, "")
        self.assertEqual(str(first.power), "HIGH = 5W")
        self.assertEqual(str(first.extra["scanlists"].value), "List [1]")

        repeater = radio.get_memory(2)
        self.assertEqual(repeater.name, "RPT 439")
        self.assertEqual(repeater.freq, 439_100_000)
        self.assertEqual((repeater.duplex, repeater.offset), ("-", 7_600_000))
        self.assertEqual(repeater.mode, "NFM")
        self.assertEqual(repeater.tmode, "Cross")
        self.assertEqual(repeater.cross_mode, "Tone->DTCS")
        self.assertEqual(repeater.rtone, 88.5)
        self.assertEqual(repeater.rx_dtcs, 23)
        self.assertEqual(repeater.dtcs_polarity, "NR")
        self.assertEqual(repeater.tuning_step, 25.0)
        self.assertEqual(str(repeater.power), "LOW 2 = 125mW")
        self.assertEqual(str(repeater.extra["compander"].value), "TX/RX")
        self.assertEqual(str(repeater.extra["scanlists"].value),
                         "List [2, 3]")

        self.assertTrue(radio.get_memory(4).empty)
        self.assertTrue(radio.get_memory(5).empty)
        self.assertNotIn("dtmfdecode", radio.get_memory(1).extra)

        vfo = radio.get_memory("F3(137M-174M)A")
        self.assertEqual(vfo.number, 205)
        self.assertEqual(vfo.freq, 145_500_000)
        self.assertIn("name", vfo.immutable)

    def test_edit_round_trip(self):
        radio, _fake = self._read(dtmf=True)
        memory = radio.get_memory(1)
        memory.name = "NEWCALL"
        memory.freq = 446_006_250
        memory.duplex = "+"
        memory.offset = 5_000_000
        memory.mode = "NAM"
        memory.tmode = "DTCS"
        memory.dtcs = 754
        memory.rx_dtcs = 754
        memory.dtcs_polarity = "RN"
        memory.tuning_step = 6.25
        memory.power = self.driver.POWER_LEVELS[6]
        memory.extra["txLock"].value = "ON"
        memory.extra["busyChLockout"].value = True
        memory.extra["pttid"].value = "APOLLO QUINDAR"
        memory.extra["dtmfdecode"].value = True
        memory.extra["compander"].value = "RX"
        memory.extra["scanlists"].value = "All List [1, 2, 3]"
        self.assertEqual(radio.validate_memory(memory), [])
        radio.set_memory(memory)

        decoded = radio.get_memory(1)
        self.assertEqual(decoded.name, "NEWCALL")
        self.assertEqual(decoded.freq, 446_006_250)
        self.assertEqual((decoded.duplex, decoded.offset), ("+", 5_000_000))
        self.assertEqual(decoded.mode, "NAM")
        self.assertEqual(decoded.tmode, "DTCS")
        self.assertEqual(decoded.dtcs, 754)
        self.assertEqual(decoded.dtcs_polarity, "RN")
        self.assertEqual(decoded.tuning_step, 6.25)
        self.assertEqual(str(decoded.power), "MID = 2W")
        for key, value in (
            ("txLock", "ON"), ("busyChLockout", "True"),
            ("pttid", "APOLLO QUINDAR"), ("dtmfdecode", "True"),
            ("compander", "RX"), ("scanlists", "All List [1, 2, 3]"),
        ):
            self.assertEqual(str(decoded.extra[key].value), value, key)

        raw = radio.get_mmap().get_packed()
        self.assertEqual(raw[0xF50:0xF60], b"NEWCALL   " + b"\x00" * 6)
        # Band 5 (400-470 MHz), compander RX (2), all three scan lists.
        self.assertEqual(raw[0xD60], 0b111_10_101)

    def test_usb_and_tx_off(self):
        radio, _fake = self._read()
        memory = radio.get_memory(1)
        memory.mode = "USB"
        memory.duplex = "off"
        radio.set_memory(memory)
        record = radio._memobj.channel[0]
        self.assertEqual((int(record.modulation), int(record.bandwidth)),
                         (2, 1))
        self.assertEqual(int(record.offset), int(record.freq))
        decoded = radio.get_memory(1)
        self.assertEqual((decoded.mode, decoded.duplex), ("USB", "off"))
        self.assertEqual(radio.validate_memory(decoded), [])

    def test_raw_demodulator_is_kept_unless_mode_changes(self):
        radio, _fake = self._read()
        memory = radio.get_memory(3)
        self.assertEqual(memory.mode, "FM")
        memory.name = "RAW2"
        radio.set_memory(memory)
        self.assertEqual(int(radio._memobj.channel[2].modulation), 4)
        memory.mode = "AM"
        radio.set_memory(memory)
        self.assertEqual(int(radio._memobj.channel[2].modulation), 1)

    def test_new_and_deleted_channels(self):
        from chirp import chirp_common

        radio, _fake = self._read()
        memory = chirp_common.Memory()
        memory.number = 4
        memory.freq = 108_000_000
        memory.mode = "AM"
        memory.name = "AIR"
        memory.tuning_step = 25.0
        memory.power = self.driver.POWER_LEVELS[0]
        radio.set_memory(memory)
        raw = radio.get_mmap().get_packed()
        # The firmware's own band for 108.0 MHz is band 1 (108-137 MHz).
        self.assertEqual(raw[0xD60 + 3], 0x01)
        self.assertEqual(raw[48:52], struct.pack("<I", 10_800_000))
        decoded = radio.get_memory(4)
        self.assertFalse(decoded.empty)
        self.assertEqual(decoded.name, "AIR")
        self.assertEqual(str(decoded.extra["scanlists"].value), "None")

        empty = radio.get_memory(2)
        empty.empty = True
        radio.set_memory(empty)
        raw = radio.get_mmap().get_packed()
        self.assertEqual(raw[16:32], b"\xff" * 16)
        self.assertEqual(raw[0xF60:0xF70], b"\xff" * 16)
        self.assertEqual(raw[0xD61], 0xFF)
        self.assertTrue(radio.get_memory(2).empty)

    def test_vfo_edit_and_band_check(self):
        radio, _fake = self._read()
        vfo = radio.get_memory("F3(137M-174M)A")
        vfo.freq = 146_000_000
        radio.set_memory(vfo)
        self.assertEqual(radio.get_memory("F3(137M-174M)A").freq,
                         146_000_000)
        # The VFO attribute byte stays the band's (not erased 0xFF).
        self.assertEqual(radio.get_mmap().get_packed()[0xD60 + 202], 0x02)

        vfo.freq = 446_000_000
        messages = [str(m) for m in radio.validate_memory(vfo)]
        self.assertTrue(any("VFO holds" in m for m in messages), messages)

        erased = radio.get_memory("F6(400M-470M)B")
        self.assertTrue(erased.empty)
        erased.empty = False
        erased.freq = 446_000_000
        erased.tuning_step = 12.5
        erased.mode = "NFM"
        erased.power = self.driver.POWER_LEVELS[0]
        radio.set_memory(erased)
        self.assertEqual(radio.get_mmap().get_packed()[0xD60 + 205], 0x05)

    def test_upload_writes_program_region_only(self):
        radio, fake = self._read()
        memory = radio.get_memory(1)
        memory.name = "WRITE"
        radio.set_memory(memory)
        image = bytes(radio.get_mmap().get_packed())
        radio.sync_out()

        self.assertTrue(fake.reset_sent)
        self.assertEqual(
            [address for address, _data in fake.write_requests],
            list(range(0, 0x1D00, 0x80)),
        )
        for address, data in fake.write_requests:
            self.assertEqual(len(data), 0x80)
            self.assertEqual(data, image[address:address + 0x80])
        self.assertTrue(all(address + len(data) <= 0x1D00
                            for address, data in fake.write_requests))

    def test_wrong_firmware_is_rejected_before_any_transfer(self):
        for firmware, hint in (
            ("F4HWN v6.3.0", "UV-K1"),
            ("EGZUMER v0.22", "egzumer"),
            ("2.01.32", "matches the installed firmware"),
        ):
            fake = _F4HWNFakeRadio(self._image(), firmware)
            radio = self._radio(fake)
            with self.assertRaisesRegex(Exception, hint):
                radio.sync_in()
            self.assertEqual(fake.read_requests, [])

        radio, _fake = self._read()
        other = _F4HWNFakeRadio(self._image(), "EGZUMER v0.22")
        radio.pipe = other
        with self.assertRaisesRegex(Exception, "Nothing was written"):
            radio.sync_out()
        self.assertEqual(other.write_requests, [])

    def test_image_from_other_firmware_is_not_written(self):
        from chirp import memmap

        radio = self._radio(_F4HWNFakeRadio(self._image(), "F4HWN v4.3"))
        radio._mmap = memmap.MemoryMapBytes(self._image())
        radio.metadata = {"uvk5_firmware": "F4HWN v4.3"}
        radio.process_mmap()
        radio.metadata = {"uvk5_firmware": "EGZUMER v0.22"}
        target = _F4HWNFakeRadio(self._image(), "F4HWN v4.3")
        radio.pipe = target
        with self.assertRaisesRegex(Exception, "nothing was written"):
            radio.sync_out()
        self.assertEqual(target.write_requests, [])

    def test_f4hwn_module_image_opens_and_writes(self):
        from chirp import memmap

        alias = self.driver.F4HWN4ModuleImageAlias
        self.assertEqual(alias.MODEL, "UV-K5 (egzumer + f4hwn)")
        self.assertIn(alias, self.driver.QuanshengUVK5F4HWN4.ALIASES)

        target = _F4HWNFakeRadio(self._image(), "F4HWN v4.2")
        radio = self._radio(target)
        radio._mmap = memmap.MemoryMapBytes(self._image())
        radio.process_mmap()
        self.assertEqual(radio.get_memory(1).name, "CALL")
        radio.sync_out()
        self.assertEqual(len(target.write_requests), 0x1D00 // 0x80)

    def test_wrong_size_image_is_refused(self):
        from chirp import memmap

        radio = self._radio(_F4HWNFakeRadio(self._image()))
        radio._mmap = memmap.MemoryMapBytes(b"\xff" * 0xB190)
        with self.assertRaisesRegex(Exception, "8192-byte|F4HWN v4 layout"):
            radio.process_mmap()

    def test_bridge_points_egzumer_users_to_this_profile(self):
        bridge = self.bridge
        bridge.RADIO_TRACE.__init__()
        self.addCleanup(bridge.RADIO_TRACE.__init__)
        bridge.RADIO_TRACE._entries.append({
            "command": "UV-K5 hello",
            "result": "firmware=F4HWN v4.3 | reply=ab cd (44 bytes)",
            "elapsed": 0.02,
        })
        errors = importlib.import_module("chirp.errors")
        message = bridge.bridge_error_message(
            errors.RadioError(
                "Firmware version is not supported by this driver"),
            command="download",
            model="Quansheng_UV-K5_egzumer",
        )
        self.assertTrue(message.startswith("This radio runs F4HWN v4.3"))
        self.assertIn('"Quansheng UV-K5 (F4HWN 4.x)"', message)


if __name__ == "__main__":
    unittest.main()
