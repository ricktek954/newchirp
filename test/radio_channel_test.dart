import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/models/radio_channel.dart';

RadioChannel channelAt(int location) =>
    RadioChannel(location: location, name: 'CH $location', frequency: 146.52);

void main() {
  group('receive-only write note', () {
    RadioChannel at(int location, double mhz, String duplex) => RadioChannel(
      location: location,
      name: 'CH $location',
      frequency: mhz,
      duplex: duplex,
    );

    test('names receive-only channels so a PTT beep is expected', () {
      final note = receiveOnlyWriteNote([
        at(1, 156.8, 'off'),
        at(2, 156.45, 'off'),
        at(3, 146.52, ''),
      ], (location) => '$location');
      expect(note, startsWith('2 channels are receive-only'));
      expect(note, contains(': 1, 2.'));
      expect(note, contains('beep and not transmit'));
    });

    test('is empty when every channel can transmit', () {
      expect(
        receiveOnlyWriteNote([
          at(1, 156.8, ''),
          at(2, 147.0, '+'),
        ], (location) => '$location'),
        isEmpty,
      );
    });

    test('summarises long lists', () {
      final note = receiveOnlyWriteNote([
        for (var i = 1; i <= 7; i++) at(i, 156.8, 'off'),
      ], (location) => '$location');
      expect(note, contains('1, 2, 3, 4, 5 and 2 more'));
    });
  });

  test('upload filtering removes channels outside radio bounds', () {
    final channels = [channelAt(1), channelAt(200), channelAt(542)];

    final writable = compatibleChannelsForUpload(
      channels,
      (channel) => channel.validate(minimumLocation: 1, maximumLocation: 199),
    );

    expect(writable.map((channel) => channel.location), [1]);
  });

  test('removing an empty slot clears the vacated highest location', () {
    final channels = [channelAt(100), channelAt(101)];

    final cleared = clearedLocationsAfterEmptySlotRemoval(
      channels: channels,
      clearedLocations: {90},
      location: 90,
    );

    expect(cleared, {101});
  });

  test('TSQL exposes one shared CTCSS tone in both directions', () {
    final channel = RadioChannel(
      location: 1,
      name: 'TSQL',
      frequency: 462.575,
      tone: 'TSQL',
      txTone: 88.5,
      rxTone: 141.3,
    );

    expect(hasSharedCtcssTone(channel), isTrue);
    expect(effectiveTransmitCtcssTone(channel), 141.3);
    expect(effectiveReceiveCtcssTone(channel), 141.3);

    channel
      ..tone = 'Cross'
      ..crossMode = 'Tone->Tone'
      ..txTone = 100
      ..rxTone = 123;
    expect(hasSharedCtcssTone(channel), isFalse);
    expect(effectiveTransmitCtcssTone(channel), 100);
    expect(effectiveReceiveCtcssTone(channel), 123);
  });

  test('transmit power is hidden when transmit is disabled', () {
    final channel = RadioChannel(location: 1, name: 'AIR', frequency: 120);

    expect(
      shouldShowTransmitPower(
        channel: channel,
        availablePowers: const ['Low', 'Mid', 'High'],
      ),
      isTrue,
    );
    channel.duplex = 'off';
    expect(
      shouldShowTransmitPower(
        channel: channel,
        availablePowers: const ['Low', 'Mid', 'High'],
      ),
      isFalse,
    );
    expect(
      shouldShowTransmitPower(
        channel: RadioChannel(location: 2, name: 'VHF', frequency: 146.52),
        availablePowers: const [],
      ),
      isFalse,
    );
  });

  test('name validation respects the actual radio limit', () {
    final repeater = RadioChannel(
      location: 215,
      name: 'Barrio El Remanso',
      frequency: 145.135,
    );
    expect(repeater.validate(maximumNameLength: 30), isEmpty);
    expect(
      repeater.validate(maximumNameLength: 16).single,
      contains('at most 16'),
    );
    repeater.name = List.filled(31, 'X').join();
    expect(
      repeater.validate(maximumNameLength: 30).single,
      contains('at most 30'),
    );
  });
  test('Midland MXT295 shows Midland channel numbers', () {
    expect(channelNumberLabel('Baofeng_UV-5R', 16), '16');
    expect(showsMidlandChannelNumbers('Baofeng_UV-5R'), isFalse);
    expect(showsMidlandChannelNumbers(midlandMxt295Model), isTrue);
    expect(channelNumberLabel(midlandMxt295Model, 1), '1');
    expect(channelNumberLabel(midlandMxt295Model, 15), '15');
    expect(channelNumberLabel(midlandMxt295Model, 16), 'RPTR 15');
    expect(channelNumberLabel(midlandMxt295Model, 17), '16');
    expect(channelNumberLabel(midlandMxt295Model, 18), 'RPTR 16');
    expect(channelNumberLabel(midlandMxt295Model, 19), '17');
    expect(channelNumberLabel(midlandMxt295Model, 29), '22');
    expect(channelNumberLabel(midlandMxt295Model, 30), 'RPTR 22');
    expect(channelNumberLabel(midlandMxt295Model, 31), '23');
    expect(channelNumberLabel(midlandMxt295Model, 107), '99');
    expect(channelNumberLabel(midlandMxt295Model, 0), '0');
  });

  test('Midland repeater rows reset to the plain GMRS repeater', () {
    expect(isMidlandRepeaterRow('Baofeng_UV-5R', 16), isFalse);
    expect(isMidlandRepeaterRow(midlandMxt295Model, 15), isFalse);
    expect(isMidlandRepeaterRow(midlandMxt295Model, 17), isFalse);
    expect(isMidlandRepeaterRow(midlandMxt295Model, 31), isFalse);
    expect(isMidlandRepeaterRow(midlandMxt295Model, 16), isTrue);
    expect(isMidlandRepeaterRow(midlandMxt295Model, 30), isTrue);
    expect(midlandRepeaterRxMhz[16], 462.550);
    expect(midlandRepeaterRxMhz[30], 462.725);

    final row = RadioChannel(
      location: 24,
      name: 'CALICO',
      frequency: 146.52,
      duplex: '',
      skip: '',
      power: 'Low',
    );
    row.restorePlainMidlandRepeater();
    expect(row.cleared, isFalse);
    expect(row.name, isEmpty);
    expect(row.frequency, 462.650);
    expect(row.duplex, '+');
    expect(row.offset, 5);
    expect(row.tone, isEmpty);
    expect(row.mode, 'FM');
    expect(row.step, 12.5);
    expect(row.skip, 'S');
    expect(row.power, 'High');

    final normal = channelAt(17);
    normal.restorePlainMidlandRepeater();
    expect(normal.name, 'CH 17');
    expect(normal.frequency, 146.52);
  });

  test('MXT295 channels 1 through 22 stay on legal GMRS values', () {
    expect(midlandFixedRxHz(1), 462562500);
    expect(midlandFixedRxHz(7), 462712500);
    expect(midlandFixedRxHz(8), 467562500);
    expect(midlandFixedRxHz(14), 467712500);
    expect(midlandFixedRxHz(15), 462550000);
    expect(midlandFixedRxHz(16), 462550000);
    expect(midlandFixedRxHz(17), 462575000);
    expect(midlandFixedRxHz(29), 462725000);
    expect(midlandFixedRxHz(30), 462725000);
    expect(midlandFixedRxHz(31), isNull);
    expect(mhzLabelFromHz(462562500), '462.562500');

    for (var slot = 1; slot <= 30; slot++) {
      final row = RadioChannel(
        location: slot,
        name: 'CH',
        frequency: 146.52,
        duplex: isMidlandRepeaterRow(midlandMxt295Model, slot) ? '+' : '',
        offset: 0.6,
      );
      row.prepareMxt295Editor();
      expect(
        midlandGmrsIssues(midlandMxt295Model, row),
        isEmpty,
        reason: 'slot $slot',
      );
      expect((row.frequency * 1000000).round(), midlandFixedRxHz(slot));
    }

    final receiveOnly = RadioChannel(
      location: 8,
      name: 'GMRS 8',
      frequency: 467.5625,
      duplex: '',
      offset: 0,
    );
    expect(
      midlandGmrsIssues(midlandMxt295Model, receiveOnly).join('\n'),
      contains('Duplex stays off'),
    );
    expect(midlandDuplexIsLocked(1), isTrue);
    expect(midlandDuplexChoices(1, ''), {'': 'Simplex'});
    expect(midlandDuplexIsLocked(8), isTrue);
    expect(midlandDuplexChoices(8, 'off'), {'off': 'off'});
    final simplexOnly = RadioChannel(
      location: 3,
      name: 'GMRS 3',
      frequency: 462.6125,
      duplex: 'off',
      offset: 0,
    );
    simplexOnly.prepareMxt295Editor();
    expect(simplexOnly.duplex, '');
    expect(simplexOnly.offset, 0);
    expect(gmrsChannelMenuLabel(1), 'GMRS Channel 1, 462.562500');
    expect(gmrsChannelMenuLabel(16), 'GMRS Channel 16, 462.575000');
    expect(
      midlandReceiveChannelChoices(31, 462.575),
      containsPair('16', 'GMRS Channel 16, 462.575000'),
    );
    expect(midlandReceiveChannelChoices(31, 462.575).length, 22);
    expect(midlandReceiveChannelValue(31, 0), isEmpty);
    expect(midlandReceiveChannelChoices(31, 0).keys.first, isEmpty);
    expect(midlandReceiveChannelValue(31, 146.52), isEmpty);
    expect(midlandReceiveChannelIsLocked(1), isTrue);
    expect(midlandReceiveChannelIsLocked(31), isFalse);
    receiveOnly.prepareMxt295Editor();
    expect(receiveOnly.duplex, 'off');
    expect(receiveOnly.offset, 0);
    expect(receiveOnly.validate(radioModel: midlandMxt295Model), isEmpty);

    final repeater = RadioChannel(
      location: 16,
      name: 'HIDESERT',
      frequency: 462.55,
      duplex: '-',
      offset: 5,
    );
    expect(midlandDuplexIsLocked(16), isTrue);
    repeater.prepareMxt295Editor();
    expect(repeater.duplex, '+');
    expect(repeater.offset, 5);
    expect(midlandGmrsIssues(midlandMxt295Model, repeater), isEmpty);

    final direct = RadioChannel(
      location: 15,
      name: 'GMRS 15',
      frequency: 462.55,
      duplex: 'split',
      offset: 467.55,
    );
    direct.prepareMxt295Editor();
    expect(direct.duplex, 'split');
    expect(
      midlandGmrsIssues(midlandMxt295Model, direct).join('\n'),
      contains('only allows simplex'),
    );
    expect(midlandDuplexChoices(15, 'split').keys, contains('split'));
    expect(midlandDuplexIsLocked(15), isFalse);

    final extra = RadioChannel(
      location: 38,
      name: 'BIKE03',
      frequency: 462.6125,
      duplex: '+',
      offset: 5,
    );
    expect(
      midlandGmrsIssues(midlandMxt295Model, extra).join('\n'),
      contains('stay simplex'),
    );
    extra.duplex = '';
    extra.offset = 0;
    expect(midlandGmrsIssues(midlandMxt295Model, extra), isEmpty);

    final picked = RadioChannel(location: 31, name: 'NEW', frequency: 146.52);
    picked.useGmrsReceiveChannel(16);
    expect(picked.frequency, 462.575);
    expect(picked.duplex, isEmpty);
    expect(picked.offset, 0);
    expect(midlandCanSelectOffset(31, picked.frequency), isTrue);
    picked.useGmrsReceiveChannel(4);
    expect(picked.duplex, isEmpty);
    expect(picked.offset, 0);
    expect(midlandDuplexIsLocked(31, frequencyMhz: picked.frequency), isTrue);
    expect(midlandCanSelectOffset(31, picked.frequency), isFalse);
    expect(midlandReceiveChannelValue(31, picked.frequency), '4');

    final otherRadio = channelAt(8);
    otherRadio.duplex = '';
    expect(midlandGmrsIssues('Baofeng_UV-5R', otherRadio), isEmpty);
    expect(otherRadio.validate(radioModel: 'Baofeng_UV-5R'), isEmpty);
  });

  test('scan codes use the same words in the list and the editor', () {
    expect(scanLabel(''), 'Include');
    expect(scanLabel('S'), 'Skip');
    expect(scanLabel('P'), 'Priority');
    expect(scanLabel('X'), 'X');
    expect(scanChoices(const ['', 'S']), {'': 'Include', 'S': 'Skip'});
    expect(scanChoices(null).keys.toList(), ['', 'S', 'P']);
  });

  test('provides the standard DTCS code set without a radio image', () {
    expect(standardDtcsCodes, hasLength(104));
    expect(standardDtcsCodes.first, 23);
    expect(standardDtcsCodes.last, 754);
    expect(standardDtcsCodes, containsAll([25, 131, 431, 732]));
  });

  test('next channel location stays within radio memory bounds', () {
    expect(
      RadioChannel.nextAvailableLocation(const [], minimum: 1, maximum: 199),
      1,
    );
    expect(
      RadioChannel.nextAvailableLocation(
        [channelAt(1), channelAt(2), channelAt(150)],
        minimum: 1,
        maximum: 199,
      ),
      151,
    );
    expect(
      RadioChannel.nextAvailableLocation(
        [channelAt(1), channelAt(2), channelAt(199)],
        minimum: 1,
        maximum: 199,
      ),
      3,
    );
    expect(
      RadioChannel.nextAvailableLocation(
        [channelAt(0), channelAt(2)],
        minimum: 0,
        maximum: 2,
      ),
      1,
    );
  });

  test('next channel location reports a full radio', () {
    expect(
      RadioChannel.nextAvailableLocation(
        [channelAt(1), channelAt(2), channelAt(3)],
        minimum: 1,
        maximum: 3,
      ),
      isNull,
    );
  });

  test('channel validation uses the selected radio memory bounds', () {
    expect(
      channelAt(200).validate(minimumLocation: 1, maximumLocation: 199),
      contains('Location must be between 1 and 199 for this radio.'),
    );
    expect(
      channelAt(107).validate(minimumLocation: 1, maximumLocation: 199),
      isEmpty,
    );
  });

  test('channel validation reports the selected radio name limit', () {
    final longName = RadioChannel(
      location: 60,
      name: 'TOO LONG FOR RADIO',
      frequency: 146.52,
    );

    expect(
      longName.validate(maximumNameLength: 12),
      contains(
        'Name is 18 characters; this radio allows at most 12. '
        'Shorten it before writing.',
      ),
    );
    expect(longName.validate(maximumNameLength: 30), isEmpty);
  });

  test('Uniden scanners do not shift slots', () {
    expect(supportsSlotShifting(unidenUbcd260dnModel), isFalse);
    expect(supportsSlotShifting('Yaesu_FTM-150R'), isTrue);
  });

  test('Uniden slot groups stop at bank borders', () {
    expect(slotGroupEnd(10, 1000, bankSize: 100), 100);
    expect(slotGroupEnd(100, 1000, bankSize: 100), 100);
    expect(slotGroupEnd(101, 1000, bankSize: 100), 200);
    expect(slotGroupStart(175, 1, bankSize: 100), 101);
    expect(slotGroupStart(5, 1, bankSize: 100), 1);
    expect(slotGroupEnd(10, 999), 999);
  });

  test('removing an empty slot leaves the next bank where it is', () {
    final channels = [
      for (final location in [1, 3, 101])
        RadioChannel(location: location, name: 'C$location', frequency: 145),
    ];

    final cleared = clearedLocationsAfterEmptySlotRemoval(
      channels: channels,
      clearedLocations: const {},
      location: 2,
      rangeEnd: slotGroupEnd(2, null, bankSize: 100),
    );

    expect(cleared, {3});
  });

  test('UBCD260DN channels show bank, channel and stored number', () {
    expect(channelNumberLabel(unidenUbcd260dnModel, 1), 'B1-01 (1)');
    expect(channelNumberLabel(unidenUbcd260dnModel, 207), 'B3-07 (207)');
    expect(channelNumberLabel(unidenUbcd260dnModel, 1000), 'B10-100 (1000)');
    expect(channelNumberLabel('Yaesu_FTM-150R', 505), '505');
  });

  test('frequency validation names the nearest supported tuning step', () {
    const uv5rSteps = [2.5, 5.0, 6.25, 10.0, 12.5, 20.0, 25.0, 50.0];
    final unsupported = RadioChannel(
      location: 1,
      name: 'BAD',
      frequency: 462.1245,
    );

    final issues = unsupported.validate(validTuningSteps: uv5rSteps);

    expect(issues, hasLength(1));
    expect(issues.single, contains('462.124500 MHz'));
    expect(issues.single, contains('462.125000 MHz'));
    expect(
      RadioChannel(
        location: 1,
        name: 'GOOD',
        frequency: 462.125,
      ).validate(validTuningSteps: uv5rSteps),
      isEmpty,
    );
    expect(
      unsupported.validate(validTuningSteps: uv5rSteps, hasTuningStep: false),
      isEmpty,
    );
  });

  test('frequency validation rejects channels outside the radio bands', () {
    const bands = [
      (startMhz: 108.0, endMhz: 136.0),
      (startMhz: 136.0, endMhz: 174.0),
      (startMhz: 200.0, endMhz: 260.0),
      (startMhz: 350.0, endMhz: 390.0),
      (startMhz: 400.0, endMhz: 520.0),
    ];
    final unsupported = RadioChannel(
      location: 4,
      name: '900',
      frequency: 927.525,
    );

    final issues = unsupported.validate(validBands: bands);

    expect(issues, hasLength(1));
    expect(issues.single, contains('927.525000 MHz'));
    expect(issues.single, contains('400.000-520.000 MHz'));
    expect(
      RadioChannel(
        location: 4,
        name: 'UHF',
        frequency: 462.5625,
      ).validate(validBands: bands),
      isEmpty,
    );
  });

  test('mode validation rejects modes the selected radio cannot use', () {
    final digital = RadioChannel(
      location: 1,
      name: 'FUSION',
      frequency: 146.52,
      mode: 'DN',
    );

    final issues = digital.validate(validModes: const ['FM', 'NFM']);

    expect(issues, hasLength(1));
    expect(issues.single, contains('Mode DN is not supported'));
    expect(issues.single, contains('FM, NFM'));

    digital.mode = 'FM';
    expect(digital.validate(validModes: const ['FM', 'NFM']), isEmpty);
  });

  test('tone validation rejects unsupported cross-tone repeaters', () {
    final repeater = RadioChannel(
      location: 15,
      name: 'CROSS',
      frequency: 146.94,
      tone: 'Cross',
      crossMode: 'Tone->Tone',
      txTone: 100,
      rxTone: 123,
    );

    final issues = repeater.validate(
      validToneModes: const ['', 'Tone', 'TSQL', 'DTCS'],
    );

    expect(issues, hasLength(1));
    expect(issues.single, contains('Tone mode Cross is not supported'));
    expect(issues.single, contains('Tone, TSQL, DTCS'));

    expect(
      repeater.validate(
        validToneModes: const ['', 'Tone', 'TSQL', 'DTCS', 'Cross'],
        validCrossModes: const ['Tone->Tone'],
      ),
      isEmpty,
    );

    repeater.crossMode = '';
    final missingCrossMode = repeater.validate(
      validToneModes: const ['', 'Tone', 'TSQL', 'DTCS', 'Cross'],
    );
    expect(missingCrossMode, hasLength(1));
    expect(missingCrossMode.single, 'Cross tone requires a cross mode.');
  });

  group('frequencyFilterMatches', () {
    test('a decimal matches exactly', () {
      expect(frequencyFilterMatches(146.52, '146.52'), isTrue);
      expect(frequencyFilterMatches(146.525, '146.52'), isFalse);
      expect(frequencyFilterMatches(462.5625, '462.562500'), isTrue);
    });

    test('a whole number matches the whole MHz', () {
      expect(frequencyFilterMatches(146.52, '146'), isTrue);
      expect(frequencyFilterMatches(146.0, '146'), isTrue);
      expect(frequencyFilterMatches(147.0, '146'), isFalse);
      expect(frequencyFilterMatches(1462.0, '146'), isFalse);
      expect(frequencyFilterMatches(146.52, '146.'), isTrue);
    });

    test('text that is not a frequency returns null', () {
      expect(frequencyFilterMatches(146.52, 'GMRS'), isNull);
      expect(frequencyFilterMatches(146.52, ''), isNull);
    });
  });

  group('defaultChannelMode', () {
    test('keeps FM when the radio offers it or reports no modes', () {
      expect(defaultChannelMode(const ['FM', 'NFM', 'AM']), 'FM');
      expect(defaultChannelMode(const []), 'FM');
    });
    test('uses the radio\'s first mode on an NFM-only radio (IC-41S)', () {
      expect(defaultChannelMode(const ['NFM']), 'NFM');
    });
  });
}
