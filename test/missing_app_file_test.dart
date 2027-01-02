import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/services/missing_app_file.dart';

const _resources = '/Applications/NewChirp.app/Contents';

void main() {
  test('a driver missing from the app says to reopen NewChirp (UID 2002)', () {
    final message = missingAppFileMessage(
      "[Errno 2] No such file or directory: '/Applications/NewChirp.app/"
      "Contents/Resources/newchirp_drivers/newchirp_uvk5_ijv.py'",
      resourcesPath: _resources,
    );
    expect(message, contains('newchirp_uvk5_ijv.py'));
    expect(message, contains('open NewChirp again'));
  });

  test('a missing bundled asset gets the same message (UID 1976)', () {
    expect(
      missingAppFileMessage(
        'Unable to load asset: "assets/GMRS_FRS_Frequency_Chart.pdf".',
        resourcesPath: _resources,
      ),
      contains('GMRS_FRS_Frequency_Chart.pdf'),
    );
  });

  test('a missing port or user file is left alone', () {
    for (final error in [
      "[Errno 2] could not open port /dev/ttyUSB0: [Errno 2] No such file or "
          "directory: '/dev/ttyUSB0'",
      "[Errno 2] No such file or directory: '/Users/me/radio.img'",
    ]) {
      expect(missingAppFileMessage(error, resourcesPath: _resources), isNull);
    }
  });
}
