import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/services/channel_list_paste.dart';

void main() {
  test('keeps line positions and drops only blank lines at the end', () {
    final list = parsePastedList(' One \r\n\r\nThree\rFour\n\n');
    expect(list.values, ['One', '', 'Three', 'Four']);
    expect(list.hasMoreColumns, isFalse);
    expect(parsePastedList(' \n\n').isEmpty, isTrue);
  });

  test('uses the first spreadsheet column', () {
    final list = parsePastedList('One\t146.52\nTwo\t147.00\n');
    expect(list.values, ['One', 'Two']);
    expect(list.hasMoreColumns, isTrue);
    expect(parsePastedList('One\t\nTwo\t').hasMoreColumns, isFalse);
  });

  test('reads MHz the way people write it and refuses anything unclear', () {
    for (final text in ['146.52', '146,520', '146.520 MHz', ' 146.520mhz ']) {
      expect(parsePastedMegahertz(text), 146.52, reason: text);
    }
    for (final text in [
      '',
      'abc',
      '-5',
      '1,146.520',
      '146.520.000',
      '1e3',
      'NaN',
      '146.52 / 0.6',
    ]) {
      expect(parsePastedMegahertz(text), isNull, reason: text);
    }
  });
}
