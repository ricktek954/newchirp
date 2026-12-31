import 'dart:async';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/l10n/app_localizations.dart';
import 'package:newchirp/main.dart';
import 'package:newchirp/services/tab_session_store.dart';
import 'package:newchirp/services/app_language.dart';
import 'package:newchirp/models/radio_channel.dart';
import 'package:newchirp/models/repeater_search.dart';
import 'package:newchirp/services/column_layout_store.dart';
import 'package:newchirp/services/file_save_warning_store.dart';
import 'package:newchirp/services/library_metrics_store.dart';
import 'package:newchirp/services/mygmrs_client.dart';
import 'package:newchirp/services/quick_write_store.dart';
import 'package:newchirp/services/radio_bridge.dart';
import 'package:newchirp/services/repeater_search_preferences_store.dart';
import 'package:newchirp/services/update_checker.dart';

import 'chirp_test_source.dart';

import 'package:newchirp/services/update_installer.dart';

var _layoutTest = 0;
NewChirpApp testApp({
  UpdateChecker? updateChecker,
  UpdateInstaller? updateInstaller,
  Future<void> Function()? exitForUpdate,
  bool checkForUpdatesOnStartup = false,
  QuickWriteStore? quickWriteStore,
  TabSessionStore? tabSessionStore,
}) {
  final id = _layoutTest++;
  return NewChirpApp(
    tabSessionStore:
        tabSessionStore ??
        TabSessionStore(
          path:
              '${Directory.systemTemp.path}/newchirp-widget-tabs-$pid-$id.json',
        ),
    columnLayoutStore: ColumnLayoutStore(
      path: '${Directory.systemTemp.path}/newchirp-widget-layout-$pid-$id.json',
    ),
    fileSaveWarningStore: FileSaveWarningStore(
      path:
          '${Directory.systemTemp.path}/newchirp-widget-save-warning-$pid-$id.json',
    ),
    libraryMetricsStore: LibraryMetricsStore(
      path:
          '${Directory.systemTemp.path}/newchirp-widget-metrics-$pid-$id.json',
    ),
    quickWriteStore:
        quickWriteStore ??
        QuickWriteStore(
          path:
              '${Directory.systemTemp.path}/newchirp-widget-quick-$pid-$id.json',
          backupDirectory:
              '${Directory.systemTemp.path}/newchirp-widget-backups-$pid-$id',
        ),
    updateChecker: updateChecker,
    updateInstaller: updateInstaller,
    exitForUpdate: exitForUpdate,
    checkForUpdatesOnStartup: checkForUpdatesOnStartup,
  );
}

class _FakeUpdateChecker extends UpdateChecker {
  _FakeUpdateChecker(this.result);

  final UpdateCheckResult result;

  @override
  Future<UpdateCheckResult> check(String currentVersion) async => result;
}

class _FailingUpdateChecker extends UpdateChecker {
  @override
  Future<UpdateCheckResult> check(String currentVersion) async {
    throw UpdateCheckException('Update service unavailable.');
  }
}

class _FakeUpdateInstaller extends UpdateInstaller {
  int downloadCount = 0;
  int installCount = 0;
  UpdateCheckResult? downloaded;
  DownloadedUpdate? installed;

  @override
  Future<DownloadedUpdate> download(
    UpdateCheckResult update, {
    UpdateProgressCallback? onProgress,
    UpdateDownloadCanceller? canceller,
  }) async {
    downloadCount++;
    downloaded = update;
    onProgress?.call(
      const UpdateDownloadProgress(receivedBytes: 50, totalBytes: 100),
    );
    return DownloadedUpdate(
      path: '/tmp/NewChirp-linux-x64-${update.latestVersion}.deb',
      platform: 'linux',
      version: update.latestVersion,
    );
  }

  @override
  Future<void> install(DownloadedUpdate update) async {
    installCount++;
    installed = update;
  }
}

/// Starts a download that never delivers more data until it is cancelled.
class _StalledUpdateInstaller extends UpdateInstaller {
  bool cancelled = false;
  int installCount = 0;

  @override
  Future<DownloadedUpdate> download(
    UpdateCheckResult update, {
    UpdateProgressCallback? onProgress,
    UpdateDownloadCanceller? canceller,
  }) async {
    onProgress?.call(
      const UpdateDownloadProgress(receivedBytes: 50, totalBytes: 100),
    );
    await canceller!.whenCancelled;
    cancelled = true;
    throw const UpdateCancelledException();
  }

  @override
  Future<void> install(DownloadedUpdate update) async => installCount++;
}

class _FakeRepeaterBridge extends RadioBridge {
  _FakeRepeaterBridge({
    this.emptyResults = false,
    this.error,
    this.manyResults = 0,
    this.firstName = 'Buffalo',
    this.secondMode = 'FM',
  });

  final bool emptyResults;
  final int manyResults;
  final String? error;
  final String firstName;
  final String secondMode;
  String? lastCountry;
  String? lastState;
  String? lastService;
  String? lastFilter;
  double? lastLatitude;
  double? lastLongitude;
  double? lastDistance;
  bool? lastFmOnly;
  bool? lastOpenOnly;

  @override
  Future<RepeaterSearchResults> searchRepeaters({
    required String country,
    required String state,
    required String service,
    String filter = '',
    double? latitude,
    double? longitude,
    double? distance,
    bool fmOnly = false,
    bool openOnly = false,
    void Function(RadioProgress)? onProgress,
  }) async {
    if (error != null) throw Exception(error);
    lastCountry = country;
    lastState = state;
    lastService = service;
    lastFilter = filter;
    lastLatitude = latitude;
    lastLongitude = longitude;
    lastDistance = distance;
    lastFmOnly = fmOnly;
    lastOpenOnly = openOnly;
    if (manyResults > 0) {
      return RepeaterSearchResults(
        source: 'RepeaterBook',
        sourceUrl: 'https://repeaterbook.com',
        totalMatches: manyResults,
        results: [
          for (var i = 0; i < manyResults; i++)
            RepeaterSearchResult(
              channel: RadioChannel(
                location: i + 1,
                name: 'Repeater $i',
                frequency: 146.01 + i * 0.015,
              ),
              callsign: 'K${i.toString().padLeft(3, '0')}',
              city: 'Town $i',
              county: 'Erie',
              state: state,
              use: 'OPEN',
              service: 'Amateur',
              latitude: 42.0 + i / 100,
              longitude: -78.0,
            ),
        ],
      );
    }
    if (emptyResults) {
      return const RepeaterSearchResults(
        source: 'RepeaterBook',
        sourceUrl: 'https://repeaterbook.com',
        totalMatches: 0,
        results: [],
      );
    }
    final channel = RadioChannel(
      location: 1,
      name: firstName,
      frequency: 146.865,
      duplex: '-',
      offset: 0.6,
      tone: 'Tone',
      txTone: 151.4,
    );
    final secondChannel = RadioChannel(
      location: 2,
      name: 'Point of Americas',
      frequency: 444,
      duplex: '+',
      offset: 5,
      tone: 'TSQL',
      txTone: 88.5,
      rxTone: 110.9,
      mode: secondMode,
    );
    return RepeaterSearchResults(
      source: 'RepeaterBook',
      sourceUrl: 'https://repeaterbook.com',
      totalMatches: 2,
      results: [
        RepeaterSearchResult(
          channel: channel,
          callsign: 'WB2ECR',
          city: 'Buffalo',
          county: 'Erie',
          state: state,
          use: 'OPEN',
          service: 'Amateur',
          latitude: 42.8864,
          longitude: -78.8784,
        ),
        RepeaterSearchResult(
          channel: secondChannel,
          callsign: 'W4BUG',
          city: 'Fort Lauderdale',
          county: 'Broward',
          state: state,
          use: 'OPEN',
          service: 'Amateur',
          latitude: 26.1224,
          longitude: -80.1373,
        ),
      ],
    );
  }
}

class _FakeRepeaterSearchPreferencesStore
    extends RepeaterSearchPreferencesStore {
  _FakeRepeaterSearchPreferencesStore([
    this.preferences = const RepeaterSearchPreferences(),
  ]);

  RepeaterSearchPreferences preferences;

  @override
  Future<RepeaterSearchPreferences> load() async => preferences;

  @override
  Future<void> save(RepeaterSearchPreferences next) async {
    preferences = next;
  }
}

class _FakeMyGmrsService implements MyGmrsService {
  bool _signedIn = false;
  int signInCalls = 0;
  int cancelCalls = 0;
  Completer<void>? _pendingSignIn;

  @override
  bool get signedIn => _signedIn;

  @override
  Future<void> signIn() {
    signInCalls++;
    _pendingSignIn = Completer<void>();
    return _pendingSignIn!.future;
  }

  @override
  void cancelSignIn() {
    cancelCalls++;
    final pending = _pendingSignIn;
    if (pending != null && !pending.isCompleted) {
      pending.completeError(
        const MyGmrsException('myGMRS sign-in was cancelled.'),
      );
    }
  }

  @override
  Future<void> signOut() async {
    _signedIn = false;
  }

  @override
  Future<RepeaterSearchResults> searchRepeaters({
    required String state,
    String query = '',
    double? latitude,
    double? longitude,
    double? distanceKm,
    bool openOnly = false,
    int limit = 100,
  }) async {
    return const RepeaterSearchResults(
      source: 'myGMRS',
      sourceUrl: 'https://mygmrs.com',
      totalMatches: 0,
      results: [],
    );
  }
}

Future<void> openGmrsStarter(WidgetTester tester) async {
  await tester.tap(find.text('New'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('GMRS starter template'));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets(
    'repeater import explains and blocks incompatible modes across list, map and select all',
    (tester) async {
      tester.view.physicalSize = const Size(1200, 1000);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      List<RadioChannel>? selected;
      final bridge = _FakeRepeaterBridge(
        firstName: 'Barrio El Remanso',
        secondMode: 'DMR',
      );
      final capabilities = RadioCapabilities.fromJson({
        'modes': ['FM', 'NFM', 'AM'],
        'nameLength': 30,
        'hasTuningStep': false,
      });
      await tester.pumpWidget(
        MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          home: Builder(
            builder: (context) => Scaffold(
              body: TextButton(
                onPressed: () async {
                  selected = await showDialog<List<RadioChannel>>(
                    context: context,
                    builder: (context) => RepeaterBookDialog(
                      bridge: bridge,
                      preferencesStore: _FakeRepeaterSearchPreferencesStore(),
                      radioModel: 'Bajeton_BJ-9000_nicFW950',
                      capabilities: capabilities,
                    ),
                  );
                },
                child: const Text('Open'),
              ),
            ),
          ),
        ),
      );
      await tester.tap(find.text('Open'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Search'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Mode DMR is not supported'), findsOneWidget);
      expect(
        find.byKey(const Key('repeater-incompatible-summary')),
        findsOneWidget,
      );
      final digital = tester.widget<CheckboxListTile>(
        find.byKey(const ValueKey('repeater-result-W4BUG-444.0')),
      );
      expect(digital.onChanged, isNull);
      final analog = tester.widget<CheckboxListTile>(
        find.byKey(const ValueKey('repeater-result-WB2ECR-146.865')),
      );
      expect(
        analog.onChanged,
        isNotNull,
      ); // 17-character name fits this radio's 30-character limit.
      await tester.ensureVisible(find.text('Map'));
      await tester.tap(find.text('Map'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 100));
      await tester.ensureVisible(
        find.byKey(const ValueKey('repeater-map-result-W4BUG')),
      );
      await tester.tap(find.byKey(const ValueKey('repeater-map-result-W4BUG')));
      await tester.pump();
      expect(
        find.textContaining('Cannot add Point of Americas: Mode DMR'),
        findsOneWidget,
      );
      await tester.tap(find.text('Select all'));
      await tester.pump();
      expect(find.text('Add 1 selected'), findsOneWidget);
      await tester.tap(find.text('Add 1 selected'));
      await tester.pumpAndSettle();
      expect(selected, hasLength(1));
      expect(selected!.single.name, 'Barrio El Remanso');
      expect(selected!.single.mode, 'FM');
    },
  );
  testWidgets('repeater import shortens names longer than the radio allows', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1200, 1000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    List<RadioChannel>? selected;
    final bridge = _FakeRepeaterBridge(
      firstName: 'Barrio El Remanso',
      secondMode: 'DMR',
    );
    final capabilities = RadioCapabilities.fromJson({
      'modes': ['FM', 'NFM', 'AM'],
      'nameLength': 8,
      'hasTuningStep': false,
    });
    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) => Scaffold(
            body: TextButton(
              onPressed: () async {
                selected = await showDialog<List<RadioChannel>>(
                  context: context,
                  builder: (context) => RepeaterBookDialog(
                    bridge: bridge,
                    preferencesStore: _FakeRepeaterSearchPreferencesStore(),
                    radioModel: 'TIDRADIO_TD-H8-GMRS_G4',
                    capabilities: capabilities,
                  ),
                );
              },
              child: const Text('Open'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Open'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Search'));
    await tester.pumpAndSettle();
    final analog = tester.widget<CheckboxListTile>(
      find.byKey(const ValueKey('repeater-result-WB2ECR-146.865')),
    );
    expect(analog.onChanged, isNotNull);
    expect(find.text('Name will be shortened to Barrio E'), findsOneWidget);
    await tester.tap(find.text('Select all'));
    await tester.pump();
    await tester.tap(find.text('Add 1 selected'));
    await tester.pumpAndSettle();
    expect(selected, hasLength(1));
    expect(selected!.single.name, 'Barrio E');
  });
  test('persisted model does not enable transfer before catalog loads', () {
    expect(radioModelSelectionReady(const [], 'Icom_IC-E90'), isFalse);
    expect(
      radioModelSelectionReady(const ['Icom_IC-E90'], 'Icom_IC-E90'),
      isTrue,
    );
    expect(
      radioModelSelectionReady(const ['Icom_IC-E90'], 'Baofeng_UV-5R'),
      isFalse,
    );
  });

  test(
    'restored model loads the catalog without overriding user selection',
    () {
      expect(
        shouldLoadRadioCatalogForRestoredSelection(const [], 'Icom_IC-E90'),
        isTrue,
      );
      expect(
        shouldLoadRadioCatalogForRestoredSelection(const [
          'Icom_IC-E90',
        ], 'Icom_IC-E90'),
        isFalse,
      );
      expect(
        shouldLoadRadioCatalogForRestoredSelection(const [], null),
        isFalse,
      );
    },
  );

  test('radio prompts use the actual NewChirp ready button', () {
    expect(
      adaptRadioPromptButton(
        '6. Click OK to download image from device.',
        'Radio is ready',
      ),
      '6. Click "Radio is ready" to download image from device.',
    );
    expect(
      adaptRadioPromptButton(
        'Select the settings, then press the OK button.',
        'Radio is ready to receive',
      ),
      'Select the settings, then press "Radio is ready to receive".',
    );
    expect(
      adaptRadioPromptButton(
        '6. <b>After clicking OK</b>, hold the [PTT] switch for one second.',
        'Radio is ready',
      ),
      '6. After clicking "Radio is ready", wait until the transfer window '
      'says "Listening for the radio", then hold the [PTT] switch for one '
      'second to send the image.',
    );
  });

  test('FT-817 Clone mode steps name the MODE keys and wait for [A]', () {
    const steps =
        '3. Press and hold in the [MODE &lt;] and [MODE &gt;] keys while\n'
        '     turning the radio on ("CLONE MODE" will appear on the\n'
        '     display).\n';
    final read = adaptRadioPromptButton(
      '$steps'
          '4. <b>After clicking OK</b>, press the [A] key to send image.\n',
      'Radio is ready',
    );
    expect(read, contains('hold in the [MODE <] and [MODE >] keys'));
    expect(
      read,
      contains(
        '4. After clicking "Radio is ready", wait until the transfer window '
        'says "Radio is ready - press...", then press the [A] key',
      ),
    );
    expect(
      adaptRadioPromptButton('Hold [F&amp;W] &amp;lt;', 'Radio is ready'),
      'Hold [F&W] &lt;',
    );
  });

  test('send-key read prompts wait for the bridge ready cue', () {
    // 2026-11-21 FT-1D and 2026-11-22 FTM-300DR reports: the radio's key
    // was pressed before the port was open, so its data was lost or arrived
    // out of step.
    const cue =
        'wait until the transfer window says "Radio is ready - press...", ';
    expect(
      adaptRadioPromptButton(
        '4. <b>After clicking OK</b>, press the [BAND] key to send image.',
        'Radio is ready',
      ),
      '4. After clicking "Radio is ready", ${cue}then press the [BAND] key '
      'to send image.',
    );
    expect(
      adaptRadioPromptButton(
        '3. <b>After clicking OK</b>, on the radio select OK and press the '
            'DIAL knob.\n',
        'Radio is ready',
      ),
      contains(
        '"Radio is ready", ${cue}then on the radio select OK and '
        'press the DIAL knob.',
      ),
    );
    expect(
      adaptRadioPromptButton(
        '5. <b>After clicking OK</b>, press "SET MHz" to send image.',
        'Radio is ready',
      ),
      contains('${cue}then press "SET MHz"'),
    );
    expect(
      adaptRadioPromptButton(
        '5. <b>After clicking OK here in Chirp</b>, press the [Send] screen '
            'button.',
        'Radio is ready',
      ),
      contains(cue),
    );
    // A later numbered step that mentions a key is not the send step.
    expect(
      adaptRadioPromptButton(
        '5. <b>After clicking OK</b>, wait.\n6. Press the [SET] key.',
        'Radio is ready',
      ),
      isNot(contains(cue)),
    );
    // Writes start from NewChirp, so their prompts are left alone.
    expect(
      adaptRadioPromptButton(
        '4. <b>After clicking OK</b>, press the [BAND] key.',
        'Radio is ready to receive',
      ),
      '4. After clicking "Radio is ready to receive", press the [BAND] key.',
    );
  });

  test('Spanish and French translate every interface message', () {
    final english = lookupAppLocalizations(const Locale('en'));
    for (final code in ['es', 'fr']) {
      final other = lookupAppLocalizations(Locale(code));
      expect(other.localeName, code);
      // Spot-check that safety prompts are really translated, not copies.
      for (final pair in [
        [english.writeToRadio, other.writeToRadio],
        [english.writeChannelsTitle, other.writeChannelsTitle],
        [english.readReplaceTitle, other.readReplaceTitle],
        [english.applyReplaceZoneNote, other.applyReplaceZoneNote],
        [english.writingProgress, other.writingProgress],
        [english.colName, other.colName],
        [english.editorSave, other.editorSave],
        [english.helpDuplex, other.helpDuplex],
      ]) {
        expect(pair[1], isNot(pair[0]), reason: '$code: ${pair[0]}');
      }
      expect(other.writeConfirmBody(3, 'UV-5R', 'COM3'), contains('UV-5R'));
      expect(other.writeConfirmBody(3, 'UV-5R', 'COM3'), contains('COM3'));
    }
  });

  testWidgets('sidebar follows the chosen interface language', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(() => appLocale.value = null);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    expect(find.text('Channel library'), findsWidgets);
    await openGmrsStarter(tester);
    expect(find.text('NAME'), findsOneWidget);

    appLocale.value = const Locale('es');
    await tester.pumpAndSettle();
    expect(find.text('Biblioteca de canales'), findsOneWidget);
    expect(find.text('Idioma: Español'), findsOneWidget);
    // Headers translate; channel data and saved column ids do not.
    expect(find.text('NOMBRE'), findsOneWidget);
    expect(find.text('NAME'), findsNothing);
    // Top bar and library toolbar.
    expect(find.text('Abrir…'), findsOneWidget);
    expect(find.text('Añadir canal'), findsOneWidget);
    expect(find.text('Canales'), findsOneWidget);

    appLocale.value = const Locale('fr');
    await tester.pumpAndSettle();
    expect(find.text('Bibliothèque de canaux'), findsOneWidget);
  });

  testWidgets('Spanish and French layouts fit where English does', (
    tester,
  ) async {
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(() => appLocale.value = null);
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(1440, 800);
    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);
    // Only widths where English is clean in the test renderer, whose square
    // glyphs are much wider than real fonts; narrower windows overflow there
    // in English too and need checking in the real app.
    for (final code in ['es', 'fr']) {
      for (final width in [1280.0, 1440.0]) {
        tester.view.physicalSize = Size(width, 800);
        appLocale.value = Locale(code);
        await tester.pumpAndSettle();
        // A RenderFlex overflow is reported as a test exception.
        expect(tester.takeException(), isNull, reason: '$code at $width');
      }
    }
  });

  testWidgets('channel summary cards collapse to show more channels', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);
    expect(find.text('Scan enabled'), findsOneWidget);

    await tester.tap(find.byKey(const Key('library-metrics-collapse')));
    await tester.pumpAndSettle();
    expect(find.text('Scan enabled'), findsNothing);
    expect(find.byKey(const Key('library-metrics-collapsed')), findsOneWidget);

    await tester.tap(find.byKey(const Key('library-metrics-expand')));
    await tester.pumpAndSettle();
    expect(find.text('Scan enabled'), findsOneWidget);
  });

  testWidgets('radio extras only toggle through the switch', (tester) async {
    var value = false;
    final field = ChannelExtraField(
      name: 'bcl',
      label: 'BCL',
      kind: 'boolean',
      value: value,
      documentation: 'Busy Channel Lockout.',
    );

    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Scaffold(
          body: StatefulBuilder(
            builder: (context, setState) => ExtraFieldEditor(
              field: field,
              onChanged: (next) => setState(() {
                value = next as bool;
                field.value = value;
              }),
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.text('BCL'));
    await tester.pump();
    expect(value, isFalse);

    await tester.tap(find.byType(Switch));
    await tester.pump();
    expect(value, isTrue);
  });

  testWidgets('Repeater results scroll with their own scroll bar', (
    tester,
  ) async {
    // 2026-11-26 report: on Windows the visible bar belonged to the dialog
    // page, so dragging it did not move the results; only Tab reached more.
    tester.view.physicalSize = const Size(1200, 720);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) => Scaffold(
            body: TextButton(
              onPressed: () => showDialog<List<RadioChannel>>(
                context: context,
                builder: (context) => RepeaterBookDialog(
                  bridge: _FakeRepeaterBridge(manyResults: 60),
                  preferencesStore: _FakeRepeaterSearchPreferencesStore(),
                ),
              ),
              child: const Text('Open repeater search'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Open repeater search'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Search'));
    await tester.pumpAndSettle();

    final list = find.byWidgetPredicate(
      (widget) => widget is ListView && widget.controller != null,
    );
    expect(list, findsOneWidget);
    final controller = tester.widget<ListView>(list).controller!;
    final bars = find.ancestor(of: list, matching: find.byType(Scrollbar));
    expect(
      tester
          .widgetList<Scrollbar>(bars)
          .where((bar) => bar.controller == controller),
      hasLength(1),
      reason: 'the results list has its own scroll bar',
    );
    expect(controller.offset, 0);
    expect(controller.position.maxScrollExtent, greaterThan(0));
    await tester.ensureVisible(list);
    await tester.pumpAndSettle();
    final box = tester.getRect(list);
    await tester.dragFrom(
      Offset(box.right - 4, box.top + 8),
      const Offset(0, 120),
      kind: PointerDeviceKind.mouse,
    );
    await tester.pumpAndSettle();
    expect(
      controller.offset,
      greaterThan(0),
      reason: 'dragging the bar scrolls',
    );
  }, variant: TargetPlatformVariant.only(TargetPlatform.windows));

  testWidgets('RepeaterBook search previews and returns selected channels', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1200, 720);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    List<RadioChannel>? selected;
    final bridge = _FakeRepeaterBridge();
    final preferencesStore = _FakeRepeaterSearchPreferencesStore();

    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) => Scaffold(
            body: TextButton(
              onPressed: () async {
                selected = await showDialog<List<RadioChannel>>(
                  context: context,
                  builder: (context) => RepeaterBookDialog(
                    bridge: bridge,
                    preferencesStore: preferencesStore,
                  ),
                );
              },
              child: const Text('Open repeater search'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Open repeater search'));
    await tester.pumpAndSettle();
    expect(
      find.byKey(const ValueKey('repeaterbook-api-pending-notice')),
      findsNothing,
    );
    expect(find.textContaining('We have applied for access'), findsNothing);
    final searchFilter = find.byKey(const ValueKey('repeater-search-filter'));
    await tester.enterText(searchFilter, 'Buffalo');
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.byKey(const ValueKey('repeater-search-clear')), findsOneWidget);
    expect(preferencesStore.preferences.query, 'Buffalo');
    await tester.ensureVisible(
      find.byKey(const ValueKey('repeater-search-clear')),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('repeater-search-clear')));
    await tester.pump();
    expect(tester.widget<TextField>(searchFilter).controller?.text, isEmpty);

    await tester.tap(find.text('Search'));
    await tester.pumpAndSettle();

    expect(bridge.lastCountry, 'United States');
    expect(bridge.lastService, 'all');
    expect(bridge.lastOpenOnly, isFalse);
    expect(bridge.lastFmOnly, isFalse);
    expect(preferencesStore.preferences.openOnly, isFalse);
    expect(preferencesStore.preferences.fmOnly, isFalse);
    expect(find.text('WB2ECR — Buffalo'), findsOneWidget);
    expect(find.text('W4BUG — Point of Americas'), findsOneWidget);
    expect(find.text('Data courtesy of RepeaterBook.com.'), findsOneWidget);
    await tester.ensureVisible(
      find.byKey(const ValueKey('repeater-sort-source')),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('repeater-sort-source')));
    await tester.pumpAndSettle();
    expect(find.text('Frequency'), findsOneWidget);
    expect(find.text('Callsign / name'), findsOneWidget);
    await tester.tap(find.text('Callsign / name'));
    await tester.pumpAndSettle();
    expect(
      tester.getTopLeft(find.text('W4BUG — Point of Americas')).dy,
      lessThan(tester.getTopLeft(find.text('WB2ECR — Buffalo')).dy),
    );
    await tester.ensureVisible(find.text('Map'));
    await tester.tap(find.text('Map'));
    await tester.pump();
    final allMarkers = tester.widget<MarkerLayer>(find.byType(MarkerLayer));
    expect(allMarkers.markers, hasLength(2));
    expect(
      allMarkers.markers
          .map((marker) => '${marker.point.latitude},${marker.point.longitude}')
          .toSet(),
      hasLength(2),
    );
    await tester.tap(find.text('List'));
    await tester.pump();

    await tester.tap(find.text('All counties'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byKey(const ValueKey('county-filter-field')),
      'Erie',
    );
    await tester.pump();
    await tester.tap(find.text('Erie').last);
    await tester.pump();
    await tester.tap(find.text('Apply'));
    await tester.pumpAndSettle();
    expect(find.text('WB2ECR — Buffalo'), findsOneWidget);
    expect(find.text('W4BUG — Point of Americas'), findsNothing);
    expect(find.text('1 county'), findsOneWidget);

    await tester.tap(find.text('1 county'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Clear all'));
    await tester.pump();
    await tester.enterText(
      find.byKey(const ValueKey('county-filter-field')),
      'Broward',
    );
    await tester.pump();
    await tester.tap(find.text('Broward').last);
    await tester.pump();
    await tester.tap(find.text('Apply'));
    await tester.pumpAndSettle();
    expect(find.text('WB2ECR — Buffalo'), findsNothing);
    expect(find.text('W4BUG — Point of Americas'), findsOneWidget);

    final resultFilter = find.byWidgetPredicate(
      (widget) =>
          widget is TextField &&
          widget.decoration?.labelText == 'Filter loaded results',
    );
    await tester.enterText(resultFilter, 'Broward');
    await tester.pumpAndSettle();
    expect(find.text('WB2ECR — Buffalo'), findsNothing);
    expect(find.text('W4BUG — Point of Americas'), findsOneWidget);
    await tester.tap(find.text('Map'));
    await tester.pump();
    final markerLayer = tester.widget<MarkerLayer>(find.byType(MarkerLayer));
    expect(markerLayer.markers, hasLength(1));
    await tester.tap(find.text('List'));
    await tester.pump();

    final initialDialogSize = tester.getSize(
      find.byKey(const Key('repeater-book-dialog')),
    );
    tester.view.physicalSize = const Size(1300, 820);
    await tester.pumpAndSettle();
    final resizedDialogSize = tester.getSize(
      find.byKey(const Key('repeater-book-dialog')),
    );
    final initialResultsSize = tester.getSize(
      find.byKey(const Key('repeater-results-area')),
    );
    expect(resizedDialogSize.width, greaterThan(initialDialogSize.width));
    expect(resizedDialogSize.height, greaterThan(initialDialogSize.height));
    await tester.drag(
      find.byKey(const Key('repeater-book-width-handle')),
      const Offset(100, 0),
    );
    await tester.pumpAndSettle();
    final widthResizedSize = tester.getSize(
      find.byKey(const Key('repeater-book-dialog')),
    );
    expect(widthResizedSize.width, greaterThan(resizedDialogSize.width));
    expect(widthResizedSize.width, greaterThan(1200));
    expect(widthResizedSize.height, resizedDialogSize.height);
    await tester.drag(
      find.byKey(const Key('repeater-book-height-handle')),
      const Offset(0, 50),
    );
    await tester.pumpAndSettle();
    final heightResizedSize = tester.getSize(
      find.byKey(const Key('repeater-book-dialog')),
    );
    final heightResizedResultsSize = tester.getSize(
      find.byKey(const Key('repeater-results-area')),
    );
    expect(heightResizedSize.width, widthResizedSize.width);
    expect(heightResizedSize.height, greaterThan(widthResizedSize.height));
    expect(
      heightResizedResultsSize.height,
      greaterThan(initialResultsSize.height),
    );

    await tester.ensureVisible(find.text('W4BUG — Point of Americas'));
    await tester.tap(find.text('W4BUG — Point of Americas'));
    await tester.pump();
    expect(find.text('Add 1 selected'), findsOneWidget);
    await tester.tap(find.text('Add 1 selected'));
    await tester.pumpAndSettle();

    expect(selected, hasLength(1));
    expect(selected!.single.frequency, 444);
    expect(selected!.single.location, 1);
  });

  testWidgets('RepeaterBook accepts and remembers a ZIP-code search', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1200, 720);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final bridge = _FakeRepeaterBridge();
    final preferencesStore = _FakeRepeaterSearchPreferencesStore();

    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) => Scaffold(
            body: TextButton(
              onPressed: () async {
                await showDialog<List<RadioChannel>>(
                  context: context,
                  builder: (context) => RepeaterBookDialog(
                    bridge: bridge,
                    preferencesStore: preferencesStore,
                  ),
                );
              },
              child: const Text('Open ZIP repeater search'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Open ZIP repeater search'));
    await tester.pumpAndSettle();
    expect(
      find.text('A 5-digit ZIP searches repeaters within 50 km by default.'),
      findsOneWidget,
    );

    await tester.enterText(
      find.byKey(const ValueKey('repeater-search-filter')),
      '33004',
    );
    await tester.pump(const Duration(milliseconds: 300));
    await tester.tap(find.text('Search'));
    await tester.pumpAndSettle();

    expect(bridge.lastFilter, '33004');
    expect(bridge.lastLatitude, isNull);
    expect(bridge.lastDistance, isNull);
    expect(preferencesStore.preferences.query, '33004');
  });

  testWidgets('RepeaterBook empty results explain country and filters', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1200, 720);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final preferencesStore = _FakeRepeaterSearchPreferencesStore();

    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) => Scaffold(
            body: TextButton(
              onPressed: () async {
                await showDialog<List<RadioChannel>>(
                  context: context,
                  builder: (context) => RepeaterBookDialog(
                    bridge: _FakeRepeaterBridge(emptyResults: true),
                    preferencesStore: preferencesStore,
                  ),
                );
              },
              child: const Text('Open empty repeater search'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Open empty repeater search'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Search'));
    await tester.pumpAndSettle();

    expect(
      find.textContaining(
        'No matching repeaters were found in New York, United States.',
      ),
      findsOneWidget,
    );
    expect(
      find.textContaining('Check the selected region or increase the radius.'),
      findsOneWidget,
    );
  });

  testWidgets('RepeaterBook service failure is shown to the user', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1200, 720);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) => Scaffold(
            body: TextButton(
              onPressed: () async {
                await showDialog<List<RadioChannel>>(
                  context: context,
                  builder: (context) => RepeaterBookDialog(
                    bridge: _FakeRepeaterBridge(
                      error:
                          'Could not download RepeaterBook data: '
                          'HTTP Error 403: Forbidden',
                    ),
                    preferencesStore: _FakeRepeaterSearchPreferencesStore(),
                  ),
                );
              },
              child: const Text('Open denied repeater search'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Open denied repeater search'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Search'));
    await tester.pumpAndSettle();

    expect(find.textContaining('HTTP Error 403: Forbidden'), findsWidgets);
  });

  testWidgets('RepeaterBook restores saved optional filters', (tester) async {
    tester.view.physicalSize = const Size(1200, 720);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final bridge = _FakeRepeaterBridge();
    final preferencesStore = _FakeRepeaterSearchPreferencesStore(
      const RepeaterSearchPreferences(openOnly: true, fmOnly: false),
    );

    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) => Scaffold(
            body: TextButton(
              onPressed: () async {
                await showDialog<List<RadioChannel>>(
                  context: context,
                  builder: (context) => RepeaterBookDialog(
                    bridge: bridge,
                    preferencesStore: preferencesStore,
                  ),
                );
              },
              child: const Text('Open remembered repeater search'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Open remembered repeater search'));
    await tester.pumpAndSettle();
    final openOnlyTile = tester.widget<CheckboxListTile>(
      find.widgetWithText(CheckboxListTile, 'Open repeaters only'),
    );
    final fmOnlyTile = tester.widget<CheckboxListTile>(
      find.widgetWithText(CheckboxListTile, 'FM-capable only'),
    );
    expect(openOnlyTile.value, isTrue);
    expect(fmOnlyTile.value, isFalse);
    await tester.tap(find.text('Search'));
    await tester.pumpAndSettle();

    expect(bridge.lastOpenOnly, isTrue);
    expect(bridge.lastFmOnly, isFalse);
  });

  testWidgets('repeater search restores all saved criteria', (tester) async {
    tester.view.physicalSize = const Size(1200, 720);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final bridge = _FakeRepeaterBridge();
    final preferencesStore = _FakeRepeaterSearchPreferencesStore(
      const RepeaterSearchPreferences(
        country: 'Canada',
        region: 'Ontario',
        service: 'amateur',
        sortOrder: 'city',
        query: 'Toronto',
        latitude: '43.6532',
        longitude: '-79.3832',
        radiusKm: '75',
        openOnly: true,
        fmOnly: true,
        mapView: true,
      ),
    );

    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) => Scaffold(
            body: TextButton(
              onPressed: () async {
                await showDialog<List<RadioChannel>>(
                  context: context,
                  builder: (context) => RepeaterBookDialog(
                    bridge: bridge,
                    preferencesStore: preferencesStore,
                  ),
                );
              },
              child: const Text('Open full repeater search'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Open full repeater search'));
    await tester.pumpAndSettle();

    expect(
      tester
          .widget<TextField>(
            find.byKey(const ValueKey('repeater-search-filter')),
          )
          .controller
          ?.text,
      'Toronto',
    );
    expect(
      tester
          .widget<TextField>(find.byKey(const ValueKey('repeater-latitude')))
          .controller
          ?.text,
      '43.6532',
    );
    expect(
      tester
          .widget<TextField>(find.byKey(const ValueKey('repeater-longitude')))
          .controller
          ?.text,
      '-79.3832',
    );
    expect(
      tester
          .widget<TextField>(find.byKey(const ValueKey('repeater-radius-km')))
          .controller
          ?.text,
      '75',
    );
    expect(
      tester
          .widget<DropdownButtonFormField<String>>(
            find.byKey(const ValueKey('repeater-country-Canada')),
          )
          .initialValue,
      'Canada',
    );
    expect(
      tester
          .widget<Autocomplete<String>>(
            find.byKey(const ValueKey('repeater-region-true-Ontario')),
          )
          .initialValue
          ?.text,
      'Ontario',
    );
    expect(
      tester
          .widget<DropdownButtonFormField<String>>(
            find.byKey(const ValueKey('repeater-service-Canada-amateur')),
          )
          .initialValue,
      'amateur',
    );
    expect(
      tester
          .widget<DropdownButtonFormField<RepeaterSortOrder>>(
            find.byKey(const ValueKey('repeater-sort-city')),
          )
          .initialValue,
      RepeaterSortOrder.city,
    );

    await tester.tap(find.text('Search'));
    await tester.pumpAndSettle();

    expect(bridge.lastCountry, 'Canada');
    expect(bridge.lastState, 'Ontario');
    expect(bridge.lastService, 'amateur');
    expect(bridge.lastFilter, 'Toronto');
    expect(bridge.lastLatitude, 43.6532);
    expect(bridge.lastLongitude, -79.3832);
    expect(bridge.lastDistance, 75);
    expect(bridge.lastOpenOnly, isTrue);
    expect(bridge.lastFmOnly, isTrue);
    expect(preferencesStore.preferences.sortOrder, 'city');
    expect(preferencesStore.preferences.query, 'Toronto');
    expect(preferencesStore.preferences.latitude, '43.6532');
    expect(preferencesStore.preferences.longitude, '-79.3832');
    expect(preferencesStore.preferences.radiusKm, '75');
    expect(preferencesStore.preferences.mapView, isTrue);
  });

  testWidgets(
    'state field supports typing and coordinates stay within the region',
    (tester) async {
      tester.view.physicalSize = const Size(1200, 720);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final bridge = _FakeRepeaterBridge();
      final preferencesStore = _FakeRepeaterSearchPreferencesStore();

      await tester.pumpWidget(
        MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          home: Builder(
            builder: (context) => Scaffold(
              body: TextButton(
                onPressed: () async {
                  await showDialog<List<RadioChannel>>(
                    context: context,
                    builder: (context) => RepeaterBookDialog(
                      bridge: bridge,
                      preferencesStore: preferencesStore,
                    ),
                  );
                },
                child: const Text('Open keyboard repeater search'),
              ),
            ),
          ),
        ),
      );
      await tester.tap(find.text('Open keyboard repeater search'));
      await tester.pumpAndSettle();

      final regionField = find.byKey(const ValueKey('repeater-region-field'));
      await tester.enterText(regionField, 'Cali');
      await tester.pumpAndSettle();
      expect(find.text('California'), findsOneWidget);
      await tester.tap(find.text('California'));
      await tester.pumpAndSettle();

      await tester.enterText(
        find.byKey(const ValueKey('repeater-latitude')),
        '34.0522',
      );
      await tester.enterText(
        find.byKey(const ValueKey('repeater-longitude')),
        '-118.2437',
      );
      await tester.enterText(
        find.byKey(const ValueKey('repeater-radius-km')),
        '50',
      );
      await tester.tap(find.text('Search'));
      await tester.pumpAndSettle();

      expect(bridge.lastCountry, 'United States');
      expect(bridge.lastState, 'California');
      expect(bridge.lastLatitude, 34.0522);
      expect(bridge.lastLongitude, -118.2437);
      expect(bridge.lastDistance, 50);
      expect(preferencesStore.preferences.region, 'California');
    },
  );

  testWidgets('myGMRS directory is available after credential approval', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1200, 720);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) => Scaffold(
            body: TextButton(
              onPressed: () => showDialog<List<RadioChannel>>(
                context: context,
                builder: (context) => RepeaterBookDialog(
                  bridge: _FakeRepeaterBridge(),
                  preferencesStore: _FakeRepeaterSearchPreferencesStore(),
                ),
              ),
              child: const Text('Open repeater search'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Open repeater search'));
    await tester.pumpAndSettle();

    expect(find.byKey(const ValueKey('mygmrs-sign-in')), findsNothing);
    expect(
      find.byKey(const ValueKey('repeater-provider-repeaterBook')),
      findsOneWidget,
    );

    await tester.tap(
      find.byKey(const ValueKey('repeater-provider-repeaterBook')),
    );
    await tester.pumpAndSettle();
    expect(find.text('myGMRS.com'), findsOneWidget);
    await tester.tap(find.text('myGMRS.com').last);
    await tester.pumpAndSettle();

    expect(find.byKey(const ValueKey('mygmrs-sign-in')), findsOneWidget);
  });

  testWidgets('myGMRS search requires explicit sign-in and can cancel', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1200, 720);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final myGmrs = _FakeMyGmrsService();

    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) => Scaffold(
            body: TextButton(
              onPressed: () => showDialog<List<RadioChannel>>(
                context: context,
                builder: (context) => RepeaterBookDialog(
                  bridge: _FakeRepeaterBridge(),
                  preferencesStore: _FakeRepeaterSearchPreferencesStore(),
                  myGmrsService: myGmrs,
                ),
              ),
              child: const Text('Open repeater search'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Open repeater search'));
    await tester.pumpAndSettle();
    await tester.tap(
      find.byKey(const ValueKey('repeater-provider-repeaterBook')),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('myGMRS.com').last);
    await tester.pumpAndSettle();

    final search = find.widgetWithText(FilledButton, 'Search');
    expect(tester.widget<FilledButton>(search).onPressed, isNull);
    await tester.tap(search);
    await tester.pump();
    expect(myGmrs.signInCalls, 0);

    await tester.tap(find.byKey(const ValueKey('mygmrs-sign-in')));
    await tester.pump();
    expect(myGmrs.signInCalls, 1);
    expect(find.text('Cancel sign-in'), findsOneWidget);

    await tester.tap(find.text('Cancel sign-in'));
    await tester.pumpAndSettle();
    expect(myGmrs.cancelCalls, 1);
    expect(find.text('myGMRS sign-in cancelled.'), findsOneWidget);
    expect(find.text('Sign in to myGMRS'), findsOneWidget);
  });

  testWidgets('startup update check offers a newer release', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      testApp(
        updateChecker: _FakeUpdateChecker(
          const UpdateCheckResult(
            currentVersion: '1.0.3',
            latestVersion: '9.9.9',
            releaseUrl: 'https://newchirp.net/#download',
          ),
        ),
        checkForUpdatesOnStartup: true,
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Update available'), findsOneWidget);
    expect(find.textContaining('NewChirp 9.9.9 is available'), findsOneWidget);
    expect(find.text('Open download page'), findsOneWidget);
    expect(find.text('Download and install'), findsNothing);
  });

  testWidgets('startup update respects automatic update support', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final installer = _FakeUpdateInstaller();
    var exited = false;
    final extension = updateArtifactExtension();

    await tester.pumpWidget(
      testApp(
        updateChecker: _FakeUpdateChecker(
          UpdateCheckResult(
            currentVersion: '1.0.3',
            latestVersion: '9.9.9',
            releaseUrl: 'https://newchirp.net/#download',
            downloadUrl:
                'https://newchirp.net/downloads/NewChirp-9.9.9${extension ?? '.exe'}',
          ),
        ),
        updateInstaller: installer,
        exitForUpdate: () async => exited = true,
        checkForUpdatesOnStartup: true,
      ),
    );
    await tester.pumpAndSettle();

    if (extension == null) {
      expect(find.text('Update available'), findsOneWidget);
      expect(find.text('Open download page'), findsOneWidget);
      expect(find.text('Download and install'), findsNothing);
      expect(installer.downloadCount, 0);
      expect(installer.installCount, 0);
      expect(exited, isFalse);
      return;
    }

    expect(find.text('NewChirp 9.9.9 is ready'), findsOneWidget);
    expect(find.text('Download and install'), findsOneWidget);

    await tester.tap(find.text('Download and install'));
    await tester.pumpAndSettle();

    expect(installer.downloadCount, 1);
    expect(installer.installCount, 1);
    expect(installer.installed?.version, '9.9.9');
    expect(exited, isTrue);
    expect(find.text('Update available'), findsNothing);
  });

  testWidgets('a slow update download says so and can be cancelled', (
    tester,
  ) async {
    final extension = updateArtifactExtension();
    if (extension == null) return;
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final installer = _StalledUpdateInstaller();
    var exited = false;
    await tester.pumpWidget(
      testApp(
        updateChecker: _FakeUpdateChecker(
          UpdateCheckResult(
            currentVersion: '1.0.3',
            latestVersion: '9.9.9',
            releaseUrl: 'https://newchirp.net/#download',
            downloadUrl:
                'https://newchirp.net/downloads/NewChirp-9.9.9$extension',
          ),
        ),
        updateInstaller: installer,
        exitForUpdate: () async => exited = true,
        checkForUpdatesOnStartup: true,
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Download and install'));
    await tester.pumpAndSettle();

    expect(find.text('Installing NewChirp update'), findsOneWidget);
    expect(find.text('50 B of 100 B'), findsOneWidget);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();

    expect(installer.cancelled, isTrue);
    expect(installer.installCount, 0);
    expect(exited, isFalse);
    expect(find.text('Installing NewChirp update'), findsNothing);
    expect(find.text('Update could not be installed'), findsNothing);
  });

  testWidgets('startup update check hides an off-site download link', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      testApp(
        updateChecker: _FakeUpdateChecker(
          const UpdateCheckResult(
            currentVersion: '1.0.3',
            latestVersion: '9.9.9',
            releaseUrl: 'https://evil.example/setup.exe',
            downloadUrl: 'https://evil.example/NewChirp-linux-x64-9.9.9.deb',
          ),
        ),
        checkForUpdatesOnStartup: true,
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Open download page'), findsOneWidget);
    expect(find.text('https://evil.example/setup.exe'), findsNothing);
    expect(find.text('Download and install'), findsNothing);
  });

  testWidgets('startup update failures stay quiet', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      testApp(
        updateChecker: _FailingUpdateChecker(),
        checkForUpdatesOnStartup: true,
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Couldn\u2019t check for updates'), findsNothing);
    expect(find.text('What would you like to do?'), findsOneWidget);
  });

  testWidgets('Help menu checks for updates on demand', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      testApp(
        updateChecker: _FakeUpdateChecker(
          const UpdateCheckResult(
            currentVersion: '1.0.3',
            latestVersion: '1.0.3',
            releaseUrl: null,
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Open channel file'), findsWidgets);
    // Windows hides the module action until a sandbox backend is available.
    expect(
      find.text('Load CHIRP driver module…'),
      Platform.isWindows ? findsNothing : findsOneWidget,
    );
    if (!Platform.isWindows) {
      final openLeft = tester.getTopLeft(find.text('Open channel file').first);
      final loadLeft = tester.getTopLeft(
        find.text('Load CHIRP driver module…'),
      );
      expect(loadLeft.dx, greaterThan(openLeft.dx));
    }

    await tester.tap(find.text('Help'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Check for updates'));
    await tester.pumpAndSettle();

    expect(find.text('You\u2019re up to date'), findsOneWidget);
  });

  testWidgets('Help glossary defines radio abbreviations', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await tester.tap(find.text('Help'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Abbreviations & terms'));
    await tester.pumpAndSettle();

    expect(find.text('CTCSS'), findsOneWidget);
    final search = find.descendant(
      of: find.byType(Dialog),
      matching: find.byType(TextField),
    );
    await tester.enterText(search, 'polarity');
    await tester.pumpAndSettle();

    expect(find.text('DTCS POL'), findsOneWidget);
    expect(find.text('CTCSS'), findsNothing);

    await tester.enterText(search, 'BCL');
    await tester.pumpAndSettle();

    expect(
      find.descendant(of: find.byType(ListTile), matching: find.text('BCL')),
      findsOneWidget,
    );
    expect(find.textContaining('Busy Channel Lockout'), findsOneWidget);
  });

  testWidgets('Help menu can submit a problem report at any time', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await tester.tap(find.text('Help'));
    await tester.pumpAndSettle();

    expect(find.text('Report a problem…'), findsOneWidget);
    await tester.tap(find.text('Report a problem…'));
    await tester.pumpAndSettle();

    expect(find.text('Submit bug report'), findsOneWidget);
    expect(find.text('Your email'), findsOneWidget);
    expect(find.text('What were you trying to do?'), findsOneWidget);
    expect(find.text('General problem report'), findsOneWidget);
  });

  testWidgets('starts with configuration choices', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();

    expect(find.text('NewChirp'), findsWidgets);
    expect(find.text('What would you like to do?'), findsOneWidget);
    expect(find.text('CHIRP-compatible channel library'), findsNothing);
    expect(find.text('Start new'), findsNothing);
    expect(find.text('Open channel file'), findsWidgets);
    expect(find.text('Use GMRS template'), findsNothing);
    expect(find.text('Connect radio'), findsOneWidget);
    expect(find.text('GMRS 1'), findsNothing);
  });

  testWidgets('left menu follows read, channels, then settings', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();

    const labels = [
      'Radio connection',
      'Channel library',
      'Radio settings',
      'Find repeaters',
      'Frequency reference',
      'About & licenses',
    ];
    final rail = find.byKey(const Key('left-menu-rail'));
    var previousTop = -1.0;
    for (final label in labels) {
      final item = find.descendant(of: rail, matching: find.text(label));
      expect(item, findsOneWidget);
      final top = tester.getTopLeft(item).dy;
      expect(top, greaterThan(previousTop));
      previousTop = top;
    }
  });

  testWidgets('radio settings distinguish live and saved sources', (
    tester,
  ) async {
    var radioReads = 0;
    var snapshotLoads = 0;

    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Scaffold(
          body: RadioSettingsSourceActions(
            canReadRadio: true,
            hasSavedSnapshot: true,
            enabled: true,
            onReadRadio: () => radioReads++,
            onUseSavedSnapshot: () => snapshotLoads++,
          ),
        ),
      ),
    );

    expect(find.text('Read current settings from radio'), findsOneWidget);
    expect(find.text('Use saved radio snapshot'), findsOneWidget);
    expect(find.text('Reload stored image'), findsNothing);

    await tester.tap(find.text('Read current settings from radio'));
    await tester.tap(find.text('Use saved radio snapshot'));
    expect(radioReads, 1);
    expect(snapshotLoads, 1);
  });

  testWidgets('Find repeaters opens from the left navigation', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await tester.tap(find.text('Find repeaters').first);
    await tester.pumpAndSettle();

    expect(find.text('Country'), findsOneWidget);
    expect(find.text('State or province'), findsOneWidget);
    expect(find.text('Data from RepeaterBook.com'), findsNothing);
  });

  testWidgets('Radio connection omits implementation-detail information card', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await tester.tap(find.text('Radio connection').first);
    await tester.pumpAndSettle();

    expect(
      find.textContaining('uses the provided CHIRP driver tree'),
      findsNothing,
    );
  });

  testWidgets('Quick write is off by default and turns on after explaining', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final path = '${Directory.systemTemp.path}/newchirp-quick-toggle-$pid.json';
    addTearDown(() {
      final file = File(path);
      if (file.existsSync()) file.deleteSync();
    });
    final store = QuickWriteStore(path: path);

    await tester.pumpWidget(testApp(quickWriteStore: store));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Radio connection').first);
    await tester.pumpAndSettle();

    expect(find.byKey(const ValueKey('write-now')), findsNothing);
    await tester.tap(find.byKey(const ValueKey('quick-write-chip')));
    await tester.pumpAndSettle();
    expect(find.text('Turn on Quick write?'), findsOneWidget);
    expect(find.textContaining('still stops and asks'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('quick-write-turn-on')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('write-now')), findsOneWidget);
    expect(find.text('Write now'), findsOneWidget);

    // One click turns it off again, without a dialog.
    await tester.tap(find.byKey(const ValueKey('quick-write-chip')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('write-now')), findsNothing);
  });

  testWidgets('channel library shows a locked radio image bar', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    expect(
      find.text(
        'No stored radio image. Read the radio before writing channels.',
      ),
      findsOneWidget,
    );
    expect(
      tester
          .widget<TextButton>(find.byKey(const Key('channel-library-discard')))
          .onPressed,
      isNull,
    );
    expect(find.text('Connect radio to write'), findsOneWidget);
    expect(find.text('Write channels to radio'), findsNothing);
  });

  testWidgets('channel search has a one-click clear control', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    final search = find.byKey(const ValueKey('channel-search-field'));
    await tester.enterText(search, 'GMRS 1');
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('channel-search-clear')), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('channel-search-clear')));
    await tester.pumpAndSettle();

    expect(tester.widget<TextField>(search).controller?.text, isEmpty);
    expect(find.text('GMRS 1'), findsOneWidget);
    expect(find.byKey(const ValueKey('channel-search-clear')), findsNothing);
  });

  testWidgets('channel search matches a whole-MHz frequency', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    // UID 1153: a frequency search only matched channel numbers.
    final search = find.byKey(const ValueKey('channel-search-field'));
    await tester.enterText(search, '462');
    await tester.pumpAndSettle();
    expect(find.text('GMRS 1'), findsOneWidget);
    expect(find.text('GMRS 2'), findsOneWidget);

    await tester.enterText(search, '462.5625');
    await tester.pumpAndSettle();
    expect(find.text('GMRS 1'), findsOneWidget);
    expect(find.text('GMRS 2'), findsNothing);
  });

  testWidgets('frequency filters match the entered decimal exactly', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    final frequencyFilter = find.byKey(
      const ValueKey('channel-column-filter-RX FREQUENCY'),
    );
    await tester.enterText(frequencyFilter, '462.562500');
    await tester.pumpAndSettle();

    expect(find.text('GMRS 1'), findsOneWidget);
    expect(find.text('GMRS 2'), findsNothing);

    await tester.enterText(frequencyFilter, '462.56');
    await tester.pumpAndSettle();
    expect(find.text('GMRS 1'), findsNothing);
    // The filter boxes stay on screen so the filter can be corrected.
    expect(find.text('No matching channels'), findsOneWidget);
    expect(frequencyFilter, findsOneWidget);

    // A whole number matches the whole MHz (UID 1153).
    await tester.enterText(frequencyFilter, '462');
    await tester.pumpAndSettle();
    expect(find.text('GMRS 1'), findsOneWidget);
    expect(find.text('GMRS 2'), findsOneWidget);
    await tester.enterText(frequencyFilter, '467');
    await tester.pumpAndSettle();
    expect(find.text('GMRS 1'), findsNothing);

    await tester.tap(
      find.byKey(const ValueKey('clear-channel-column-filters')),
    );
    await tester.pumpAndSettle();
    expect(find.text('GMRS 1'), findsOneWidget);
    expect(find.text('GMRS 2'), findsOneWidget);
  });

  for (final width in [1440.0, 1760.0]) {
    testWidgets('Sort channels reorders the selection within its slots '
        '(${width.toInt()} px)', (tester) async {
      tester.view.physicalSize = Size(width, 1000);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      await tester.pumpWidget(testApp());
      await tester.pumpAndSettle();
      await openGmrsStarter(tester);

      Finder inSlot(int location, String text) => find.descendant(
        of: find.byKey(ValueKey('channel-slot-$location')),
        matching: find.text(text),
      );

      await tester.tap(find.text('GMRS 1').first);
      await tester.pump();
      await tester.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
      await tester.tap(find.text('GMRS 4').first);
      await tester.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
      await tester.pump();

      await tester.tap(find.byKey(const ValueKey('sort-channels')));
      await tester.pumpAndSettle();
      expect(find.text('Selected channels (4)'), findsOneWidget);
      await tester.tap(find.text('Z to A'));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('sort-channels-apply')));
      await tester.pumpAndSettle();

      expect(inSlot(1, 'GMRS 4'), findsOneWidget);
      expect(inSlot(2, 'GMRS 3'), findsOneWidget);
      expect(inSlot(3, 'GMRS 2'), findsOneWidget);
      expect(inSlot(4, 'GMRS 1'), findsOneWidget);
      // Channels outside the selection keep their slots.
      expect(inSlot(5, 'GMRS 5'), findsOneWidget);
      expect(find.text('Sorted 4 channels'), findsOneWidget);

      // One undo restores the original order.
      await tester.sendKeyDownEvent(LogicalKeyboardKey.metaLeft);
      await tester.sendKeyEvent(LogicalKeyboardKey.keyZ);
      await tester.sendKeyUpEvent(LogicalKeyboardKey.metaLeft);
      await tester.pumpAndSettle();
      expect(inSlot(1, 'GMRS 1'), findsOneWidget);
      expect(inSlot(4, 'GMRS 4'), findsOneWidget);
    });
  }

  testWidgets('Shift and Ctrl click select channels for bulk editing', (
    tester,
  ) async {
    // Keep all selected rows visible below the compatibility notice.
    tester.view.physicalSize = const Size(1440, 1000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    await tester.tap(find.text('GMRS 1').first);
    await tester.pump();
    await tester.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
    await tester.tap(find.text('GMRS 4').first);
    await tester.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
    await tester.pump();

    expect(find.text('Edit 4 selected'), findsOneWidget);
    expect(find.byKey(const ValueKey('bulk-edit-channels')), findsOneWidget);

    await tester.sendKeyDownEvent(LogicalKeyboardKey.metaLeft);
    await tester.tap(find.text('GMRS 6').first);
    await tester.sendKeyUpEvent(LogicalKeyboardKey.metaLeft);
    await tester.pump();

    expect(find.text('Edit 5 selected'), findsOneWidget);
    await tester.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    await tester.tap(find.text('GMRS 7').first);
    await tester.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await tester.pump();

    expect(find.text('Edit 6 selected'), findsOneWidget);
    final propertiesMenu = await tester.startGesture(
      tester.getCenter(find.text('GMRS 7').first),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await propertiesMenu.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Edit selected properties'));
    await tester.pumpAndSettle();

    expect(find.text('Edit 6 channels'), findsOneWidget);
    expect(
      find.textContaining('Only fields you change here are applied'),
      findsOneWidget,
    );
    final bulkName = find.descendant(
      of: find.byType(Dialog),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is TextField && widget.decoration?.labelText == 'Name',
      ),
    );
    tester.widget<TextField>(bulkName).onChanged!('BULK');
    await tester.pump();
    tester
        .widget<DropdownButtonFormField<String>>(
          find.descendant(
            of: find.byType(Dialog),
            matching: find.byWidgetPredicate(
              (widget) =>
                  widget is DropdownButtonFormField<String> &&
                  widget.decoration.labelText == 'Scan',
            ),
          ),
        )
        .onChanged!('S');
    await tester.pump();
    await tester.tap(find.text('Update 6'));
    await tester.pumpAndSettle();

    for (final location in [1, 2, 3, 4, 6, 7]) {
      expect(
        find.descendant(
          of: find.byKey(ValueKey('channel-slot-$location')),
          matching: find.text('Skip'),
        ),
        findsOneWidget,
      );
      expect(
        find.descendant(
          of: find.byKey(ValueKey('channel-slot-$location')),
          matching: find.text('BULK'),
        ),
        findsOneWidget,
      );
    }
    expect(
      find.descendant(
        of: find.byKey(const ValueKey('channel-slot-5')),
        matching: find.text('Include'),
      ),
      findsOneWidget,
    );
    expect(
      find.descendant(
        of: find.byKey(const ValueKey('channel-slot-5')),
        matching: find.text('GMRS 5'),
      ),
      findsOneWidget,
    );
  });

  // 2026-11-18 5RM report: "how to select all the channels (cntl-A didn't
  // work)".
  testWidgets('Ctrl and Cmd+A select every visible channel, not field text', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    await tester.tap(find.text('GMRS 1').first);
    await tester.pump();
    await tester.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    await tester.sendKeyEvent(LogicalKeyboardKey.keyA);
    await tester.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await tester.pump();
    expect(find.text('Edit 22 selected'), findsOneWidget);

    await tester.tap(find.text('GMRS 3').first);
    await tester.pump();
    expect(find.text('Edit 22 selected'), findsNothing);
    await tester.sendKeyDownEvent(LogicalKeyboardKey.metaLeft);
    await tester.sendKeyEvent(LogicalKeyboardKey.keyA);
    await tester.sendKeyUpEvent(LogicalKeyboardKey.metaLeft);
    await tester.pump();
    expect(find.text('Edit 22 selected'), findsOneWidget);

    // Inside a text field the shortcut stays text select-all.
    await tester.tap(find.text('GMRS 3').first);
    await tester.pump();
    final search = find.byKey(const ValueKey('channel-search-field'));
    await tester.enterText(search, 'GMRS');
    await tester.pumpAndSettle();
    await tester.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    await tester.sendKeyEvent(LogicalKeyboardKey.keyA);
    await tester.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await tester.pump();
    expect(find.text('Edit 22 selected'), findsNothing);
    final controller = tester.widget<TextField>(search).controller!;
    expect(controller.selection.start, 0);
    expect(controller.selection.end, 'GMRS'.length);
  });

  testWidgets('opens the GMRS starter only when selected', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    expect(find.text('GMRS Starter Library'), findsOneWidget);
    expect(find.text('Add channel'), findsOneWidget);
    expect(find.text('GMRS 1'), findsWidgets);
    expect(find.text('TX TONE'), findsOneWidget);
    expect(find.text('RX DTCS'), findsOneWidget);
    expect(find.text('DTCS POL'), findsOneWidget);
    expect(find.text('POWER'), findsOneWidget);
    expect(find.text('COMMENT'), findsOneWidget);
    expect(
      find.byTooltip(
        'Receive frequency: the frequency the radio listens on.\n\n'
        'Drag to reorder column',
      ),
      findsOneWidget,
    );
  });

  testWidgets('adding a channel reveals it and confirms creation', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    final verticalList = find.descendant(
      of: find.byType(ListView),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is Scrollable && widget.axisDirection == AxisDirection.down,
      ),
    );
    final before = tester.state<ScrollableState>(verticalList).position;
    final beforePixels = before.pixels;
    expect(beforePixels, lessThan(before.maxScrollExtent));

    await tester.tap(find.text('Add channel'));
    await tester.pumpAndSettle();
    expect(find.text('Where should the new channel go?'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('add-channel-at-end')));
    await tester.pumpAndSettle();

    final after = tester.state<ScrollableState>(verticalList).position;
    expect(after.pixels, greaterThan(beforePixels));
    expect(after.pixels, lessThanOrEqualTo(after.maxScrollExtent));
    expect(find.text('NEW 23'), findsOneWidget);
    expect(
      find.descendant(
        of: find.byType(SnackBar),
        matching: find.text('Channel 23 added'),
      ),
      findsOneWidget,
    );

    await tester.pump(const Duration(seconds: 3));
    await tester.pumpAndSettle();
  });

  testWidgets('adding before or after selected shifts memory locations', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);
    await tester.tap(find.text('GMRS 2'));
    await tester.pump();

    await tester.tap(find.text('Add channel'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('add-channel-before-selected')));
    await tester.pumpAndSettle();

    expect(
      find.descendant(
        of: find.byKey(const ValueKey('channel-slot-2')),
        matching: find.text('NEW 2'),
      ),
      findsOneWidget,
    );
    expect(
      find.descendant(
        of: find.byKey(const ValueKey('channel-slot-3')),
        matching: find.text('GMRS 2'),
      ),
      findsOneWidget,
    );

    await tester.tap(find.text('Add channel'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('add-channel-after-selected')));
    await tester.pumpAndSettle();

    expect(
      find.descendant(
        of: find.byKey(const ValueKey('channel-slot-3')),
        matching: find.text('NEW 3'),
      ),
      findsOneWidget,
    );
    expect(
      find.descendant(
        of: find.byKey(const ValueKey('channel-slot-4')),
        matching: find.text('GMRS 2'),
      ),
      findsOneWidget,
    );

    final clearedRow = await tester.startGesture(
      tester.getCenter(find.text('NEW 3')),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await clearedRow.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Clear channel'));
    await tester.pumpAndSettle();

    expect(find.byKey(const ValueKey('channel-slot-3')), findsNothing);
    expect(find.text('Empty slot'), findsNothing);

    await tester.tap(find.byKey(const ValueKey('show-empty-slots-toggle')));
    await tester.pumpAndSettle();
    expect(
      find.descendant(
        of: find.byKey(const ValueKey('channel-slot-3')),
        matching: find.text('Empty slot'),
      ),
      findsOneWidget,
    );
  });

  testWidgets('double-clicking a channel opens the modal editor', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);
    await tester.tap(find.text('GMRS 1').first);
    await tester.pump(const Duration(milliseconds: 50));
    await tester.tap(find.text('GMRS 1').first);
    await tester.pumpAndSettle();

    expect(find.text('Channel details'), findsOneWidget);
    expect(find.byTooltip('Close editor'), findsOneWidget);
    expect(find.text('Receive frequency (MHz)'), findsOneWidget);
  });

  testWidgets('editor provides standard tones without radio metadata', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);
    await tester.tap(find.text('GMRS 1').first);
    await tester.pump(const Duration(milliseconds: 50));
    await tester.tap(find.text('GMRS 1').first);
    await tester.pumpAndSettle();

    Finder dropdown(String label) => find.descendant(
      of: find.byType(Dialog),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is DropdownButtonFormField<String> &&
            widget.decoration.labelText == label,
      ),
    );

    tester
        .widget<DropdownButtonFormField<String>>(dropdown('Tone mode'))
        .onChanged!('DTCS');
    await tester.pumpAndSettle();

    final dtcsButton = tester.widget<DropdownButton<String>>(
      find.descendant(
        of: dropdown('DTCS code'),
        matching: find.byWidgetPredicate(
          (widget) => widget is DropdownButton<String>,
        ),
      ),
    );
    final values = dtcsButton.items!.map((item) => item.value).toList();
    expect(values, hasLength(standardDtcsCodes.length));
    expect(values, containsAll(['23', '25', '131', '754']));
    expect(
      find.descendant(
        of: find.byType(Dialog),
        matching: find.text('Receive DTCS'),
      ),
      findsNothing,
    );

    tester
        .widget<DropdownButtonFormField<String>>(dropdown('Tone mode'))
        .onChanged!('Tone');
    await tester.pumpAndSettle();

    final toneButton = tester.widget<DropdownButton<String>>(
      find.descendant(
        of: dropdown('Transmit tone (Hz)'),
        matching: find.byWidgetPredicate(
          (widget) => widget is DropdownButton<String>,
        ),
      ),
    );
    final tones = toneButton.items!.map((item) => item.value).toList();
    expect(tones, hasLength(standardCtcssTones.length));
    expect(tones, containsAll(['88.5', '100.0', '254.1']));
  });

  testWidgets('channel editor save commits and close cancels unsaved changes', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    Future<void> openEditor() async {
      await tester.tap(find.text('GMRS 1').first);
      await tester.pump(const Duration(milliseconds: 50));
      await tester.tap(find.text('GMRS 1').first);
      await tester.pumpAndSettle();
    }

    Finder editorNameField() => find.descendant(
      of: find.byType(Dialog),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is TextField && widget.decoration?.labelText == 'Name',
      ),
    );

    await openEditor();
    tester.widget<TextField>(editorNameField()).onChanged!('UNSAVED');
    await tester.pump();
    await tester.tap(find.byTooltip('Close editor'));
    await tester.pumpAndSettle();

    expect(find.text('UNSAVED'), findsNothing);
    expect(find.text('GMRS 1'), findsWidgets);

    await openEditor();
    tester.widget<TextField>(editorNameField()).onChanged!('SAVED');
    await tester.pump();
    await tester.tap(find.text('Save channel'));
    await tester.pumpAndSettle();

    expect(find.text('SAVED'), findsOneWidget);
    expect(find.text('GMRS 1'), findsNothing);
  });

  testWidgets('invalid channel names explain why writing is blocked', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    await tester.tap(find.text('GMRS 1').first);
    await tester.pump(const Duration(milliseconds: 50));
    await tester.tap(find.text('GMRS 1').first);
    await tester.pumpAndSettle();
    final nameField = find.descendant(
      of: find.byType(Dialog),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is TextField && widget.decoration?.labelText == 'Name',
      ),
    );
    tester.widget<TextField>(nameField).onChanged!('THIS NAME IS LONG');
    await tester.pump();
    await tester.tap(find.text('Save channel'));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('channel-attention-banner')), findsOneWidget);
    expect(
      find.textContaining(
        '1: Name is 17 characters; many radios allow at most 16.',
      ),
      findsOneWidget,
    );
    await tester.tap(find.byKey(const Key('review-channel-attention')));
    await tester.pumpAndSettle();
    expect(nameField, findsOneWidget);
    expect(
      tester.widget<TextField>(nameField).controller?.text,
      'THIS NAME IS LONG',
    );
    tester.widget<TextField>(nameField).onChanged!('SHORT');
    await tester.pump();
    await tester.tap(find.text('Save channel'));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('channel-attention-banner')), findsNothing);
  });

  testWidgets('changing a channel location sorts the table by memory slot', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    final verticalList = find.descendant(
      of: find.byType(ListView),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is Scrollable && widget.axisDirection == AxisDirection.down,
      ),
    );
    Finder locationField() => find.descendant(
      of: find.byType(Dialog),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is TextField && widget.decoration?.labelText == 'Location',
      ),
    );

    Future<void> openChannel(String name) async {
      await tester.scrollUntilVisible(
        find.text(name).first,
        100,
        scrollable: verticalList,
      );
      await tester.tap(find.text(name).first);
      await tester.pump(const Duration(milliseconds: 50));
      await tester.tap(find.text(name).first);
      await tester.pumpAndSettle();
    }

    Future<void> setLocation(int location, {String? conflictAction}) async {
      await tester.tap(locationField());
      await tester.pump();
      tester.testTextInput.enterText('$location');
      await tester.pump();
      await tester.tap(find.text('Save channel'));
      await tester.pumpAndSettle();
      if (conflictAction != null) {
        expect(find.text('Channel $location is occupied'), findsOneWidget);
        await tester.tap(find.text(conflictAction));
        await tester.pumpAndSettle();
      }
    }

    await openChannel('GMRS 1');
    await setLocation(22, conflictAction: 'Move and shift');

    final gmrs1 = tester.getTopLeft(
      find.descendant(
        of: find.byKey(const ValueKey('channel-slot-22')),
        matching: find.text('GMRS 1'),
      ),
    );
    expect(gmrs1.dy, isNonNegative);
    expect(find.text('GMRS 1'), findsOneWidget);
  });

  testWidgets('occupied channel locations require an explicit swap', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    await tester.tap(find.text('GMRS 2').first);
    await tester.pump(const Duration(milliseconds: 50));
    await tester.tap(find.text('GMRS 2').first);
    await tester.pumpAndSettle();
    final locationField = find.descendant(
      of: find.byType(Dialog),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is TextField && widget.decoration?.labelText == 'Location',
      ),
    );
    await tester.tap(locationField);
    await tester.pump();
    tester.testTextInput.enterText('1');
    await tester.pump();
    await tester.tap(find.text('Save channel'));
    await tester.pumpAndSettle();

    expect(find.text('Channel 1 is occupied'), findsOneWidget);
    expect(find.text('Replace'), findsOneWidget);
    expect(find.text('Swap'), findsOneWidget);
    expect(find.text('Move and shift'), findsOneWidget);
    await tester.tap(find.text('Swap'));
    await tester.pumpAndSettle();

    expect(
      find.descendant(
        of: find.byKey(const ValueKey('channel-slot-1')),
        matching: find.text('GMRS 2'),
      ),
      findsOneWidget,
    );
    expect(
      find.descendant(
        of: find.byKey(const ValueKey('channel-slot-2')),
        matching: find.text('GMRS 1'),
      ),
      findsOneWidget,
    );
  });

  testWidgets('vertical channel scrollbar stays at the visible table edge', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    final verticalScrollbar = find.byKey(
      const ValueKey('channel-vertical-scrollbar'),
    );
    final horizontalScrollbar = find.byKey(
      const ValueKey('channel-horizontal-scrollbar'),
    );
    final horizontalViewport = find.descendant(
      of: horizontalScrollbar,
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is SingleChildScrollView &&
            widget.scrollDirection == Axis.horizontal,
      ),
    );

    expect(verticalScrollbar, findsOneWidget);
    expect(
      find.ancestor(
        of: verticalScrollbar,
        matching: find.byWidgetPredicate(
          (widget) =>
              widget is SingleChildScrollView &&
              widget.scrollDirection == Axis.horizontal,
        ),
      ),
      findsNothing,
    );
    expect(horizontalViewport, findsOneWidget);
    expect(
      tester.getRect(verticalScrollbar).right,
      closeTo(tester.getRect(horizontalViewport).right, 1),
    );

    await tester.drag(horizontalViewport, const Offset(-800, 0));
    await tester.pumpAndSettle();

    expect(
      tester.getRect(verticalScrollbar).right,
      closeTo(tester.getRect(horizontalViewport).right, 1),
    );
  });

  testWidgets('dragging a channel rearranges and renumbers the rows', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    final handles = find.byTooltip('Drag to rearrange channel');
    expect(handles, findsWidgets);
    final start = tester.getCenter(handles.first);
    final target = tester.getCenter(find.text('GMRS 5').first);
    final gesture = await tester.startGesture(start);
    await tester.pump();
    await gesture.moveTo(target);
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();

    final gmrs2 = tester.getTopLeft(find.text('GMRS 2'));
    final gmrs1 = tester.getTopLeft(find.text('GMRS 1'));
    final gmrs6 = tester.getTopLeft(find.text('GMRS 6'));
    expect(gmrs2.dy, lessThan(gmrs1.dy));
    expect(gmrs1.dy, lessThan(gmrs6.dy));
    expect(find.text('Moved GMRS 1 to channel 5'), findsOneWidget);
  });

  testWidgets('frequency field keeps focus while typing', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);
    await tester.tap(find.text('GMRS 1').first);
    await tester.pump(const Duration(milliseconds: 50));
    await tester.tap(find.text('GMRS 1').first);
    await tester.pumpAndSettle();

    Finder field(String label) => find.descendant(
      of: find.byType(Dialog),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is TextField && widget.decoration?.labelText == label,
      ),
    );

    final frequency = field('Receive frequency (MHz)');
    final frequencyInput = find.descendant(
      of: frequency,
      matching: find.byType(EditableText),
    );

    await tester.tap(frequency);
    await tester.pump();
    tester.testTextInput.enterText('');
    await tester.pump();
    tester.testTextInput.enterText('1');
    await tester.pump();

    expect(
      tester.widget<EditableText>(frequencyInput).focusNode.hasFocus,
      isTrue,
    );

    for (final value in ['14', '146', '146.', '146.5', '146.52', '146.520']) {
      tester.testTextInput.enterText(value);
      await tester.pump();
    }

    expect(tester.widget<TextField>(frequency).controller?.text, '146.520');
    expect(tester.widget<TextField>(field('Name')).controller?.text, 'GMRS 1');
    expect(
      tester.widget<EditableText>(frequencyInput).focusNode.hasFocus,
      isTrue,
    );
  });

  testWidgets('channel selection updates on pointer down', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    final gesture = await tester.startGesture(
      tester.getCenter(find.text('GMRS 2')),
    );
    await tester.pump();

    final selectedContainer = find.ancestor(
      of: find.text('GMRS 2'),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is Container && widget.color == const Color(0xFFE8F3ED),
      ),
    );
    expect(selectedContainer, findsOneWidget);
    await gesture.up();
    await tester.pump(const Duration(milliseconds: 500));
  });

  testWidgets('channel columns can be resized and reordered', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    final frequencyBefore = tester.getTopLeft(find.text('RX FREQUENCY')).dx;
    await tester.drag(
      find.byKey(const ValueKey('resize-NAME')),
      const Offset(40, 0),
    );
    await tester.pumpAndSettle();
    final frequencyAfter = tester.getTopLeft(find.text('RX FREQUENCY')).dx;
    expect(frequencyAfter, greaterThan(frequencyBefore + 30));

    final tone = find.text('TONE MODE');
    final name = find.text('NAME');
    final dragOffset = tester.getCenter(name) - tester.getCenter(tone);
    await tester.drag(tone, dragOffset);
    await tester.pumpAndSettle();

    expect(tester.getTopLeft(tone).dx, lessThan(tester.getTopLeft(name).dx));
  });

  testWidgets('New confirms before discarding the current channel list', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);
    await tester.tap(find.text('New'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Blank configuration'));
    await tester.pumpAndSettle();

    expect(find.text('Start a new blank configuration?'), findsOneWidget);
    expect(find.text('GMRS 1'), findsWidgets);

    await tester.tap(find.text('Discard and continue'));
    await tester.pumpAndSettle();

    expect(find.text('Untitled Library'), findsOneWidget);
    expect(find.text('GMRS 1'), findsNothing);
  });

  testWidgets('GMRS starter remains available from the New menu', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);
    await tester.tap(find.text('New'));
    await tester.pumpAndSettle();

    expect(find.text('GMRS starter template'), findsOneWidget);
    await tester.tap(find.text('GMRS starter template'));
    await tester.pumpAndSettle();
    expect(find.text('Apply GMRS starter template'), findsOneWidget);

    await tester.tap(find.text('Apply'));
    await tester.pumpAndSettle();
    expect(find.text('GMRS Starter Library'), findsOneWidget);
    expect(find.text('GMRS 1'), findsWidgets);
  });

  testWidgets('Marine VHF template applies the selected receive-only plan', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await tester.tap(find.text('New'));
    await tester.pumpAndSettle();
    expect(find.text('Marine VHF template'), findsOneWidget);
    await tester.tap(find.text('Marine VHF template'));
    await tester.pumpAndSettle();

    expect(find.text('Marine VHF channel template'), findsOneWidget);
    expect(
      find.textContaining('The channel plan is selected by regulatory region'),
      findsOneWidget,
    );
    expect(
      tester
          .widget<CheckboxListTile>(
            find.byKey(const ValueKey('marine-program-transmit')),
          )
          .value,
      isFalse,
    );

    await tester.tap(find.byKey(const ValueKey('marine-template-continue')));
    await tester.pumpAndSettle();

    expect(find.text('US Marine VHF'), findsOneWidget);
    expect(find.text('SEA 01'), findsWidgets);
    expect(find.text('SEA 05'), findsWidgets);
  });

  testWidgets('GMRS template can be inserted starting at a channel number', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    await tester.tap(find.text('New'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('GMRS starter template'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Insert starting at channel number'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).last, '23');
    await tester.tap(find.text('Apply'));
    await tester.pumpAndSettle();

    expect(find.text('44'), findsWidgets);
  });

  testWidgets('tabs keep separate channel lists and share the clipboard', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);
    expect(find.byKey(const ValueKey('document-tab-1')), findsNothing);

    // Copy a channel in the first document.
    var gesture = await tester.startGesture(
      tester.getCenter(find.text('GMRS 1')),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Copy'));
    await tester.pumpAndSettle();

    // A second tab opens empty; the first keeps its list.
    await tester.tap(find.text('New'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('New tab'));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('document-tab-1')), findsOneWidget);
    expect(find.byKey(const ValueKey('document-tab-2')), findsOneWidget);
    expect(find.text('GMRS 1'), findsNothing);
    expect(find.text('What would you like to do?'), findsOneWidget);

    // Paste the channel copied in the first tab over GMRS 2 in the second.
    await openGmrsStarter(tester);
    gesture = await tester.startGesture(
      tester.getCenter(find.text('GMRS 2')),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Paste'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Overwrite channel'));
    await tester.pumpAndSettle();
    expect(find.text('GMRS 1'), findsNWidgets(2));
    expect(find.text('GMRS 2'), findsNothing);

    // Back to the first tab: its own channels are untouched.
    await tester.tap(find.byKey(const ValueKey('document-tab-1')));
    await tester.pumpAndSettle();
    expect(find.text('GMRS 1'), findsOneWidget);
    expect(find.text('GMRS 2'), findsOneWidget);
  });

  testWidgets('Ctrl+T opens a tab even when nothing has focus', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);
    FocusManager.instance.primaryFocus?.unfocus();
    await tester.pump();

    await tester.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    await tester.sendKeyEvent(LogicalKeyboardKey.keyT);
    await tester.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await tester.pumpAndSettle();

    expect(find.byKey(const ValueKey('document-tab-2')), findsOneWidget);
  });

  testWidgets('closing a tab with unsaved changes asks first', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);
    // An edit leaves the first document with unsaved changes.
    final gesture = await tester.startGesture(
      tester.getCenter(find.text('GMRS 1')),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Duplicate').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('New'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('New tab'));
    await tester.pumpAndSettle();

    final firstTab = find.byKey(const ValueKey('document-tab-1'));
    await tester.tap(
      find.descendant(of: firstTab, matching: find.byIcon(Icons.close)),
    );
    await tester.pumpAndSettle();
    expect(find.text('Keep tab'), findsOneWidget);
    await tester.tap(find.text('Keep tab'));
    await tester.pumpAndSettle();
    expect(firstTab, findsOneWidget);

    await tester.tap(
      find.descendant(of: firstTab, matching: find.byIcon(Icons.close)),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Close tab'));
    await tester.pumpAndSettle();
    // One document left: the tab strip goes away.
    expect(firstTab, findsNothing);
    expect(find.byKey(const ValueKey('document-tab-2')), findsNothing);
    expect(find.text('GMRS 1'), findsNothing);
  });

  group('tab session', () {
    late Directory temp;

    setUp(() => temp = Directory.systemTemp.createTempSync('newchirp-tabs-'));
    tearDown(() => temp.deleteSync(recursive: true));

    String csv(String name, List<String> channels) {
      final file = File('${temp.path}/$name.csv');
      final rows = [
        'Location,Name,Frequency,Duplex,Offset,Tone,rToneFreq,cToneFreq,'
            'DtcsCode,DtcsPolarity,Mode,TStep,Skip,Comment',
        for (var i = 0; i < channels.length; i++)
          '${i + 1},${channels[i]},146.${520 + i * 20}000,,0.000000,,88.5,'
              '88.5,023,NN,FM,5.00,,',
      ];
      file.writeAsStringSync('${rows.join('\n')}\n');
      return file.path;
    }

    /// Lets the restore's real file reads finish.
    Future<void> settle(WidgetTester tester) async {
      for (var i = 0; i < 40; i++) {
        await tester.runAsync(
          () => Future<void>.delayed(const Duration(milliseconds: 25)),
        );
        await tester.pump();
      }
      await tester.pumpAndSettle();
    }

    Future<void> bigWindow(WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
    }

    testWidgets('reopens the last session\'s tabs from their files', (
      tester,
    ) async {
      await bigWindow(tester);
      final store = TabSessionStore(path: '${temp.path}/tabs.json');
      final home = csv('Home', ['HOME A', 'HOME B']);
      final field = csv('Field', ['FIELD 1']);
      await tester.runAsync(
        () => store.save(
          TabSession(
            activeId: 4,
            tabs: [
              SavedTab(id: 2, label: 'Home', libraryPath: home),
              SavedTab(id: 4, label: 'Field', libraryPath: field),
            ],
          ),
        ),
      );

      await tester.pumpWidget(testApp(tabSessionStore: store));
      await settle(tester);

      expect(find.byKey(const ValueKey('document-tab-2')), findsOneWidget);
      expect(find.byKey(const ValueKey('document-tab-4')), findsOneWidget);
      // The tab that was active comes back active.
      expect(find.text('FIELD 1'), findsOneWidget);
      expect(find.text('HOME A'), findsNothing);
      expect(
        find.textContaining('Reopened 2 tabs from your last session'),
        findsWidgets,
      );

      await tester.tap(find.byKey(const ValueKey('document-tab-2')));
      await tester.pumpAndSettle();
      expect(find.text('HOME A'), findsOneWidget);
      expect(find.text('HOME B'), findsOneWidget);

      // A new tab never reuses a restored tab's number.
      await tester.tap(find.byTooltip('New tab'));
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('document-tab-5')), findsOneWidget);
    });

    testWidgets('skips a tab whose file is gone and says so', (tester) async {
      await bigWindow(tester);
      final store = TabSessionStore(path: '${temp.path}/tabs.json');
      final home = csv('Home', ['HOME A']);
      await tester.runAsync(
        () => store.save(
          TabSession(
            activeId: 1,
            tabs: [
              SavedTab(id: 1, label: 'Home', libraryPath: home),
              SavedTab(
                id: 2,
                label: 'Old list',
                libraryPath: '${temp.path}/deleted.csv',
              ),
            ],
          ),
        ),
      );

      await tester.pumpWidget(testApp(tabSessionStore: store));
      await settle(tester);

      expect(find.text('HOME A'), findsOneWidget);
      // One document left: no tab strip.
      expect(find.byKey(const ValueKey('document-tab-1')), findsNothing);
      expect(find.textContaining("Couldn't reopen Old list"), findsOneWidget);
    });

    testWidgets('does not reopen tabs when that is turned off', (tester) async {
      await bigWindow(tester);
      final store = TabSessionStore(path: '${temp.path}/tabs.json');
      final home = csv('Home', ['HOME A']);
      await tester.runAsync(
        () => store.save(
          TabSession(
            reopen: false,
            tabs: [SavedTab(id: 1, label: 'Home', libraryPath: home)],
          ),
        ),
      );

      await tester.pumpWidget(testApp(tabSessionStore: store));
      await settle(tester);

      expect(find.text('HOME A'), findsNothing);
      expect(find.text('What would you like to do?'), findsOneWidget);
    });

    testWidgets('the tab menu turns reopening off', (tester) async {
      await bigWindow(tester);
      final store = TabSessionStore(path: '${temp.path}/tabs.json');
      await tester.pumpWidget(testApp(tabSessionStore: store));
      await settle(tester);
      await openGmrsStarter(tester);
      await tester.tap(find.text('New'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('New tab'));
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const ValueKey('tab-options')));
      await tester.pumpAndSettle();
      await tester.tap(
        find.byKey(const ValueKey('reopen-tabs-at-startup')).first,
      );
      await settle(tester);

      final session = await tester.runAsync(store.load);
      expect(session!.reopen, isFalse);
    });

    testWidgets('quitting saves which tab was active', (tester) async {
      await bigWindow(tester);
      final store = TabSessionStore(path: '${temp.path}/tabs.json');
      final home = csv('Home', ['HOME A']);
      final field = csv('Field', ['FIELD 1']);
      await tester.runAsync(
        () => store.save(
          TabSession(
            activeId: 2,
            tabs: [
              SavedTab(id: 1, label: 'Home', libraryPath: home),
              SavedTab(id: 2, label: 'Field', libraryPath: field),
            ],
          ),
        ),
      );
      await tester.pumpWidget(testApp(tabSessionStore: store));
      await settle(tester);
      await tester.tap(find.byKey(const ValueKey('document-tab-1')));
      await tester.pumpAndSettle();

      late ui.AppExitResponse response;
      await tester.runAsync(() async {
        response = await tester.binding.handleRequestAppExit();
      });
      await tester.pumpAndSettle();

      expect(response, ui.AppExitResponse.exit);
      final session = await tester.runAsync(store.load);
      expect(session!.activeId, 1);
      expect(session.tabs.map((tab) => tab.libraryPath), [home, field]);
    });

    testWidgets('quitting with unsaved changes asks first', (tester) async {
      await bigWindow(tester);
      await tester.pumpWidget(
        testApp(
          tabSessionStore: TabSessionStore(path: '${temp.path}/tabs.json'),
        ),
      );
      await settle(tester);
      await openGmrsStarter(tester);
      final gesture = await tester.startGesture(
        tester.getCenter(find.text('GMRS 1')),
        buttons: kSecondaryMouseButton,
      );
      await tester.pump();
      await gesture.up();
      await tester.pumpAndSettle();
      await tester.tap(find.text('Duplicate').last);
      await tester.pumpAndSettle();

      var exit = tester.binding.handleRequestAppExit();
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('quit-confirmation')), findsOneWidget);
      expect(find.textContaining('unsaved changes'), findsOneWidget);
      await tester.tap(find.text('Keep working'));
      await tester.pumpAndSettle();
      expect(await exit, ui.AppExitResponse.cancel);

      exit = tester.binding.handleRequestAppExit();
      await tester.pumpAndSettle();
      await tester.tap(find.text('Quit anyway'));
      await settle(tester);
      expect(await exit, ui.AppExitResponse.exit);
    });
  });

  testWidgets('right-click can copy and paste a channel row', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    var gesture = await tester.startGesture(
      tester.getCenter(find.text('GMRS 1')),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Copy'));
    await tester.pumpAndSettle();

    gesture = await tester.startGesture(
      tester.getCenter(find.text('GMRS 2')),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Paste'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Overwrite channel'));
    await tester.pumpAndSettle();

    expect(find.text('GMRS 1'), findsNWidgets(2));
  });

  testWidgets('right-click can copy and paste a selected channel block', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    await tester.tap(find.text('GMRS 1').first);
    await tester.pump();
    await tester.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
    await tester.tap(find.text('GMRS 3').first);
    await tester.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
    await tester.pump();
    expect(find.text('Edit 3 selected'), findsOneWidget);

    var gesture = await tester.startGesture(
      tester.getCenter(find.text('GMRS 3').first),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Copy 3 channels'));
    await tester.pumpAndSettle();

    gesture = await tester.startGesture(
      tester.getCenter(find.text('GMRS 5').first),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Paste 3 channels'));
    await tester.pumpAndSettle();

    expect(find.text('Overwrite 3 channels?'), findsOneWidget);
    await tester.tap(find.text('Overwrite channels'));
    await tester.pumpAndSettle();

    expect(find.text('GMRS 1'), findsNWidgets(2));
    expect(find.text('GMRS 2'), findsNWidgets(2));
    expect(find.text('GMRS 3'), findsNWidgets(2));
    expect(find.text('Edit 3 selected'), findsOneWidget);
  });

  testWidgets('pasting onto a selected block starts at its first row', (
    tester,
  ) async {
    // 2026-12-18 RT97L report (mailbox UID 1562): rows 1-3 selected and a
    // right-click on row 3 pasted into rows 3-5.
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    Future<void> selectRange(String first, String last) async {
      await tester.tap(find.text(first).first);
      await tester.pump();
      await tester.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
      await tester.tap(find.text(last).first);
      await tester.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
      await tester.pump();
    }

    Future<void> rightClickAndChoose(String row, String action) async {
      final gesture = await tester.startGesture(
        tester.getCenter(find.text(row).first),
        buttons: kSecondaryMouseButton,
      );
      await tester.pump();
      await gesture.up();
      await tester.pumpAndSettle();
      await tester.tap(find.text(action));
      await tester.pumpAndSettle();
    }

    await selectRange('GMRS 1', 'GMRS 3');
    await rightClickAndChoose('GMRS 3', 'Copy 3 channels');

    await selectRange('GMRS 4', 'GMRS 6');
    expect(find.text('Edit 3 selected'), findsOneWidget);
    await rightClickAndChoose('GMRS 6', 'Paste 3 channels');
    await tester.tap(find.text('Overwrite channels'));
    await tester.pumpAndSettle();

    expect(find.text('GMRS 1'), findsNWidgets(2));
    expect(find.text('GMRS 3'), findsNWidgets(2));
    expect(find.text('GMRS 4'), findsNothing);
    expect(find.text('GMRS 6'), findsNothing);
    expect(find.text('GMRS 7'), findsOneWidget);
  });

  testWidgets('right-click cut clears and copies a selected channel block', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    await tester.tap(find.text('GMRS 1').first);
    await tester.pump();
    await tester.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
    await tester.tap(find.text('GMRS 2').first);
    await tester.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
    await tester.pump();

    final gesture = await tester.startGesture(
      tester.getCenter(find.text('GMRS 2').first),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Cut 2 channels'));
    await tester.pumpAndSettle();

    expect(find.text('GMRS 1'), findsNothing);
    expect(find.text('GMRS 2'), findsNothing);
  });

  testWidgets('right-click can clear a channel row', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    final gesture = await tester.startGesture(
      tester.getCenter(find.text('GMRS 1')),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Clear channel'));
    await tester.pumpAndSettle();

    expect(find.text('GMRS 1'), findsNothing);
  });

  testWidgets('right-click can clear all selected channels', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    await tester.tap(find.text('GMRS 1').first);
    await tester.pump();
    await tester.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
    await tester.tap(find.text('GMRS 3').first);
    await tester.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
    await tester.pump();
    expect(find.text('Edit 3 selected'), findsOneWidget);
    expect(
      find.byKey(const ValueKey('clear-selected-channels')),
      findsOneWidget,
    );

    final gesture = await tester.startGesture(
      tester.getCenter(find.text('GMRS 3').first),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Clear 3 selected channels'));
    await tester.pumpAndSettle();

    expect(find.text('GMRS 1'), findsNothing);
    expect(find.text('GMRS 2'), findsNothing);
    expect(find.text('GMRS 3'), findsNothing);
    expect(find.text('GMRS 4'), findsOneWidget);
    expect(find.textContaining('Cleared 3 channels'), findsOneWidget);
  });

  testWidgets('toolbar can clear all selected channels', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    await tester.tap(find.text('GMRS 1').first);
    await tester.pump();
    await tester.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
    await tester.tap(find.text('GMRS 2').first);
    await tester.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
    await tester.pump();

    await tester.tap(find.byKey(const ValueKey('clear-selected-channels')));
    await tester.pumpAndSettle();

    expect(find.text('GMRS 1'), findsNothing);
    expect(find.text('GMRS 2'), findsNothing);
    expect(find.text('GMRS 3'), findsOneWidget);
    expect(find.textContaining('Cleared 2 channels'), findsOneWidget);
  });

  testWidgets('right-click cut clears the row in place and paste can move it', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    var gesture = await tester.startGesture(
      tester.getCenter(find.text('GMRS 1')),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Cut'));
    await tester.pumpAndSettle();

    expect(find.text('GMRS 1'), findsNothing);
    expect(find.text('GMRS 2'), findsOneWidget);

    gesture = await tester.startGesture(
      tester.getCenter(find.text('GMRS 2')),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Paste'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Overwrite channel'));
    await tester.pumpAndSettle();

    expect(find.text('GMRS 1'), findsOneWidget);
    expect(find.text('GMRS 2'), findsNothing);
  });

  testWidgets('deleting a channel requires confirmation', (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);
    await tester.tap(find.text('GMRS 1').first);
    await tester.pump(const Duration(milliseconds: 50));
    await tester.tap(find.text('GMRS 1').first);
    await tester.pumpAndSettle();

    await tester.tap(find.byTooltip('Delete channel'));
    await tester.pumpAndSettle();
    expect(find.text('Delete channel 1?'), findsOneWidget);

    await tester.tap(
      find.descendant(
        of: find.byType(AlertDialog),
        matching: find.text('Cancel'),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Channel details'), findsOneWidget);
    expect(find.text('GMRS 1'), findsWidgets);

    await tester.tap(find.byTooltip('Delete channel'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Delete channel'));
    await tester.pumpAndSettle();
    expect(find.text('Channel details'), findsNothing);
    expect(find.text('GMRS 1'), findsNothing);
  });

  testWidgets('empty memory slots can be shown and filled in place', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    await tester.tap(find.text('GMRS 3').first);
    await tester.pump(const Duration(milliseconds: 50));
    await tester.tap(find.text('GMRS 3').first);
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Delete channel'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Delete channel'));
    await tester.pumpAndSettle();

    final emptySlot = find.byKey(const ValueKey('channel-slot-3'));
    expect(emptySlot, findsNothing);

    await tester.tap(find.byKey(const ValueKey('show-empty-slots-toggle')));
    await tester.pumpAndSettle();

    expect(emptySlot, findsOneWidget);
    expect(find.text('Empty slot'), findsOneWidget);

    await tester.tap(emptySlot);
    await tester.pump(const Duration(milliseconds: 50));
    await tester.tap(emptySlot);
    await tester.pumpAndSettle();

    expect(find.text('Channel details'), findsOneWidget);
    expect(find.byTooltip('Delete channel'), findsNothing);
    expect(find.text('NEW 3'), findsOneWidget);

    await tester.tap(find.text('Save channel'));
    await tester.pumpAndSettle();

    expect(emptySlot, findsOneWidget);
    expect(find.text('NEW 3'), findsWidgets);
  });

  testWidgets('channels can be dragged into empty memory slots', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    await tester.tap(find.text('GMRS 3').first);
    await tester.pump(const Duration(milliseconds: 50));
    await tester.tap(find.text('GMRS 3').first);
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Delete channel'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Delete channel'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('show-empty-slots-toggle')));
    await tester.pumpAndSettle();

    final source = find.descendant(
      of: find.byKey(const ValueKey('channel-slot-4')),
      matching: find.byTooltip('Drag to rearrange channel'),
    );
    final target = find.byKey(const ValueKey('channel-slot-3'));
    final gesture = await tester.startGesture(tester.getCenter(source));
    await tester.pump();
    await gesture.moveTo(tester.getCenter(target));
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();

    expect(find.text('Moved GMRS 4 to channel 3'), findsOneWidget);
    expect(
      find.descendant(of: target, matching: find.text('GMRS 4')),
      findsOneWidget,
    );
    expect(
      find.descendant(of: target, matching: find.text('Empty slot')),
      findsNothing,
    );
    expect(
      find.descendant(
        of: find.byKey(const ValueKey('channel-slot-4')),
        matching: find.text('Empty slot'),
      ),
      findsOneWidget,
    );
  });

  testWidgets('empty slots can be inserted and removed without dragging', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await openGmrsStarter(tester);

    var gesture = await tester.startGesture(
      tester.getCenter(find.text('GMRS 2')),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Insert empty slot before'));
    await tester.pumpAndSettle();

    expect(
      find.descendant(
        of: find.byKey(const ValueKey('channel-slot-3')),
        matching: find.text('GMRS 2'),
      ),
      findsOneWidget,
    );
    expect(find.byKey(const ValueKey('channel-slot-2')), findsNothing);
    expect(
      find.text('Inserted an empty slot before channel 2'),
      findsOneWidget,
    );

    await tester.tap(find.byKey(const ValueKey('show-empty-slots-toggle')));
    await tester.pumpAndSettle();
    final emptySlot = find.byKey(const ValueKey('channel-slot-2'));
    expect(
      find.descendant(of: emptySlot, matching: find.text('Empty slot')),
      findsOneWidget,
    );

    gesture = await tester.startGesture(
      tester.getCenter(emptySlot),
      buttons: kSecondaryMouseButton,
    );
    await tester.pump();
    await gesture.up();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Remove empty slot'));
    await tester.pumpAndSettle();

    expect(
      find.descendant(of: emptySlot, matching: find.text('GMRS 2')),
      findsOneWidget,
    );
    expect(find.text('Empty slot'), findsNothing);
  });

  testWidgets('welcome screen fits the default macOS window', (tester) async {
    tester.view.physicalSize = const Size(800, 600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(find.text('What would you like to do?'), findsOneWidget);
  });

  testWidgets('About screen preserves CHIRP attribution and license notice', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1200, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await tester.tap(find.text('About & licenses'));
    await tester.pumpAndSettle();

    expect(find.text('CHIRP compatibility layer'), findsOneWidget);
    expect(find.textContaining('GNU General Public License'), findsOneWidget);
    expect(
      find.textContaining('available for incorporation into upstream CHIRP'),
      findsOneWidget,
    );
    expect(find.textContaining('WITHOUT ANY WARRANTY'), findsOneWidget);
    expect(
      find.textContaining('https://github.com/ricktek954/newchirp'),
      findsOneWidget,
    );
    expect(find.text('View complete licenses'), findsOneWidget);
    expect(find.textContaining('not affiliated with'), findsOneWidget);
    expect(find.text('New'), findsNothing);
    expect(find.text('Open channel file'), findsNothing);
    expect(
      find.textContaining('Rick Lopez · Lead Programmer'),
      findsNWidgets(2),
    );
    expect(find.textContaining('rick@newchirp.net'), findsNWidgets(2));
    expect(find.textContaining('Randolpho Cafe · Contributor'), findsOneWidget);
    expect(find.textContaining('[redacted-email]'), findsOneWidget);
  });

  testWidgets('sidebar always shows a link to the website', (tester) async {
    // Shorter than the default macOS window.
    tester.view.physicalSize = const Size(800, 540);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    final link = find.byKey(const Key('website-link'));
    for (final page in ['Channel library', 'About & licenses']) {
      await tester.ensureVisible(find.text(page).first);
      await tester.tap(find.text(page).first);
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(
        find.descendant(of: link, matching: find.text('newchirp.net')),
        findsOneWidget,
      );
    }
    expect(tester.widget<InkWell>(link).onTap, isNotNull);
    expect(isAllowedDownloadUrl(officialWebsiteUrl), isTrue);
    expect(trustedDownloadUrl(officialWebsiteUrl), officialWebsiteUrl);
  });

  testWidgets('frequency reference is available from the sidebar', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    await tester.tap(find.text('Frequency reference'));
    await tester.pumpAndSettle();

    expect(find.text('Frequency Reference'), findsOneWidget);
    expect(find.text('GMRS & FRS Frequency Reference'), findsOneWidget);
    expect(find.text('462.5625'), findsOneWidget);
    expect(find.text('Repeater Pairs (GMRS Only)'), findsOneWidget);
    expect(find.text('467.5500'), findsOneWidget);
    expect(find.text('New'), findsNothing);
    expect(find.text('Open channel file'), findsNothing);
    expect(find.text('Print'), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('frequency-plan-marine-vhf')));
    await tester.pumpAndSettle();
    expect(find.text('International Marine VHF'), findsNWidgets(2));
    expect(find.text('156.800'), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('frequency-plan-cb-27')));
    await tester.pumpAndSettle();
    expect(find.text('27 MHz CB'), findsNWidgets(2));
    expect(find.text('27.60125'), findsOneWidget);

    await tester.tap(
      find.byKey(const ValueKey('frequency-plan-australia-uhf-cb')),
    );
    await tester.pumpAndSettle();
    expect(find.text('Australian UHF CB'), findsNWidgets(2));
    expect(find.text('476.4625'), findsOneWidget);
  });

  testWidgets('bundled serial backend loads the CHIRP radio catalog', (
    tester,
  ) async {
    await tester.pumpWidget(testApp());
    await tester.pumpAndSettle();
    final source = requireChirpSourceForTests();
    final models = await tester.runAsync(
      () => RadioBridge(sourcePath: source).models(),
    );
    final instructions = await tester.runAsync(
      () => RadioBridge(sourcePath: source).instructions('Baofeng_UV-5R_Mini'),
    );

    expect(models, contains('Baofeng_UV-5R'));
    expect(models, contains('Yaesu_FT-60'));
    expect(instructions?.experimental, contains('beta version'));
    expect(instructions?.preDownload, contains('Turn off your radio'));
    expect(instructions?.writeDisabled, isFalse);
    // Read-only drivers say so before a write starts (RT-950 Pro report).
    final readOnly = await tester.runAsync(
      () => RadioBridge(
        sourcePath: source,
        newDriversPath: '${Directory.current.path}/drivers',
      ).instructions('Radtel_RT-860'),
    );
    expect(readOnly?.writeDisabled, isTrue);

    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pumpAndSettle();
  });
}
