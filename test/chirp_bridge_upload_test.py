"""Protocol regression tests for CHIRP bridge uploads."""

from __future__ import annotations

import importlib.util
import io
import json
import struct
import sys
import tempfile
import unittest
from collections import deque
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
TD_H3_IMAGE = SOURCE / "tests/images/TIDRADIO_TD-H3.img"
TD_H8_IMAGE = SOURCE / "tests/images/TIDRADIO_TD-H8.img"
A36PLUS_IMAGE = SOURCE / "tests/images/Talkpod_A36plus.img"
GMRS_V2_IMAGE = SOURCE / "tests/images/BTECH_GMRS-V2.img"
DM32UV_IMAGE = SOURCE / "tests/images/Baofeng_DM-32UV.img"

spec = importlib.util.spec_from_file_location(
    "newchirp_chirp_bridge", ROOT / "scripts/chirp_bridge.py"
)
if spec is None or spec.loader is None:
    raise RuntimeError("Could not load chirp_bridge.py")

bridge = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = bridge
spec.loader.exec_module(bridge)


def repeaterbook_api_row(
    callsign,
    frequency,
    input_frequency=None,
    *,
    service="Amateur",
    city="Buffalo",
    county="Erie",
    state="New York",
    use="OPEN",
    mode="FM",
    latitude=None,
    longitude=None,
    distance_km=None,
    tx_tone=None,
    rx_tone=None,
):
    return {
        "name": callsign,
        "callsign": callsign,
        "city": city,
        "county": county,
        "state": state,
        "use": use,
        "service": service,
        "latitude": latitude,
        "longitude": longitude,
        "distanceKm": distance_km,
        "rxFrequency": frequency,
        "txFrequency": input_frequency,
        "txTone": tx_tone,
        "rxTone": rx_tone,
        "mode": mode,
        "notes": "Test repeater",
        "source": "RepeaterBook",
    }


class FakeTDH3Serial:
    def __init__(
        self,
        magic=b"PVOJH\x5c\x14",
        identity=b"P31183\xff\xff",
    ):
        self.timeout = 0.25
        self.writes: list[bytes] = []
        self._responses: deque[bytes] = deque()
        self.ident_count = 0
        self.magic = magic
        self.identity = identity

    def write(self, data):
        self.writes.append(bytes(data))
        if data == self.magic:
            self.ident_count += 1
            if self.ident_count == 1:
                self._responses.append(b"\x06")
        elif data == b"\x02":
            self._responses.append(self.identity)
        elif data == b"\x06":
            self._responses.append(b"\x06")
        elif data[:1] == b"R":
            command = bytes(data)
            self._responses.append(
                b"W" + command[1:] + b"\x00" * 0x20 + b"\x00"
            )
        elif data[:1] == b"W":
            self._responses.append(b"\x06")

    def read(self, size):
        result = bytearray()
        while self._responses and len(result) < size:
            chunk = self._responses[0]
            take = min(size - len(result), len(chunk))
            result.extend(chunk[:take])
            if take == len(chunk):
                self._responses.popleft()
            else:
                self._responses[0] = chunk[take:]
        return bytes(result)

    def close(self):
        pass


class FakeLineSerial:
    def __init__(self, response):
        self.response = response

    def write(self, data):
        return len(data)

    def readline(self, _size=-1):
        return self.response

    def close(self):
        pass


class UploadHandshakeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = bridge.load_chirp(str(SOURCE), str(VENDOR))
        from chirp import errors

        cls.errors = errors
        bridge.status_progress = lambda *_args, **_kwargs: None

    def test_td_h3_upload_handshakes_once_before_writing(self):
        serial = FakeTDH3Serial()
        bridge.open_serial = lambda _radio_class, _port: serial

        radio = bridge.radio_for(
            self.directory,
            "TIDRADIO_TD-H3",
            "fake",
            image=str(TD_H3_IMAGE),
            detect_serial=False,
        )
        self.assertEqual(serial.writes, [])

        radio.load_mmap(str(TD_H3_IMAGE))
        radio.sync_out()

        self.assertEqual(serial.ident_count, 1)
        write_blocks = [
            data for data in serial.writes if data[:1] == b"W"
        ]
        self.assertGreater(len(write_blocks), 0)
        self.assertEqual(serial.writes[-1], b"E")

    def test_probe_before_td_h3_upload_causes_second_handshake_failure(self):
        serial = FakeTDH3Serial()
        bridge.open_serial = lambda _radio_class, _port: serial

        radio = bridge.radio_for(
            self.directory,
            "TIDRADIO_TD-H3",
            "fake",
            image=str(TD_H3_IMAGE),
            detect_serial=True,
        )
        radio.load_mmap(str(TD_H3_IMAGE))

        with self.assertRaises(self.errors.RadioNoResponse):
            radio.sync_out()
        self.assertEqual(serial.ident_count, 2)

    def test_td_h3_variant_selection_resolves_the_generic_identity(self):
        serial = FakeTDH3Serial()
        selected = self.directory.get_radio("TIDRADIO_TD-H3-HAM")

        detected = selected.detect_from_serial(serial)

        self.assertIs(
            detected,
            self.directory.get_radio("TIDRADIO_TD-H3"),
        )
        self.assertEqual(serial.ident_count, 1)

    def test_tk880_image_uses_populated_channel_subdevice(self):
        image = SOURCE / "tests/images/Kenwood_TK-880.img"
        radio = bridge.radio_from_image(
            self.directory,
            "Kenwood_TK-880",
            str(image),
        )

        channel_radio, zones, selected_zone = bridge.channel_context(radio)

        self.assertIsNot(channel_radio, radio)
        self.assertFalse(channel_radio.get_memory(1).empty)
        self.assertGreaterEqual(len(zones), 2)
        self.assertEqual(selected_zone, 0)
        self.assertEqual(zones[0]["name"], "1")
        self.assertEqual(zones[0]["channelCount"], 30)
        self.assertEqual(
            channel_radio.get_features().memory_bounds,
            (1, 250),
        )

    def test_dm32uv_mapping_payload_exposes_zone_memberships(self):
        radio = self.directory.get_radio_by_image(str(DM32UV_IMAGE))

        models = bridge.mapping_payload(radio)

        self.assertEqual(len(models), 1)
        self.assertEqual(models[0]["name"], "Zones")
        self.assertTrue(models[0]["editable"])
        self.assertTrue(models[0]["multiple"])
        self.assertEqual(
            [entry["name"] for entry in models[0]["mappings"]],
            ["Analog", "Digital", "New zone"],
        )
        self.assertEqual(
            models[0]["mappings"][0]["channelLocations"],
            list(range(1, 10)) + [13, 14],
        )

    def test_dm32uv_zone_name_stops_at_embedded_nul(self):
        radio = self.directory.get_radio_by_image(str(DM32UV_IMAGE))
        radio._zone(1).name = "Analog\x00o".ljust(16, "\x00")

        models = bridge.mapping_payload(radio)

        self.assertEqual(models[0]["mappings"][0]["name"], "Analog")

    def _dm32uv_active(self, radio):
        start, end = radio.get_features().memory_bounds
        return {
            location for location in range(start, end + 1)
            if not radio.get_memory(location).empty
        }

    def test_dm32uv_moving_last_zones_channels_keeps_the_zone(self):
        # Mailbox UID 1525: the write cleared the old slots of the last
        # zone's channels first, the radio dropped that zone and its spare,
        # and the unchanged empty spare ("3") stopped the write with
        # "Bank 3 is no longer available".
        radio = self.directory.get_radio_by_image(str(DM32UV_IMAGE))
        models = bridge.mapping_payload(radio)
        digital = models[0]["mappings"][1]
        self.assertEqual(digital["channelLocations"], [10, 11, 12])
        self.assertEqual(models[0]["mappings"][2]["channelLocations"], [])
        for old, new in ((10, 30), (11, 31), (12, 32)):
            memory = radio.get_memory(old)
            memory.number = new
            radio.set_memory(memory)
            bridge.erase_memory_with_extras(radio, old)
        self.assertEqual(radio._zone_count(), 1)
        digital["channelLocations"] = [30, 31, 32]

        updated = bridge.apply_mapping_payload(
            radio, [models[0]], self._dm32uv_active(radio)
        )

        self.assertEqual(
            [(entry["index"], entry["name"], entry["channelLocations"])
             for entry in updated[0]["mappings"]],
            [
                ("1", "Analog", [1, 2, 3, 4, 5, 6, 7, 8, 9, 13, 14]),
                ("2", "Digital", [30, 31, 32]),
                ("3", "New zone", []),
            ],
        )

    def test_dm32uv_zone_after_an_emptied_zone_is_written(self):
        # Mailbox UID 1993: clearing unused slots emptied the last two zones
        # and the radio dropped both. The write kept the first of them empty
        # and put channels in the second: "Bank 3 is no longer available".
        radio = self.directory.get_radio_by_image(str(DM32UV_IMAGE))
        models = bridge.mapping_payload(radio)
        third = models[0]["mappings"][2]
        third["name"] = "Third"
        third["channelLocations"] = [13]
        models = bridge.apply_mapping_payload(
            radio, [models[0]], self._dm32uv_active(radio))
        self.assertEqual(radio._zone_count(), 3)

        memory = radio.get_memory(13)
        memory.number = 20
        radio.set_memory(memory)
        for location in (10, 11, 12, 13):
            bridge.erase_memory_with_extras(radio, location)
        for location in range(10, 20):
            bridge.erase_memory_with_extras(radio, location)
        active = self._dm32uv_active(radio)
        zones = models[0]["mappings"]
        zones[0]["channelLocations"] = [
            n for n in zones[0]["channelLocations"] if n in active]
        zones[1]["channelLocations"] = []
        zones[2]["channelLocations"] = [20]
        radio._memobj.zone_hdr.count = 1
        radio._forget()

        updated = bridge.apply_mapping_payload(radio, [models[0]], active)

        self.assertEqual(
            [(entry["index"], entry["name"], entry["channelLocations"])
             for entry in updated[0]["mappings"][1:]],
            [("2", "Digital", []), ("3", "Third", [20]),
             ("4", "New zone", [])],
        )

    def test_broken_pipe_points_at_the_usb_cable(self):
        message = bridge.bridge_error_message(
            BrokenPipeError(32, "Broken pipe"), "download",
            "Quansheng_UV-K5", "/dev/ttyUSB4")
        self.assertIn("/dev/ttyUSB4", message)
        self.assertIn("USB programming cable stopped", message)

    def test_newer_f4hwn_is_not_sent_to_a_profile_that_refuses_it(self):
        # Mailbox UID 1976: F4HWN 8.0.0 was told to use the 6.3 profile.
        for version, expected in (("8.0.0", "not this version"),
                                  ("7.0.0", "Quansheng UV-K1 (F4HWN 6.3)")):
            with mock.patch.object(
                bridge.RADIO_TRACE, "format",
                return_value="UV-K5 hello | firmware=F4HWN v%s | x" % version,
            ):
                message = bridge.bridge_error_message(
                    Exception("Firmware version is not supported by this "
                              "driver"), "download", "Quansheng_UV-K1")
            self.assertIn(expected, message)
            self.assertNotIn("next NewChirp release", message)

    def test_ha1g_keeps_a_channel_in_two_zones(self):
        # Mailbox UID 1973: a read had channels 66 and 67 in three zones.
        for name in ("Retevis_HA1G.img", "Retevis_HA2.img"):
            radio = self.directory.get_radio_by_image(
                str(SOURCE / "tests/images" / name))
            models = bridge.mapping_payload(radio)
            self.assertTrue(models[0]["multiple"], name)
            first, second = models[0]["mappings"][:2]
            # The HA1G sample lists a channel 0 in its banks; the bridge
            # would refuse to place it, so leave it as it is.
            location = next(n for n in first["channelLocations"] if n)
            if location not in second["channelLocations"]:
                second["channelLocations"].append(location)
            second["name"] = "BOTH"
            start, end = radio.get_features().memory_bounds
            active = {n for n in range(start, end + 1)
                      if not radio.get_memory(n).empty}
            real = bridge.mapping_model_allows_multiple
            self.assertTrue(real(radio.get_bank_model()), name)
            if 0 in first["channelLocations"]:
                continue
            updated = bridge.apply_mapping_payload(
                radio, [models[0]], active)
            holders = [entry["index"] for entry in updated[0]["mappings"]
                       if location in entry["channelLocations"]]
            self.assertIn(first["index"], holders, name)
            self.assertIn(second["index"], holders, name)

    def test_dm32uv_deleting_last_zones_channels_removes_the_zone(self):
        radio = self.directory.get_radio_by_image(str(DM32UV_IMAGE))
        models = bridge.mapping_payload(radio)
        for location in (10, 11, 12):
            bridge.erase_memory_with_extras(radio, location)
        models[0]["mappings"][1]["channelLocations"] = []

        updated = bridge.apply_mapping_payload(
            radio, [models[0]], self._dm32uv_active(radio)
        )

        self.assertEqual(radio._zone_count(), 1)
        # The removed zone is the spare again, without its old name.
        self.assertEqual(
            [(entry["index"], entry["name"], entry["channelLocations"])
             for entry in updated[0]["mappings"]],
            [
                ("1", "Analog", [1, 2, 3, 4, 5, 6, 7, 8, 9, 13, 14]),
                ("2", "New zone", []),
            ],
        )

    def test_dm32uv_refused_channel_does_not_stop_the_zone_write(self):
        # Mailbox UIDs 1757/1774: the driver refused a channel, its slot
        # stayed empty, and the zone that listed it stopped the whole write.
        radio = self.directory.get_radio_by_image(str(DM32UV_IMAGE))
        channels, _undecoded = bridge.list_channels(radio)
        good = dict(next(c for c in channels if c["location"] == 1))
        good.update(location=30, name="GOOD")
        airband = dict(
            good, location=31, name="AIR", frequency=121.5, duplex="",
            offset=0, mode="FM", tone="")
        models = bridge.mapping_payload(radio)
        models[0]["mappings"][0]["channelLocations"] += [30, 31]

        skipped, _adjusted, written = bridge.prepare_upload_channels(
            radio, [good, airband])
        self.assertEqual(written, 1)
        self.assertEqual([entry["location"] for entry in skipped], [31])
        self.assertIn("out of supported ranges", skipped[0]["reason"])

        requested = bridge.drop_skipped_from_mappings(radio, models, skipped)
        updated = bridge.apply_mapping_payload(
            radio, requested, self._dm32uv_active(radio))
        zone = updated[0]["mappings"][0]["channelLocations"]
        self.assertIn(30, zone)
        self.assertNotIn(31, zone)

        # An empty slot that no skip explains is still an error.
        with self.assertRaisesRegex(RuntimeError, "Channel 31 is empty"):
            bridge.apply_mapping_payload(
                radio, models, self._dm32uv_active(radio))

    def test_skipped_channel_that_still_exists_keeps_its_zone(self):
        radio = self.directory.get_radio_by_image(str(DM32UV_IMAGE))
        models = bridge.mapping_payload(radio)
        requested = bridge.drop_skipped_from_mappings(
            radio, models, [{"location": 1, "skipped": True},
                            {"location": "x", "skipped": True}])
        self.assertEqual(requested, models)

    def test_dm32uv_zone_that_cannot_be_created_still_fails(self):
        radio = self.directory.get_radio_by_image(str(DM32UV_IMAGE))
        models = bridge.mapping_payload(radio)
        models[0]["mappings"].append({
            "index": "5",
            "name": "Far",
            "channelLocations": [1],
            "nameEditable": True,
        })
        with self.assertRaisesRegex(RuntimeError, "Bank 5 is no longer"):
            bridge.apply_mapping_payload(
                radio, [models[0]], self._dm32uv_active(radio)
            )

    def test_dm32uv_full_zone_explains_the_capacity_limit(self):
        radio = self.directory.get_radio_by_image(str(DM32UV_IMAGE))
        for location in range(15, 66):
            memory = radio.get_memory(1)
            memory.number = location
            radio.set_memory(memory)
        active_locations = set(range(1, 66))
        models = bridge.mapping_payload(radio)
        models[0]["mappings"][0]["channelLocations"] = list(
            range(1, 66)
        )

        with self.assertRaisesRegex(
            RuntimeError,
            r"Zone 'Analog' is full.*at most 64 channels per zone"
            r".*another zone",
        ):
            bridge.apply_mapping_payload(
                radio,
                [models[0]],
                active_locations=active_locations,
            )

    def test_apply_json_coerces_stringified_numeric_extra_choice(self):
        from chirp import chirp_common
        from chirp.settings import (
            RadioSetting,
            RadioSettingGroup,
            RadioSettingValueList,
        )

        memory = chirp_common.Memory()
        memory.number = 1
        memory.freq = 146_520_000
        memory.name = "TEST"
        memory.duplex = ""
        memory.tmode = ""
        memory.mode = "FM"
        memory.tuning_step = 5.0
        memory.skip = ""
        memory.comment = ""
        memory.power = None
        memory.extra = RadioSettingGroup("Extra", "extra")
        memory.extra.append(
            RadioSetting(
                "squelch",
                "Squelch",
                RadioSettingValueList(list(range(0, 9)), current_index=4),
            )
        )

        extras = bridge.extra_fields_json(memory)
        self.assertEqual(extras[0]["value"], "4")
        bridge.apply_json(
            SimpleNamespace(),
            memory,
            {
                "location": 1,
                "frequency": 146.52,
                "offset": 0,
                "name": "TEST",
                "duplex": "",
                "tone": "",
                "txTone": memory.rtone,
                "rxTone": memory.ctone,
                "dtcs": memory.dtcs,
                "dtcsPolarity": memory.dtcs_polarity,
                "rxDtcs": memory.rx_dtcs,
                "crossMode": memory.cross_mode,
                "mode": "FM",
                "step": 5.0,
                "skip": "",
                "comment": "",
                "power": None,
                "extras": extras,
            },
        )

        setting = next(
            item for item in memory.extra if item.get_name() == "squelch"
        )
        self.assertEqual(setting.value.get_value(), 4)

    def test_dm32uv_mapping_changes_create_rename_and_keep_multi_zone(self):
        radio = self.directory.get_radio_by_image(str(DM32UV_IMAGE))
        models = bridge.mapping_payload(radio)
        analytics = models[0]["mappings"][0]
        digital = models[0]["mappings"][1]
        new_zone = models[0]["mappings"][2]
        analytics["channelLocations"].append(10)
        new_zone["name"] = "Local"
        new_zone["channelLocations"] = [10]

        updated = bridge.apply_mapping_payload(
            radio,
            [models[0]],
            active_locations={
                *analytics["channelLocations"],
                *digital["channelLocations"],
                *new_zone["channelLocations"],
            },
        )

        self.assertEqual(
            updated[0]["mappings"][0]["channelLocations"][-1],
            10,
        )
        self.assertEqual(updated[0]["mappings"][2]["name"], "Local")
        self.assertEqual(
            updated[0]["mappings"][2]["channelLocations"],
            [10],
        )
        with tempfile.TemporaryDirectory() as directory:
            saved = Path(directory) / "dm32uv-zones.img"
            radio.save_mmap(str(saved))
            reopened = self.directory.get_radio_by_image(str(saved))
            reopened_models = bridge.mapping_payload(reopened)

        self.assertEqual(
            reopened_models[0]["mappings"][0]["channelLocations"][-1],
            10,
        )
        self.assertIn(
            10,
            reopened_models[0]["mappings"][1]["channelLocations"],
        )
        self.assertEqual(
            reopened_models[0]["mappings"][2]["name"],
            "Local",
        )

    def test_ft5d_banks_allow_a_channel_in_multiple_banks(self):
        image = SOURCE / "tests/images/Yaesu_FT5D_R.img"
        directory = bridge.load_chirp(
            str(SOURCE),
            str(VENDOR),
            str(ROOT / "drivers"),
        )
        radio = directory.get_radio_by_image(str(image))
        models = bridge.mapping_payload(radio)

        self.assertEqual(len(models), 1)
        self.assertTrue(models[0]["multiple"])

        first = models[0]["mappings"][0]["channelLocations"]
        second = models[0]["mappings"][1]["channelLocations"]
        start, end = radio.get_features().memory_bounds
        location = next(
            number
            for number in range(start, end + 1)
            if not radio.get_memory(number).empty
        )
        first.append(location)
        second.append(location)
        active_locations = {
            channel
            for mapping in models[0]["mappings"]
            for channel in mapping["channelLocations"]
        }

        updated = bridge.apply_mapping_payload(
            radio,
            [models[0]],
            active_locations,
        )

        self.assertIn(location, updated[0]["mappings"][0]["channelLocations"])
        self.assertIn(location, updated[0]["mappings"][1]["channelLocations"])

    def test_vx3_keeps_a_channel_in_two_banks(self):
        # Mailbox UID 1321: the VX-3 keeps a channel list per bank, and the
        # reporter's own read had channel 53 in a band bank and a
        # favourites bank. Writing it back stopped with "Channel 53 can be
        # in only one banks."
        image = SOURCE / "tests/images/Yaesu_VX-3.img"
        radio = self.directory.get_radio_by_image(str(image))
        models = bridge.mapping_payload(radio)
        self.assertTrue(models[0]["multiple"])

        start, end = radio.get_features().memory_bounds
        location = next(
            number
            for number in range(start, end + 1)
            if not radio.get_memory(number).empty
        )
        mappings = models[0]["mappings"]
        for mapping in mappings[:2]:
            if location not in mapping["channelLocations"]:
                mapping["channelLocations"].append(location)
        active_locations = {
            channel
            for mapping in mappings
            for channel in mapping["channelLocations"]
        }

        updated = bridge.apply_mapping_payload(
            radio, [models[0]], active_locations
        )

        self.assertIn(location, updated[0]["mappings"][0]["channelLocations"])
        self.assertIn(location, updated[0]["mappings"][1]["channelLocations"])

    def test_single_bank_model_accepts_overlaps_the_radio_already_has(self):
        image = SOURCE / "tests/images/Yaesu_VX-3.img"
        radio = self.directory.get_radio_by_image(str(image))
        start, end = radio.get_features().memory_bounds
        location = next(
            number
            for number in range(start, end + 1)
            if not radio.get_memory(number).empty
        )
        models = bridge.mapping_payload(radio)
        for mapping in models[0]["mappings"][:2]:
            if location not in mapping["channelLocations"]:
                mapping["channelLocations"].append(location)
        active = {
            channel
            for mapping in models[0]["mappings"]
            for channel in mapping["channelLocations"]
        }
        bridge.apply_mapping_payload(radio, [models[0]], active)

        with mock.patch.object(
            bridge, "mapping_model_allows_multiple", return_value=False
        ):
            models = bridge.mapping_payload(radio)
            self.assertFalse(models[0]["multiple"])
            models[0]["mappings"][2]["name"] = "RENAMED"
            bridge.apply_mapping_payload(radio, [models[0]], active)
            models = bridge.mapping_payload(radio)
            other = location + 1
            copy = radio.get_memory(location)
            copy.number = other
            radio.set_memory(copy)
            for mapping in models[0]["mappings"][:2]:
                if other not in mapping["channelLocations"]:
                    mapping["channelLocations"].append(other)
            with self.assertRaisesRegex(
                RuntimeError, "Channel %i is in more than one" % other
            ):
                bridge.apply_mapping_payload(
                    radio, [models[0]], active | {other}
                )

    def test_mapping_change_rejects_an_empty_channel(self):
        radio = self.directory.get_radio_by_image(str(DM32UV_IMAGE))
        models = bridge.mapping_payload(radio)
        models[0]["mappings"][2]["name"] = "Local"
        models[0]["mappings"][2]["channelLocations"] = [999]
        active_locations = {
            location
            for mapping in models[0]["mappings"]
            for location in mapping["channelLocations"]
        }

        with self.assertRaisesRegex(
            RuntimeError,
            "Channel 999 is empty",
        ):
            bridge.apply_mapping_payload(
                radio,
                [models[0]],
                active_locations,
            )

    def test_ft60_read_ready_message_follows_serial_open(self):
        calls = []
        serial = FakeTDH3Serial()
        with (
            mock.patch.object(
                bridge,
                "open_serial",
                lambda _radio_class, _port: (
                    calls.append("open") or serial
                ),
            ),
            mock.patch.object(
                bridge,
                "emit_progress",
                lambda label, fraction=None: calls.append(
                    ("ready", label, fraction)
                ),
            ),
        ):
            radio = bridge.radio_for(
                self.directory,
                "Yaesu_FT-60",
                "fake",
                detect_serial=False,
            )
            bridge.emit_read_ready(radio)

        self.assertEqual(
            calls,
            [
                "open",
                (
                    "ready",
                    bridge.MANUAL_READ_READY_MESSAGE,
                    0.01,
                ),
            ],
        )

    def test_anytone_no_answer_to_program_explains_usb_port(self):
        message = bridge.bridge_error_message(
            Exception("Radio returned 0 of 3 bytes while entering program mode"),
            command="download",
            model="AnyTone_AT-D878UVII_Plus",
            port="COM9",
        )

        self.assertIn("did not answer on COM9", message)
        self.assertIn("GD virtual COM port driver", message)

    def test_d168uv_no_answer_explains_usb_c_port(self):
        message = bridge.bridge_error_message(
            Exception("Radio returned 0 of 3 bytes while entering program mode"),
            command="download",
            model="AnyTone_AT-D168UV",
            port="COM5",
        )

        self.assertIn("did not answer on COM5", message)
        self.assertIn("USB-C data", message)
        self.assertIn("VirtualCOM driver", message)

    def test_reported_sibling_model_names_the_model_to_choose(self):
        message = bridge.bridge_error_message(
            Exception("Radio reports TH-D7G (not TH-D7)"),
            command="download",
            model="Kenwood_TH-D7",
        )

        self.assertIn("Choose Kenwood TH-D7G", message)

    def test_reported_unknown_model_keeps_original_error(self):
        message = bridge.bridge_error_message(
            Exception("Radio reports XYZ123 (not TH-D7)"),
            command="download",
            model="Kenwood_TH-D7",
        )

        self.assertIn("Radio reports XYZ123 (not TH-D7)", message)
        self.assertNotIn("Choose", message)

    def test_ft60_read_timeout_explains_when_to_press_ptt(self):
        error = self.errors.RadioNoResponse()

        message = bridge.bridge_error_message(
            error,
            command="download",
            model="Yaesu_FT-60",
        )

        self.assertIn("F8 CLONE", message)
        self.assertIn("[F/W]", message)
        self.assertIn(bridge.MANUAL_READ_READY_MESSAGE, message)
        self.assertNotIn(
            "read again",
            bridge.bridge_error_message(
                error,
                command="upload",
                model="Yaesu_FT-60",
            ),
        )

    def test_ar8200_timeout_checks_rs232_lead_and_remote_id(self):
        message = bridge.bridge_error_message(
            self.errors.RadioNoResponse(),
            command="download",
            model="AOR_AR8200",
            port="COM4",
        )

        self.assertIn("CC8200-compatible", message)
        self.assertIn("RMT-ID to 00", message)
        self.assertIn("REMOTE BPS", message)
        self.assertIn("echoed back", message)
        self.assertIn("using COM4", message)
        self.assertNotIn("using COM6", message)

    def test_rt1_timeout_distinguishes_rt21(self):
        message = bridge.bridge_error_message(
            self.errors.RadioNoResponse(),
            command="download",
            model="Retevis_RT1",
        )

        self.assertIn("select Retevis RT21", message)
        self.assertIn("2400 baud", message)
        self.assertIn("9600 baud", message)
        self.assertIn("PRMZUNE", message)

    def test_f8hp_pro_timeout_checks_exact_model_and_firmware(self):
        message = bridge.bridge_error_message(
            self.errors.RadioNoResponse(),
            command="download",
            model="Baofeng_BF-F8HP-PRO",
            port="COM8",
        )

        self.assertIn("includes PRO", message)
        self.assertIn("separate Baofeng BF-F8HP entry", message)
        self.assertIn("firmware v0.52", message)
        self.assertIn("keep COM8 selected", message)
        self.assertNotIn("COM4", message)

    def test_uv5r_mini_timeout_checks_for_the_usb_com_port(self):
        message = bridge.bridge_error_message(
            self.errors.RadioNoResponse(),
            command="download",
            model="Baofeng_UV-5R_Mini",
        )

        self.assertIn("not a built-in COM1 port", message)
        self.assertIn("newly appears", message)
        self.assertIn("Bluetooth serial port", message)

    def test_uv5rh_timeout_points_pro_owners_to_v2_model(self):
        message = bridge.bridge_error_message(
            self.errors.RadioNoResponse(),
            command="download",
            model="Baofeng_UV-5RH",
            port="COM6",
        )

        self.assertIn("legacy UV-5RH handshake on COM6", message)
        self.assertIn("select the matching v2 model", message)
        self.assertIn("firmware v2_0_09", message)

    def test_setting_error_names_the_rejected_setting_and_value(self):
        from chirp.settings import RadioSetting, RadioSettingValueList

        setting = RadioSetting(
            "squelch",
            "Squelch",
            RadioSettingValueList(["Off", "1", "2"], current_index=0),
        )

        with self.assertRaisesRegex(
            RuntimeError,
            r"Radio setting 'Squelch' rejected value '3'",
        ):
            bridge.apply_setting_changes(
                [setting],
                [{"id": [0], "value": "3"}],
            )

    def test_numeric_choice_restores_the_driver_option_type(self):
        from chirp.settings import RadioSetting, RadioSettingValueList

        setting = RadioSetting(
            "squelch",
            "Squelch",
            RadioSettingValueList(list(range(0, 9)), current_index=3),
        )

        bridge.apply_setting_changes(
            [setting],
            [{"id": [0], "value": "3"}],
        )

        self.assertEqual(setting.value.get_value(), 3)

    def test_read_only_drivers_are_declared_for_the_app(self):
        """RT-950 Pro report: a write was refused only at channel 1."""
        directory = bridge.load_chirp(
            str(SOURCE), str(VENDOR), str(ROOT / "drivers"))
        flagged = sorted(
            ident for ident, cls in directory.DRV_TO_RADIO.items()
            if getattr(cls, "NEWCHIRP_WRITE_DISABLED", False)
        )
        self.assertEqual(flagged, sorted([
            "Ailunce_HD2",
            "AnyTone_AT-D878UVII_Plus",
            "Baofeng_AR-152Pro",
            "Binqi_BQ-889_Analog_Probe",
            "Connect_Systems_CS750",
            "Icom_IC-F50V_F60V", "Icom_IC-F50V_F60V_Capture",
            "Icom_ID-50", "Icom_ID-52", "Icom_ID-5200",
            "Kenwood_TK-3401D",
            "QYT_KT-780_Plus_UHF", "QYT_KT-780_Plus_VHF",
            "Quansheng_UV-K5_IJV_N3", "Quansheng_UV-K5_RO-KO_512K",
            "Kenwood_TK-863G", "Kenwood_TM-V71_CloneMode",
            "Radioddity_DB35-G", "Radtel_RT-860",
            "Radtel_RT-1000_Pro", "Retevis_NR40", "Retevis_RT97L",
        ]))
        # Writable subclasses must not inherit the flag.
        for model in ("Radtel_RT-950_Pro_nicFW950", "Radtel_RT-950_Pro",
                      "Radioddity_TRIVOX",
                      "Radtel_RT-950",
                      "AnyTone_AT-D578UVIII_Plus", "AnyTone_AT-D168UV",
                      "Baofeng_K67_Pro_CPS_V1.1.2", "Moonraker_Metis",
                      "Zastone_D500"):
            self.assertFalse(getattr(
                directory.get_radio(model), "NEWCHIRP_WRITE_DISABLED", False))

    def test_bare_exception_messages_name_their_type(self):
        """2026-11-19 5RM report showed only "Reported error: 1"."""
        self.assertEqual(
            bridge.bridge_error_message(KeyError(1), command="model-info"),
            "KeyError: 1",
        )
        self.assertEqual(
            bridge.bridge_error_message(KeyError("pttid")),
            "KeyError: 'pttid'",
        )
        self.assertEqual(
            bridge.bridge_error_message(ValueError("bad value")),
            "bad value",
        )

    def test_trace_records_readline_data(self):
        trace = bridge.RadioCommunicationTrace()
        serial = bridge.TracedSerial(FakeLineSerial(b"\xff"), trace)

        serial.write(b"VR\r")
        self.assertEqual(serial.readline(), b"\xff")

        rendered = trace.format()
        self.assertIn("VR | incomplete response (1 bytes)", rendered)

    def test_trace_shows_five_digit_memory_reads_whole(self):
        # 2026-12-12 FTX-1 report (mailbox UID 1442): "MR00001;" showed as
        # "MR memory=000", which looked like the wrong channel.
        trace = bridge.RadioCommunicationTrace()
        trace.begin(b"MR00001;")
        trace.received(b"?;")
        self.assertIn("MR memory=00001", trace.format())
        # 1.0.93 FTX-1 write (mailbox UID 1459) showed "MW memory=000".
        trace = bridge.RadioCommunicationTrace()
        trace.begin(b"MW00001146940000+000000411001;")
        self.assertIn("MW memory=00001", trace.format())

    def test_trace_shows_short_binary_identification_reply(self):
        """2026-11-21 RT22 report: the rejected 8-byte ID was not shown."""
        trace = bridge.RadioCommunicationTrace()
        trace.begin(b"\x02")
        trace.received(b"P3207s\xf8\xff")

        rendered = trace.format()

        self.assertIn(
            "<binary command, 1 bytes: 02> | reply=50 33 32 30 37 73 f8 ff (8 bytes)",
            rendered,
        )

    def test_send_key_radios_get_a_named_ready_cue(self):
        # 2026-11-21 FT-1D report: no "press now" cue for [BAND] radios.
        cases = {
            "Yaesu_FT-1D_R": "[BAND]",
            "Yaesu_FT-817": "[A]",
            "Yaesu_FT-8800": "[V/M]",
            "Yaesu_FT-70D": "[BAND]",
            "Yaesu_FT2D_R": "[Send]",
            "Yaesu_FTM-300DR": "the DIAL knob",
            "Yaesu_FT-2900R_1900R": '"SET MHz"',
            "Yaesu_FT-2800M": "the MHz key",
            "Yaesu_FT-8000R": "RPT",
            "Yaesu_VX-2": "the send key",
            "Yaesu_FT-60": None,  # [PTT] radios keep their own cue
        }
        for model, key in cases.items():
            pre = self.directory.get_radio(model).get_prompts().pre_download
            self.assertEqual(bridge.manual_send_key(pre), key, model)
        self.assertEqual(
            bridge.manual_send_ready_message("[BAND]"),
            "Radio is ready - press [BAND] on the radio now.",
        )
        self.assertEqual(
            bridge.manual_send_ready_message("[Send]"),
            bridge.MANUAL_SEND_READY_MESSAGE,
        )
        self.assertIsNone(bridge.manual_send_key("Turn the radio on."))

    def test_send_key_checksum_failure_explains_the_timing(self):
        # 2026-11-22 FTM-300DR report: "Block failed checksum" on the first
        # frame after three read attempts on two ports.
        message = bridge.bridge_error_message(
            self.errors.RadioError("Block failed checksum"),
            command="download",
            model="Yaesu_FTM-300DR",
        )
        self.assertTrue(message.startswith("Block failed checksum. "))
        self.assertIn("press the DIAL knob only after NewChirp says", message)
        self.assertIn(
            "Radio is ready - press the DIAL knob on the radio now.", message
        )

    def test_port_input_is_flushed_when_opened(self):
        class StaleSerial:
            def __init__(self):
                self.buffer = b"\x00\x80stale"
                self.timeout = 1

            def reset_input_buffer(self):
                self.buffer = b""

            def read(self, size=1):
                data, self.buffer = self.buffer[:size], self.buffer[size:]
                return data

            def write(self, data):
                return len(data)

            def close(self):
                pass

        stale = StaleSerial()
        with mock.patch.object(bridge, "open_serial", return_value=stale):
            radio_class = self.directory.get_radio("Yaesu_FTM-300DR")
            radio = bridge.radio_for(
                self.directory, "Yaesu_FTM-300DR", "/dev/null",
                detect_serial=False,
            )
        self.assertEqual(stale.buffer, b"")
        self.assertIsInstance(radio, radio_class)

    def test_write_watchdog_ends_a_stalled_write_with_details(self):
        # 2026-11-22 DM-32UV report: a write sat at ~18% indefinitely.
        import io
        import threading

        stream = io.StringIO()
        exited = threading.Event()
        codes = []

        def fake_exit(code):
            codes.append(code)
            exited.set()

        bridge.RADIO_TRACE.__init__()
        self.addCleanup(bridge.RADIO_TRACE.__init__)
        bridge.RADIO_TRACE.begin(b"W\x00\x10\x00")
        stop = bridge.start_write_watchdog(
            seconds=0.4, exit_fn=fake_exit, stream=stream)
        bridge._note_serial_state("sending a 4102-byte command to the radio")
        self.assertTrue(exited.wait(5))
        stop.set()
        text = stream.getvalue()
        self.assertEqual(codes, [bridge.WRITE_STALL_EXIT_CODE])
        self.assertIn("could not send data to the programming cable", text)
        self.assertIn("sending a 4102-byte command", text)
        self.assertIn("Radio communication trace:", text)
        self.assertIn("Stalled threads:", text)

    def test_stall_while_waiting_for_the_radio_keeps_radio_wording(self):
        text = bridge.write_stall_message(150, "waiting for the radio's reply")
        self.assertIn("stopped responding during the write", text)

    def test_blocked_cable_write_fails_fast_with_cable_message(self):
        import serial

        class Blocked:
            write_timeout = 20.0

            def write(self, data):
                raise serial.SerialTimeoutException("Write timeout")

        port = bridge.TracedSerial(Blocked(), bridge.RadioCommunicationTrace())
        with self.assertRaises(self.errors.RadioError) as raised:
            port.write(b"PROGRAM")
        message = str(raised.exception)
        self.assertIn("could not send data to the programming cable", message)
        self.assertIn("7-byte command", message)
        self.assertIn("faq#cable-driver", message)

    def test_blocked_cable_is_explained_when_the_driver_hides_it(self):
        # 2026-12-28 KT8900D report (mailbox UID 1835): btech._send turned
        # the cable message into "Error sending data to radio".
        import importlib
        import serial

        btech = importlib.import_module("chirp.drivers.btech")
        bridge.RADIO_TRACE.__init__()
        self.addCleanup(bridge.RADIO_TRACE.__init__)

        class Port:
            write_timeout = 20.0
            blocked = True

            def write(self, data):
                if self.blocked:
                    raise serial.SerialTimeoutException("Write timeout")
                return len(data)

        class Radio:
            pipe = bridge.TracedSerial(Port(), bridge.RADIO_TRACE)

        with self.assertRaisesRegex(
                self.errors.RadioError, "Error sending data") as raised:
            btech._send(Radio, bytes(8))
        message = bridge.bridge_error_message(
            raised.exception, command="download", model="QYT_KT8900D")
        self.assertIn("8-byte command did not leave the computer", message)
        self.assertIn("faq#cable-driver", message)

        # A later command that does go out clears it.
        Radio.pipe._serial_port.blocked = False
        btech._send(Radio, bytes(8))
        self.assertNotIn("did not leave", bridge.bridge_error_message(
            self.errors.RadioError("Bad ack"), command="download",
            model="QYT_KT8900D"))

    def test_empty_reads_do_not_keep_the_watchdog_quiet(self):
        import io
        import threading

        class Silent:
            timeout = 0.01

            def read(self, size=1):
                return b""

            def write(self, data):
                return len(data)

        port = bridge.TracedSerial(Silent(), bridge.RadioCommunicationTrace())
        exited = threading.Event()
        stop = bridge.start_write_watchdog(
            seconds=0.4, exit_fn=lambda code: exited.set(),
            stream=io.StringIO())
        try:
            deadline = __import__("time").monotonic() + 5
            while not exited.is_set() and __import__("time").monotonic() < deadline:
                port.read(1)
        finally:
            stop.set()
        self.assertTrue(exited.is_set())

    def test_write_watchdog_stays_quiet_while_progress_continues(self):
        import io
        import time as _time

        codes = []
        stop = bridge.start_write_watchdog(
            seconds=0.6, exit_fn=codes.append, stream=io.StringIO())
        try:
            for _ in range(8):
                _time.sleep(0.15)
                with mock.patch.object(bridge.sys, "stderr", io.StringIO()):
                    bridge.emit_progress("Writing", 0.5)
        finally:
            stop.set()
        self.assertEqual(codes, [])

    def test_wouxun_kg_uv9_no_response_mentions_the_volume(self):
        message = bridge.bridge_error_message(
            self.errors.RadioNoResponse(),
            command="download",
            model="Wouxun_KG-UV9D_Plus",
        )
        self.assertIn("volume is around halfway", message)
        self.assertIn("faq#wouxun-volume", message)
        other = bridge.bridge_error_message(
            self.errors.RadioNoResponse(), command="download",
            model="Baofeng_UV-5R")
        self.assertNotIn("volume", other)

    def test_wouxun_short_block_mentions_the_volume(self):
        # KG-805G read lost one byte of a block (mailbox UID 1361).
        message = bridge.bridge_error_message(
            self.errors.RadioError(
                "Failed to communicate with radio: Failed to read full "
                "block (67!=68)"),
            command="download",
            model="Wouxun_KG-805G",
        )
        self.assertIn("67!=68", message)
        self.assertIn("faq#wouxun-volume", message)

    def test_f4hwn_on_a_stock_uvk5_profile_names_the_right_profile(self):
        # 2026-11-22 report: F4HWN v7.0.0 read with Quansheng_UV-K5_egzumer.
        bridge.RADIO_TRACE.__init__()
        self.addCleanup(bridge.RADIO_TRACE.__init__)
        bridge.RADIO_TRACE._entries.append({
            "command": "UV-K5 hello",
            "result": "firmware=F4HWN v7.0.0 | reply=ab cd (44 bytes)",
            "elapsed": 0.02,
        })
        message = bridge.bridge_error_message(
            self.errors.RadioError(
                "Firmware version is not supported by this driver"),
            command="download",
            model="Quansheng_UV-K5_egzumer",
        )
        self.assertTrue(message.startswith("This radio runs F4HWN v7.0.0"))
        self.assertIn('Select "Quansheng UV-K1 (F4HWN 6.3)"', message)

        bridge.RADIO_TRACE.__init__()
        bridge.RADIO_TRACE._entries.append({
            "command": "UV-K5 hello",
            "result": "firmware=F4HWN v4.3 | reply=ab cd (44 bytes)",
            "elapsed": 0.02,
        })
        old = bridge.bridge_error_message(
            self.errors.RadioError(
                "Firmware version is not supported by this driver"),
            command="download",
            model="Quansheng_UV-K5_egzumer",
        )
        # F4HWN v4.x keeps the 8 KB UV-K5 map: its own NewChirp profile.
        self.assertTrue(old.startswith("This radio runs F4HWN v4.3"))
        self.assertIn('"Quansheng UV-K5 (F4HWN 4.x)"', old)

    def test_send_key_no_response_explains_the_timing(self):
        message = bridge.bridge_error_message(
            self.errors.RadioNoResponse(),
            command="download",
            model="Yaesu_FT-1D_R",
        )
        self.assertIn("press [BAND] on the radio only after", message)
        self.assertIn("Radio is ready - press [BAND] on the radio now.", message)

    def test_echo_only_reply_is_named_and_explained(self):
        # 2026-11-21 KT7900D report: the 8-byte magic came back as 8 bytes
        # and the user saw only "Bad ack from radio".
        magic = b"\x55\x20\x15\x09\x16\x45\x4d\x02"
        bridge.RADIO_TRACE.__init__()
        self.addCleanup(bridge.RADIO_TRACE.__init__)
        bridge.RADIO_TRACE.begin(magic)
        bridge.RADIO_TRACE.received(magic)

        message = bridge.bridge_error_message(
            self.errors.RadioError("Bad ack from radio"),
            command="download",
            model="QYT_KT7900D",
        )

        self.assertTrue(message.startswith(bridge.ECHO_ONLY_GUIDANCE))
        self.assertIn("Bad ack from radio", message)
        self.assertIn("echo of the command only, no radio reply (8 bytes)",
                      message)

    def test_ft60_write_echo_explains_moni_rx(self):
        # 2026-12-01 report (mailbox UIDs 1176/1179): FT-60 reads worked,
        # writes got only the cable echo of the 8-byte header.
        header = bytes(range(8))
        bridge.RADIO_TRACE.__init__()
        self.addCleanup(bridge.RADIO_TRACE.__init__)
        bridge.RADIO_TRACE.begin(header)
        bridge.RADIO_TRACE.received(header)

        message = bridge.bridge_error_message(
            self.errors.RadioError("No response from radio"),
            command="upload",
            model="Yaesu_FT-60",
        )

        self.assertTrue(message.startswith("The FT-60 did not accept the write"))
        self.assertIn("--RX--", message)
        self.assertNotIn(bridge.ECHO_ONLY_GUIDANCE, message)
        self.assertIn("echo of the command only", message)
        read = bridge.bridge_error_message(
            self.errors.RadioError("No response from radio"),
            command="download",
            model="Yaesu_FT-60",
        )
        self.assertNotIn("--RX--", read)

    def test_echo_followed_by_a_reply_is_not_echo_only(self):
        trace = bridge.RadioCommunicationTrace()
        trace.begin(b"PROGRAM")
        trace.received(b"PROGRAM\x06")
        self.assertFalse(trace.last_reply_was_echo_only())
        self.assertIn("reply=50 52 4f 47 52 41 4d 06", trace.format())

    def test_trace_shows_short_block_command_bytes(self):
        """2026-11-21 UV-5R Mini report: the stalled block address was hidden."""
        trace = bridge.RadioCommunicationTrace()
        trace.begin(b"\x52\x11\x40\x40")
        trace.received(b"\xaa" * 0x44)
        trace.begin(b"R0@@")  # printable address bytes used to show "R"
        trace.begin(b"\x02\x01\x02\x03\x04\x05")  # longer frames stay hidden

        rendered = trace.format()

        self.assertIn("<binary command, 4 bytes: 52 11 40 40>", rendered)
        self.assertIn("<binary command, 4 bytes: 52 30 40 40>", rendered)
        self.assertIn("<binary command, 6 bytes> |", rendered)

    def test_trace_hides_long_binary_replies(self):
        trace = bridge.RadioCommunicationTrace()
        trace.begin(b"\x52\x00\x00\x40")
        trace.received(b"\xaa" * 0x40)

        self.assertIn("binary reply (64 bytes)", trace.format())

    def test_trace_separates_cable_echo_from_block_reply(self):
        """Mailbox UID 1577: 4-byte echo + 22-byte 778UV block, not 'incomplete'."""
        trace = bridge.RadioCommunicationTrace()
        trace.begin(b"\x52\x2e\x70\x10")
        trace.received(b"\x52\x2e\x70\x10" + b"\xaa" * 22)

        self.assertIn("reply (22 bytes after the 4-byte echo)", trace.format())

    def test_trace_shows_short_program_handshake_reply_bytes(self):
        trace = bridge.RadioCommunicationTrace()
        trace.begin(b"PROGRAMBFNORMALU")
        trace.received(b"\x05")

        rendered = trace.format()

        self.assertIn("PROGRAMBFNOR", rendered)
        self.assertIn("reply=05 (1 bytes)", rendered)

    def test_bridge_error_does_not_require_a_model_argument(self):
        message = bridge.bridge_error_message(
            RuntimeError("catalog failed"),
            command="list-models",
            model=None,
        )

        self.assertEqual(message, "catalog failed")

    def test_serial_access_denied_explains_port_ownership(self):
        with mock.patch.object(bridge.sys, "platform", "win32"):
            message = bridge.bridge_error_message(
                RuntimeError(
                    "could not open port 'COM100': "
                    "PermissionError(13, 'Access is denied.', None, 5)"
                ),
                command="read-settings",
                model="Baofeng_DM-32UV",
            )

        self.assertIn("COM100", message)
        self.assertIn("another program or driver", message)
        self.assertIn("Close Baofeng CPS", message)
        self.assertIn("old saved port", message)

    def test_serial_configure_failure_names_device_recovery(self):
        with mock.patch.object(bridge.sys, "platform", "win32"):
            message = bridge.bridge_error_message(
                RuntimeError(
                    "Cannot configure port, something went wrong. Original "
                    "message: PermissionError(13, 'A device attached to the "
                    "system is not functioning.', None, 31)"
                ),
                command="download",
                model="Radtel_RT-950_Pro_nicFW950",
                port="COM3",
            )

        self.assertIn("Windows could not configure COM3", message)
        self.assertIn("device failure", message)
        self.assertIn("Windows error 31", message)
        self.assertIn("CH340", message)
        self.assertNotIn("PermissionError", message)

    def test_serial_configure_failure_names_cable_steps_off_windows(self):
        with mock.patch.object(bridge.sys, "platform", "linux"):
            message = bridge.bridge_error_message(
                RuntimeError(
                    "Cannot configure port, something went wrong. Original "
                    "message: PermissionError(13, 'A device attached to the "
                    "system is not functioning.', None, 31)"
                ),
                command="download",
                model="Radtel_RT-950_Pro_nicFW950",
                port="COM3",
            )

        self.assertIn("Could not configure COM3", message)
        self.assertIn("different USB port", message)
        self.assertNotIn("Windows", message)

    def test_localized_permission_error_explains_port_ownership(self):
        with mock.patch.object(bridge.sys, "platform", "win32"):
            message = bridge.bridge_error_message(
                RuntimeError(
                    "could not open port 'COM4': PermissionError(13, "
                    "'Zugriff verweigert', None, 5)"
                ),
                command="download",
                model="Baofeng_DM-32UV",
            )

        self.assertIn("Windows could not open COM4", message)
        self.assertIn("another program or driver", message)
        self.assertNotIn("Zugriff", message)

    def test_serial_missing_port_explains_reconnect_steps(self):
        with mock.patch.object(bridge.sys, "platform", "win32"):
            message = bridge.bridge_error_message(
                RuntimeError(
                    "could not open port 'COM4': "
                    "FileNotFoundError(2, 'Das System kann die angegebene "
                    "Datei nicht finden.', None, 2)"
                ),
                command="download",
                model="Radtel_RT-950",
            )

        self.assertIn("Windows could not open COM4", message)
        self.assertIn("not available", message)
        self.assertIn("Device Manager", message)
        self.assertNotIn("FileNotFoundError", message)
        self.assertNotIn("Das System", message)

    def test_serial_missing_port_uses_selected_port(self):
        with mock.patch.object(bridge.sys, "platform", "win32"):
            message = bridge.bridge_error_message(
                RuntimeError("could not open port: device gone"),
                command="download",
                model="Radtel_RT-950",
                port="COM7",
            )

        self.assertIn("Windows could not open COM7", message)

    def test_linux_serial_access_denied_names_linux(self):
        with mock.patch.object(bridge.sys, "platform", "linux"):
            message = bridge.bridge_error_message(
                RuntimeError(
                    "could not open port '/dev/ttyUSB0': "
                    "PermissionError(13, 'Permission denied', None, 13)"
                ),
                command="download",
                model="Quansheng_UV-K5",
            )

        self.assertIn("Linux could not open /dev/ttyUSB0", message)
        self.assertIn("dialout", message)
        self.assertNotIn("Windows", message)

    def test_common_extra_fields_include_documentation(self):
        image = SOURCE / "tests/images/Baofeng_UV-5R_Mini.img"
        radio = self.directory.get_radio_by_image(str(image))
        start, end = radio.get_features().memory_bounds
        channel = next(
            mem
            for number in range(start, end + 1)
            if not (mem := radio.get_memory(number)).empty
        )
        fields = {
            field["name"]: field["documentation"]
            for field in bridge.extra_fields_json(channel)
        }

        self.assertIn("Prevents transmitting", fields["bcl"])
        self.assertIn("DTMF PTT-ID", fields["pttid"])
        self.assertIn("DTMF PTT-ID codes", fields["scode"])

    def test_driver_specific_live_modes_are_accepted_by_memory_map(self):
        from chirp import chirp_common

        for mode in ("DR", "R-CW"):
            memory = chirp_common.Memory()
            memory.mode = mode
            self.assertEqual(memory.mode, mode)

    def test_download_decode_failure_preserves_saved_image_path(self):
        message = bridge.download_decode_error_message(
            "Icom_ID-50",
            r"C:\Users\Nick\AppData\Local\Temp\newchirp-id50.img",
            ValueError("`???` is not in valid list"),
        )

        self.assertIn("downloaded successfully", message)
        self.assertIn(r"newchirp-id50.img", message)
        self.assertIn("Icom_ID-50 channel map", message)
        self.assertIn("Do not write this image back", message)

    def test_metadata_backed_channel_comments_round_trip(self):
        image = SOURCE / "tests/images/Yaesu_FT-60.img"
        radio = self.directory.get_radio_by_image(str(image))
        memory = radio.get_memory(1)
        self.assertFalse(memory.empty)
        memory.comment = "Spirit Mountain - Peak Radio Association"

        bridge.set_memory_with_extras(radio, memory)
        with tempfile.TemporaryDirectory() as directory:
            saved = Path(directory) / "ft60-comments.img"
            radio.save_mmap(str(saved))
            reopened = self.directory.get_radio_by_image(str(saved))

            restored = bridge.memory_with_extras(reopened, 1)
            self.assertEqual(restored.comment, memory.comment)

            bridge.erase_memory_with_extras(reopened, 1)
            self.assertTrue(reopened.get_memory(1).empty)
            self.assertNotIn(
                "0001_comment",
                reopened.metadata.get("mem_extra", {}),
            )

    def test_channel_subdevice_comments_use_parent_metadata(self):
        image = SOURCE / "tests/images/Kenwood_TK-880.img"
        radio = self.directory.get_radio_by_image(str(image))
        channel_radio, _zones, _selected_zone = bridge.channel_context(radio)
        radio.metadata = {
            "mem_extra": {
                "0001_comment": "Zone A repeater",
            }
        }

        restored = bridge.memory_with_extras(channel_radio, 1)

        self.assertEqual(restored.comment, "Zone A repeater")

    def test_subdevice_comments_do_not_leak_between_zones(self):
        # 2026-12-06 report (mailbox UID 1290): a comment on channel 1 of one
        # zone showed on channel 1 of every zone.
        image = SOURCE / "tests/images/Kenwood_TK-880.img"
        radio = self.directory.get_radio_by_image(str(image))
        zones = radio.get_sub_devices()
        self.assertGreaterEqual(len(zones), 2)
        for index, zone in enumerate(zones[:2]):
            memory = zone.get_memory(1)
            memory.comment = "zone %i" % (index + 1)
            bridge.set_memory_with_extras(zone, memory)

        with tempfile.TemporaryDirectory() as directory:
            saved = Path(directory) / "tk880-zone-comments.img"
            radio.save_mmap(str(saved))
            reopened = self.directory.get_radio_by_image(str(saved))
            zones = reopened.get_sub_devices()
            self.assertEqual(
                bridge.memory_with_extras(zones[0], 1).comment, "zone 1")
            self.assertEqual(
                bridge.memory_with_extras(zones[1], 1).comment, "zone 2")
            extras = reopened.metadata["mem_extra"]
            self.assertEqual(extras["0001_comment"], "zone 1")
            self.assertEqual(extras["sub2/0001_comment"], "zone 2")

            bridge.erase_memory_with_extras(zones[1], 1)
            self.assertEqual(
                bridge.memory_with_extras(zones[1], 1).comment, "")
            self.assertEqual(
                bridge.memory_with_extras(zones[0], 1).comment, "zone 1")

    def test_dynamic_tkx160_zone_uses_parent_metadata(self):
        image = SOURCE / "tests/images/Kenwood_TK-7160K.img"
        radio = self.directory.get_radio_by_image(str(image))
        channel_radio, zones, _selected_zone = bridge.channel_context(radio)

        self.assertTrue(zones)
        memory = bridge.memory_with_extras(channel_radio, 1)
        self.assertEqual(memory.number, 1)

    def test_live_radio_gets_headless_sync_interface(self):
        from chirp import chirp_common

        class FakeLiveRadio(chirp_common.LiveRadio):
            VENDOR = "Kenwood"
            MODEL = "TS-2000"

            def __init__(self, pipe):
                super().__init__(pipe)
                self.pipe = pipe

            def get_features(self):
                features = chirp_common.RadioFeatures()
                features.memory_bounds = (0, 2)
                return features

        serial = FakeTDH3Serial()
        with (
            mock.patch.object(
                bridge,
                "open_serial",
                lambda _radio_class, _port: serial,
            ),
            mock.patch.object(
                self.directory,
                "get_radio",
                return_value=FakeLiveRadio,
            ),
        ):
            radio = bridge.radio_for(
                self.directory,
                "Kenwood_TS-2000",
                "fake",
                detect_serial=False,
            )

        self.assertEqual(radio.MODEL, "TS-2000")
        self.assertTrue(hasattr(radio, "sync_in"))
        self.assertTrue(hasattr(radio, "sync_out"))
        self.assertIsInstance(radio._live_radio.pipe, bridge.TracedSerial)
        self.assertIs(radio._live_radio.pipe._serial_port, serial)
        self.assertTrue(
            issubclass(
                self.directory.get_radio("Kenwood_TS-2000"),
                chirp_common.LiveRadio,
            )
        )

    def test_repeaterbook_result_converts_to_channel(self):
        channel = bridge.repeaterbook_item_to_channel({
            "Frequency": "146.865000",
            "Input Freq": "146.265000",
            "PL": "151.4",
            "TSQ": "",
            "Callsign": "WB2ECR",
            "Landmark": "Buffalo",
            "Nearest City": "Buffalo",
            "County": "Erie",
            "State": "New York",
            "Use": "OPEN",
            "Operational Status": "On-air",
            "FM Analog": "Yes",
            "DMR": "No",
            "D-Star": "No",
            "System Fusion": "No",
        }, 1)

        self.assertEqual(channel["frequency"], 146.865)
        self.assertEqual(channel["duplex"], "-")
        self.assertEqual(channel["offset"], 0.6)
        self.assertEqual(channel["tone"], "Tone")
        self.assertEqual(channel["txTone"], 151.4)
        self.assertIn("RepeaterBook: WB2ECR", channel["comment"])

    def test_repeaterbook_prefers_fm_when_analog_is_available(self):
        channel = bridge.repeaterbook_item_to_channel({
            "Frequency": "146.865000",
            "Input Freq": "146.265000",
            "PL": "151.4",
            "TSQ": "",
            "Callsign": "WB2ECR",
            "Landmark": "Buffalo",
            "Nearest City": "Buffalo",
            "County": "Erie",
            "State": "New York",
            "Use": "OPEN",
            "Operational Status": "On-air",
            "FM Analog": "Yes",
            "DMR": "No",
            "D-Star": "No",
            "System Fusion": "Yes",
        }, 1)

        self.assertEqual(channel["mode"], "FM")

    def test_nostep_tuning_is_exported(self):
        # DM-32UV stores frequencies to 10 Hz (has_nostep_tuning), so the
        # app must not restrict channel frequencies to its tuning steps.
        dm32 = bridge.radio_from_image(
            self.directory,
            "Baofeng_DM-32UV",
            str(SOURCE / "tests/images/Baofeng_DM-32UV.img"),
        )
        uv5rm = bridge.radio_from_image(
            self.directory,
            "Baofeng_5RM",
            str(SOURCE / "tests/images/Baofeng_5RM.img"),
        )

        self.assertTrue(bridge.features_json(dm32)["hasNostepTuning"])
        self.assertFalse(bridge.features_json(uv5rm)["hasNostepTuning"])

        mem = dm32.get_memory(1)
        mem.empty = False
        mem.freq = 145_163_750
        mem.duplex = ""
        messages = [str(m) for m in dm32.validate_memory(mem)]
        self.assertFalse(
            [m for m in messages if "step" in m.lower()],
            messages,
        )

    def test_driver_frequency_bands_are_exported_in_mhz(self):
        image = SOURCE / "tests/images/Baofeng_5RM.img"
        radio = bridge.radio_from_image(
            self.directory,
            "Baofeng_5RM",
            str(image),
        )

        bands = bridge.features_json(radio)["validBands"]

        self.assertIn(
            {"startMhz": 400.0, "endMhz": 520.0},
            bands,
        )

    def test_repeaterbook_search_forwards_filters_to_server_relay(self):
        row = repeaterbook_api_row(
            "OPEN1",
            146_865_000,
            146_265_000,
            tx_tone={"mode": "ctcss", "value": 151.4},
        )
        with mock.patch.object(
            bridge,
            "fetch_repeaterbook_search",
            return_value={"totalMatches": 1, "results": [row]},
        ) as fetch:
            results = bridge.search_repeaterbook(
                "United States",
                "New York",
                query="Buffalo County",
                open_only=True,
                fm_only=True,
            )

        fetch.assert_called_once_with(
            country="United States",
            state="New York",
            service="amateur",
            query="buffalo",
            latitude=None,
            longitude=None,
            distance=None,
            fm_only=True,
            open_only=True,
            limit=200,
        )
        self.assertEqual(results["totalMatches"], 1)
        self.assertEqual(results["results"][0]["callsign"], "OPEN1")
        self.assertEqual(results["results"][0]["channel"]["tone"], "Tone")

    def test_repeaterbook_radius_is_forwarded(self):
        row = repeaterbook_api_row(
            "NOCOORD",
            146_865_000,
            146_265_000,
            latitude=None,
            longitude=None,
        )
        with mock.patch.object(
            bridge,
            "fetch_repeaterbook_search",
            return_value={"totalMatches": 0, "results": [row]},
        ) as fetch:
            results = bridge.search_repeaterbook(
                "United States",
                "New York",
                latitude=42.8864,
                longitude=-78.8784,
                distance=50,
            )

        fetch.assert_called_once_with(
            country="United States",
            state="New York",
            service="amateur",
            query="",
            latitude=42.8864,
            longitude=-78.8784,
            distance=50,
            fm_only=False,
            open_only=False,
            limit=200,
        )
        self.assertEqual(results["totalMatches"], 0)

    def test_repeaterbook_zip_search_uses_default_radius(self):
        zip_location = {
            "zip": "33004",
            "city": "Dania",
            "state": "Florida",
            "latitude": 26.0476,
            "longitude": -80.1447,
        }
        repeaters = {"totalMatches": 1, "results": [
            repeaterbook_api_row(
                "NEARBY",
                146_865_000,
                146_265_000,
                city="Dania",
                county="Broward",
                state="Florida",
                latitude=26.1224,
                longitude=-80.1373,
                distance_km=12.3,
            )
        ]}
        with (
            mock.patch.object(
                bridge,
                "resolve_us_zip_code",
                return_value=zip_location,
            ) as resolve_zip,
            mock.patch.object(
                bridge,
                "fetch_repeaterbook_search",
                return_value=repeaters,
            ) as fetch,
        ):
            results = bridge.search_repeaterbook(
                "United States",
                "Florida",
                query="33004",
            )

        resolve_zip.assert_called_once_with("33004")
        self.assertEqual(fetch.call_args.kwargs["latitude"], 26.0476)
        self.assertEqual(fetch.call_args.kwargs["longitude"], -80.1447)
        self.assertEqual(fetch.call_args.kwargs["distance"], 50.0)
        self.assertEqual(fetch.call_args.kwargs["query"], "")
        self.assertEqual(results["totalMatches"], 1)
        self.assertEqual(results["results"][0]["callsign"], "NEARBY")
        self.assertLessEqual(results["results"][0]["distanceKm"], 50)

    def test_repeaterbook_zip_must_match_selected_region(self):
        zip_location = {
            "zip": "33004",
            "city": "Dania",
            "state": "Florida",
            "latitude": 26.0476,
            "longitude": -80.1447,
        }
        with mock.patch.object(
            bridge,
            "resolve_us_zip_code",
            return_value=zip_location,
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "ZIP code 33004 is in Florida, but Region is New York",
            ):
                bridge.search_repeaterbook(
                    "United States",
                    "New York",
                    query="33004",
                )

    def test_repeaterbook_zip_lookup_failure_is_not_an_empty_search(self):
        with mock.patch.object(
            bridge,
            "resolve_us_zip_code",
            side_effect=RuntimeError("Could not resolve ZIP code 33004"),
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "Could not resolve ZIP code 33004",
            ):
                bridge.search_repeaterbook(
                    "United States",
                    "Florida",
                    query="33004",
                )

    def test_us_zip_lookup_parses_and_caches_zippopotam_response(self):
        payload = json.dumps({
            "places": [
                {
                    "place name": "Dania",
                    "state": "Florida",
                    "latitude": "26.0476",
                    "longitude": "-80.1447",
                }
            ]
        })
        with (
            tempfile.TemporaryDirectory() as cache_dir,
            mock.patch.object(
                bridge.tempfile,
                "gettempdir",
                return_value=cache_dir,
            ),
            mock.patch.object(
                bridge.urllib.request,
                "urlopen",
                return_value=io.StringIO(payload),
            ) as urlopen,
        ):
            first = bridge.resolve_us_zip_code("33004-1234")
            second = bridge.resolve_us_zip_code("33004")

        self.assertEqual(first, second)
        self.assertEqual(first["city"], "Dania")
        self.assertEqual(first["state"], "Florida")
        self.assertAlmostEqual(first["latitude"], 26.0476)
        self.assertAlmostEqual(first["longitude"], -80.1447)
        self.assertEqual(urlopen.call_count, 1)
        self.assertEqual(
            urlopen.call_args.args[0].full_url,
            "https://api.zippopotam.us/us/33004",
        )

    def test_repeaterbook_zip_and_coordinates_are_mutually_exclusive(self):
        with self.assertRaisesRegex(
            RuntimeError,
            "Use either a ZIP code or latitude and longitude",
        ):
            bridge.search_repeaterbook(
                "United States",
                "Florida",
                query="33004",
                latitude=26.0476,
                longitude=-80.1447,
            )

    def test_repeaterbook_query_normalizes_county_suffix(self):
        self.assertEqual(
            bridge.normalize_repeaterbook_query("Broward County"),
            "broward",
        )
        self.assertEqual(
            bridge.normalize_repeaterbook_query("East Baton Rouge Parish"),
            "east baton rouge",
        )

    def test_legacy_wouxun_uses_extended_serial_timeout(self):
        self.assertEqual(
            bridge.serial_read_timeout(SimpleNamespace(MODEL="KG-UVD1P")),
            1.0,
        )
        self.assertEqual(
            bridge.serial_read_timeout(SimpleNamespace(MODEL="FT-60")),
            0.25,
        )

    def test_kguv9_family_uses_cps_length_serial_timeout(self):
        for module in ("chirp.drivers.kguv9dplus", "chirp.drivers.ft60"):
            radio_class = type("Radio", (), {"MODEL": "KG-UV9GX",
                                             "__module__": module})
            self.assertEqual(
                bridge.serial_read_timeout(radio_class),
                2.0 if module.endswith("kguv9dplus") else 0.25,
            )

    def test_kg935g_family_waits_for_a_late_page(self):
        # 2026-12-09 report (mailbox UID 1379): a page arrived 2 bytes
        # short after 0.55 s with the 0.25 s default.
        for module, expected in (("chirp.drivers.kg935g", 1.0),
                                 ("chirp.drivers.ft60", 0.25)):
            radio_class = type("Radio", (), {"MODEL": "KG-935G",
                                             "__module__": module})
            self.assertEqual(bridge.serial_read_timeout(radio_class),
                             expected)

    def test_legacy_wouxun_timeout_is_applied_to_serial_port(self):
        radio_class = SimpleNamespace(
            MODEL="KG-UVD1P",
            BAUD_RATE=9600,
            HARDWARE_FLOW=False,
            WANTS_RTS=True,
            WANTS_DTR=True,
        )
        with mock.patch("serial.Serial") as serial_constructor:
            bridge.open_serial(radio_class, "COM6")

        serial_constructor.assert_called_once_with(
            baudrate=9600,
            rtscts=False,
            xonxoff=False,
            timeout=1.0,
            write_timeout=bridge.SERIAL_WRITE_TIMEOUT,
        )

    def test_wouxun_block_failure_suggests_power_cycle(self):
        message = bridge.bridge_error_message(
            Exception(
                "Failed to communicate with radio: "
                "Failed to read full block (67!=68)"
            ),
            command="download",
            model="Wouxun_KG-UVD1P",
        )

        self.assertIn("KG-UV2D", message)
        self.assertIn("power the radio off and on", message)
        self.assertIn("Wouxun CPS", message)

    def test_ic2730_settings_timeout_suggests_leaving_clone_mode(self):
        message = bridge.bridge_error_message(
            Exception(
                "Data stream stopped before end-of-clone received"
            ),
            command="read-settings",
            model="Icom_IC-2730A",
        )

        self.assertIn("turn the radio off and back on", message)
        self.assertIn("Load from stored image", message)

    def test_tk359_identity_timeout_explains_pc_mode_and_cable(self):
        message = bridge.bridge_error_message(
            Exception(
                "Radio returned 0 of 8 bytes while reading the radio identity"
            ),
            command="download",
            model="Kenwood_TK-359",
            port="COM3",
        )

        self.assertIn("KPG-8 or KPG-22", message)
        self.assertIn("[LMP] and [CALL]", message)
        self.assertIn('"-PC-"', message)
        self.assertIn("COM3", message)
        self.assertIn("OEM KPG-32D", message)
        self.assertIn('"PROG"', message)
        self.assertIn("firmware-loading mode", message)

    def test_tk350_identity_timeout_names_kpg23d_and_prog_mode(self):
        message = bridge.bridge_error_message(
            Exception(
                "Radio returned 0 of 8 bytes while reading the radio identity"
            ),
            command="download",
            model="Kenwood_TK-350",
            port="COM2",
        )

        self.assertIn("The TK-350 did not answer", message)
        self.assertIn("KPG-23D", message)
        self.assertNotIn("KPG-32D", message)
        self.assertNotIn("[LMP] and [CALL]", message)
        self.assertIn("without holding any keys", message)
        self.assertIn('"PROG"', message)
        self.assertIn("COM2", message)

    def test_empty_live_radio_snapshot_can_be_filled_for_upload(self):
        from chirp import chirp_common

        written = []
        erased = []
        stored = {}

        def blank_memory(number):
            memory = chirp_common.Memory()
            memory.number = number
            memory.empty = True
            return memory

        def set_live_memory(memory):
            written.append(memory.number)
            stored[memory.number] = memory.dupe()

        def erase_live_memory(number):
            erased.append(number)
            stored[number] = blank_memory(number)

        features = SimpleNamespace(memory_bounds=(1, 2))
        live_radio = SimpleNamespace(
            VENDOR="Icom",
            MODEL="IC-7100",
            VARIANT="",
            BAUD_RATE=19200,
            HARDWARE_FLOW=False,
            pipe=SimpleNamespace(),
            status_fn=None,
            get_features=lambda: features,
            get_memory=lambda number: stored.get(number, blank_memory(number)),
            set_memory=set_live_memory,
            erase_memory=erase_live_memory,
        )
        adapter = bridge.headless_live_adapter(live_radio)
        adapter.status_fn = None

        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".img",
            encoding="utf-8",
        ) as handle:
            handle.write(",".join(chirp_common.Memory.CSV_FORMAT) + "\n")
            handle.flush()
            adapter.load_mmap(handle.name)

        memory = chirp_common.Memory()
        memory.number = 1
        memory.freq = 146520000
        adapter.set_memory(memory)
        adapter.sync_out()

        self.assertEqual(written, [1])
        self.assertEqual(erased, [2])

    def test_live_write_sends_the_radio_its_own_power_levels(self):
        """2026-12-10 BTECH UV-PRO reports (mailbox UIDs 1391/1392): CHIRP's
        CSV store renamed "Low" to "0.5W" and gave a channel without a
        power "50W", and the radio's driver refused both."""
        from chirp import chirp_common

        levels = [chirp_common.PowerLevel("Low", watts=0.5),
                  chirp_common.PowerLevel("Med", watts=2.0),
                  chirp_common.PowerLevel("High", watts=5.0)]
        sent = {}

        def blank_memory(number):
            memory = chirp_common.Memory()
            memory.number = number
            memory.empty = True
            return memory

        def set_live_memory(memory):
            if str(memory.power) not in ("Low", "Med", "High"):
                raise self.errors.RadioError(
                    "Refused: power level %r" % str(memory.power))
            sent[memory.number] = str(memory.power)
            stored[memory.number] = memory.dupe()

        stored = {}
        features = SimpleNamespace(memory_bounds=(0, 2),
                                   valid_power_levels=levels)
        live_radio = SimpleNamespace(
            VENDOR="BTECH", MODEL="UV-PRO", VARIANT="", BAUD_RATE=9600,
            HARDWARE_FLOW=False, pipe=SimpleNamespace(), status_fn=None,
            get_features=lambda: features,
            get_memory=lambda number: stored.get(number, blank_memory(number)),
            set_memory=set_live_memory,
            erase_memory=lambda number: None,
        )
        adapter = bridge.headless_live_adapter(live_radio)
        adapter.status_fn = None
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".img", encoding="utf-8",
        ) as handle:
            handle.write(",".join(chirp_common.Memory.CSV_FORMAT) + "\n")
            handle.flush()
            adapter.load_mmap(handle.name)
        for number, power in ((0, levels[0]), (1, None), (2, levels[1])):
            memory = chirp_common.Memory()
            memory.number = number
            memory.freq = 462550000
            memory.power = power
            adapter.set_memory(memory)

        self.assertEqual(str(adapter.get_memory(0).power), "Low")
        adapter.sync_out()

        self.assertEqual(sent, {0: "Low", 1: "High", 2: "Med"})

    def test_live_adapter_has_no_sample_channel_zero(self):
        """CSVRadio's sample channel 0 (146.010 MHz, 50W) ended up in an
        FT-991 snapshot, whose memories start at 1 (mailbox UID 1395)."""
        features = SimpleNamespace(memory_bounds=(1, 2))
        live_radio = SimpleNamespace(
            VENDOR="Yaesu", MODEL="FT-991", VARIANT="", BAUD_RATE=38400,
            HARDWARE_FLOW=False, pipe=SimpleNamespace(), status_fn=None,
            get_features=lambda: features,
        )

        adapter = bridge.headless_live_adapter(live_radio)

        self.assertTrue(adapter.get_memory(0).empty)

    def test_live_refusal_names_channel_and_stopping_point(self):
        from chirp import chirp_common

        def blank_memory(number):
            memory = chirp_common.Memory()
            memory.number = number
            memory.empty = True
            return memory

        written = []

        def set_live_memory(memory):
            if memory.number == 3:
                raise self.errors.InvalidDataError("Radio refused 3")
            written.append(memory.number)

        features = SimpleNamespace(memory_bounds=(1, 4))
        live_radio = SimpleNamespace(
            VENDOR="Kenwood", MODEL="TH-D7G", VARIANT="", BAUD_RATE=9600,
            HARDWARE_FLOW=False, pipe=SimpleNamespace(), status_fn=None,
            get_features=lambda: features,
            get_memory=blank_memory,
            set_memory=set_live_memory,
            erase_memory=lambda number: None,
        )
        adapter = bridge.headless_live_adapter(live_radio)
        adapter.status_fn = None
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".img", encoding="utf-8",
        ) as handle:
            handle.write(",".join(chirp_common.Memory.CSV_FORMAT) + "\n")
            handle.flush()
            adapter.load_mmap(handle.name)
        for number, freq in ((1, 146520000), (3, 121512500)):
            memory = chirp_common.Memory()
            memory.number = number
            memory.freq = freq
            memory.mode = "AM"
            memory.tuning_step = 12.5
            memory.name = "AIR"
            adapter.set_memory(memory)

        with self.assertRaises(self.errors.RadioError) as caught:
            adapter.sync_out()

        message = str(caught.exception)
        self.assertEqual(written, [1])
        self.assertIn("refused channel 3 (121.51250 MHz, AM", message)
        self.assertIn("Channels 1-2 were written; 3-4 were not", message)
        self.assertIn("(Radio refused 3)", message)

    def test_upload_preparation_skips_locations_outside_radio_bounds(self):
        radio = self.directory.get_radio_by_image(str(TD_H8_IMAGE))
        radio.load_mmap(str(TD_H8_IMAGE))
        base = bridge.memory_json(radio.get_memory(1))
        items = []
        for location in range(1, 543):
            item = dict(base)
            item["location"] = location
            item["name"] = "R%03d" % location
            items.append(item)

        skipped, adjusted, written = bridge.prepare_upload_channels(
            radio,
            items,
        )

        self.assertEqual(written, 199)
        self.assertEqual(adjusted, [])
        self.assertEqual(
            [entry["location"] for entry in skipped],
            list(range(200, 543)),
        )
        self.assertIn(
            "outside this radio's supported range 1-199",
            skipped[0]["reason"],
        )

    def test_td_h8_542_channel_library_writes_only_supported_slots(self):
        serial = FakeTDH3Serial(
            magic=b"PVOJH\x1c\x14",
            identity=b"P31183\xff\xff",
        )
        with mock.patch.object(
            bridge,
            "open_serial",
            lambda _radio_class, _port: serial,
        ):
            radio = bridge.radio_for(
                self.directory,
                "TIDRADIO_TD-H8",
                "fake",
                image=str(TD_H8_IMAGE),
                detect_serial=False,
            )
        radio.load_mmap(str(TD_H8_IMAGE))
        base = bridge.memory_json(radio.get_memory(1))
        items = []
        for location in range(1, 543):
            item = dict(base)
            item["location"] = location
            item["name"] = "R%03d" % location
            items.append(item)

        skipped, _, written = bridge.prepare_upload_channels(radio, items)
        radio.sync_out()

        self.assertEqual(written, 199)
        self.assertEqual(len(skipped), 343)
        self.assertEqual(
            sum(command[:1] == b"W" for command in serial.writes),
            248,
        )

    def _live_expected(self, number=2, name="CALL"):
        from chirp import chirp_common

        expected = chirp_common.Memory()
        expected.number = number
        expected.freq = 146520000
        expected.duplex = ""
        expected.offset = 0
        expected.mode = "FM"
        expected.name = name
        return expected

    def _no_retry_delay(self):
        original = bridge.LIVE_VERIFY_RETRY_DELAY
        bridge.LIVE_VERIFY_RETRY_DELAY = 0
        self.addCleanup(
            setattr, bridge, "LIVE_VERIFY_RETRY_DELAY", original)

    def test_live_write_verification_rereads_a_cut_short_reply(self):
        # 2026-12-05 TM-V71 report (mailbox UID 1282): five Kenwood command
        # timeouts during the readback became five channels that "did not
        # retain" their changes. A slow reply must be read again, from the
        # radio rather than the driver's cache, after discarding late bytes.
        self._no_retry_delay()
        expected = self._live_expected()
        truncated = expected.dupe()
        truncated.name = ""
        replies = [truncated, expected.dupe()]
        resets = []

        class FakeLive:
            def __init__(self):
                self._memcache = {}
                self.pipe = SimpleNamespace(
                    reset_input_buffer=lambda: resets.append(True))

            def get_memory(self, number):
                if number in self._memcache:
                    return self._memcache[number]
                memory = replies.pop(0)
                self._memcache[number] = memory
                return memory

        bridge.verify_live_write(FakeLive(), [expected], [])
        self.assertEqual(replies, [])
        self.assertEqual(resets, [True])

    def test_live_write_verification_reports_unreadable_channels(self):
        from chirp import errors

        self._no_retry_delay()
        expected = self._live_expected()

        def fail(number):
            raise errors.RadioError("Unexpected result returned from radio")

        with self.assertRaises(RuntimeError) as caught:
            bridge.verify_live_write(
                SimpleNamespace(get_memory=fail), [expected], [])
        message = str(caught.exception)
        self.assertIn("could not read back channel 2", message)
        self.assertIn("Read the radio again", message)
        self.assertNotIn("did not retain", message)

    def test_live_write_verification_rejects_silent_changes(self):
        from chirp import chirp_common

        self._no_retry_delay()

        expected = chirp_common.Memory()
        expected.number = 1
        expected.freq = 146520000
        expected.duplex = ""
        expected.offset = 0
        expected.mode = "FM"
        expected.name = "CALL"

        stored = {}
        live_radio = SimpleNamespace(
            get_memory=lambda number: stored.get(
                number,
                SimpleNamespace(empty=True),
            )
        )

        with self.assertRaisesRegex(
            Exception,
            "did not retain the changes: channel 1",
        ):
            bridge.verify_live_write(live_radio, [expected], [])

        stored[1] = expected.dupe()
        bridge.verify_live_write(live_radio, [expected], [])

    def test_repeaterbook_broker_request_is_bounded_and_credential_free(self):
        payload = {
            "totalMatches": 0,
            "results": [],
        }
        with (
            mock.patch.dict(
                bridge.os.environ,
                {"REPEATERBOOK_BROKER_BASE": "https://newchirp.test"},
            ),
            mock.patch.object(
                bridge.urllib.request,
                "urlopen",
                return_value=io.BytesIO(json.dumps(payload).encode("utf-8")),
            ) as urlopen,
        ):
            result = bridge.fetch_repeaterbook_search(
                "United States",
                "New York",
                "all",
                query="Buffalo",
                open_only=True,
                limit=200,
            )

        request = urlopen.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "https://newchirp.test/api/repeaters/repeaterbook/search",
        )
        self.assertEqual(result, payload)
        self.assertNotIn("X-RB-App-Token", request.headers)
        self.assertNotIn("Authorization", request.headers)
        body = json.loads(request.data)
        self.assertEqual(body["service"], "all")
        self.assertEqual(body["limit"], 200)
        self.assertTrue(body["openOnly"])

    def test_non_us_repeaterbook_search_uses_amateur_service(self):
        calls = []

        def fetch(**kwargs):
            calls.append(kwargs)
            return {"totalMatches": 0, "results": []}

        with mock.patch.object(
            bridge,
            "fetch_repeaterbook_search",
            side_effect=fetch,
        ):
            bridge.search_repeaterbook(
                "Canada",
                "Ontario",
                service="all",
            )

        self.assertEqual(calls[0]["service"], "amateur")
        self.assertEqual(calls[0]["country"], "Canada")
        self.assertEqual(calls[0]["state"], "Ontario")

    def test_repeaterbook_all_services_combines_results(self):
        response = {
            "totalMatches": 2,
            "results": [
                repeaterbook_api_row(
                    "GMRS1",
                    462_550_000,
                    467_550_000,
                    service="GMRS",
                    city="Dania",
                    county="Broward",
                    state="Florida",
                    latitude=26.1224,
                    longitude=-80.1373,
                ),
                repeaterbook_api_row(
                    "HAM1",
                    146_865_000,
                    146_265_000,
                    latitude=42.8864,
                    longitude=-78.8784,
                ),
            ],
        }
        with mock.patch.object(
            bridge,
            "fetch_repeaterbook_search",
            return_value=response,
        ):
            results = bridge.search_repeaterbook(
                "United States",
                "Florida",
                service="all",
                query="Broward County",
            )

        self.assertEqual(results["totalMatches"], 2)
        self.assertEqual(
            {result["service"] for result in results["results"]},
            {"Amateur", "GMRS"},
        )
        coordinates = {
            result["callsign"]: (result["latitude"], result["longitude"])
            for result in results["results"]
        }
        self.assertEqual(coordinates["HAM1"], (42.8864, -78.8784))
        self.assertEqual(coordinates["GMRS1"], (26.1224, -80.1373))


class UnloadableSettingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = bridge.load_chirp(str(SOURCE), str(VENDOR))

    def test_out_of_range_calibration_is_written_back_unchanged(self):
        radio = bridge.radio_from_image(
            # Same uv5r.py service-settings code as the UV-5R, on a
            # non-original firmware image that has the service block.
            self.directory, "Baofeng_F-11",
            str(SOURCE / "tests/images/Baofeng_F-11.img"),
        )
        self.assertEqual(type(radio).__module__.rsplit(".", 1)[-1], "uv5r")
        squelch = radio._memobj.squelch_new.vhf
        squelch.sql9 = 124  # factory value above CHIRP's 0-123 range
        settings = radio.get_settings()
        self.assertTrue(any(
            setting.get_name() == "squelch_new.vhf.sql9"
            and not setting.value.initialized
            for group in settings for setting in group.walk()
        ))

        preserved = bridge.preserve_unloadable_settings(settings)
        self.assertIn("squelch_new.vhf.sql9", preserved)
        radio.set_settings(settings)

        self.assertEqual(int(radio._memobj.squelch_new.vhf.sql9), 124)

    def test_out_of_range_list_index_does_not_block_other_settings(self):
        # 2026-11-29 KG-1000G report (mailbox UID 1131): the radio stores
        # Key C = 13 against CHIRP's 12-entry key list, and turning off the
        # roger beep failed with "13 is not in list".
        radio = bridge.radio_from_image(
            self.directory, "Wouxun_KG-1000G",
            str(SOURCE / "tests/images/Wouxun_KG-1000G.img"),
        )
        radio._memobj.settings.KeyC = 13
        settings = radio.get_settings()
        preserved = bridge.preserve_unloadable_settings(settings)
        self.assertIn("KeyC", preserved)

        roger = next(
            setting for group in settings for setting in group.walk()
            if setting.get_name() == "roger"
        )
        roger.value = roger.value.get_options()[1]
        radio.set_settings(settings)

        self.assertEqual(int(radio._memobj.settings.KeyC), 13)
        self.assertEqual(int(radio._memobj.settings.roger), 1)
        key_c = next(
            setting for group in radio.get_settings()
            for setting in group.walk() if setting.get_name() == "KeyC"
        )
        self.assertEqual(len(key_c.value.get_options()), 12)


class AliasModelTest(unittest.TestCase):
    """CHIRP alias models (rebadged radios) are selectable and programmable."""

    @classmethod
    def setUpClass(cls):
        cls.directory = bridge.load_chirp(str(SOURCE), str(VENDOR))

    def test_alias_models_are_listed_under_their_own_vendor(self):
        # Mailbox UID 1139: a Radioddity QB25 owner could not find the radio
        # and chose the DB25-G; CHIRP lists QB25 as a KT7900D alias.
        models = bridge.live_models_by_vendor(self.directory)
        self.assertIn("Radioddity_QB25", models["Radioddity"])
        self.assertIn("Baofeng_UV-82III", models["Baofeng"])
        self.assertNotIn("Radioddity_QB25", models.get("QYT", []))
        self.assertNotIn("Radioddity_QB25", self.directory.DRV_TO_RADIO)

    def test_alias_programs_with_its_driver(self):
        self.assertIs(
            bridge.get_radio_class(self.directory, "Radioddity_QB25"),
            self.directory.get_radio("QYT_KT7900D"),
        )
        radio = bridge.radio_from_image(
            self.directory, "Radioddity_QB25",
            str(SOURCE / "tests/images/QYT_KT7900D.img"),
        )
        self.assertEqual(radio.MODEL, "KT7900D")
        # btech.py sets its POWER_LEVELS global in get_features(), which the
        # app always calls before reading channels.
        radio.get_features()
        self.assertIsNotNone(radio.get_memory(1))

    def test_unknown_model_still_fails(self):
        with self.assertRaisesRegex(Exception, "Unknown radio type"):
            bridge.get_radio_class(self.directory, "Nobody_X1")


class FrequencyPrecisionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = bridge.load_chirp(str(SOURCE), str(VENDOR))

    def test_a36plus_airband_frequency_rounds_to_whole_hertz(self):
        radio = bridge.radio_from_image(
            self.directory, "Talkpod_A36plus", str(A36PLUS_IMAGE)
        )
        memory = radio.get_memory(83)
        item = bridge.memory_json(memory)
        item.update({"frequency": 131.325, "step": 25.0})

        bridge.apply_json(radio, memory, item)

        self.assertEqual(memory.freq, 131325000)
        self.assertEqual(radio.validate_memory(memory), [])

    def test_blank_cross_mode_does_not_stop_a_non_cross_channel(self):
        radio = bridge.radio_from_image(
            self.directory, "Talkpod_A36plus", str(A36PLUS_IMAGE)
        )
        memory = radio.get_memory(83)
        item = bridge.memory_json(memory)
        item.update({"tone": "Tone", "txTone": 136.5, "crossMode": ""})

        bridge.apply_json(radio, memory, item)

        self.assertEqual(memory.tmode, "Tone")
        self.assertEqual(memory.rtone, 136.5)
        self.assertIn(memory.cross_mode, ("Tone->Tone", "Tone->"))

    def test_zero_tone_for_an_unused_tone_does_not_stop_the_write(self):
        # 2026-12-03 AT-778UV report (UIDs 1232/1236): a spreadsheet CSV
        # with cToneFreq 0.0 on Tone channels stopped every write.
        radio = bridge.radio_from_image(
            self.directory, "Talkpod_A36plus", str(A36PLUS_IMAGE)
        )
        memory = radio.get_memory(83)
        item = bridge.memory_json(memory)
        item.update({"tone": "Tone", "txTone": 91.5, "rxTone": 0.0})

        bridge.apply_json(radio, memory, item)

        self.assertEqual(memory.tmode, "Tone")
        self.assertEqual(memory.rtone, 91.5)
        self.assertNotEqual(memory.ctone, 0.0)

        item.update({"tone": "", "txTone": 0.0, "rxTone": 0})
        bridge.apply_json(radio, memory, item)
        self.assertEqual(memory.tmode, "")

    def test_zero_tone_the_channel_uses_is_still_refused(self):
        radio = bridge.radio_from_image(
            self.directory, "Talkpod_A36plus", str(A36PLUS_IMAGE)
        )
        memory = radio.get_memory(83)
        item = bridge.memory_json(memory)
        item.update({"tone": "TSQL", "rxTone": 0.0})

        with self.assertRaises(Exception):
            bridge.apply_json(radio, memory, item)

    def test_unsupported_frequency_error_names_nearest_programmable_value(self):
        message = bridge.channel_validation_message(
            SimpleNamespace(freq=462124500),
            ["Unable to find a supported tuning step for 462.124500"],
            [2.5, 5.0, 6.25, 10.0, 12.5, 25.0],
        )

        self.assertIn("Nearest frequency", message)
        self.assertIn("462.125000 MHz", message)

    def test_custom_gmrs_v2_channel_is_written_as_receive_only(self):
        radio = bridge.radio_from_image(
            self.directory,
            "BTECH_GMRS-V2",
            str(GMRS_V2_IMAGE),
        )
        memory = radio.get_memory(31)
        item = bridge.memory_json(memory)
        item.update({
            "location": 31,
            "name": "CUSTOM",
            "frequency": 155.0,
            "duplex": "",
            "offset": 0,
        })

        locked_fields = bridge.apply_json(radio, memory, item)
        errors, warnings, fields, notes = bridge.normalize_upload_memory(
            radio,
            memory,
        )

        self.assertEqual(locked_fields, [])
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(fields, ["duplex", "offset"])
        self.assertIn("TX off", notes[0])
        self.assertEqual(memory.duplex, "off")
        self.assertEqual(memory.offset, 0)

        bridge.set_memory_with_extras(radio, memory)
        stored = radio.get_memory(31)
        self.assertEqual(stored.freq, 155000000)
        self.assertEqual(stored.duplex, "off")
        self.assertEqual(stored.offset, 0)

    def test_standard_gmrs_v2_simplex_channel_is_unchanged(self):
        radio = bridge.radio_from_image(
            self.directory,
            "BTECH_GMRS-V2",
            str(GMRS_V2_IMAGE),
        )
        memory = radio.get_memory(15)

        errors, warnings, fields, notes = bridge.normalize_upload_memory(
            radio,
            memory,
        )

        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(fields, [])
        self.assertEqual(notes, [])
        self.assertEqual(memory.duplex, "")
        self.assertEqual(memory.offset, 0)

    def test_unsupported_step_is_fitted_silently_when_radio_has_no_step(self):
        from chirp import chirp_common

        features = chirp_common.RadioFeatures()
        features.has_tuning_step = False
        radio = SimpleNamespace(get_features=lambda: features)
        memory = chirp_common.Memory()
        memory.number = 1
        memory.freq = 462_562_500
        memory.tuning_step = 2.5
        self.assertNotIn(2.5, features.valid_tuning_steps)
        self.assertIsNone(bridge.fit_tuning_step(radio, memory))
        self.assertIn(memory.tuning_step, features.valid_tuning_steps)
        self.assertFalse(any(
            "Tuning step" in str(message)
            for message in features.validate_memory(memory)))

    def test_unsupported_step_is_fitted_and_reported_when_radio_has_steps(self):
        from chirp import chirp_common

        features = chirp_common.RadioFeatures()
        features.has_tuning_step = True
        features.valid_tuning_steps = [5.0, 12.5, 25.0]
        radio = SimpleNamespace(get_features=lambda: features)
        memory = chirp_common.Memory()
        memory.freq = 462_562_500
        memory.tuning_step = 2.5
        note = bridge.fit_tuning_step(radio, memory)
        self.assertEqual(memory.tuning_step, 12.5)
        self.assertIn("12.50", note)
        memory.tuning_step = 5.0
        self.assertIsNone(bridge.fit_tuning_step(radio, memory))
        self.assertEqual(memory.tuning_step, 5.0)

    def test_gmrs_v2_normalization_does_not_hide_fatal_errors(self):
        radio = bridge.radio_from_image(
            self.directory,
            "BTECH_GMRS-V2",
            str(GMRS_V2_IMAGE),
        )
        memory = radio.get_memory(31)
        item = bridge.memory_json(memory)
        item.update({
            "location": 31,
            "name": "CUSTOM",
            "frequency": 155.0,
            "duplex": "",
            "offset": 0,
            "mode": "AM",
        })

        bridge.apply_json(radio, memory, item)
        errors, warnings, fields, notes = bridge.normalize_upload_memory(
            radio,
            memory,
        )

        self.assertTrue(errors)
        self.assertEqual(warnings, [])
        self.assertEqual(fields, ["duplex", "offset"])
        self.assertTrue(notes)
        self.assertIn("Mode AM not supported", str(errors[0]))



class PerChannelDecodeTest(unittest.TestCase):
    """One undecodable channel must not hide the others (UID 1017)."""

    @classmethod
    def setUpClass(cls):
        bridge.load_chirp(str(SOURCE), str(VENDOR))
        from chirp import chirp_common
        cls.chirp_common = chirp_common

    def _radio(self, broken):
        chirp_common = self.chirp_common

        class Radio:
            def get_features(self):
                features = chirp_common.RadioFeatures()
                features.memory_bounds = (1, 5)
                return features

            def get_memory(self, number):
                if number in broken:
                    raise IndexError("list index out of range")
                memory = chirp_common.Memory()
                memory.number = number
                memory.freq = 146_520_000 + number * 10_000
                memory.empty = number == 5
                return memory

            def get_raw_memory(self, number):
                return "raw-%d" % number

        return Radio()

    def test_failures_are_reported_and_other_channels_load(self):
        progress = []
        channels, undecoded = bridge.list_channels(
            self._radio({2, 4}), lambda i, n: progress.append((i, n)))
        self.assertEqual([c["location"] for c in channels], [1, 3])
        self.assertEqual(
            undecoded,
            [{"location": 2, "error": "list index out of range", "raw": "raw-2"},
             {"location": 4, "error": "list index out of range", "raw": "raw-4"}])
        self.assertEqual(progress[-1], (4, 5))

    def test_only_channel_undecodable_among_empty_slots_is_reported(self):
        radio = self._radio({1})
        get_memory = radio.get_memory

        def mostly_empty(number):
            memory = get_memory(number)
            memory.empty = True
            return memory

        radio.get_memory = mostly_empty
        channels, undecoded = bridge.list_channels(radio)
        self.assertEqual((channels, [u["location"] for u in undecoded]), ([], [1]))

    def test_a_decoder_that_fails_everywhere_still_raises(self):
        with self.assertRaisesRegex(IndexError, "out of range"):
            bridge.list_channels(self._radio({1, 2, 3, 4, 5}))


class ImageMismatchMessageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge.load_chirp(str(SOURCE), str(VENDOR))

    def test_uv82_image_refusal_explains_the_csv_route(self):
        from chirp import errors
        message = bridge.bridge_error_message(
            errors.RadioError(
                "Image not supported by radio. You must...\n"
                "1. Download from radio.\n2. Make changes.\n"
                "3. Upload back to same radio."),
            command="upload", model="Baofeng_UV-82")
        self.assertIn("doesn't match this UV-82", message)
        self.assertIn("save it as CSV", message)
        self.assertIn("nothing was changed", message)

if __name__ == "__main__":
    unittest.main()
