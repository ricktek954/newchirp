// Ledger w-20261206-d2f3: change channel values (power, mode, name,
// frequency...) straight from the channel table instead of the editor.
import 'dart:io';

import 'package:file_selector_platform_interface/file_selector_platform_interface.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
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

var _model = 'Test_Analog';

class _RememberedSelection extends RadioSelectionStore {
  @override
  Future<RadioSelection?> load() async => RadioSelection(model: _model);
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
class _ImageBridge extends RadioBridge {
  @override
  Future<List<SerialPortInfo>> serialPortDetails() async => const [];

  @override
  Future<RadioModelCatalog> modelCatalog() async =>
      RadioModelCatalog(models: [_model], groups: []);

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
    mappings: const <RadioMappingModel>[],
    zone: null,
  );
}

class _ImageSelector extends FileSelectorPlatform {
  _ImageSelector(this.path);
  final String path;

  @override
  Future<XFile?> openFile({
    List<XTypeGroup>? acceptedTypeGroups,
    String? initialDirectory,
    String? confirmButtonText,
  }) async => XFile(path);
}

/// Opens the fake radio image so the table shows its three channels.
Future<void> _openRadioImage(WidgetTester tester) async {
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
  await tester.pumpWidget(
    NewChirpApp(
      radioBridge: _ImageBridge(),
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
}

Finder _inRow(int location, String text) => find.descendant(
  of: find.byKey(ValueKey('channel-slot-$location')),
  matching: find.text(text),
);

Future<void> _rightClick(WidgetTester tester, Finder target) async {
  final gesture = await tester.startGesture(
    tester.getCenter(target),
    buttons: kSecondaryMouseButton,
  );
  await tester.pump();
  await gesture.up();
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('row menu quick-sets power on every selected channel', (
    tester,
  ) async {
    await _openRadioImage(tester);

    // One row: the menu lists the radio's own power levels.
    await _rightClick(tester, find.text('CH1'));
    expect(find.text('Set power'), findsOneWidget);
    expect(find.text('Set mode'), findsOneWidget);
    await tester.tap(find.text('Set power'));
    await tester.pumpAndSettle();
    expect(
      find.byKey(const ValueKey('quick-set-power-High')),
      findsOneWidget,
    );
    await tester.tap(find.byKey(const ValueKey('quick-set-power-Low')));
    await tester.pumpAndSettle();
    expect(_inRow(1, 'Low'), findsOneWidget);
    expect(_inRow(2, 'High'), findsOneWidget);

    // Shift-select rows 2-3, then set them both from the menu.
    await tester.tap(find.text('CH2'));
    await tester.pump();
    await tester.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
    await tester.tap(find.text('CH3'));
    await tester.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
    await tester.pump();
    await _rightClick(tester, find.text('CH3'));
    expect(find.text('Set power on 2 channels'), findsOneWidget);
    await tester.tap(find.text('Set power on 2 channels'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('quick-set-power-Low')));
    await tester.pumpAndSettle();
    for (final location in [1, 2, 3]) {
      expect(_inRow(location, 'Low'), findsOneWidget);
    }

    // The whole quick set is one undo step.
    await tester.sendKeyDownEvent(LogicalKeyboardKey.metaLeft);
    await tester.sendKeyEvent(LogicalKeyboardKey.keyZ);
    await tester.sendKeyUpEvent(LogicalKeyboardKey.metaLeft);
    await tester.pumpAndSettle();
    expect(_inRow(1, 'Low'), findsOneWidget);
    expect(_inRow(2, 'High'), findsOneWidget);
    expect(_inRow(3, 'High'), findsOneWidget);
  });

  testWidgets('mode quick set offers only the radio modes', (tester) async {
    await _openRadioImage(tester);
    await _rightClick(tester, find.text('CH2'));
    await tester.tap(find.text('Set mode'));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('quick-set-mode-FM')), findsOneWidget);
    expect(find.byKey(const ValueKey('quick-set-mode-NFM')), findsOneWidget);
    expect(find.byKey(const ValueKey('quick-set-mode-AM')), findsNothing);
    expect(find.byKey(const ValueKey('quick-set-mode-DMR')), findsNothing);
    await tester.tap(find.byKey(const ValueKey('quick-set-mode-NFM')));
    await tester.pumpAndSettle();
    expect(_inRow(2, 'NFM'), findsOneWidget);
    expect(_inRow(1, 'FM'), findsOneWidget);
  });

  testWidgets('F2 renames in the row; Esc cancels; double-click opens editor', (
    tester,
  ) async {
    await _openRadioImage(tester);
    await tester.tap(find.text('CH2'));
    await tester.pump();

    await tester.sendKeyEvent(LogicalKeyboardKey.f2);
    await tester.pumpAndSettle();
    final editor = find.byKey(const ValueKey('inline-edit-2-NAME'));
    expect(editor, findsOneWidget);
    await tester.enterText(
      find.descendant(of: editor, matching: find.byType(TextField)),
      'NOPE',
    );
    await tester.sendKeyEvent(LogicalKeyboardKey.escape);
    await tester.pumpAndSettle();
    expect(editor, findsNothing);
    expect(_inRow(2, 'CH2'), findsOneWidget);

    await tester.sendKeyEvent(LogicalKeyboardKey.f2);
    await tester.pumpAndSettle();
    await tester.enterText(
      find.descendant(of: editor, matching: find.byType(TextField)),
      'RENAMED',
    );
    await tester.testTextInput.receiveAction(TextInputAction.done);
    await tester.pumpAndSettle();
    expect(editor, findsNothing);
    expect(_inRow(2, 'RENAMED'), findsOneWidget);

    // Double-click still opens the full channel editor.
    await tester.tap(find.text('CH1'));
    await tester.pump(const Duration(milliseconds: 50));
    await tester.tap(find.text('CH1'));
    await tester.pumpAndSettle();
    expect(find.text('Channel details'), findsOneWidget);
  });

  testWidgets('channel form leaves out what the scanners do not store', (
    tester,
  ) async {
    _model = unidenUbcd260dnModel;
    addTearDown(() => _model = 'Test_Analog');
    await _openRadioImage(tester);
    await tester.tap(find.text('CH1'));
    await tester.pump(const Duration(milliseconds: 50));
    await tester.tap(find.text('CH1'));
    await tester.pumpAndSettle();

    expect(find.text('Channel details'), findsOneWidget);
    final form = find.byType(Dialog);
    for (final label in ['Duplex', 'Offset (MHz)', 'Comment']) {
      expect(
        find.descendant(of: form, matching: find.textContaining(label)),
        findsNothing,
        reason: label,
      );
    }
    expect(
      find.descendant(of: form, matching: find.textContaining('Name')),
      findsWidgets,
    );
  });

  testWidgets('frequency typed in the row uses the radio band limits', (
    tester,
  ) async {
    await _openRadioImage(tester);
    await _rightClick(tester, find.text('146.600000'));
    await tester.tap(find.text('Edit RX frequency in row'));
    await tester.pumpAndSettle();
    final editor = find.byKey(const ValueKey('inline-edit-1-RX FREQUENCY'));
    final box = find.descendant(of: editor, matching: find.byType(TextField));
    expect(editor, findsOneWidget);

    // Not a number: refused and the box stays open.
    await tester.enterText(box, 'abc');
    await tester.testTextInput.receiveAction(TextInputAction.done);
    await tester.pumpAndSettle();
    expect(editor, findsOneWidget);
    expect(find.textContaining('Enter a number in MHz'), findsOneWidget);

    // Outside the radio's 136-174 MHz band: refused with the editor's message.
    await tester.enterText(box, '446.000000');
    await tester.testTextInput.receiveAction(TextInputAction.done);
    await tester.pumpAndSettle();
    expect(editor, findsOneWidget);
    expect(find.byType(SnackBar), findsOneWidget);

    await tester.enterText(box, '147.000000');
    await tester.testTextInput.receiveAction(TextInputAction.done);
    await tester.pumpAndSettle();
    expect(editor, findsNothing);
    expect(_inRow(1, '147.000000'), findsOneWidget);
  });
}
