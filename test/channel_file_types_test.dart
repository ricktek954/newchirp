import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/services/channel_file_types.dart';

void main() {
  late Directory temp;

  setUp(() async {
    temp = await Directory.systemTemp.createTemp('newchirp_open_');
  });

  tearDown(() async {
    await temp.delete(recursive: true);
  });

  test('a Pages document package is refused (mailbox UID 1553)', () async {
    // Pages, Numbers and Keynote documents are folders on macOS.
    final pages = Directory('${temp.path}/40th Anniversary.pages');
    await pages.create();
    await File('${pages.path}/Index.zip').writeAsBytes([0x50, 0x4b]);

    expect(await isOpenableChannelFile(pages.path), isFalse);
  });

  test('a folder named like a channel file is refused', () async {
    final folder = Directory('${temp.path}/backup.img');
    await folder.create();

    expect(await isOpenableChannelFile(folder.path), isFalse);
  });

  test('listed channel file types are accepted, others are not', () async {
    for (final name in [
      'radio.img',
      'Channels.CSV',
      'ic.icf',
      'k10.dat',
      'cps.xml',
    ]) {
      final file = File('${temp.path}/$name');
      await file.writeAsBytes([0]);
      expect(await isOpenableChannelFile(file.path), isTrue, reason: name);
    }
    for (final name in ['letter.docx', 'notes.txt', 'noextension']) {
      final file = File('${temp.path}/$name');
      await file.writeAsBytes([0]);
      expect(await isOpenableChannelFile(file.path), isFalse, reason: name);
    }
  });
}
