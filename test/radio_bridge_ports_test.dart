import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/services/radio_bridge.dart';

void main() {
  group('Windows serial port details', () {
    test('merges device names with live ports in numeric order', () {
      final ports = RadioBridge.parseWindowsSerialPortDetails(
        '[{"port":"COM10","deviceName":"USB Serial Port"},'
        '{"port":"COM7","deviceName":"Prolific PL2303GS USB Serial COM Port"},'
        '{"port":"COM99","deviceName":"Disconnected Cable"},'
        '{"port":"COM7","deviceName":"USB Serial Port"}]',
        ['COM7', 'COM2', 'COM10'],
      );

      expect(ports.map((port) => port.port), ['COM2', 'COM7', 'COM10']);
      expect(ports[0].label, 'COM2');
      expect(ports[1].label, 'COM7 — Prolific PL2303GS USB Serial COM Port');
      expect(ports[2].label, 'COM10 — USB Serial Port');
    });

    test('accepts a single device entry', () {
      final ports = RadioBridge.parseWindowsSerialPortDetails(
        '{"port":"com5","deviceName":"Communications Port"}',
        ['COM5'],
      );

      expect(ports.single.port, 'COM5');
      expect(ports.single.label, 'COM5 — Communications Port');
    });

    test('keeps live ports when device metadata is unavailable', () {
      final ports = RadioBridge.parseWindowsSerialPortDetails('', ['COM3']);

      expect(ports.single.port, 'COM3');
      expect(ports.single.label, 'COM3');
    });
  });

  group('Unix serial port names', () {
    bool mac(String path) =>
        RadioBridge.isProgrammingSerialPortPath(path, macOS: true);

    test('macOS lists vendor-named cables such as Prolific PL2303G', () {
      // Forum post 220 (mailbox UID 1152): the cable worked but the list
      // stayed empty because only cu.usb/cu.SLAB/cu.wch names were shown.
      expect(mac('/dev/cu.PL2303G-USBtoUART210'), isTrue);
      expect(mac('/dev/cu.usbserial-A10KJZRQ'), isTrue);
      expect(mac('/dev/cu.usbmodem1401'), isTrue);
      expect(mac('/dev/cu.SLAB_USBtoUART'), isTrue);
      expect(mac('/dev/cu.wchusbserial1420'), isTrue);
      expect(mac('/dev/tty.usbserial-14340'), isTrue);
    });

    test('macOS hides built-in Bluetooth and debug ports', () {
      expect(mac('/dev/cu.Bluetooth-Incoming-Port'), isFalse);
      expect(mac('/dev/cu.BLTH'), isFalse);
      expect(mac('/dev/cu.debug-console'), isFalse);
      expect(mac('/dev/cu.wlan-debug'), isFalse);
      expect(mac('/dev/cu.AirPods-Pro'), isFalse);
      expect(mac('/dev/tty.PL2303G-USBtoUART210'), isFalse);
      expect(mac('/dev/console'), isFalse);
    });

    test('Linux keeps USB serial and ACM devices only', () {
      bool linux(String path) =>
          RadioBridge.isProgrammingSerialPortPath(path, macOS: false);
      expect(linux('/dev/ttyUSB0'), isTrue);
      expect(linux('/dev/ttyACM1'), isTrue);
      expect(linux('/dev/ttyS0'), isFalse);
      expect(linux('/dev/cu.usbserial'), isFalse);
    });
  });
}
