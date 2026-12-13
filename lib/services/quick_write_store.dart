import 'dart:convert';
import 'dart:io';

/// Quick write: writes without the routine confirmation dialogs.
///
/// Requested by a frequent writer (mailbox UID 1252, 2026-12-04). The
/// setting, and the radio models whose write instructions the person has
/// already seen once, are kept in a small JSON file in the app data folder.
/// Before every write the radio image is copied to a backup folder so the
/// last write can be undone.
class QuickWriteStore {
  QuickWriteStore({String? path, String? backupDirectory})
    : _path = path ?? _defaultPath('quick-write.json'),
      _backupDirectory = backupDirectory ?? _defaultPath('write-backups');

  final String _path;
  final String _backupDirectory;

  /// How many pre-write backups are kept.
  static const keptBackups = 20;

  static final _backupStampPattern = RegExp(
    r'(\d{4}-\d{2}-\d{2}T\d{6}-\d{6})\.img$',
  );

  Future<({bool enabled, Set<String> instructionsSeen})> load() async {
    final file = File(_path);
    if (!await file.exists()) {
      return (enabled: false, instructionsSeen: <String>{});
    }
    try {
      final data = jsonDecode(await file.readAsString());
      if (data is! Map) return (enabled: false, instructionsSeen: <String>{});
      final seen = data['instructionsSeen'];
      return (
        enabled: data['enabled'] == true,
        instructionsSeen: seen is List
            ? seen.map((entry) => '$entry').toSet()
            : <String>{},
      );
    } on FormatException {
      return (enabled: false, instructionsSeen: <String>{});
    } on FileSystemException {
      return (enabled: false, instructionsSeen: <String>{});
    }
  }

  Future<void> save({
    required bool enabled,
    required Set<String> instructionsSeen,
  }) async {
    final file = File(_path);
    await file.parent.create(recursive: true);
    await file.writeAsString(
      jsonEncode({
        'version': 1,
        'enabled': enabled,
        'instructionsSeen': (instructionsSeen.toList()..sort()),
      }),
      flush: true,
    );
  }

  /// Copies [imagePath] (the radio's contents before a write) to the backup
  /// folder and returns the copy's path; keeps the newest [keptBackups].
  Future<String> backupBeforeWrite(String imagePath, String model) async {
    final directory = Directory(_backupDirectory);
    await directory.create(recursive: true);
    final stamp = DateTime.now()
        .toIso8601String()
        .replaceAll(':', '')
        .replaceAll('.', '-');
    final safeModel = model.replaceAll(RegExp(r'[^A-Za-z0-9_-]'), '_');
    final target =
        '${directory.path}${Platform.pathSeparator}$safeModel-$stamp.img';
    await File(imagePath).copy(target);
    final backups =
        directory
            .listSync()
            .whereType<File>()
            .where((file) => file.path.endsWith('.img'))
            .toList()
          ..sort((a, b) {
            final stampOrder = _backupStamp(
              b.path,
            ).compareTo(_backupStamp(a.path));
            if (stampOrder != 0) return stampOrder;
            return b.statSync().modified.compareTo(a.statSync().modified);
          });
    for (final old in backups.skip(keptBackups)) {
      try {
        await old.delete();
      } on FileSystemException {
        // A backup another window still holds open is pruned next time.
      }
    }
    return target;
  }

  static String _backupStamp(String path) {
    return _backupStampPattern.firstMatch(path)?.group(1) ?? '';
  }

  /// Path in the per-user app data folder for this platform.
  static String _defaultPath(String name) {
    if (Platform.isMacOS) {
      final home = Platform.environment['HOME'] ?? '.';
      return '$home/Library/Application Support/NewChirp/$name';
    }
    if (Platform.isWindows) {
      final appData =
          Platform.environment['APPDATA'] ??
          Platform.environment['USERPROFILE'] ??
          '.';
      return '$appData\\NewChirp\\$name';
    }
    final home = Platform.environment['HOME'] ?? '.';
    final config = Platform.environment['XDG_CONFIG_HOME'] ?? '$home/.config';
    return '$config/newchirp/$name';
  }
}
