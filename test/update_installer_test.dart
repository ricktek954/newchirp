import 'dart:async';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/services/update_installer.dart';

/// Serves [body] over a raw socket so a test can stall or cut the connection.
/// [limits] gives how many body bytes each connection sends before it stalls
/// (or closes, with [closeEarly]); later connections send everything.
Future<(ServerSocket, List<String>)> _serve(
  List<int> body, {
  List<int> limits = const [],
  bool closeEarly = false,
  bool ranges = true,
}) async {
  final server = await ServerSocket.bind(InternetAddress.loopbackIPv4, 0);
  final requests = <String>[];
  server.listen((socket) {
    socket.done.ignore();
    socket.listen((data) async {
      final text = String.fromCharCodes(data);
      final index = requests.length;
      requests.add(text);
      final match = RegExp(
        r'range: bytes=(\d+)-',
        caseSensitive: false,
      ).firstMatch(text);
      final start = ranges && match != null ? int.parse(match.group(1)!) : 0;
      final part = body.sublist(start);
      socket.write(
        start > 0
            ? 'HTTP/1.1 206 Partial Content\r\n'
                  'Content-Range: bytes $start-${body.length - 1}/${body.length}\r\n'
            : 'HTTP/1.1 200 OK\r\n',
      );
      socket.write('Content-Length: ${part.length}\r\n\r\n');
      final limited = index < limits.length;
      socket.add(limited ? part.sublist(0, limits[index]) : part);
      await socket.flush();
      if (!limited || closeEarly) await socket.close();
    }, onError: (_) {});
  });
  return (server, requests);
}

void main() {
  const installer = UpdateInstaller();
  final body = List<int>.generate(200000, (index) => index % 251);
  late Directory directory;
  late File file;

  setUp(() {
    directory = Directory.systemTemp.createTempSync('update-installer-test-');
    file = File('${directory.path}/installer');
  });
  tearDown(() => directory.deleteSync(recursive: true));

  Uri address(ServerSocket server) =>
      Uri.parse('http://127.0.0.1:${server.port}/installer');

  Future<void> fetch(
    ServerSocket server, {
    UpdateProgressCallback? onProgress,
    UpdateDownloadCanceller? canceller,
    Duration stallTimeout = const Duration(milliseconds: 300),
  }) => installer.fetchToFile(
    address(server),
    file,
    onProgress: onProgress,
    canceller: canceller,
    stallTimeout: stallTimeout,
    retryDelay: const Duration(milliseconds: 10),
  );

  for (final closeEarly in [false, true]) {
    test('continues after a connection that '
        '${closeEarly ? 'drops' : 'goes silent'}', () async {
      final (server, requests) = await _serve(
        body,
        limits: [70000],
        closeEarly: closeEarly,
      );
      addTearDown(server.close);
      int? total;
      await fetch(server, onProgress: (value) => total = value.totalBytes);
      expect(file.readAsBytesSync(), body);
      expect(total, body.length);
      expect(requests, hasLength(2));
      expect(requests.last.toLowerCase(), contains('range: bytes=70000-'));
    });
  }

  test('starts over when the server cannot resume', () async {
    final (server, _) = await _serve(body, limits: [70000], ranges: false);
    addTearDown(server.close);
    await fetch(server);
    expect(file.readAsBytesSync(), body);
  });

  test('gives up after repeated failures without new data', () async {
    final (server, requests) = await _serve(body, limits: [0, 0, 0, 0, 0]);
    addTearDown(server.close);
    await expectLater(
      fetch(server),
      throwsA(
        isA<UpdateInstallException>().having(
          (error) => error.message,
          'message',
          contains('timed out'),
        ),
      ),
    );
    expect(requests, hasLength(3));
  });

  test('cancel ends a silent download at once', () async {
    final (server, requests) = await _serve(body, limits: [70000]);
    addTearDown(server.close);
    final canceller = UpdateDownloadCanceller();
    final watch = Stopwatch()..start();
    await expectLater(
      fetch(
        server,
        canceller: canceller,
        stallTimeout: const Duration(seconds: 20),
        onProgress: (value) {
          if (value.receivedBytes == 70000) canceller.cancel();
        },
      ),
      throwsA(isA<UpdateCancelledException>()),
    );
    expect(watch.elapsed, lessThan(const Duration(seconds: 5)));
    expect(requests, hasLength(1));
  });

  test('only a sustained crawl counts as slow', () {
    final crawl = UpdateSpeedMonitor();
    final normal = UpdateSpeedMonitor();
    final recovers = UpdateSpeedMonitor();
    for (var second = 0; second <= 60; second++) {
      final at = Duration(seconds: second);
      expect(crawl.isSlow(at, second * 20000), second >= 20);
      expect(normal.isSlow(at, second * 1000000), isFalse);
      final slow = recovers.isSlow(
        at,
        second <= 30 ? 0 : (second - 30) * 1000000,
      );
      if (second == 30) expect(slow, isTrue);
      if (second == 60) expect(slow, isFalse);
    }
  });
}
