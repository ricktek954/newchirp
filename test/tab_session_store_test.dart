import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/services/tab_session_store.dart';

void main() {
  late Directory temp;

  setUp(() => temp = Directory.systemTemp.createTempSync('newchirp-tabs-'));
  tearDown(() => temp.deleteSync(recursive: true));

  test('round-trips the open tabs and the active tab', () async {
    final store = TabSessionStore(path: '${temp.path}/tabs.json');
    await store.save(
      const TabSession(
        activeId: 3,
        tabs: [
          SavedTab(id: 1, label: 'Home', libraryPath: '/x/home.csv'),
          SavedTab(
            id: 3,
            label: 'UV-5R',
            model: 'Baofeng_UV-5R',
            port: '/dev/cu.usbserial-1',
            radioImage: '/x/Baofeng_UV-5R-document-3.img',
          ),
        ],
      ),
    );

    final session = await store.load();

    expect(session.reopen, isTrue);
    expect(session.activeId, 3);
    expect(session.tabs.map((tab) => tab.id), [1, 3]);
    expect(session.tabs.first.libraryPath, '/x/home.csv');
    expect(session.tabs.last.model, 'Baofeng_UV-5R');
    expect(session.tabs.last.port, '/dev/cu.usbserial-1');
    expect(session.tabs.last.radioImage, '/x/Baofeng_UV-5R-document-3.img');
    expect(File('${temp.path}/tabs.json.tmp').existsSync(), isFalse);
  });

  test('drops tabs with nothing to reopen from', () async {
    final store = TabSessionStore(path: '${temp.path}/tabs.json');
    await store.save(
      const TabSession(
        tabs: [
          SavedTab(id: 1, label: 'New tab'),
          SavedTab(id: 2, label: 'Repeaters', libraryPath: '/x/r.csv'),
        ],
      ),
    );

    final session = await store.load();

    expect(session.tabs.map((tab) => tab.label), ['Repeaters']);
  });

  test('remembers that reopening is turned off', () async {
    final store = TabSessionStore(path: '${temp.path}/tabs.json');
    await store.save(const TabSession(reopen: false));

    expect((await store.load()).reopen, isFalse);
  });

  test('a missing or damaged file gives an empty session', () async {
    final missing = TabSessionStore(path: '${temp.path}/none.json');
    expect((await missing.load()).tabs, isEmpty);
    expect((await missing.load()).reopen, isTrue);

    File('${temp.path}/bad.json').writeAsStringSync('{"tabs": [oops');
    final damaged = TabSessionStore(path: '${temp.path}/bad.json');
    expect((await damaged.load()).tabs, isEmpty);

    File('${temp.path}/odd.json').writeAsStringSync(
      '{"tabs": [{"id": "one", "label": 5}, {"id": 0, "label": "x"}]}',
    );
    final odd = TabSessionStore(path: '${temp.path}/odd.json');
    expect((await odd.load()).tabs, isEmpty);
  });
}
