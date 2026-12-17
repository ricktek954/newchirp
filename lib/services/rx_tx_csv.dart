import '../models/radio_channel.dart';

/// Channel CSVs that list receive and transmit frequencies in separate
/// columns instead of CHIRP's Frequency/Duplex/Offset, as vendor CPS exports,
/// spreadsheets and repeater lists do. For example:
///
///   Channel Name,RX Frequency,TX Frequency,Mode,Bandwidth,RX Tone,TX Tone
///   No.,Channel Name,Channel Type,RX Frequency[MHz],TX Frequency[MHz],...
///   Frequency Output,Frequency Input,FCC Callsign,Agency/Category,
///     Description,Alpha Tag,PL Output Tone,PL Input Tone,Mode,...
///     (RadioReference.com's frequency download)
///
/// Headers match case-insensitively, ignoring spaces, punctuation and units
/// in brackets. Duplex, offset and CHIRP's tone mode are worked out from the
/// two frequencies and the two tones.
class RxTxCsv {
  static const _locationNames = {
    'location',
    'no',
    'number',
    'channel',
    'ch',
    'chno',
    'channelno',
    'channelnumber',
    'nr',
    'index',
    'slot',
    'memory',
    'mem',
    'id',
  };
  static const _nameNames = {
    'name',
    'channelname',
    'chname',
    'alias',
    'label',
    'tag',
    'alphatag',
  };
  static const _rxNames = {
    'rxfrequency',
    'rxfreq',
    'rx',
    'receivefrequency',
    'receivefreq',
    'receive',
    'rxf',
    // RadioReference: the repeater's output is what the radio receives.
    'frequencyoutput',
    'outputfrequency',
  };
  static const _txNames = {
    'txfrequency',
    'txfreq',
    'tx',
    'transmitfrequency',
    'transmitfreq',
    'transmit',
    'txf',
    'frequencyinput',
    'inputfrequency',
  };
  static const _modeNames = {
    'mode',
    'channeltype',
    'type',
    'channelmode',
    'modulation',
  };
  static const _bandwidthNames = {
    'bandwidth',
    'bw',
    'channelbandwidth',
    'width',
  };
  static const _rxToneNames = {
    'rxtone',
    'rxctcss',
    'rxctcssdcs',
    'rxdcs',
    'rxqt',
    'rxqtdqt',
    'rxsubaudio',
    'rxcode',
    'decode',
    'decodetone',
    'ctcssdcsdecode',
    'rxctcssdcsdecode',
    'rxctcssdcsdec',
    'decoder',
    'ploutputtone',
    'outputtone',
  };
  static const _txToneNames = {
    'txtone',
    'txctcss',
    'txctcssdcs',
    'txdcs',
    'txqt',
    'txqtdqt',
    'txsubaudio',
    'txcode',
    'encode',
    'encodetone',
    'ctcssdcsencode',
    'txctcssdcsencode',
    'txctcssdcsenc',
    'encoder',
    'plinputtone',
    'inputtone',
  };
  static const _powerNames = {'power', 'txpower', 'powerlevel'};
  static const _commentNames = {
    'comment',
    'comments',
    'note',
    'notes',
    'remark',
    'remarks',
    'description',
  };

  /// Channels from [rows] when [header] has a receive-frequency column, or
  /// null when it does not (the caller then reports an unknown layout).
  static List<RadioChannel>? decode(
    List<String> header,
    Iterable<List<String>> rows,
  ) {
    final keys = header.map(_key).toList();
    int find(Set<String> names) => keys.indexWhere(names.contains);
    final rxColumn = find(_rxNames);
    if (rxColumn < 0) return null;
    final locationColumn = find(_locationNames);
    final nameColumn = find(_nameNames);
    final txColumn = find(_txNames);
    final modeColumn = find(_modeNames);
    final bandwidthColumn = find(_bandwidthNames);
    final rxToneColumn = find(_rxToneNames);
    final txToneColumn = find(_txToneNames);
    final powerColumn = find(_powerNames);
    final commentColumn = find(_commentNames);

    String cell(List<String> row, int column) =>
        column >= 0 && column < row.length ? row[column].trim() : '';

    final channels = <RadioChannel>[];
    var nextLocation = 1;
    for (final row in rows) {
      final rx = parseFrequency(cell(row, rxColumn));
      if (rx == null) continue;
      // RadioReference lists P25, NXDN and other digital systems alongside
      // analog ones. No analog radio can use them, so leave them out
      // (2026-12-16 report, mailbox UID 1487).
      if (_digitalOnly(cell(row, modeColumn))) continue;
      final location = int.tryParse(cell(row, locationColumn)) ?? nextLocation;
      nextLocation = location + 1;
      final name = cell(row, nameColumn);
      final channel = RadioChannel(
        location: location,
        name: name.isEmpty ? cell(row, commentColumn) : name,
        frequency: rx,
        offset: 0,
        mode: _mode(cell(row, modeColumn), cell(row, bandwidthColumn)),
        power: _power(cell(row, powerColumn)),
        comment: cell(row, commentColumn),
      );
      _applyTransmit(channel, cell(row, txColumn));
      _applyTones(
        channel,
        tx: parseTone(cell(row, txToneColumn)),
        rx: parseTone(cell(row, rxToneColumn)),
      );
      channels.add(channel);
    }
    return channels;
  }

  /// "RX Frequency [MHz]" -> "rxfrequency".
  static String _key(String header) => header
      .toLowerCase()
      .replaceAll(RegExp(r'\[[^\]]*\]|\([^)]*\)'), '')
      .replaceAll(RegExp('[^a-z0-9]'), '')
      .replaceFirst(RegExp(r'(mhz|khz|hz)$'), '');

  /// Frequency in MHz from MHz, kHz or Hz text ("446.00625", "446,00625",
  /// "446006.25", "446006250", "145.500 MHz"); null when there is none.
  static double? parseFrequency(String text) {
    var value = text.toLowerCase().replaceAll(RegExp(r'\s|mhz|khz|hz'), '');
    if (value.contains(',') && !value.contains('.')) {
      value = value.replaceAll(',', '.');
    }
    final number = double.tryParse(value);
    if (number == null || number <= 0) return null;
    final mhz = number >= 1e6
        ? number / 1e6
        : number >= 1e4
        ? number / 1e3
        : number;
    return double.parse(mhz.toStringAsFixed(6));
  }

  static const _transmitOff = {
    'off',
    'none',
    'no',
    '0',
    '-',
    'rxonly',
    'rx',
    'n/a',
    'na',
    'inhibit',
    'brak',
  };

  /// Simplex for an empty or equal TX cell, "off" for an explicit TX-inhibit
  /// value, +/- for a same-band offset, and split for anything else.
  static void _applyTransmit(RadioChannel channel, String text) {
    if (text.isEmpty) return;
    if (_transmitOff.contains(text.toLowerCase().replaceAll(' ', ''))) {
      channel.duplex = 'off';
      return;
    }
    final tx = parseFrequency(text);
    if (tx == null) return;
    final difference = double.parse(
      (tx - channel.frequency).toStringAsFixed(6),
    );
    if (difference == 0) return;
    if (difference.abs() < 50) {
      channel.duplex = difference > 0 ? '+' : '-';
      channel.offset = difference.abs();
    } else {
      channel.duplex = 'split';
      channel.offset = tx;
    }
  }

  static const _toneOff = {
    '',
    'off',
    'none',
    'no',
    '-',
    '0',
    'n/a',
    'na',
    'csq',
    'carrier',
    'brak',
    'nie',
  };

  /// A CTCSS tone ("67.0", "67", "CTCSS 67.0 Hz", "T67.0") or DCS code
  /// ("D023N", "D023I", "023N", "DCS 023", "023"); null for none.
  static CsvTone? parseTone(String text) {
    var value = text.toUpperCase().replaceAll(RegExp(r'\s'), '');
    // RadioReference writes "136.5 PL" and "023 DPL" (DCS normal), and
    // "NAC 293", "RAN 1" or "CC 1" for digital systems (no analog tone).
    if (RegExp(r'^(NAC|RAN|CC|TG)').hasMatch(value)) return null;
    final dpl = RegExp(r'^([0-7]{3})DPL$').firstMatch(value);
    if (dpl != null) value = 'D${dpl.group(1)}N';
    if (value.endsWith('PL') && !value.endsWith('DPL')) {
      value = value.substring(0, value.length - 2);
    }
    if (_toneOff.contains(value.toLowerCase())) return null;
    final dcs = RegExp(
      r'^(?:(?:DCS|DTCS|CDCSS|DQT|D)-?)?([0-7]{3})([NIR])?$',
    ).firstMatch(value);
    if (dcs != null) {
      final prefixed = !value.startsWith(dcs.group(1)!);
      final suffixed = dcs.group(2) != null;
      // A bare three-digit number is DCS only when it cannot be a tone
      // (leading zero, or above the CTCSS range).
      final code = int.parse(dcs.group(1)!);
      if (prefixed || suffixed || value.startsWith('0') || code > 260) {
        return CsvTone.dcs(
          code,
          inverted: const {'I', 'R'}.contains(dcs.group(2)),
        );
      }
    }
    final ctcss = RegExp(
      r'^(?:CTCSS|CTC|QT|TONE|T)?-?(\d{2,3}(?:[.,]\d)?)(?:HZ)?$',
    ).firstMatch(value);
    if (ctcss != null) {
      final hz = double.parse(ctcss.group(1)!.replaceAll(',', '.'));
      if (hz >= 60 && hz <= 260) return CsvTone.ctcss(hz);
    }
    return null;
  }

  /// CHIRP tone mode, tones and codes for the given TX and RX squelch.
  static void _applyTones(
    RadioChannel channel, {
    required CsvTone? tx,
    required CsvTone? rx,
  }) {
    if (tx == null && rx == null) return;
    if (tx?.hz != null) channel.txTone = tx!.hz!;
    if (rx?.hz != null) channel.rxTone = rx!.hz!;
    if (tx?.code != null) channel.dtcs = tx!.code!;
    if (rx?.code != null) channel.rxDtcs = rx!.code!;
    channel.dtcsPolarity =
        '${tx?.inverted ?? false ? 'R' : 'N'}${rx?.inverted ?? false ? 'R' : 'N'}';

    if (tx != null && rx == null && tx.hz != null) {
      channel.tone = 'Tone';
    } else if (tx != null && rx != null && tx.hz != null && tx.hz == rx.hz) {
      channel.tone = 'TSQL';
    } else if (tx != null &&
        rx != null &&
        tx.code != null &&
        tx.code == rx.code) {
      channel.tone = 'DTCS';
      channel.rxDtcs = tx.code!;
    } else {
      channel.tone = 'Cross';
      final from = tx == null ? '' : (tx.hz != null ? 'Tone' : 'DTCS');
      final to = rx == null ? '' : (rx.hz != null ? 'Tone' : 'DTCS');
      channel.crossMode = '$from->$to';
    }
  }

  /// CHIRP mode from a mode or channel-type cell and a bandwidth cell.
  static String _mode(String modeText, String bandwidthText) {
    final mode = modeText.toUpperCase().replaceAll(RegExp(r'\s'), '');
    if (mode.contains('DMR') ||
        mode.contains('DIGITAL') ||
        mode == 'D' ||
        mode == 'DIG') {
      return 'DMR';
    }
    if (mode == 'WFM' || mode == 'FMW' || mode == 'BROADCAST') return 'WFM';
    final narrow =
        mode == 'NFM' ||
        mode == 'FMN' ||
        mode == 'NAM' ||
        _isNarrow(bandwidthText);
    if (mode.contains('AM')) return narrow ? 'NAM' : 'AM';
    return narrow ? 'NFM' : 'FM';
  }

  /// Digital-only systems no analog channel can carry: RadioReference's
  /// P25, NXDN, TDMA, D-STAR, ProVoice and encrypted digital ("DE").
  static bool _digitalOnly(String modeText) {
    final mode = modeText.toUpperCase().replaceAll(RegExp(r'[\s-]'), '');
    return mode.startsWith('P25') ||
        mode.startsWith('NXDN') ||
        mode == 'TDMA' ||
        mode == 'DSTAR' ||
        mode == 'PROVOICE' ||
        mode == 'DE' ||
        mode == 'DPMR' ||
        mode == 'TETRA';
  }

  /// "Narrow", "N", "12.5", "12.5K", "12,5 kHz", "6.25" are narrow.
  static bool _isNarrow(String text) {
    final value = text.toUpperCase().replaceAll(RegExp(r'\s'), '');
    if (value.isEmpty) return false;
    if (value.startsWith('N')) return true;
    final number = double.tryParse(
      value.replaceAll(RegExp('KHZ|K'), '').replaceAll(',', '.'),
    );
    return number != null && number > 0 && number <= 12.5;
  }

  static String _power(String text) => switch (text.toUpperCase()) {
    'H' || 'HI' || 'HIGH' => 'High',
    'M' || 'MID' || 'MEDIUM' || 'MIDDLE' => 'Mid',
    'L' || 'LO' || 'LOW' => 'Low',
    _ => text,
  };
}

/// One squelch setting from a CSV cell: a CTCSS tone or a DCS code.
class CsvTone {
  const CsvTone.ctcss(double this.hz) : code = null, inverted = false;
  const CsvTone.dcs(int this.code, {this.inverted = false}) : hz = null;

  final double? hz;
  final int? code;
  final bool inverted;
}
