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

  testWidgets('a fixed zone names the channels it holds', (tester) async {
    // GM-30 Plus: ten fixed 100-channel zones (mailbox UID 1740).
    final zones = RadioMappingModel(
      index: 0,
      name: 'Zones',
      editable: false,
      multiple: false,
      mappings: [
        for (var zone = 1; zone <= 10; zone++)
          RadioMappingEntry(
            index: '$zone',
            name: 'Zone $zone',
            channelLocations: [
              for (var c = (zone - 1) * 100 + 1; c <= zone * 100; c++) c,
            ],
            nameEditable: false,
          ),
      ],
    );
    await _showDialog(tester, model: zones);

    expect(
      find.textContaining(
        'Zone 1 is fixed by the radio: it holds channels 1–100',
      ),
      findsOneWidget,
    );
    await tester.tap(find.text('Zone 2').first);
    await tester.pumpAndSettle();
    expect(find.textContaining('it holds channels 101–200'), findsOneWidget);
  });

  group('Shift-click', () {
    RadioMappingModel zones({
      bool multiple = true,
      List<int> first = const [],
      List<int> second = const [],
    }) => RadioMappingModel(
      index: 0,
      name: 'Zones',
      editable: true,
      multiple: multiple,
      mappings: [
        RadioMappingEntry(
          index: '1',
          name: 'One',
          channelLocations: first,
          nameEditable: true,
        ),
        RadioMappingEntry(
          index: '2',
          name: 'Two',
          channelLocations: second,
          nameEditable: true,
        ),
      ],
    );
    final channels = [
      for (var n = 1; n <= 8; n++)
        RadioChannel(
          location: n,
          name: n.isEven ? 'EVEN$n' : 'ODD$n',
          frequency: 146.0 + n / 100,
        ),
    ];
    Future<void> click(
      WidgetTester tester,
      int n, {
      bool shift = false,
      bool up = false,
    }) async {
      if (shift) await tester.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
      final row = find.byKey(ValueKey('radio-mapping-channel-$n'));
      if (row.evaluate().isEmpty) {
        await tester.scrollUntilVisible(
          row,
          up ? -40 : 40,
          scrollable: find.descendant(
            of: find.byType(Card),
            matching: find.byType(Scrollable),
          ),
        );
      }
      await tester.ensureVisible(row);
      await tester.pump();
      await tester.tap(row);
      await tester.pump();
      if (shift) await tester.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
    }

    Future<List<List<int>>> apply(WidgetTester tester, _DialogResult r) async {
      await tester.tap(find.byKey(const ValueKey('apply-radio-mappings')));
      await tester.pumpAndSettle();
      return [for (final m in r.value!.single.mappings) m.channelLocations];
    }

    testWidgets('adds every channel in between', (tester) async {
      final r = await _showDialog(tester, model: zones(), channels: channels);
      await click(tester, 2);
      await click(tester, 6, shift: true);
      expect((await apply(tester, r))[0], [2, 3, 4, 5, 6]);
    });

    testWidgets('works upwards and keeps channels already in the zone', (
      tester,
    ) async {
      final r = await _showDialog(
        tester,
        model: zones(first: [4]),
        channels: channels,
      );
      await click(tester, 6);
      await click(tester, 3, shift: true, up: true);
      expect((await apply(tester, r))[0].toSet(), {3, 4, 5, 6});
    });

    testWidgets('clears a range after the first is unticked', (tester) async {
      final r = await _showDialog(
        tester,
        model: zones(first: [1, 2, 3, 4, 5]),
        channels: channels,
      );
      await click(tester, 2);
      await click(tester, 4, shift: true);
      expect((await apply(tester, r))[0], [1, 5]);
    });

    testWidgets('leaves channels hidden by the search alone', (tester) async {
      final r = await _showDialog(tester, model: zones(), channels: channels);
      await tester.enterText(
        find.byKey(const ValueKey('radio-mapping-channel-search')),
        'even',
      );
      await tester.pump();
      await click(tester, 2);
      await click(tester, 6, shift: true);
      expect((await apply(tester, r))[0], [2, 4, 6]);
    });

    testWidgets('moves channels when a radio allows one zone each', (
      tester,
    ) async {
      final r = await _showDialog(
        tester,
        model: zones(multiple: false, second: [3, 4, 8]),
        channels: channels,
      );
      await click(tester, 2);
      await click(tester, 5, shift: true);
      expect(await apply(tester, r), [
        [2, 3, 4, 5],
        [8],
      ]);
    });

    testWidgets('does not carry over to another zone', (tester) async {
      final r = await _showDialog(tester, model: zones(), channels: channels);
      await click(tester, 2);
      await tester.tap(find.text('Two'));
      await tester.pump();
      await click(tester, 6, shift: true);
      expect(await apply(tester, r), [
        [2],
        [6],
      ]);
    });
  });
}
