import 'dart:convert';
import 'dart:io';

/// One open tab, as remembered between launches.
///
/// A tab is reopened from its channel file ([libraryPath], CSV or MOTOTRBO
/// XML) when it has one, otherwise from the radio image NewChirp keeps for
/// it ([radioImage], written by the last read or image import). Unsaved
/// edits are never stored: a reopened tab shows the file or the last read.
class SavedTab {
  const SavedTab({
    required this.id,
    required this.label,
    this.libraryPath,
    this.model,
    this.port,
    this.radioImage,
  });

  final int id;
  final String label;
  final String? libraryPath;
  final String? model;
  final String? port;
  final String? radioImage;

  /// True when the tab has something to reopen from.
  bool get hasSource => libraryPath != null || radioImage != null;

  Map<String, dynamic> toJson() => {
    'id': id,
    'label': label,
    if (libraryPath != null) 'libraryPath': libraryPath,
    if (model != null) 'model': model,
    if (port != null) 'port': port,
    if (radioImage != null) 'radioImage': radioImage,
  };

  static SavedTab? fromJson(Object? data) {
    if (data is! Map) return null;
    final id = data['id'];
    final label = data['label'];
    if (id is! int || id < 1 || label is! String) return null;
    String? text(String key) {
      final value = data[key];
      return value is String && value.isNotEmpty ? value : null;
    }

    return SavedTab(
      id: id,
      label: label,
      libraryPath: text('libraryPath'),
      model: text('model'),
      port: text('port'),
      radioImage: text('radioImage'),
    );
  }
}

/// The tabs open when NewChirp last quit, and whether to reopen them.
///
/// Requested by an owner of three radios (mailbox UID 1288, 2026-12-06).
class TabSession {
  const TabSession({this.reopen = true, this.activeId, this.tabs = const []});

  final bool reopen;
  final int? activeId;
  final List<SavedTab> tabs;
}

class TabSessionStore {
  TabSessionStore({String? path}) : _path = path ?? _defaultPath();

  final String _path;

  /// The saved session; an empty one (reopen on) when none is readable.
  Future<TabSession> load() async {
    final file = File(_path);
    try {
      if (!await file.exists()) return const TabSession();
      final data = jsonDecode(await file.readAsString());
      if (data is! Map) return const TabSession();
      final tabs = data['tabs'];
      final activeId = data['activeId'];
      return TabSession(
        reopen: data['reopen'] != false,
        activeId: activeId is int ? activeId : null,
        tabs: [
          if (tabs is List)
            for (final entry in tabs)
              if (SavedTab.fromJson(entry) case final tab?)
                if (tab.hasSource) tab,
        ],
      );
    } on FormatException {
      return const TabSession();
    } on FileSystemException {
      return const TabSession();
    }
  }

  Future<void> save(TabSession session) async {
    final file = File(_path);
    await file.parent.create(recursive: true);
    // Write a temporary file and rename it, so a crash mid-write never
    // leaves a half-written session behind.
    final temporary = File('$_path.tmp');
    await temporary.writeAsString(
      jsonEncode({
        'version': 1,
        'reopen': session.reopen,
        if (session.activeId != null) 'activeId': session.activeId,
        'tabs': [
          for (final tab in session.tabs)
            if (tab.hasSource) tab.toJson(),
        ],
      }),
      flush: true,
    );
    await temporary.rename(file.path);
  }

  /// Path in the per-user app data folder for this platform.
  static String _defaultPath() {
    const name = 'tab-session.json';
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
