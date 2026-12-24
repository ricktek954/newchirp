import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/services/radio_bridge.dart';

import 'chirp_test_source.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('catalog exposes the experimental Uniden UBCD260DN driver', () async {
    final source = requireChirpSourceForTests();
    final bridge = RadioBridge(sourcePath: source, newDriversPath: 'drivers');

    expect(await bridge.models(), contains('Uniden_UBCD260DN'));
    final instructions = await bridge.instructions('Uniden_UBCD260DN');
    expect(instructions.experimental, contains('experimental'));
    expect(instructions.info, contains('115200'));
    expect(instructions.preDownload, contains('program mode'));
  });
}
