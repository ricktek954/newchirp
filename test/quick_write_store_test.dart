import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/services/quick_write_store.dart';

void main() {
  late Directory root;

  setUp(() {
    root = Directory.systemTemp.createTempSync('newchirp-quick-write-');
  });

  tearDown(() {
    if (root.existsSync()) root.deleteSync(recursive: true);
  });

  QuickWriteStore store() => QuickWriteStore(
    path: '${root.path}/quick-write.json',
    backupDirectory: '${root.path}/backups',
  );

  test('Quick write is off with no models seen until saved', () async {
    final loaded = await store().load();
    expect(loaded.enabled, isFalse);
    expect(loaded.instructionsSeen, isEmpty);

    await store().save(enabled: true, instructionsSeen: {'Baofeng_UV-5R'});
    final saved = await store().load();
    expect(saved.enabled, isTrue);
    expect(saved.instructionsSeen, {'Baofeng_UV-5R'});
  });

  test('a damaged settings file leaves Quick write off', () async {
    File('${root.path}/quick-write.json').writeAsStringSync('{not json');
    expect((await store().load()).enabled, isFalse);
  });

  test('backups copy the image and keep only the newest ones', () async {
    final image = File('${root.path}/radio.img')
      ..writeAsBytesSync([1, 2, 3, 4]);
    String? last;
    for (var index = 0; index < QuickWriteStore.keptBackups + 3; index++) {
      last = await store().backupBeforeWrite(image.path, 'Baofeng_UV-5R');
      // Distinct timestamps and modification times.
      await Future<void>.delayed(const Duration(milliseconds: 5));
    }
    expect(File(last!).readAsBytesSync(), [1, 2, 3, 4]);
    expect(last, contains('Baofeng_UV-5R-'));
    final kept = Directory('${root.path}/backups').listSync();
    expect(kept, hasLength(QuickWriteStore.keptBackups));
    expect(kept.map((file) => file.path), contains(last));
  });
}
