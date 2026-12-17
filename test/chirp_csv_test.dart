import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/models/radio_channel.dart';
import 'package:newchirp/services/chirp_csv.dart';

void main() {
  test('CHIRP CSV round trips values and quoted comments', () {
    final source = RadioChannel(
      location: 12,
      name: 'LOCAL',
      frequency: 146.52,
      duplex: '-',
      offset: 0.6,
      tone: 'Tone',
      txTone: 100,
      comment: 'Club, primary "calling" channel',
    );

    final decoded = ChirpCsv.decode(ChirpCsv.encode([source]));

    expect(decoded, hasLength(1));
    expect(decoded.single.location, 12);
    expect(decoded.single.frequency, 146.52);
    expect(decoded.single.duplex, '-');
    expect(decoded.single.comment, source.comment);
  });

  test('blank DTCS polarity from OpenGD77 imports as NN', () {
    const source = '''
Location,Name,Frequency,Duplex,Offset,Tone,rToneFreq,cToneFreq,DtcsCode,DtcsPolarity,RxDtcsCode,CrossMode,Mode,TStep,Skip,Power,Comment,URCALL,RPT1CALL,RPT2CALL,DVCODE
1,RX ONLY,146.520000,,,,88.5,88.5,023,,023,Tone->Tone,FM,5.0,,,Imported,,,,
''';

    final decoded = ChirpCsv.decode(source);

    expect(decoded, hasLength(1));
    expect(decoded.single.dtcsPolarity, 'NN');
  });

  group('CSV files from spreadsheets and OEM programs', () {
    const header =
        'Location,Name,Frequency,Duplex,Offset,Tone,rToneFreq,cToneFreq,'
        'DtcsCode,DtcsPolarity,RxDtcsCode,CrossMode,Mode,TStep,Skip,Power,'
        'Comment';
    const row =
        '1,CAFE,462.562500,,0.000000,,88.5,88.5,023,NN,023,'
        'Tone->Tone,FM,12.5,,High,Café 5°';

    // 2026-11-19 UV-32 report: "Failed to decode data using encoding
    // 'utf-8'" for a CSV saved by Windows software.
    test('Windows-1252 bytes decode instead of failing', () {
      final bytes = [for (final unit in '$header\r\n$row\r\n'.codeUnits) unit];
      expect(() => utf8.decode(bytes), throwsFormatException);
      final decoded = ChirpCsv.decodeBytes(bytes);
      expect(decoded.single.frequency, 462.5625);
      expect(decoded.single.comment, 'Café 5°');
    });

    test('UTF-8 with BOM keeps the Location column', () {
      final bytes = [0xEF, 0xBB, 0xBF, ...utf8.encode('$header\n$row\n')];
      final decoded = ChirpCsv.decodeBytes(bytes);
      expect(decoded.single.location, 1);
      expect(decoded.single.comment, 'Café 5°');
    });

    test('UTF-16 LE with BOM decodes', () {
      final text = '$header\r\n$row\r\n';
      final bytes = <int>[0xFF, 0xFE];
      for (final unit in text.codeUnits) {
        bytes
          ..add(unit & 0xFF)
          ..add(unit >> 8);
      }
      expect(ChirpCsv.decodeBytes(bytes).single.name, 'CAFE');
    });

    test('semicolon-separated spreadsheet export decodes', () {
      final source =
          '${header.replaceAll(',', ';')}\n${row.replaceAll(',', ';')}\n';
      final decoded = ChirpCsv.decode(source);
      expect(decoded.single.frequency, 462.5625);
      expect(decoded.single.mode, 'FM');
    });

    // 2026-11-27 report (mailbox UID 1084): a GMRS CHIRP.csv whose lines
    // were each wrapped in quotes was rejected for having no Frequency
    // column although the one-cell header named it.
    test('a CSV with every line wrapped in quotes decodes', () {
      final quotedRow = row.replaceAll('"', '""');
      final source = '"$header"\r\n"$quotedRow"\r\n';
      final decoded = ChirpCsv.decode(source);
      expect(decoded.single.frequency, 462.5625);
      expect(decoded.single.name, 'CAFE');
      expect(decoded.single.comment, 'Café 5°');
    });

    test('a CSV with RX/TX frequency columns imports', () {
      const source = 'CH,RX Freq,TX Freq,Name\n1,462.5625,462.5625,GMRS1\n';
      final decoded = ChirpCsv.decode(source).single;
      expect(decoded.location, 1);
      expect(decoded.name, 'GMRS1');
      expect(decoded.frequency, 462.5625);
      expect(decoded.duplex, '');
    });

    test(
      'a CSV with neither layout is rejected instead of importing 0 MHz rows',
      () {
        const source = 'CH,Freq MHz,Label\n1,462.5625,GMRS1\n';
        expect(
          () => ChirpCsv.decode(source),
          throwsA(
            isA<FormatException>().having(
              (e) => e.message,
              'message',
              allOf(contains('not in CHIRP format'), contains('Freq MHz')),
            ),
          ),
        );
      },
    );
  });

  test('GMRS starter library contains all 22 channels', () {
    final channels = gmrsStarterChannels();
    expect(channels, hasLength(22));
    expect(channels.first.frequency, 462.5625);
    expect(channels.last.duplex, '+');
    expect(channels.last.offset, 5.0);
    expect(channels.take(7).map((channel) => channel.mode), everyElement('FM'));
    expect(
      channels.skip(7).take(7).map((channel) => channel.mode),
      everyElement('NFM'),
    );
    expect(
      channels.skip(14).map((channel) => channel.mode),
      everyElement('FM'),
    );
  });

  test('a blank CrossMode cell imports as the default cross mode', () {
    final channels = ChirpCsv.decode(
      'Location,Name,Frequency,Duplex,Offset,Tone,rToneFreq,cToneFreq,'
      'DtcsCode,DtcsPolarity,CrossMode,Mode\n'
      '111,NCTC,147.0400,+,0.600000,Tone,136.5,88.5,023,NN,,FM\n',
    );
    expect(channels.single.tone, 'Tone');
    expect(channels.single.txTone, 136.5);
    expect(channels.single.crossMode, 'Tone->Tone');
  });

  // 2026-12-05 report (mailbox UID 1273/1274): an RT-950 Pro owner's
  // listening list with Channel Name/RX Frequency/TX Frequency/Mode/
  // Bandwidth/RX Tone/TX Tone/Color Code columns was rejected.
  group('RX/TX frequency CSV layouts', () {
    const reporterHeader =
        'Channel Name,RX Frequency,TX Frequency,Mode,Bandwidth,RX Tone,TX Tone,Color Code';

    test('the reported layout imports with numbered rows', () {
      const source =
          '$reporterHeader\n'
          'PMR 1,446.00625,446.00625,FM,Narrow,None,None,\n'
          'SR Szczecin,439.0750,431.4750,FM,12.5,DCS 023N,D023N,\n'
          'Port,156.8000,,FM,25,,,\n';
      final rows = ChirpCsv.decode(source);
      expect(rows.map((c) => c.location), [1, 2, 3]);
      expect(rows[0].name, 'PMR 1');
      expect(rows[0].frequency, 446.00625);
      expect(rows[0].duplex, '');
      expect(rows[0].mode, 'NFM');
      expect(rows[0].tone, '');
      expect(rows[1].duplex, '-');
      expect(rows[1].offset, closeTo(7.6, 1e-9));
      expect(rows[1].tone, 'DTCS');
      expect(rows[1].dtcs, 23);
      expect(rows[1].dtcsPolarity, 'NN');
      expect(rows[2].mode, 'FM');
      expect(rows[2].duplex, '');
    });

    test('tone combinations map to CHIRP tone modes', () {
      RadioChannel row(String tx, String rx) => ChirpCsv.decode(
        '$reporterHeader\nX,145.5,145.5,FM,Wide,$rx,$tx,\n',
      ).single;
      final tone = row('88.5', 'Off');
      expect((tone.tone, tone.txTone), ('Tone', 88.5));
      final tsql = row('CTCSS 100.0 Hz', '100');
      expect((tsql.tone, tsql.rxTone), ('TSQL', 100.0));
      final crossTones = row('67.0', '71.9');
      expect(
        (
          crossTones.tone,
          crossTones.crossMode,
          crossTones.txTone,
          crossTones.rxTone,
        ),
        ('Cross', 'Tone->Tone', 67.0, 71.9),
      );
      final toneToDcs = row('T67.0', 'D754I');
      expect(
        (toneToDcs.crossMode, toneToDcs.rxDtcs, toneToDcs.dtcsPolarity),
        ('Tone->DTCS', 754, 'NR'),
      );
      final rxOnly = row('', '023');
      expect((rxOnly.crossMode, rxOnly.rxDtcs), ('->DTCS', 23));
      final dcsTx = row('D125N', 'None');
      expect((dcsTx.crossMode, dcsTx.dtcs), ('DTCS->', 125));
    });

    test('vendor CPS header with units, channel type and band width', () {
      const source =
          'No.,Channel Name,Channel Type,RX Frequency[MHz],TX Frequency[MHz],Power,Band Width,Scan List\n'
          '5,Rep,Analog,146.940,146.340,High,25K,List1\n'
          '6,Talk,Digital,441.000,446.000,Low,12.5K,None\n'
          '7,Cross,Analog,145.500,435.500,L,12.5K,\n';
      final rows = ChirpCsv.decode(source);
      expect(rows.map((c) => c.location), [5, 6, 7]);
      expect(
        (rows[0].duplex, rows[0].offset, rows[0].mode, rows[0].power),
        ('-', 0.6, 'FM', 'High'),
      );
      expect(
        (rows[1].mode, rows[1].duplex, rows[1].power),
        ('DMR', '+', 'Low'),
      );
      expect(
        (rows[2].duplex, rows[2].offset, rows[2].mode),
        ('split', 435.5, 'NFM'),
      );
    });

    test('semicolon list with decimal commas, Hz values and TX off', () {
      const source =
          'Nr;Nazwa;RX Frequency;TX Frequency;Mode\n'
          '1;Lotnisko;118,1;Off;AM\n'
          ';Hz;446006250;446006250;NFM\n';
      final rows = ChirpCsv.decode(source);
      expect(rows[0].frequency, 118.1);
      expect(rows[0].duplex, 'off');
      expect(rows[0].mode, 'AM');
      expect(rows[1].location, 2);
      expect(rows[1].frequency, 446.00625);
      expect(rows[1].mode, 'NFM');
    });

    // 2026-12-16 report (mailbox UID 1487): RadioReference.com's
    // frequency download was rejected as "not in CHIRP format".
    test('RadioReference frequency download imports', () {
      const source =
          'Frequency Output,Frequency Input,FCC Callsign,Agency/Category,'
          'Description,Alpha Tag,PL Output Tone,PL Input Tone,Mode,'
          'Class Station Use\n'
          '155.47500,,KA1234,Statewide,Nationwide Law Enforcement,NLEEC,'
          'CSQ,156.7 PL,FMN,BM\n'
          '453.25000,458.25000,WQ1234,Fire,Fire Dispatch,FD Disp,'
          '023 DPL,023 DPL,FM,RM\n'
          '154.43000,,,Fire,Fireground,,136.5 PL,136.5 PL,FMN,M\n'
          '851.01250,806.01250,,County,Sheriff Trunked,SO Main,'
          'NAC 293,NAC 293,P25,RM\n';
      final rows = ChirpCsv.decode(source);
      expect(rows.map((c) => c.name), ['NLEEC', 'FD Disp', 'Fireground']);
      expect(rows[0].frequency, 155.475);
      expect(rows[0].mode, 'NFM');
      expect(rows[0].tone, 'Tone');
      expect(rows[0].txTone, 156.7);
      expect(rows[0].comment, 'Nationwide Law Enforcement');
      expect(rows[1].duplex, '+');
      expect(rows[1].offset, closeTo(5.0, 1e-9));
      expect(rows[1].tone, 'DTCS');
      expect(rows[1].dtcs, 23);
      expect(rows[1].mode, 'FM');
      expect(rows[2].tone, 'TSQL');
      expect(rows[2].rxTone, 136.5);
    });
    test('rows without a receive frequency are skipped', () {
      final rows = ChirpCsv.decode(
        '$reporterHeader\nEmpty,,,FM,,,,\nOK,462.5625,,FM,,,,\n',
      );
      expect(rows.single.name, 'OK');
    });
  });
}
