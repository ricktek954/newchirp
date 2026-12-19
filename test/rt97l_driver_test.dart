import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/services/radio_bridge.dart';

import 'chirp_test_source.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('catalog exposes the read-only RT97L driver', () async {
    final source = requireChirpSourceForTests();
    final bridge = RadioBridge(sourcePath: source, newDriversPath: 'drivers');

    expect(await bridge.models(), contains('Retevis_RT97L'));
    final instructions = await bridge.instructions('Retevis_RT97L');
    expect(instructions.experimental, contains('read-only'));
    expect(instructions.info, contains('9600'));
    expect(instructions.preDownload, contains('report channel'));
  });

  test('catalog exposes the RT97L GMRS driver as supported', () async {
    final source = requireChirpSourceForTests();
    final bridge = RadioBridge(sourcePath: source, newDriversPath: 'drivers');

    expect(await bridge.models(), contains('Retevis_RT97L_GMRS'));
    final instructions = await bridge.instructions('Retevis_RT97L_GMRS');
    // Core read/write hardware-confirmed 2026-12-19 (mailbox UID 1562).
    expect(instructions.experimental, anyOf(isNull, isEmpty));
    expect(instructions.info, contains('9600'));
  });
}
