import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:newchirp/l10n/app_localizations.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/models/radio_channel.dart';
import 'package:newchirp/models/radio_mapping.dart';
import 'package:newchirp/widgets/radio_mapping_dialog.dart';

const _dm32Zones = RadioMappingModel(
  index: 0,
  name: 'Zones',
  editable: true,
  multiple: true,
  mappings: [
    RadioMappingEntry(
      index: '1',
      name: 'Analog',
      channelLocations: [1],
      nameEditable: true,
    ),
    RadioMappingEntry(
      index: '2',
      name: 'Digital',
      channelLocations: [10],
      nameEditable: true,
    ),
    RadioMappingEntry(
      index: '3',
      name: 'New zone',
      channelLocations: [],
      nameEditable: true,
    ),
  ],
);

const _d75Locations = [3, 30, 33, 100, 101, 102, 103, 104, 105, 300, 345, 399];

const _d75Groups = RadioMappingModel(
  index: 0,
  name: 'Groups',
  editable: true,
  multiple: false,
  mappings: [
    RadioMappingEntry(
      index: '0',
      name: 'GRP-0',
      channelLocations: _d75Locations,
      nameEditable: true,
    ),
    RadioMappingEntry(
      index: '1',
      name: 'GRP-1',
      channelLocations: [],
      nameEditable: true,
    ),
  ],
);

final _d75Channels = [
  for (final location in _d75Locations)
    RadioChannel(
      location: location,
      name: 'CH $location',
      frequency: 146.0 + location / 1000,
    ),
];

// Few enough rows that the test window builds and shows them all
final _rangeChannels = [
  for (final location in [100, 101, 102, 103, 104, 105])
    RadioChannel(
      location: location,
      name: 'CH $location',
      frequency: 146.0 + location / 1000,
    ),
];

class _DialogResult {
  List<RadioMappingModel>? value;
}

Future<_DialogResult> _showDialog(
  WidgetTester tester, {
  RadioMappingModel model = _dm32Zones,
  List<RadioChannel>? channels,
}) async {
  final result = _DialogResult();
  await tester.binding.setSurfaceSize(const Size(1200, 900));
  addTearDown(() => tester.binding.setSurfaceSize(null));
  await tester.pumpWidget(
    MaterialApp(
      localizationsDelegates: AppLocalizations.localizationsDelegates,
      supportedLocales: AppLocalizations.supportedLocales,
      home: Scaffold(
        body: Builder(
          builder: (context) => FilledButton(
            onPressed: () async {
              result.value = await showDialog<List<RadioMappingModel>>(
                context: context,
                builder: (context) => RadioMappingDialog(
                  models: [model],
                  channels:
                      channels ??
                      [
                        RadioChannel(
                          location: 1,
                          name: 'Local',
                          frequency: 146.52,
                        ),
                        RadioChannel(
                          location: 10,
                          name: 'DMR',
                          frequency: 444.0,
                          mode: 'DMR',
                        ),
                      ],
                  radioName: 'Baofeng DM-32UV',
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
  return result;
}

void main() {
  testWidgets('creates and names a zone from the spare entry', (tester) async {
    final captured = await _showDialog(tester);

    await tester.tap(find.text('New zone'));
    await tester.pump();
    await tester.enterText(
      find.byKey(const ValueKey('radio-mapping-name')),
      'Local',
    );
    await tester.tap(find.byKey(const ValueKey('radio-mapping-channel-10')));
    await tester.pump();
    await tester.tap(find.byKey(const ValueKey('apply-radio-mappings')));
    await tester.pumpAndSettle();

    expect(find.byType(RadioMappingDialog), findsNothing);
    final local = captured.value!.single.mappings[2];
    expect(local.name, 'Local');
    expect(local.channelLocations, [10]);
  });

  testWidgets('allows a channel in multiple zones', (tester) async {
    final captured = await _showDialog(tester);

    await tester.tap(find.text('New zone'));
    await tester.pump();
    await tester.enterText(
      find.byKey(const ValueKey('radio-mapping-name')),
      'Local',
    );
    await tester.tap(find.byKey(const ValueKey('radio-mapping-channel-1')));
    await tester.pump();
    await tester.tap(find.byKey(const ValueKey('apply-radio-mappings')));
    await tester.pumpAndSettle();

    expect(find.byType(RadioMappingDialog), findsNothing);
    expect(captured.value!.single.mappings[0].channelLocations, [1]);
    expect(captured.value!.single.mappings[2].channelLocations, [1]);
  });

  void useLargeWindow(WidgetTester tester) {
    tester.view.physicalSize = const Size(1600, 1200);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);
  }

  Finder channelTile(int location) =>
      find.byKey(ValueKey('radio-mapping-channel-$location'));

  Future<void> shiftTap(WidgetTester tester, Finder finder) async {
    await tester.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
    await tester.tap(finder);
    await tester.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
    await tester.pump();
  }

  Future<List<int>> applyAndReadGroup(
    WidgetTester tester,
    _DialogResult captured,
    int group,
  ) async {
    await tester.tap(find.byKey(const ValueKey('apply-radio-mappings')));
    await tester.pumpAndSettle();
    return [...captured.value!.single.mappings[group].channelLocations]..sort();
  }

  testWidgets('shift-click ticks every channel from the last click', (
    tester,
  ) async {
    useLargeWindow(tester);
    final captured = await _showDialog(
      tester,
      model: _d75Groups,
      channels: _rangeChannels,
    );
    await tester.tap(find.text('GRP-1'));
    await tester.pump();

    await tester.tap(channelTile(100));
    await tester.pump();
    await shiftTap(tester, channelTile(104));

    expect(await applyAndReadGroup(tester, captured, 1), [
      100,
      101,
      102,
      103,
      104,
    ]);
    expect(
      captured.value!.single.mappings[0].channelLocations,
      isNot(contains(102)),
    );
  });

  testWidgets('shift-click after unticking unticks the range', (tester) async {
    useLargeWindow(tester);
    final captured = await _showDialog(
      tester,
      model: _d75Groups,
      channels: _rangeChannels,
    );

    await tester.tap(channelTile(101));
    await tester.pump();
    await shiftTap(tester, channelTile(103));

    final remaining = await applyAndReadGroup(tester, captured, 0);
    expect(remaining, isNot(contains(101)));
    expect(remaining, isNot(contains(102)));
    expect(remaining, isNot(contains(103)));
    expect(remaining, containsAll([100, 104]));
  });

  testWidgets('percent or star in the search matches channel numbers', (
    tester,
  ) async {
    useLargeWindow(tester);
    await _showDialog(tester, model: _d75Groups, channels: _d75Channels);
    final search = find.byKey(const ValueKey('radio-mapping-channel-search'));

    await tester.enterText(search, '3%');
    await tester.pump();
    for (final location in [300, 345, 399]) {
      expect(channelTile(location), findsOneWidget);
    }
    for (final location in [3, 30, 33, 100]) {
      expect(channelTile(location), findsNothing);
    }

    await tester.enterText(search, '*5');
    await tester.pump();
    expect(channelTile(105), findsOneWidget);
    expect(channelTile(345), findsOneWidget);
    expect(channelTile(104), findsNothing);
  });

  testWidgets('search explains the channel number wildcard', (tester) async {
    await _showDialog(tester, model: _d75Groups, channels: _d75Channels);

    expect(find.textContaining('3* shows 300 to 399'), findsOneWidget);
  });

  testWidgets('arrow keys move through channels after a click', (tester) async {
    useLargeWindow(tester);
    final captured = await _showDialog(
      tester,
      model: _d75Groups,
      channels: _rangeChannels,
    );
    await tester.tap(find.text('GRP-1'));
    await tester.pump();

    await tester.tap(channelTile(100));
    await tester.pump();
    await tester.sendKeyEvent(LogicalKeyboardKey.arrowDown);
    await tester.pumpAndSettle();
    await tester.sendKeyEvent(LogicalKeyboardKey.space);
    await tester.pump();

    expect(await applyAndReadGroup(tester, captured, 1), [100, 101]);
  });
}
