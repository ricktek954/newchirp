"""Offline tests for the experimental TYT MD-UV380 DFU driver."""

import importlib.util
from pathlib import Path
import sys
import unittest
from unittest import mock


from chirp_test_source import chirp_source


ROOT = Path(__file__).resolve().parent.parent
SOURCE = chirp_source()
PYTHON_VENDOR = ROOT / "assets/python/pyserial-3.5-py2.py3-none-any.whl"
sys.path.insert(0, str(ROOT / "scripts"))

SEGMENT0 = 0x3E000
SEGMENT1 = 0x90000


def _load_bridge():
    spec = importlib.util.spec_from_file_location(
        "newchirp_chirp_bridge_uv380",
        ROOT / "scripts/chirp_bridge.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load chirp_bridge.py")
    bridge = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = bridge
    spec.loader.exec_module(bridge)
    return bridge


def _bcd_le(number):
    value = 0
    for index in range(8):
        value |= (number % 10) << (index * 4)
        number //= 10
    return value.to_bytes(4, "little")


def _ctcss(value):
    scaled = int(round(value * 10))
    return (
        ((scaled // 1000) & 0x03) << 12
        | ((scaled // 100) % 10) << 8
        | ((scaled // 10) % 10) << 4
        | scaled % 10
    ).to_bytes(2, "little")


def _channel(frequency, tx_frequency, name, digital):
    record = bytearray(0x40)
    record[0] = 2 if digital else 0x09
    record[0x01] = 0x19 if digital else 0x01
    record[0x06:0x08] = (5).to_bytes(2, "little")
    record[0x0C] = 2
    record[0x10:0x14] = _bcd_le(frequency // 10)
    record[0x14:0x18] = _bcd_le(tx_frequency // 10)
    record[0x18:0x1A] = _ctcss(123.0)
    record[0x1A:0x1C] = _ctcss(123.0)
    record[0x1E] = 0xC0
    record[0x20:0x40] = name.encode("utf-16le").ljust(0x20, b"\x00")
    return bytes(record)


class FakeDfuTransport:
    def __init__(self):
        self.segment0 = bytearray(b"\xff" * SEGMENT0)
        self.segment1 = bytearray(b"\xff" * SEGMENT1)
        self.erased = []
        self.closed = False
        self.segment1[0:0x40] = _channel(
            439_200_000,
            439_200_000,
            "DMR ONE",
            True,
        )
        self.segment1[0x40:0x80] = _channel(
            146_940_000,
            147_540_000,
            "146.94 RPT",
            False,
        )

        zone = bytearray(0x40)
        zone[0:0x20] = "Local".encode("utf-16le").ljust(0x20, b"\x00")
        zone[0x20:0x22] = (1).to_bytes(2, "little")
        zone[0x22:0x24] = (2).to_bytes(2, "little")
        zones_offset = 0x0149E0 - 0x002000
        self.segment0[zones_offset:zones_offset + 0x40] = zone

    def program_mode(self):
        return b"MD-UV380".ljust(64, b"\x00")

    def read(self, address, length):
        if address >= 0x110000:
            offset = address - 0x110000
            return bytes(self.segment1[offset:offset + length])
        offset = address - 0x002000
        return bytes(self.segment0[offset:offset + length])

    def erase(self, address, size):
        self.erased.append((address, size))

    def write(self, address, data):
        if address >= 0x110000:
            offset = address - 0x110000
            self.segment1[offset:offset + len(data)] = data
        else:
            offset = address - 0x002000
            self.segment0[offset:offset + len(data)] = data

    def close(self, reboot=True):
        self.closed = True


class ShortIdentityLibusb:
    """libusb stand-in: GET_STATE says idle, GET_STATUS is OK, the identity
    upload (block 0) returns only 32 bytes as in INBOX:986, and memory
    uploads return a chosen length."""

    def __init__(self, memory_reply=1024):
        self.memory_reply = memory_reply

    def libusb_control_transfer(self, _handle, request_type, request, value,
                                _index, buffer, length, _timeout):
        import ctypes
        if request_type == 0x21:
            return length
        if request == 5:  # GET_STATE
            buffer[0] = 2  # dfuIDLE
            return 1
        if request == 3:  # GET_STATUS
            ctypes.memset(buffer, 0, 6)
            buffer[4] = 2
            return 6
        if request == 2 and value == 0:  # identity upload
            ident = b"MD-UV380".ljust(32, b"\x00")
            ctypes.memmove(buffer, ident, len(ident))
            return len(ident)
        return min(self.memory_reply, length)


class DfuShortReplyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_usb_dfu_short_test", ROOT / "scripts/newchirp_usb_dfu.py")
        cls.dfu = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.dfu)

    def _transport(self, lib):
        transport = object.__new__(self.dfu.DfuTransport)
        transport.lib = lib
        transport.handle = None
        return transport

    def test_identity_accepts_a_32_byte_reply(self):
        transport = self._transport(ShortIdentityLibusb())
        with mock.patch.object(self.dfu.time, "sleep"):
            identity = transport.identity()
        self.assertEqual(identity, b"MD-UV380".ljust(32, b"\x00"))

    def test_memory_reads_still_require_the_full_block(self):
        transport = self._transport(ShortIdentityLibusb(memory_reply=512))
        with self.assertRaisesRegex(self.dfu.DfuError, "returned 512 of 1024"):
            transport.read(0x2000, 1024)


class DfuStateLibusb:
    def __init__(self, stall_status_after_erase=0, refuse_erase_at=None):
        self.state = 2
        self.stall_status_after_erase = stall_status_after_erase
        self.refuse_erase_at = refuse_erase_at
        self.erased = []
        self.requests = []
        self.busy_polls = 0

    def libusb_control_transfer(self, _handle, request_type, request, value,
                                _index, buffer, length, _timeout):
        import ctypes
        self.requests.append((request, self.state))
        if request == 1:
            payload = bytes(buffer[:length])
            if self.state not in (2, 5):
                return -9
            if value == 0 and payload[:1] == b"\x41":
                address = int.from_bytes(payload[1:5], "little")
                if address == self.refuse_erase_at:
                    return -9
                self.erased.append(address)
                self.busy_polls = 2
            self.state = 3
            return length
        if request == 2:
            self.state = 9
            return length
        if request == 3:
            if self.busy_polls and self.stall_status_after_erase:
                self.stall_status_after_erase -= 1
                return -9
            ctypes.memset(buffer, 0, 6)
            if self.state == 3:
                self.state = 4 if self.busy_polls else 5
            buffer[4] = self.state
            return 6
        if request == 5:
            if self.state == 4:
                self.busy_polls -= 1
                if self.busy_polls <= 0:
                    self.busy_polls = 0
                    self.state = 5
            buffer[0] = self.state
            return 1
        if request == 6:
            self.state = 2
            return 0
        if request == 4:
            self.state = 2
            return 0
        return -1


class DfuNotFoundTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_usb_dfu_missing_test",
            ROOT / "scripts/newchirp_usb_dfu.py")
        cls.dfu = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.dfu)

    def _open(self, port):
        lib = mock.Mock()
        lib.libusb_init.return_value = 0
        with mock.patch.object(self.dfu, "_load_library", return_value=lib), \
                mock.patch.object(self.dfu, "_bind_library"), \
                mock.patch.object(self.dfu, "_devices", return_value=iter([])):
            with self.assertRaises(self.dfu.DfuError) as caught:
                self.dfu.DfuTransport(port)
        return str(caught.exception)

    def test_com_port_choice_names_the_usb_cable(self):
        # Mailbox UIDs 1658 and 1722: COM4 chosen, no DFU device present.
        message = self._open("COM4")
        self.assertIn("COM4 is a serial port", message)
        self.assertIn("TYT's USB programming cable", message)

    def test_saved_usb_interface_keeps_the_short_message(self):
        self.assertEqual(
            self._open("usb-dfu:1:5"),
            "The TYT USB DFU interface (0483:df11) was not found")


class DfuEraseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_usb_dfu_erase_test", ROOT / "scripts/newchirp_usb_dfu.py")
        cls.dfu = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.dfu)

    def _transport(self, lib):
        transport = object.__new__(self.dfu.DfuTransport)
        transport.lib = lib
        transport.handle = None
        return transport

    def test_download_idle_is_aborted_back_to_dfu_idle(self):
        lib = DfuStateLibusb()
        transport = self._transport(lib)
        with mock.patch.object(self.dfu.time, "sleep"):
            transport.set_address(0)
        self.assertEqual(lib.state, 2)
        self.assertIn((6, 5), lib.requests)

    def test_erase_recovers_from_a_stall_while_the_page_erases(self):
        lib = DfuStateLibusb(stall_status_after_erase=1)
        transport = self._transport(lib)
        with mock.patch.object(self.dfu.time, "sleep"):
            transport.erase(0x110000, 0x90000)
        self.assertEqual(
            lib.erased, [0x110000 + i * 0x10000 for i in range(9)])
        self.assertEqual(lib.state, 2)

    def test_refused_erase_stops_with_the_address(self):
        lib = DfuStateLibusb(refuse_erase_at=0x120000)
        transport = self._transport(lib)
        with mock.patch.object(self.dfu.time, "sleep"):
            with self.assertRaisesRegex(
                    self.dfu.DfuError, "erase at 0x120000 failed"):
                transport.erase(0x110000, 0x90000)
        self.assertEqual(lib.erased, [0x110000])

    def test_write_error_names_the_address(self):
        lib = DfuStateLibusb()
        transport = self._transport(lib)
        lib.state = 9
        with mock.patch.object(self.dfu.time, "sleep"):
            with self.assertRaisesRegex(
                    self.dfu.DfuError, "write at 0x002000 failed"):
                transport.write(0x2000, bytes(1024))


class DfuDeviceSelectionTest(unittest.TestCase):
    """A saved usb-dfu:<bus>:<address> port survives re-enumeration."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "newchirp_usb_dfu_select_test",
            ROOT / "scripts/newchirp_usb_dfu.py")
        cls.dfu = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.dfu)

    class Lib:
        def __init__(self):
            self.refs = {}

        def libusb_ref_device(self, device):
            self.refs[device] = self.refs.get(device, 0) + 1
            return device

        def libusb_unref_device(self, device):
            self.refs[device] -= 1

    def _device(self, name, bus, address, pid=None):
        descriptor = mock.Mock(
            idVendor=self.dfu.VID,
            idProduct=self.dfu.PID if pid is None else pid,
        )
        return (name, descriptor, bus, address)

    def test_moved_radio_is_found_at_its_new_address(self):
        # Mailbox UID 1122: read on usb-dfu:2:21, write minutes later
        # failed with "interface was not found" (the radio had moved).
        lib = self.Lib()
        devices = [
            self._device("mouse", 2, 3, pid=0x1234),
            self._device("radio", 2, 24),
        ]
        selected = self.dfu._select_device(lib, iter(devices), (2, 21))
        self.assertEqual(selected, "radio")
        self.assertEqual(lib.refs, {"radio": 1})

    def test_exact_saved_address_wins(self):
        lib = self.Lib()
        devices = [self._device("first", 1, 5), self._device("second", 2, 21)]
        selected = self.dfu._select_device(lib, iter(devices), (2, 21))
        self.assertEqual(selected, "second")
        self.assertEqual(lib.refs, {"first": 0, "second": 1})

    def test_two_other_radios_are_not_guessed(self):
        lib = self.Lib()
        devices = [self._device("first", 1, 5), self._device("second", 1, 6)]
        selected = self.dfu._select_device(lib, iter(devices), (2, 21))
        self.assertIs(selected, self.dfu._AMBIGUOUS)
        self.assertEqual(lib.refs, {"first": 0, "second": 0})

    def test_no_radio(self):
        lib = self.Lib()
        self.assertIsNone(self.dfu._select_device(lib, iter([]), (2, 21)))


class TYTMDUV380Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = _load_bridge()
        cls.directory = cls.bridge.load_chirp(
            str(SOURCE),
            str(PYTHON_VENDOR),
            str(ROOT / "drivers"),
        )
        cls.radio_class = cls.directory.get_radio("TYT_MD-UV380")

    def test_catalog_and_features(self):
        transport = FakeDfuTransport()
        radio = self.radio_class(transport)
        radio.status_fn = None
        radio.sync_in()
        features = radio.get_features()
        self.assertEqual(features.memory_bounds, (1, 3000))
        self.assertTrue(features.has_bank)
        self.assertIn("DMR", features.valid_modes)
        self.assertIn(
            "experimental",
            self.radio_class.get_prompts().experimental.lower(),
        )


    def test_gmrs_and_narrow_channels_pass_validation(self):
        from chirp import chirp_common

        radio = self.radio_class(None)
        for freq, step in ((462_562_500, 2.5), (467_712_500, 12.5),
                           (446_006_250, 6.25), (145_000_000, 5.0)):
            memory = chirp_common.Memory()
            memory.number = 1
            memory.freq = freq
            memory.tuning_step = step
            messages = [str(message) for message in radio.validate_memory(memory)
                        if "step" in str(message).lower()]
            self.assertEqual(messages, [], freq)
    def test_bridge_selects_usb_dfu_transport(self):
        transport = FakeDfuTransport()
        with mock.patch(
            "newchirp_usb_dfu.DfuTransport",
            return_value=transport,
        ) as factory:
            radio = self.bridge.radio_for(
                self.directory,
                "TYT_MD-UV380",
                "usb-dfu:1:2",
            )
        factory.assert_called_once_with("usb-dfu:1:2")
        radio.status_fn = lambda _status: None
        radio.sync_in()
        self.assertEqual(radio.get_memory(1).name, "DMR ONE")

    def test_reads_channel_fields_and_zone(self):
        radio = self.radio_class(FakeDfuTransport())
        radio.status_fn = None
        radio.sync_in()

        first = radio.get_memory(1)
        self.assertEqual(first.freq, 439_200_000)
        self.assertEqual(first.name, "DMR ONE")
        self.assertEqual(first.mode, "DMR")
        self.assertEqual(first.extra["color_code"].value, 1)
        self.assertEqual(first.extra["time_slot"].value, "2")

        second = radio.get_memory(2)
        self.assertEqual(second.freq, 146_940_000)
        self.assertEqual(second.duplex, "+")
        self.assertEqual(second.offset, 600_000)
        self.assertEqual(second.mode, "FM")
        self.assertEqual(second.tmode, "TSQL")
        self.assertEqual(second.rtone, 123.0)

        mapping = radio.get_bank_model().get_mappings()[0]
        self.assertEqual(mapping.get_name(), "Local")
        self.assertEqual(
            [memory.number for memory in
             radio.get_bank_model().get_mapping_memories(mapping)],
            [1, 2],
        )

    def test_edits_and_round_trips_channel(self):
        transport = FakeDfuTransport()
        radio = self.radio_class(transport)
        radio.status_fn = None
        radio.sync_in()
        memory = radio.get_memory(1)
        memory.freq = 440_000_000
        memory.name = "NEW DMR"
        memory.extra["color_code"].value = 7
        memory.extra["time_slot"].value = "1"
        radio.set_memory(memory)
        radio.sync_out()

        self.assertEqual(
            transport.erased,
            [
                (0x002000, SEGMENT0),
                (0x110000, SEGMENT1),
            ],
        )
        second = self.radio_class(transport)
        second.status_fn = None
        second.sync_in()
        readback = second.get_memory(1)
        self.assertEqual(readback.freq, 440_000_000)
        self.assertEqual(readback.name, "NEW DMR")
        self.assertEqual(readback.extra["color_code"].value, 7)
        self.assertEqual(readback.extra["time_slot"].value, "1")

    def test_opengd77_radio_is_refused_before_any_erase(self):
        # Mailbox UID 1773: OpenGD77 answers the same DFU commands.
        from chirp import errors, memmap

        gd77 = FakeDfuTransport()
        gd77.segment0[0x1E000:0x1E008] = b"OpenGD77"
        with self.assertRaisesRegex(errors.RadioError, "OpenGD77 CPS"):
            self.radio_class(gd77).sync_in()

        # A good TYT image must not be written to an OpenGD77 radio.
        stock = self.radio_class(FakeDfuTransport())
        stock.sync_in()
        stock.pipe = gd77
        with self.assertRaisesRegex(errors.RadioError, "OpenGD77 CPS"):
            stock.sync_out()
        self.assertEqual(gd77.erased, [])

        saved = self.radio_class(None)
        saved._mmap = memmap.MemoryMapBytes(
            bytes(gd77.segment0 + gd77.segment1))
        with self.assertRaisesRegex(errors.RadioError, "OpenGD77 CPS"):
            saved.process_mmap()

    def test_saved_newchirp_image_reopens(self):
        from chirp import memmap

        radio = self.radio_class(FakeDfuTransport())
        radio.status_fn = None
        radio.sync_in()
        image = radio.get_mmap().get_packed()
        reopened = self.radio_class(FakeDfuTransport())
        reopened._mmap = memmap.MemoryMapBytes(image)
        reopened.process_mmap()
        self.assertEqual(reopened.get_memory(1).name, "DMR ONE")
        self.assertEqual(reopened.get_memory(2).name, "146.94 RPT")


if __name__ == "__main__":
    unittest.main()
