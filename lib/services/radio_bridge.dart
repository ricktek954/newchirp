import 'dart:async';
import 'dart:convert';
import 'dart:ffi' show Abi;
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import '../models/radio_channel.dart';
import '../models/radio_mapping.dart';
import '../models/repeater_search.dart';
import 'module_sandbox.dart';

const _progressPrefix = '__NEWCHIRP_PROGRESS__ ';

/// CHIRP and native dependencies can emit legacy-encoded diagnostic bytes.
/// Keep those bytes from aborting an otherwise valid radio operation.
const bridgeProcessDecoder = Utf8Decoder(allowMalformed: true);

/// Firmware version reported by the bridge, or null when it sent none.
String? _firmwareFromPayload(Map<String, dynamic> data) {
  final firmware = '${data['firmware'] ?? ''}'.trim();
  return firmware.isEmpty ? null : firmware;
}

const _windowsSerialPortDeviceScript = r'''
$ports = @(
  Get-CimInstance Win32_PnPEntity |
    Where-Object { $_.Name -match '\((COM\d+)\)$' } |
    ForEach-Object {
      $match = [regex]::Match($_.Name, '\((COM\d+)\)$')
      [pscustomobject]@{
        port = $match.Groups[1].Value
        deviceName = ($_.Name -replace '\s*\(COM\d+\)$', '')
      }
    }
  Get-CimInstance Win32_SerialPort |
    ForEach-Object {
      [pscustomobject]@{
        port = $_.DeviceID
        deviceName = $_.Description
      }
    }
)
ConvertTo-Json -InputObject $ports -Compress
''';

class RadioBridgeException implements Exception {
  RadioBridgeException(this.message);
  final String message;
  @override
  String toString() => message;
}

/// True for harmless stderr lines (CHIRP's "Replacing existing driver id" notice
/// when NewChirp's drivers override stock ones), which are not errors.
bool isBenignBridgeStderrLine(String line) {
  final trimmed = line.trim();
  return trimmed.startsWith("Replacing existing driver id '") ||
      trimmed.startsWith('Replacing existing driver id "') ||
      trimmed.startsWith('Replacing existing driver id `');
}

/// User-facing message for a bridge process that exited with [exitCode];
/// recognizes a few known failures and otherwise shows [details].
String radioBridgeFailureMessage({
  required int exitCode,
  required String details,
  required bool moduleSandboxed,
}) {
  if (moduleSandboxed &&
      details.contains(
        'bwrap: loopback: Failed RTM_NEWADDR: Operation not permitted',
      )) {
    return 'NewChirp could not load the CHIRP module because this Linux system '
        "refused bubblewrap's private network sandbox. The module was not run.\n\n"
        'Keep using the built-in NewChirp radio support for this model, or ask '
        'your Linux administrator to allow unprivileged bubblewrap network '
        'namespaces, then try loading the module again.';
  }
  // Windows exit codes are unsigned 32-bit values; Dart may report them as
  // negative, so mask to 32 bits. 0xC0000005 = STATUS_ACCESS_VIOLATION (crash).
  if ((exitCode & 0xFFFFFFFF) == 0xC0000005) {
    return 'NewChirp\u2019s radio helper crashed while communicating with the '
        'radio (Windows access violation, exit code 0xC0000005).\n\n'
        'Unplug and reconnect the programming cable, put the radio back in '
        'CLONE mode, and try again. If it keeps happening, restart NewChirp '
        'and the computer before retrying.';
  }
  return details.isEmpty
      ? 'Radio bridge failed with exit code $exitCode.'
      : details;
}

typedef PythonVersionProbe =
    Future<ProcessResult> Function(String executable, List<String> arguments);

/// Resolves a Python 3.10+ interpreter for the radio bridge.
///
/// Packaged Windows builds must use NewChirp's private runtime. Falling back to
/// `python` or `python3` there can silently launch the Microsoft Store aliases,
/// which produce a misleading Python-not-installed error for end users.
@visibleForTesting
Future<String> resolvePythonExecutable({
  required String operatingSystem,
  required String? resourcesDirectory,
  required String? configuredPath,
  required String? macRuntime,
  required bool allowSystemPython,
  required PythonVersionProbe probe,
}) async {
  final isWindows = operatingSystem == 'windows';
  final isMacOS = operatingSystem == 'macos';
  final separator = isWindows ? r'\' : '/';
  final bundledCandidates = <String>[
    if (resourcesDirectory != null && isWindows)
      '$resourcesDirectory${separator}python${separator}python.exe',
    if (resourcesDirectory != null && isMacOS && macRuntime != null)
      '$resourcesDirectory$separator$macRuntime${separator}bin${separator}python3',
    if (resourcesDirectory != null && !isWindows && !isMacOS)
      '$resourcesDirectory${separator}python${separator}bin${separator}python3',
    if (resourcesDirectory != null && isMacOS)
      '$resourcesDirectory${separator}python${separator}bin${separator}python3',
  ];
  final candidates = <String>[
    if (configuredPath != null && configuredPath.isNotEmpty) configuredPath,
    ...bundledCandidates,
    if (allowSystemPython && isMacOS) '/opt/homebrew/bin/python3',
    if (allowSystemPython && isMacOS) '/usr/local/bin/python3',
    if (allowSystemPython && isWindows) 'python',
    if (allowSystemPython) 'python3',
  ];
  for (final candidate in candidates) {
    try {
      final result = await probe(candidate, [
        '-c',
        'import sys; print("%d.%d" % sys.version_info[:2])',
      ]);
      if (result.exitCode != 0) continue;
      final parts = '${result.stdout}'.trim().split('.');
      final major = int.tryParse(parts.first);
      final minor = int.tryParse(parts.length > 1 ? parts[1] : '0');
      if (major != null &&
          minor != null &&
          (major > 3 || (major == 3 && minor >= 10))) {
        return candidate;
      }
    } on ProcessException {
      // Candidate is not available; try the next interpreter.
    }
  }
  if (isWindows && !allowSystemPython) {
    final expectedPath = bundledCandidates.isEmpty
        ? r'<NewChirp install>\python\python.exe'
        : bundledCandidates.first;
    throw RadioBridgeException(
      'NewChirp could not start its bundled Python runtime at '
      '"$expectedPath". The runtime is missing, damaged, or blocked from '
      'running.\n\nReinstall NewChirp using the full official installer. If '
      'the problem continues, check that antivirus or application-control '
      'software did not remove or quarantine that file. Installing Python '
      'from the Microsoft Store will not fix this problem.',
    );
  }
  return 'python3';
}

class RadioModelGroup {
  const RadioModelGroup({required this.name, required this.models});

  final String name;
  final List<String> models;
}

class RadioModelCatalog {
  const RadioModelCatalog({required this.models, required this.groups});

  final List<String> models;
  final List<RadioModelGroup> groups;

  factory RadioModelCatalog.fromJson(Map<String, dynamic> json) {
    final models = (json['models'] as List? ?? const [])
        .map((model) => '$model')
        .toList(growable: false);
    final groups = (json['vendors'] as List? ?? const [])
        .whereType<Map>()
        .map(
          (group) => RadioModelGroup(
            name: '${group['name'] ?? ''}',
            models: (group['models'] as List? ?? const [])
                .map((model) => '$model')
                .toList(growable: false),
          ),
        )
        .where((group) => group.name.isNotEmpty && group.models.isNotEmpty)
        .toList(growable: false);
    return RadioModelCatalog(models: models, groups: groups);
  }
}

/// A channel slot the driver could not decode. The bridge leaves it out of
/// the channel list, the radio's bytes stay untouched, and uploads refuse
/// to write that slot (2026-11-26 IC-E90 report, mailbox UID 1017).
class UndecodedChannel {
  const UndecodedChannel({
    required this.location,
    required this.error,
    this.raw = '',
  });

  factory UndecodedChannel.fromJson(Map<String, dynamic> json) =>
      UndecodedChannel(
        location: (json['location'] as num).toInt(),
        error: '${json['error'] ?? ''}',
        raw: '${json['raw'] ?? ''}',
      );

  final int location;
  final String error;
  final String raw;
}

/// Parses the bridge's list of channel slots it could not decode.
List<UndecodedChannel> undecodedChannelsFromJson(Object? value) =>
    (value as List? ?? const [])
        .map(
          (entry) =>
              UndecodedChannel.fromJson((entry as Map).cast<String, dynamic>()),
        )
        .toList();

class RadioInstructions {
  const RadioInstructions({
    required this.info,
    required this.experimental,
    required this.preDownload,
    required this.preUpload,
    this.writeDisabled = false,
    this.liveRadio = false,
  });

  final String? info;
  final String? experimental;
  final String? preDownload;
  final String? preUpload;

  /// The driver reads this radio but never writes it yet.
  final bool writeDisabled;

  /// A live radio (for example Icom CI-V) keeps no clone image: its saved
  /// snapshot holds only the zone or band that was read.
  final bool liveRadio;

  Iterable<String> get readMessages => [?experimental, ?info, ?preDownload];
  Iterable<String> get writeMessages => [?experimental, ?info, ?preUpload];
}

class RadioCapabilities {
  const RadioCapabilities({
    required this.duplexes,
    required this.toneModes,
    required this.crossModes,
    required this.modes,
    required this.steps,
    required this.skips,
    required this.powers,
    required this.tones,
    required this.dtcsCodes,
    required this.memoryStart,
    required this.memoryEnd,
    required this.nameLength,
    required this.validCharacters,
    required this.validBands,
    required this.hasTuningStep,
    this.hasNostepTuning = false,
  });

  final List<String> duplexes;
  final List<String> toneModes;
  final List<String> crossModes;
  final List<String> modes;
  final List<double> steps;
  final List<String> skips;
  final List<String> powers;
  final List<double> tones;
  final List<int> dtcsCodes;
  final int? memoryStart;
  final int? memoryEnd;
  final int nameLength;
  final String validCharacters;
  final List<({double startMhz, double endMhz})> validBands;
  final bool hasTuningStep;

  /// CHIRP `has_nostep_tuning`: the radio stores any frequency (for example
  /// to 10 Hz), so the tuning steps do not restrict channel frequencies.
  final bool hasNostepTuning;

  /// Steps a channel frequency must fit, or empty when any frequency can be
  /// stored. Matches CHIRP's `validate_memory`.
  List<double> get frequencyGridSteps => hasNostepTuning ? const [] : steps;

  bool get uppercaseNames =>
      validCharacters.isNotEmpty &&
      validCharacters == validCharacters.toUpperCase();

  factory RadioCapabilities.fromJson(Map<String, dynamic> json) {
    /// The JSON list [key] as strings (empty when missing).
    List<String> strings(String key) => (json[key] as List? ?? const [])
        .map((item) => item.toString())
        .toList();
    return RadioCapabilities(
      duplexes: strings('duplexes'),
      toneModes: strings('toneModes'),
      crossModes: strings('crossModes'),
      modes: strings('modes'),
      steps: (json['steps'] as List? ?? const [])
          .map((item) => (item as num).toDouble())
          .toList(),
      skips: strings('skips'),
      powers: strings('powers'),
      tones: (json['tones'] as List? ?? const [])
          .map((item) => (item as num).toDouble())
          .toList(),
      dtcsCodes: (json['dtcsCodes'] as List? ?? const [])
          .map((item) => (item as num).toInt())
          .toList(),
      memoryStart: (json['memoryStart'] as num?)?.toInt(),
      memoryEnd: (json['memoryEnd'] as num?)?.toInt(),
      nameLength: (json['nameLength'] as num?)?.toInt() ?? 16,
      validCharacters: '${json['validCharacters'] ?? ''}',
      validBands: (json['validBands'] as List? ?? const [])
          .whereType<Map>()
          .map(
            (band) => (
              startMhz: (band['startMhz'] as num).toDouble(),
              endMhz: (band['endMhz'] as num).toDouble(),
            ),
          )
          .toList(),
      hasTuningStep: json['hasTuningStep'] as bool? ?? true,
      hasNostepTuning: json['hasNostepTuning'] as bool? ?? false,
    );
  }
}

class RadioZone {
  const RadioZone({
    required this.index,
    required this.name,
    required this.channelCount,
  });

  final int index;
  final String name;
  final int channelCount;

  factory RadioZone.fromJson(Map<String, dynamic> json) => RadioZone(
    index: (json['index'] as num).toInt(),
    name: '${json['name'] ?? 'Zone'}',
    channelCount: (json['channelCount'] as num?)?.toInt() ?? 0,
  );
}

class RadioProgress {
  const RadioProgress({required this.label, this.fraction});

  final String label;
  final double? fraction;
}

class SerialPortInfo {
  const SerialPortInfo({required this.port, this.deviceName});

  final String port;
  final String? deviceName;

  String get label {
    final name = deviceName?.trim() ?? '';
    return name.isEmpty ? port : '$port — $name';
  }
}

class RadioSettingNode {
  RadioSettingNode({
    required this.id,
    required this.name,
    required this.shortName,
    required this.kind,
    required this.documentation,
    required this.value,
    required this.options,
    required this.mutable,
    required this.min,
    required this.max,
    required this.step,
    required this.minLength,
    required this.maxLength,
    required this.children,
  });

  final List<int> id;
  final String name;
  final String shortName;
  final String? documentation;
  final String kind;
  final List<String> options;
  final bool mutable;
  final num? min;
  final num? max;
  final num? step;
  final int? minLength;
  final int? maxLength;
  final List<RadioSettingNode> children;
  Object? value;
  bool invalid = false;
  bool changed = false;

  String get label => shortName.isEmpty ? name : shortName;
  bool get isGroup => kind == 'group';

  factory RadioSettingNode.fromJson(Map<String, dynamic> json) {
    return RadioSettingNode(
      id: (json['id'] as List? ?? const [])
          .map((item) => (item as num).toInt())
          .toList(),
      name: '${json['name'] ?? ''}',
      shortName: '${json['shortName'] ?? ''}',
      kind: '${json['kind'] ?? 'string'}',
      documentation: json['documentation'] as String?,
      value: json['value'],
      options: (json['options'] as List? ?? const [])
          .map((item) => '$item')
          .toList(),
      mutable: json['mutable'] as bool? ?? false,
      min: json['min'] as num?,
      max: json['max'] as num?,
      step: json['step'] as num?,
      minLength: (json['minLength'] as num?)?.toInt(),
      maxLength: (json['maxLength'] as num?)?.toInt(),
      children: (json['children'] as List? ?? const [])
          .map(
            (item) => RadioSettingNode.fromJson(
              (item as Map).cast<String, dynamic>(),
            ),
          )
          .toList(),
    );
  }

  Map<String, Object?> toChangeJson() => {'id': id, 'value': value};
}

class RadioSettings {
  const RadioSettings({
    required this.hasSettings,
    required this.items,
    this.imagePath,
    this.firmware,
  });

  final bool hasSettings;
  final List<RadioSettingNode> items;
  final String? imagePath;
  final String? firmware;

  factory RadioSettings.fromJson(Map<String, dynamic> json) {
    return RadioSettings(
      hasSettings: json['hasSettings'] as bool? ?? false,
      imagePath: json['imagePath'] as String?,
      firmware: _firmwareFromPayload(json),
      items: (json['settings'] as List? ?? const [])
          .map(
            (item) => RadioSettingNode.fromJson(
              (item as Map).cast<String, dynamic>(),
            ),
          )
          .toList(),
    );
  }
}

class RadioBridge {
  RadioBridge({
    this.sourcePath,
    this.newDriversPath,
    Future<List<int>> Function(String key)? assetLoader,
  }) : _assetLoader = assetLoader ?? _loadRootBundleAsset;
  final String? sourcePath;
  final String? newDriversPath;
  final Future<List<int>> Function(String key) _assetLoader;
  final Map<String, Uint8List> _assetCache = {};
  String? _loadedModulePath;
  final ModuleSandbox _moduleSandbox = ModuleSandbox();
  Process? _activeProcess;
  bool _cancelRequested = false;

  /// Slots the last [download] or [readImage] could not decode.
  List<UndecodedChannel> lastUndecodedChannels = const [];

  /// Loads an asset from the app bundle (the default [assetLoader]).
  static Future<List<int>> _loadRootBundleAsset(String key) async {
    final data = await rootBundle.load(key);
    return data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes);
  }

  Future<List<int>> loadBundledAsset(String key) => _loadAssetBytes(key);

  String get chirpSource => _findChirpSource();
  String? get loadedModulePath => _loadedModulePath;

  /// Asks the running bridge process to stop (SIGTERM). True when nothing is running
  /// or the signal was sent.
  bool cancelActive() {
    _cancelRequested = true;
    final process = _activeProcess;
    return process == null || process.kill(ProcessSignal.sigterm);
  }

  /// Serial ports (with device names where the OS gives them) plus USB mass-storage
  /// radio interfaces, without duplicates.
  Future<List<SerialPortInfo>> serialPortDetails() async {
    final interfaces = await _massStoragePortDetails();
    if (Platform.isWindows) {
      final serial = await _windowsSerialPortDetails();
      return _deduplicatePorts([...serial, ...interfaces]);
    }
    final dev = Directory('/dev');
    if (!dev.existsSync()) return interfaces;
    final ports =
        dev
            .listSync()
            .whereType<FileSystemEntity>()
            .map((e) => e.path)
            .where(
              (path) =>
                  isProgrammingSerialPortPath(path, macOS: Platform.isMacOS),
            )
            .toList()
          ..sort();
    return _deduplicatePorts([
      ...ports.map((port) => SerialPortInfo(port: port)),
      ...interfaces,
    ]);
  }

  /// Whether a /dev entry can be a programming cable.
  ///
  /// macOS: every call-out (`cu.*`) device except the built-in Bluetooth and
  /// debug ports. Vendor drivers pick their own names (Prolific's DriverKit
  /// driver for the PL2303G creates `cu.PL2303G-USBtoUART210`; forum post
  /// 220, mailbox UID 1152), so a fixed prefix list hid working cables.
  /// `tty.usb*` stays listed for owners who saved that spelling.
  @visibleForTesting
  static bool isProgrammingSerialPortPath(String path, {required bool macOS}) {
    final name = path.split('/').last;
    if (!macOS) {
      return name.startsWith('ttyUSB') || name.startsWith('ttyACM');
    }
    if (name.startsWith('tty.usb')) return true;
    if (!name.startsWith('cu.')) return false;
    final lower = name.toLowerCase();
    // cu.BLTH is the built-in Bluetooth port on newer macOS; one owner
    // chose it because no cable was listed, and every read stopped with
    // "no serial device exists" (BTECH GMRS-V2, mailbox UID 1397).
    const systemPorts = [
      'cu.bluetooth-incoming-port',
      'cu.blth',
      'cu.debug-console',
      'cu.wlan-debug',
    ];
    if (systemPorts.contains(lower)) return false;
    // AirPods, phones and other paired Bluetooth devices also appear as
    // cu.* entries; they are never a wired programming cable.
    if (lower.contains('bluetooth') || lower.contains('airpods')) {
      return false;
    }
    return true;
  }

  /// Radios that appear as USB mass-storage devices, as reported by the bridge;
  /// empty if the bridge can't list them.
  Future<List<SerialPortInfo>> _massStoragePortDetails() async {
    try {
      final data = await _run(['list-interfaces']);
      final entries = data['interfaces'] as List? ?? const [];
      return entries
          .whereType<Map>()
          .map(
            (entry) => SerialPortInfo(
              port: '${entry['port'] ?? ''}',
              deviceName: '${entry['deviceName'] ?? ''}',
            ),
          )
          .where((entry) => entry.port.isNotEmpty)
          .toList();
    } catch (_) {
      // A missing platform helper must not hide serial clone-mode radios.
      return const [];
    }
  }

  /// Drops repeated port names, keeping the first.
  List<SerialPortInfo> _deduplicatePorts(List<SerialPortInfo> ports) {
    final seen = <String>{};
    return ports.where((entry) => seen.add(entry.port)).toList();
  }

  /// Just the port names from [serialPortDetails].
  Future<List<String>> serialPorts() async {
    final ports = await serialPortDetails();
    return ports.map((port) => port.port).toList();
  }

  /// Windows: read the live COM ports from the SERIALCOMM registry key, then
  /// fall back to .NET's SerialPort.GetPortNames() so only real ports show up.
  Future<List<String>> _windowsSerialPortNames() async {
    try {
      final result = await Process.run('reg', [
        'query',
        r'HKEY_LOCAL_MACHINE\HARDWARE\DEVICEMAP\SERIALCOMM',
      ]);
      if (result.exitCode == 0) {
        final ports = _parseComPorts('${result.stdout}');
        if (ports.isNotEmpty) return ports;
      }
    } on ProcessException {
      // reg.exe unavailable; fall through to the .NET lookup below.
    }
    try {
      final result = await Process.run('powershell', [
        '-NoProfile',
        '-Command',
        '[System.IO.Ports.SerialPort]::GetPortNames()',
      ]);
      if (result.exitCode == 0) return _parseComPorts('${result.stdout}');
    } on ProcessException {
      // Fall through; no ports available.
    }
    return const [];
  }

  /// Windows COM ports with their device names (looked up with PowerShell).
  Future<List<SerialPortInfo>> _windowsSerialPortDetails() async {
    final ports = await _windowsSerialPortNames();
    if (ports.isEmpty) return const [];
    String deviceOutput = '';
    try {
      final result = await Process.run('powershell', [
        '-NoProfile',
        '-Command',
        _windowsSerialPortDeviceScript,
      ]);
      if (result.exitCode == 0) deviceOutput = '${result.stdout}';
    } on ProcessException {
      // Device names are optional; the COM port list remains usable.
    }
    return parseWindowsSerialPortDetails(deviceOutput, ports);
  }

  /// Pairs each live COM port with its device name from the PowerShell JSON output.
  static List<SerialPortInfo> parseWindowsSerialPortDetails(
    String output,
    Iterable<String> livePorts,
  ) {
    final deviceNames = <String, String>{};
    try {
      final decoded = jsonDecode(output.trim());
      final entries = decoded is List ? decoded : [decoded];
      for (final entry in entries) {
        if (entry is! Map) continue;
        final port = '${entry['port'] ?? ''}'.trim().toUpperCase();
        final deviceName = '${entry['deviceName'] ?? ''}'.trim();
        if (RegExp(r'^COM\d+$').hasMatch(port) && deviceName.isNotEmpty) {
          deviceNames.putIfAbsent(port, () => deviceName);
        }
      }
    } on FormatException {
      // Missing or malformed device metadata should not hide the ports.
    }
    final ports =
        livePorts
            .map((port) => port.trim().toUpperCase())
            .where((port) => RegExp(r'^COM\d+$').hasMatch(port))
            .toSet()
            .toList()
          ..sort((a, b) {
            return int.parse(
              a.substring(3),
            ).compareTo(int.parse(b.substring(3)));
          });
    return ports
        .map(
          (port) => SerialPortInfo(port: port, deviceName: deviceNames[port]),
        )
        .toList();
  }

  /// COM port names (COM1, COM12...) found at the end of each output line.
  List<String> _parseComPorts(String output) {
    final ports = <String>{};
    for (final line in output.split('\n')) {
      final parts = line.trim().split(RegExp(r'\s+'));
      if (parts.isEmpty) continue;
      final last = parts.last;
      if (RegExp(r'^COM\d+$', caseSensitive: false).hasMatch(last)) {
        ports.add(last.toUpperCase());
      }
    }
    final list = ports.toList();
    list.sort((a, b) {
      return int.parse(a.substring(3)).compareTo(int.parse(b.substring(3)));
    });
    return list;
  }

  /// CHIRP model ids the bridge can program.
  Future<List<String>> models() async {
    return (await modelCatalog()).models;
  }

  /// Model ids plus vendor groups, from the bridge's list-models command.
  Future<RadioModelCatalog> modelCatalog() async {
    final data = await _run(['list-models']);
    return RadioModelCatalog.fromJson(data);
  }

  /// Loads a user-supplied CHIRP driver (.py or .mod); it then runs in the module
  /// sandbox. Returns the models it adds.
  Future<List<String>> loadModule(String path) async {
    final extension = path.toLowerCase();
    if (!extension.endsWith('.py') && !extension.endsWith('.mod')) {
      throw RadioBridgeException(
        'CHIRP modules must be Python .py files or .mod files.',
      );
    }
    if (!File(path).existsSync()) {
      throw RadioBridgeException('The selected CHIRP module was not found.');
    }
    final previous = _loadedModulePath;
    _loadedModulePath = path;
    try {
      return await models();
    } catch (_) {
      _loadedModulePath = previous;
      if (previous == null) await _moduleSandbox.dispose();
      rethrow;
    }
  }

  /// Stops using the loaded module and deletes its sandbox work folder.
  void unloadModule() {
    _loadedModulePath = null;
    unawaited(_moduleSandbox.dispose());
  }

  /// Driver instructions for [model] (info, experimental warning, steps before
  /// download/upload) from the bridge's model-info command.
  Future<RadioInstructions> instructions(String model) async {
    final data = await _run(['model-info', '--model', model]);
    return RadioInstructions(
      info: data['info'] as String?,
      experimental: data['experimental'] as String?,
      preDownload: data['preDownload'] as String?,
      preUpload: data['preUpload'] as String?,
      writeDisabled: data['writeDisabled'] == true,
      liveRadio: data['liveRadio'] == true,
    );
  }

  /// Channels, capabilities and zones/banks from a saved radio image (optionally
  /// one [zone]). Slots that can't be decoded go to [lastUndecodedChannels].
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
  readImage(String imagePath, {int? zone, String? model}) async {
    lastUndecodedChannels = const [];
    final data = await _run([
      'read-image',
      '--image',
      imagePath,
      if (zone != null) ...['--zone', '$zone'],
      // Lets the bridge open a live radio's CSV snapshot, which CHIRP
      // cannot identify by itself (BTECH UV-PRO report, mailbox UID 1376).
      if (model != null && model.isNotEmpty) ...['--model', model],
    ]);
    lastUndecodedChannels = undecodedChannelsFromJson(
      data['undecodedChannels'],
    );
    return (
      channels: (data['channels'] as List)
          .map(
            (entry) =>
                RadioChannel.fromJson((entry as Map).cast<String, dynamic>()),
          )
          .toList(),
      model: '${data['model']}',
      imagePath: '${data['imagePath']}',
      firmware: _firmwareFromPayload(data),
      capabilities: RadioCapabilities.fromJson(
        (data['features'] as Map).cast<String, dynamic>(),
      ),
      zones: (data['zones'] as List? ?? const [])
          .map(
            (entry) =>
                RadioZone.fromJson((entry as Map).cast<String, dynamic>()),
          )
          .toList(),
      mappings: radioMappingsFromJson(data['mappings'] as List? ?? const []),
      zone: (data['zone'] as num?)?.toInt(),
    );
  }

  /// Capabilities, model and zone list of an image without decoding its channels.
  Future<
    ({
      RadioCapabilities capabilities,
      String? firmware,
      List<RadioZone> zones,
      List<RadioMappingModel> mappings,
      int? zone,
    })
  >
  imageInfo(String imagePath) async {
    final data = await _run([
      'read-image',
      '--image',
      imagePath,
      '--metadata-only',
    ]);
    return (
      firmware: _firmwareFromPayload(data),
      capabilities: RadioCapabilities.fromJson(
        (data['features'] as Map).cast<String, dynamic>(),
      ),
      zones: (data['zones'] as List? ?? const [])
          .map(
            (entry) =>
                RadioZone.fromJson((entry as Map).cast<String, dynamic>()),
          )
          .toList(),
      mappings: radioMappingsFromJson(data['mappings'] as List? ?? const []),
      zone: (data['zone'] as num?)?.toInt(),
    );
  }

  /// Just the capabilities of an image.
  Future<RadioCapabilities> imageCapabilities(String imagePath) async =>
      (await imageInfo(imagePath)).capabilities;

  /// Reads the radio on [port] and saves its image; returns the channels and the
  /// image path. Progress comes through [onProgress].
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
  }) async {
    lastUndecodedChannels = const [];
    final data = await _run([
      'download',
      '--model',
      model,
      '--port',
      port,
      if (zone != null) ...['--zone', '$zone'],
    ], onProgress: onProgress);
    lastUndecodedChannels = undecodedChannelsFromJson(
      data['undecodedChannels'],
    );
    return (
      channels: (data['channels'] as List)
          .map((e) => RadioChannel.fromJson((e as Map).cast<String, dynamic>()))
          .toList(),
      imagePath: data['imagePath'] as String,
      firmware: _firmwareFromPayload(data),
      capabilities: RadioCapabilities.fromJson(
        (data['features'] as Map).cast<String, dynamic>(),
      ),
      zones: (data['zones'] as List? ?? const [])
          .map(
            (entry) =>
                RadioZone.fromJson((entry as Map).cast<String, dynamic>()),
          )
          .toList(),
      mappings: radioMappingsFromJson(data['mappings'] as List? ?? const []),
      zone: (data['zone'] as num?)?.toInt(),
      // Set when the driver recognised newer firmware and the bridge read
      // the radio again as that model (UV-5RM Plus -> UV-5RM Plus v2).
      switchedModel: data['switchedModel'] as String?,
    );
  }

  /// Writes [channels] (and cleared slots and zone changes) into the image and
  /// uploads it to the radio. The channel list goes to the bridge in a temp JSON file.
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
    final temp = File(
      '${Directory.systemTemp.path}/newchirp-upload-$pid-'
      '${DateTime.now().microsecondsSinceEpoch}.json',
    );
    File? mappingFile;
    try {
      await temp.writeAsString(
        jsonEncode(channels.map((e) => e.toJson()).toList()),
      );
      if (mappings != null) {
        mappingFile = File(
          '${Directory.systemTemp.path}/newchirp-mappings-$pid-'
          '${DateTime.now().microsecondsSinceEpoch}.json',
        );
        await mappingFile.writeAsString(
          jsonEncode(radioMappingsToJson(mappings)),
        );
      }
      final data = await _run([
        'upload',
        '--model',
        model,
        '--port',
        port,
        if (zone != null) ...['--zone', '$zone'],
        '--image',
        imagePath,
        '--channels',
        temp.path,
        '--cleared',
        cleared.join(','),
        if (mappingFile != null) ...['--mappings', mappingFile.path],
      ], onProgress: onProgress);
      final skipped = (data['skipped'] as List? ?? const [])
          .map((entry) => (entry as Map).cast<String, dynamic>())
          .toList();
      final adjusted = (data['adjusted'] as List? ?? const [])
          .map((entry) => (entry as Map).cast<String, dynamic>())
          .toList();
      return (
        adjustments: [...skipped, ...adjusted],
        mappings: radioMappingsFromJson(data['mappings'] as List? ?? const []),
        // Set when the driver found nothing it could send and never
        // contacted the radio (TK-359 sends only changed blocks).
        nothingWritten: data['nothingWritten'] == true,
      );
    } finally {
      if (await temp.exists()) await temp.delete();
      if (mappingFile != null && await mappingFile.exists()) {
        await mappingFile.delete();
      }
    }
  }

  /// Saves [imagePath] with the given edits as a new radio file, [outputPath].
  /// Holds channels, banks/zones and settings. No radio is contacted and
  /// [imagePath] is not changed. Returns the channels skipped or adjusted.
  Future<List<Map<String, dynamic>>> saveImage({
    required String model,
    required String imagePath,
    required String outputPath,
    required List<RadioChannel> channels,
    required List<int> cleared,
    List<RadioMappingModel>? mappings,
    int? zone,
  }) async {
    final folder = await Directory.systemTemp.createTemp('newchirp-save-');
    try {
      final channelFile = File('${folder.path}/channels.json');
      await channelFile.writeAsString(
        jsonEncode(channels.map((e) => e.toJson()).toList()),
      );
      final mappingFile = File('${folder.path}/mappings.json');
      if (mappings != null) {
        await mappingFile.writeAsString(
          jsonEncode(radioMappingsToJson(mappings)),
        );
      }
      final output = File('${folder.path}/radio.img');
      final data = await _run([
        'save-image',
        '--model',
        model,
        if (zone != null) ...['--zone', '$zone'],
        '--image',
        imagePath,
        '--output',
        output.path,
        '--channels',
        channelFile.path,
        '--cleared',
        cleared.join(','),
        if (mappings != null) ...['--mappings', mappingFile.path],
      ]);
      // Written only once the whole file is ready.
      await File(outputPath).writeAsBytes(await output.readAsBytes());
      return [
        for (final key in const ['skipped', 'adjusted'])
          for (final entry in data[key] as List? ?? const [])
            (entry as Map).cast<String, dynamic>(),
      ];
    } finally {
      await folder.delete(recursive: true);
    }
  }

  /// Reads the radio's settings from an image or a port (exactly one of the two).
  Future<RadioSettings> readSettings({
    required String model,
    String? imagePath,
    String? port,
    void Function(RadioProgress)? onProgress,
  }) async {
    if ((imagePath == null) == (port == null)) {
      throw ArgumentError(
        'Specify exactly one of imagePath or port for readSettings.',
      );
    }
    final data = await _run([
      'read-settings',
      '--model',
      model,
      if (port != null) ...['--port', port] else ...['--image', imagePath!],
    ], onProgress: onProgress);
    return RadioSettings.fromJson(data);
  }

  /// Applies setting [changes] to the image and writes it to the radio.
  Future<void> writeSettings({
    required String model,
    required String port,
    required String imagePath,
    required List<Map<String, Object?>> changes,
    void Function(RadioProgress)? onProgress,
  }) async {
    final temp = File(
      '${Directory.systemTemp.path}/newchirp-settings-$pid-'
      '${DateTime.now().microsecondsSinceEpoch}.json',
    );
    try {
      await temp.writeAsString(jsonEncode({'changes': changes}));
      await _run([
        'write-settings',
        '--model',
        model,
        '--port',
        port,
        '--image',
        imagePath,
        '--settings',
        temp.path,
      ], onProgress: onProgress);
    } finally {
      if (await temp.exists()) await temp.delete();
    }
  }

  /// Runs one bridge command in a fresh temp folder that is deleted afterwards.
  Future<Map<String, dynamic>> _run(
    List<String> args, {
    void Function(RadioProgress)? onProgress,
  }) async {
    final runtime = await Directory.systemTemp.createTemp('newchirp-run-');
    try {
      return await _runWithRuntime(args, runtime, onProgress: onProgress);
    } finally {
      if (await runtime.exists()) await runtime.delete(recursive: true);
    }
  }

  /// RepeaterBook search through the bridge.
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
    final data = await _run([
      'repeaterbook-search',
      '--country',
      country,
      '--state',
      state,
      '--service',
      service,
      '--filter',
      filter,
      if (latitude != null) ...['--latitude', '$latitude'],
      if (longitude != null) ...['--longitude', '$longitude'],
      if (distance != null) ...['--distance', '$distance'],
      if (fmOnly) '--fm-only',
      if (openOnly) '--open-only',
      '--limit',
      '200',
    ], onProgress: onProgress);
    return RepeaterSearchResults.fromJson(data);
  }

  /// Starts the Python bridge with CHIRP and NewChirp's drivers, streams progress
  /// lines from stderr to [onProgress], and returns the JSON from stdout. A non-zero
  /// exit becomes a RadioBridgeException with a readable message.
  Future<Map<String, dynamic>> _runWithRuntime(
    List<String> args,
    Directory runtime, {
    void Function(RadioProgress)? onProgress,
  }) async {
    _cancelRequested = false;
    final script = await _materializeBridge(runtime);
    final vendor = await _materializePythonDependencies(runtime);
    final source = _findChirpSource();
    final newDrivers = _findNewChirpDrivers();
    final python = await _resolvePython();
    final scsiHelper = _findScsiHelper();
    final libusbRuntime = _findLibusbRuntime();
    final arguments = <String>[
      script,
      '--source',
      source,
      '--vendor',
      vendor,
      if (newDrivers != null) ...['--newchirp-driver-dir', newDrivers],
      if (_loadedModulePath != null) ...['--module', _loadedModulePath!],
      ...args,
    ];
    late final Process process;
    try {
      if (_loadedModulePath != null) {
        final launch = await _moduleSandbox.prepare(
          python: python,
          chirpSource: source,
          driverDir: newDrivers,
          wheel: vendor,
          bridge: script,
          modulePath: _loadedModulePath!,
          arguments: arguments,
          windowsLauncher: Platform.isWindows
              ? File(
                  '${runtime.path}${Platform.pathSeparator}'
                  'newchirp_win_sandbox.py',
                ).path
              : null,
        );
        process = await Process.start(
          launch.executable,
          launch.arguments,
          workingDirectory: launch.workingDirectory,
          environment: {...launch.environment, 'PYTHONIOENCODING': 'utf-8'},
          includeParentEnvironment: false,
        );
      } else {
        process = await Process.start(
          python,
          arguments,
          environment: {
            'NEWCHIRP_SCSI_HELPER': ?scsiHelper,
            'NEWCHIRP_LIBUSB': ?libusbRuntime,
            'PYTHONIOENCODING': 'utf-8',
          },
          includeParentEnvironment: true,
        );
      }
    } on ModuleSandboxException catch (error) {
      throw RadioBridgeException(error.message);
    } on ProcessException catch (error) {
      final detail = _loadedModulePath == null
          ? 'NewChirp could not start its CHIRP helper with "$python" '
                '(${error.message}). If this is the bundled runtime, reinstall '
                'NewChirp using the full official installer.'
          : 'NewChirp could not start the CHIRP module sandbox '
                '(${error.message}).';
      throw RadioBridgeException(detail);
    }
    _activeProcess = process;
    if (_cancelRequested) process.kill(ProcessSignal.sigterm);
    final stdoutFuture = process.stdout.transform(bridgeProcessDecoder).join();
    final stderrLines = <String>[];
    final stderrFuture = process.stderr
        .transform(bridgeProcessDecoder)
        .transform(const LineSplitter())
        .forEach((line) {
          if (!line.startsWith(_progressPrefix)) {
            if (isBenignBridgeStderrLine(line)) return;
            stderrLines.add(line);
            return;
          }
          try {
            final data = jsonDecode(line.substring(_progressPrefix.length));
            if (data is! Map) return;
            final rawFraction = data['fraction'];
            final fraction = rawFraction is num
                ? rawFraction.toDouble().clamp(0.0, 1.0).toDouble()
                : null;
            onProgress?.call(
              RadioProgress(
                label: '${data['label'] ?? 'Working...'}',
                fraction: fraction,
              ),
            );
          } on FormatException {
            stderrLines.add(line);
          }
        });
    late final int exitCode;
    late final String stdout;
    late final String stderr;
    try {
      exitCode = await process.exitCode;
      stdout = (await stdoutFuture).trim();
      await stderrFuture;
      stderr = stderrLines.join('\n').trim();
    } finally {
      if (identical(_activeProcess, process)) _activeProcess = null;
    }
    if (exitCode != 0) {
      final details = stderr.isNotEmpty ? stderr : stdout;
      throw RadioBridgeException(
        radioBridgeFailureMessage(
          exitCode: exitCode,
          details: details,
          moduleSandboxed: _loadedModulePath != null,
        ),
      );
    }
    final output = stdout;
    try {
      return (jsonDecode(output) as Map).cast<String, dynamic>();
    } on FormatException {
      throw RadioBridgeException(
        output.isEmpty
            ? 'The radio bridge completed without returning data.'
            : 'The radio bridge returned an invalid response: $output',
      );
    }
  }

  /// The bundled CHIRP tree uses Python 3.10+ syntax, so prefer an interpreter
  /// that is new enough even when an older system Python is first on PATH.
  Future<String> _resolvePython() async {
    final macRuntime = switch (Abi.current()) {
      Abi.macosArm64 => 'python-arm64',
      Abi.macosX64 => 'python-x64',
      _ => null,
    };
    final allowSystemPython =
        !Platform.isWindows || !kReleaseMode || sourcePath != null;
    return resolvePythonExecutable(
      operatingSystem: Platform.operatingSystem,
      resourcesDirectory: _bundledResourcesDirectory()?.path,
      configuredPath: Platform.environment['NEWCHIRP_PYTHON'],
      macRuntime: macRuntime,
      allowSystemPython: allowSystemPython,
      probe: Process.run,
    );
  }

  /// The app bundle's resources folder (macOS Contents/Resources), or null elsewhere.
  Directory? _bundledResourcesDirectory() {
    final executable = File(Platform.resolvedExecutable);
    if (Platform.isMacOS) {
      final macosDirectory = executable.parent;
      final contentsDirectory = macosDirectory.parent;
      if (!contentsDirectory.path.endsWith('/Contents')) return null;
      return Directory('${contentsDirectory.path}/Resources');
    }
    return executable.parent;
  }

  /// Writes chirp_bridge.py and its helper scripts from the app's assets into [runtime].
  Future<String> _materializeBridge(Directory runtime) async {
    final file = File('${runtime.path}/chirp_bridge.py');
    final data = await _loadAssetBytes('scripts/chirp_bridge.py');
    await file.writeAsString(utf8.decode(data), flush: true);
    final massStorage = File('${runtime.path}/newchirp_mass_storage.py');
    final massStorageData = await _loadAssetBytes(
      'scripts/newchirp_mass_storage.py',
    );
    await massStorage.writeAsBytes(massStorageData, flush: true);
    final usbDfu = File('${runtime.path}/newchirp_usb_dfu.py');
    final usbDfuData = await _loadAssetBytes('scripts/newchirp_usb_dfu.py');
    await usbDfu.writeAsBytes(usbDfuData, flush: true);
    final usbHid = File('${runtime.path}/newchirp_usb_hid.py');
    final usbHidData = await _loadAssetBytes('scripts/newchirp_usb_hid.py');
    await usbHid.writeAsBytes(usbHidData, flush: true);
    if (Platform.isWindows) {
      final sandbox = File('${runtime.path}/newchirp_win_sandbox.py');
      final sandboxData = await _loadAssetBytes(
        'scripts/newchirp_win_sandbox.py',
      );
      await sandbox.writeAsBytes(sandboxData, flush: true);
    }
    return file.path;
  }

  /// Writes the bundled pyserial wheel into [runtime] (Python imports it from there).
  Future<String> _materializePythonDependencies(Directory runtime) async {
    final file = File('${runtime.path}/pyserial-3.5-py2.py3-none-any.whl');
    final data = await _loadAssetBytes(
      'assets/python/pyserial-3.5-py2.py3-none-any.whl',
    );
    await file.writeAsBytes(data, flush: true);
    return file.path;
  }

  /// Asset bytes, cached; falls back to reading the file from known install locations.
  Future<List<int>> _loadAssetBytes(String key) async {
    final cached = _assetCache[key];
    if (cached != null) return cached;
    try {
      final data = Uint8List.fromList(await _assetLoader(key));
      _assetCache[key] = data;
      return data;
    } catch (_) {
      for (final candidate in _bundledAssetCandidates(key)) {
        if (await candidate.exists()) {
          final data = Uint8List.fromList(await candidate.readAsBytes());
          _assetCache[key] = data;
          return data;
        }
      }
      throw RadioBridgeException(
        'NewChirp could not load its bundled helper "$key". '
        'Reinstall the current NewChirp build or verify that the installation '
        'contains data/flutter_assets/$key.',
      );
    }
  }

  /// Places an asset file may be on disk: the working folder, then this platform's
  /// Flutter assets folder.
  Iterable<File> _bundledAssetCandidates(String key) sync* {
    if (!key.contains('..') && !key.startsWith('/')) {
      yield File(key);
    }
    final executable = File(Platform.resolvedExecutable);
    if (Platform.isMacOS) {
      final contents = executable.parent.parent;
      yield File(
        '${contents.path}/Frameworks/App.framework/Versions/A/Resources/'
        'flutter_assets/$key',
      );
      yield File('${contents.path}/Resources/flutter_assets/$key');
    } else {
      yield File('${executable.parent.path}/data/flutter_assets/$key');
    }
  }

  /// CHIRP source folder: the configured path or CHIRP_SOURCE, else the copy
  /// bundled with the app, else a development checkout.
  String _findChirpSource() {
    final configured = sourcePath ?? Platform.environment['CHIRP_SOURCE'];
    if (configured != null && Directory(configured).existsSync()) {
      return Directory(configured).absolute.path;
    }

    final resources = _bundledResourcesDirectory();
    if (resources != null &&
        Directory('${resources.path}/chirp').existsSync()) {
      return resources.absolute.path;
    }

    final candidates = <Directory>[Directory('../chirp-20260626')];
    var cursor = File(Platform.resolvedExecutable).parent;
    for (var i = 0; i < 10; i++) {
      candidates.add(Directory('${cursor.path}/chirp-20260626'));
      candidates.add(Directory('${cursor.path}/../chirp-20260626'));
      cursor = cursor.parent;
    }
    for (final candidate in candidates) {
      if (File('${candidate.path}/chirp/chirp_common.py').existsSync()) {
        return candidate.absolute.path;
      }
    }
    throw RadioBridgeException(
      'The CHIRP driver folder was not found. Keep chirp-20260626 beside '
      'NewChirp, or set the CHIRP_SOURCE environment variable.',
    );
  }

  /// NewChirp's own drivers folder: the settings or NEWCHIRP_DRIVERS, else
  /// the `newchirp_drivers` folder installed beside CHIRP's package. The
  /// bridge loads it after CHIRP's drivers so a NewChirp driver always takes
  /// precedence over an upstream driver with the same ID.
  String? _findNewChirpDrivers() {
    final configured =
        newDriversPath ?? Platform.environment['NEWCHIRP_DRIVERS'];
    if (configured != null && configured.isNotEmpty) {
      final directory = Directory(configured);
      return directory.existsSync() ? directory.absolute.path : null;
    }
    try {
      final bundled = Directory('${_findChirpSource()}/newchirp_drivers');
      if (bundled.existsSync()) return bundled.absolute.path;
    } on RadioBridgeException {
      return null;
    }
    return null;
  }

  /// The SCSI helper used for USB mass-storage radios on macOS, if found.
  String? _findScsiHelper() {
    final configured = Platform.environment['NEWCHIRP_SCSI_HELPER'];
    final resources = _bundledResourcesDirectory();
    final candidates = <String>[
      if (configured != null && configured.isNotEmpty) configured,
      if (resources != null) '${resources.path}/newchirp_scsi',
      'tools/newchirp_scsi_mac',
      'build/newchirp_scsi_mac',
    ];
    for (final candidate in candidates) {
      if (File(candidate).existsSync()) return File(candidate).absolute.path;
    }
    return null;
  }

  /// The bundled libusb library (for USB radios), if found.
  String? _findLibusbRuntime() {
    final configured = Platform.environment['NEWCHIRP_LIBUSB'];
    final resources = _bundledResourcesDirectory();
    final candidates = <String>[
      if (configured != null && configured.isNotEmpty) configured,
      if (resources != null) '${resources.path}/libusb-1.0.dylib',
      if (resources != null) '${resources.path}/libusb-1.0.so.0',
      if (resources != null) '${resources.path}/libusb-1.0.dll',
      if (Platform.isMacOS) '/opt/homebrew/lib/libusb-1.0.dylib',
      if (Platform.isMacOS) '/usr/local/lib/libusb-1.0.dylib',
    ];
    for (final candidate in candidates) {
      if (File(candidate).existsSync()) return File(candidate).absolute.path;
    }
    return null;
  }
}
