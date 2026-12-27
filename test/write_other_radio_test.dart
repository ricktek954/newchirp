import 'dart:io';

import 'package:file_selector_platform_interface/file_selector_platform_interface.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/main.dart';
import 'package:newchirp/models/radio_channel.dart';
import 'package:newchirp/models/radio_mapping.dart';
import 'package:newchirp/services/column_layout_store.dart';
import 'package:newchirp/services/file_save_warning_store.dart';
import 'package:newchirp/services/library_metrics_store.dart';
import 'package:newchirp/services/quick_write_store.dart';
import 'package:newchirp/services/radio_bridge.dart';
import 'package:newchirp/services/radio_image_store.dart';
import 'package:newchirp/services/radio_selection_store.dart';
import 'package:newchirp/services/tab_session_store.dart';

const _connected = 'Test_Handheld';
const _fileModel = 'Test_Mobile';
const _port = 'TEST-NO-HARDWARE';

class _Selection extends RadioSelectionStore {
  @override
  Future<RadioSelection?> load() async =>
      const RadioSelection(model: _connected);
}

class _FileSelector extends FileSelectorPlatform {
  _FileSelector(this.path);
  final String path;

  @override
  Future<XFile?> openFile({
    List<XTypeGroup>? acceptedTypeGroups,
    String? initialDirectory,
    String? confirmButtonText,
  }) async => XFile(path);
}

class _Bridge extends RadioBridge {
  _Bridge(this.readPath);

  final String readPath;
  final uploads = <String>[];

  static final _capabilities = RadioCapabilities.fromJson({
    'modes': ['FM', 'NFM'],
    'nameLength': 16,
    'hasTuningStep': false,
    'memoryStart': 1,
    'memoryEnd': 99,
  });

  List<RadioChannel> _channels(String name) => [
    RadioChannel(location: 1, name: name, frequency: 146.52),
  ];

  @override
  Future<List<SerialPortInfo>> serialPortDetails() async => const [
    SerialPortInfo(port: _port),
  ];

  @override
  Future<RadioModelCatalog> modelCatalog() async =>
      const RadioModelCatalog(models: [_connected, _fileModel], groups: []);

  @override
  Future<RadioInstructions> instructions(String model) async =>
      const RadioInstructions(
        info: null,
        experimental: null,
        preDownload: null,
        preUpload: null,
      );

  @override
  Future<
    ({
      RadioCapabilities capabilities,
      String? firmware,
      List<RadioZone> zones,
      List<RadioMappingModel> mappings,
      int? zone,
    })
  >
  imageInfo(String imagePath) async => (
    firmware: null,
    capabilities: _capabilities,
    zones: const <RadioZone>[],
    mappings: const <RadioMappingModel>[],
    zone: null,
  );

  @override
  Future<
    ({
      List<RadioChannel> channels,
      String imagePath,
      String? firmware,
      RadioCapabilities capabilities,
      List<RadioZone> zones,
      List<RadioMappingModel> mappings,
      int? zone,
      String? switchedModel,
    })
  >
  download({
    required String model,
    required String port,
    int? zone,
    void Function(RadioProgress)? onProgress,
  }) async => (
    channels: _channels('From radio'),
    imagePath: readPath,
    firmware: null,
    capabilities: _capabilities,
    zones: const <RadioZone>[],
    mappings: const <RadioMappingModel>[],
    zone: null,
    switchedModel: null,
  );

  @override
  Future<
    ({
      List<RadioChannel> channels,
      String model,
      String imagePath,
      String? firmware,
      RadioCapabilities capabilities,
      List<RadioZone> zones,
      List<RadioMappingModel> mappings,
      int? zone,
    })
  >
  readImage(String imagePath, {String? model, int? zone}) async => (
    channels: _channels('From file'),
    model: _fileModel,
    imagePath: imagePath,
    firmware: null,
    capabilities: _capabilities,
    zones: const <RadioZone>[],
    mappings: const <RadioMappingModel>[],
    zone: null,
  );

  @override
  Future<
    ({
      List<Map<String, dynamic>> adjustments,
      List<RadioMappingModel> mappings,
      bool nothingWritten,
    })
  >
  upload({
    required String model,
    required String port,
    required String imagePath,
    required List<RadioChannel> channels,
    required List<int> cleared,
    List<RadioMappingModel>? mappings,
    int? zone,
    void Function(RadioProgress)? onProgress,
  }) async {
    uploads.add(model);
    return (
      adjustments: <Map<String, dynamic>>[],
      mappings: <RadioMappingModel>[],
      nothingWritten: false,
    );
  }
}

void main() {
  testWidgets('asks before writing a file for a different radio to a port '
      'where another radio was just read', (tester) async {
    tester.view.physicalSize = const Size(1440, 1000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final temp = Directory.systemTemp.createTempSync('newchirp-other-radio-');
    addTearDown(() async {
      await tester.pumpWidget(const SizedBox.shrink());
      await tester.runAsync(() => temp.delete(recursive: true));
    });
    final read = File('${temp.path}/read.img')..writeAsStringSync('read');
    final file = File('${temp.path}/file.img')..writeAsStringSync('file');
    final previousSelector = FileSelectorPlatform.instance;
    FileSelectorPlatform.instance = _FileSelector(file.path);
    addTearDown(() => FileSelectorPlatform.instance = previousSelector);
    final bridge = _Bridge(read.path);

    Future<void> settle() async {
      for (var i = 0; i < 6; i++) {
        await tester.runAsync(
          () => Future<void>.delayed(const Duration(milliseconds: 25)),
        );
        await tester.pump();
      }
      await tester.pumpAndSettle();
    }

    await tester.pumpWidget(
      NewChirpApp(
        radioBridge: bridge,
        radioImageStore: RadioImageStore(
          rootDirectory: Directory('${temp.path}/images'),
        ),
        radioSelectionStore: _Selection(),
        columnLayoutStore: ColumnLayoutStore(path: '${temp.path}/layout.json'),
        tabSessionStore: TabSessionStore(path: '${temp.path}/tabs.json'),
        fileSaveWarningStore: FileSaveWarningStore(
          path: '${temp.path}/save-warning.json',
        ),
        libraryMetricsStore: LibraryMetricsStore(
          path: '${temp.path}/metrics.json',
        ),
        quickWriteStore: QuickWriteStore(
          path: '${temp.path}/quick.json',
          backupDirectory: '${temp.path}/backups',
        ),
        checkForUpdatesOnStartup: false,
      ),
    );
    await settle();

    await tester.tap(find.text('Radio connection').first);
    await settle();
    await tester.tap(find.text('Read channels from radio').first);
    await settle();
    expect(find.text('From radio'), findsOneWidget);

    // Writing back to the radio that was just read asks nothing extra.
    final write = find.byKey(const Key('channel-library-write'));
    await tester.tap(write);
    await settle();
    expect(find.byKey(const ValueKey('write-other-radio')), findsNothing);
    await tester.tap(find.text('Cancel'));
    await settle();

    await tester.tap(find.text('Open channel file').first);
    await settle();
    await tester.tap(find.text('Discard and continue'));
    await settle();
    expect(find.text('From file'), findsOneWidget);

    await tester.tap(write);
    await settle();
    expect(find.text('Is the Test Mobile connected?'), findsOneWidget);
    expect(find.textContaining('was a Test Handheld'), findsOneWidget);
    await tester.tap(find.text('Cancel'));
    await settle();
    expect(find.text('Write to radio'), findsNothing);
    expect(bridge.uploads, isEmpty);

    // Someone who did swap radios can go on, and is not asked again.
    await tester.tap(write);
    await settle();
    await tester.tap(find.byKey(const ValueKey('write-other-radio')));
    await settle();
    await tester.tap(find.text('Write to radio'));
    await settle();
    expect(bridge.uploads, [_fileModel]);
    await tester.tap(write);
    await settle();
    expect(find.byKey(const ValueKey('write-other-radio')), findsNothing);
  });
}
