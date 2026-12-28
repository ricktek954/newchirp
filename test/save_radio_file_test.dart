// Forum report 2026-12-27: zones were missing from a saved file. CSV cannot
// hold them, so the Save menu also offers a radio file (.img).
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

const _model = 'Test_Analog';

class _RememberedSelection extends RadioSelectionStore {
  @override
  Future<RadioSelection?> load() async => const RadioSelection(model: _model);
}

final _capabilities = RadioCapabilities.fromJson({
  'modes': ['FM', 'NFM'],
  'powers': ['High', 'Low'],
  'duplexes': ['', '+', '-', 'split'],
  'toneModes': ['', 'Tone', 'TSQL'],
  'skips': ['', 'S'],
  'nameLength': 8,
  'hasTuningStep': false,
  'memoryStart': 1,
  'memoryEnd': 99,
  'validBands': [
    {'startMhz': 136.0, 'endMhz': 174.0},
  ],
});

/// Radio image with three 2 m channels and the capabilities above.
const _zones = [
  RadioMappingModel(
    index: 0,
    name: 'Zones',
    editable: true,
    multiple: true,
    mappings: [
      RadioMappingEntry(
        index: '0',
        name: 'Local',
        channelLocations: [1, 2],
        nameEditable: true,
      ),
    ],
  ),
];

class _ImageBridge extends RadioBridge {
  String? savedTo;
  List<RadioChannel> savedChannels = const [];

  @override
  Future<List<Map<String, dynamic>>> saveImage({
    required String model,
    required String imagePath,
    required String outputPath,
    required List<RadioChannel> channels,
    required List<int> cleared,
    List<RadioMappingModel>? mappings,
    int? zone,
  }) async {
    savedTo = outputPath;
    savedChannels = channels;
    return const [];
  }

  @override
  Future<List<SerialPortInfo>> serialPortDetails() async => const [];

  @override
  Future<RadioModelCatalog> modelCatalog() async =>
      const RadioModelCatalog(models: [_model], groups: []);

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
    mappings: _zones,
    zone: null,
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
    channels: [
      for (var location = 1; location <= 3; location++)
        RadioChannel(
          location: location,
          name: 'CH$location',
          frequency: 146.5 + location / 10,
          power: 'High',
          mode: 'FM',
        ),
    ],
    model: _model,
    imagePath: imagePath,
    firmware: null,
    capabilities: _capabilities,
    zones: const <RadioZone>[],
    mappings: _zones,
    zone: null,
  );
}

class _ImageSelector extends FileSelectorPlatform {
  _ImageSelector(this.path);
  final String path;

  @override
  Future<FileSaveLocation?> getSaveLocation({
    List<XTypeGroup>? acceptedTypeGroups,
    SaveDialogOptions options = const SaveDialogOptions(),
  }) async => FileSaveLocation(
    '${File(path).parent.path}/saved.${acceptedTypeGroups!.single.extensions!.single}',
  );

  @override
  Future<XFile?> openFile({
    List<XTypeGroup>? acceptedTypeGroups,
    String? initialDirectory,
    String? confirmButtonText,
  }) async => XFile(path);
}

/// Opens the fake radio image so the table shows its three channels.
Future<_ImageBridge> _openRadioImage(WidgetTester tester) async {
  tester.view.physicalSize = const Size(1600, 1000);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  final temp = Directory.systemTemp.createTempSync('newchirp-inline-edit-');
  addTearDown(() async {
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.runAsync(() => temp.delete(recursive: true));
  });
  final image = File('${temp.path}/source.img')..writeAsStringSync('image');
  final previous = FileSelectorPlatform.instance;
  FileSelectorPlatform.instance = _ImageSelector(image.path);
  addTearDown(() => FileSelectorPlatform.instance = previous);
  final bridge = _ImageBridge();
  await tester.pumpWidget(
    NewChirpApp(
      radioBridge: bridge,
      radioImageStore: RadioImageStore(
        rootDirectory: Directory('${temp.path}/images'),
      ),
      radioSelectionStore: _RememberedSelection(),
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
  await tester.runAsync(
    () => Future<void>.delayed(const Duration(milliseconds: 100)),
  );
  await tester.pumpAndSettle();
  await tester.runAsync(() async {
    await tester.tap(find.text('Open channel file').first);
    await Future<void>.delayed(const Duration(milliseconds: 100));
  });
  await tester.pumpAndSettle();
  expect(find.text('CH2'), findsOneWidget);
  return bridge;
}

Future<void> _save(WidgetTester tester, Finder item) async {
  await tester.tap(find.widgetWithText(FilledButton, 'Save'));
  await tester.pumpAndSettle();
  await tester.tap(item);
  await tester.pumpAndSettle();
  await tester.tap(find.widgetWithText(FilledButton, 'OK'));
  await tester.pumpAndSettle();
  // The file write takes several real I/O steps.
  for (var i = 0; i < 10; i++) {
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 20)),
    );
    await tester.pump();
  }
  await tester.pump(const Duration(seconds: 1));
}

void main() {
  testWidgets('Save menu saves a radio file', (tester) async {
    final bridge = await _openRadioImage(tester);
    await _save(tester, find.byKey(const ValueKey('save-radio-file')));
    expect(bridge.savedTo, endsWith('/saved.img'));
    expect(bridge.savedChannels, hasLength(3));
    expect(find.textContaining('CSV files hold channels only'), findsNothing);
  });

  testWidgets('a CSV save says zones are not in the file', (tester) async {
    final bridge = await _openRadioImage(tester);
    await _save(tester, find.widgetWithText(MenuItemButton, 'Save'));
    expect(bridge.savedTo, isNull);
    expect(find.textContaining('CSV files hold channels only'), findsOneWidget);
    expect(find.text('Save radio file'), findsOneWidget);
  });
}
