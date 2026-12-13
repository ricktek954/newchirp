import 'dart:convert';

import 'radio_channel.dart';

/// Fingerprint of the channel list last read from, imported from, or written
/// to the stored radio image.
///
/// Screen edits are compared with this so Discard and Write follow the radio
/// image, not whether a CSV file was saved.
class ChannelImageBaseline {
  const ChannelImageBaseline({
    required this.imagePath,
    required this.zone,
    required this.signature,
    this.mappingSignature = '',
    required this.loadedFromRadio,
  });

  final String imagePath;
  final int? zone;
  final String signature;
  final String mappingSignature;
  final bool loadedFromRadio;
}

enum ChannelImageMatch {
  noImage,
  notLoaded,
  matchesRadio,
  matchesImage,
  differs,
}

/// Fingerprint (JSON text) of a channel list plus its cleared slots, sorted by
/// location so the same channels always give the same string.
String channelListSignature(
  List<RadioChannel> channels,
  Iterable<int> cleared,
) {
  final encoded = [...channels]
    ..sort((left, right) => left.location.compareTo(right.location));
  final clearedLocations = cleared.toList()..sort();
  return jsonEncode({
    'channels': encoded.map((channel) => channel.toJson()).toList(),
    'cleared': clearedLocations,
  });
}

/// Cleared slots to retain when replacing the current channel library.
///
/// Active locations present before the replacement but absent from the new
/// list must be erased from the radio on upload. Explicit clears remain unless
/// the replacement puts a channel in that slot.
Set<int> clearedLocationsAfterReplacement({
  required Iterable<RadioChannel> previousChannels,
  required Iterable<int> previousCleared,
  required Iterable<RadioChannel> replacementChannels,
}) {
  final replacementLocations = replacementChannels
      .where((channel) => !channel.cleared)
      .map((channel) => channel.location)
      .toSet();
  final previousActive = previousChannels
      .where((channel) => !channel.cleared)
      .map((channel) => channel.location)
      .toSet();
  return previousCleared
      .where((location) => !replacementLocations.contains(location))
      .toSet()
    ..addAll(previousActive.difference(replacementLocations));
}

/// All radio locations that must be blank for the current library to match.
///
/// Clear tracking can become incomplete after replacing a library, importing
/// external data, or moving channels between views. For a full-image upload,
/// any in-range location not present as an active channel is empty.
Set<int> clearedLocationsForUpload({
  required Iterable<RadioChannel> channels,
  required Iterable<int> existingCleared,
  int? minimum,
  int? maximum,
}) {
  final cleared = existingCleared.toSet();
  final active = channels
      .where((channel) => !channel.cleared)
      .map((channel) => channel.location)
      .toSet();
  if (minimum != null && maximum != null && maximum >= minimum) {
    for (var location = minimum; location <= maximum; location++) {
      if (!active.contains(location)) cleared.add(location);
    }
  }
  return cleared;
}

/// How the on-screen channel list relates to the stored radio image: no image,
/// not loaded this session, identical to it, or edited since.
ChannelImageMatch channelImageMatch({
  required String? imagePath,
  required int? zone,
  required List<RadioChannel> channels,
  required Iterable<int> cleared,
  String mappingSignature = '',
  required ChannelImageBaseline? baseline,
}) {
  if (imagePath == null) return ChannelImageMatch.noImage;
  if (baseline == null || baseline.imagePath != imagePath) {
    return ChannelImageMatch.notLoaded;
  }
  // Replacing the library clears the selected zone. Keep comparing against
  // the zone that was loaded until the user chooses a different one.
  if (zone != null && zone != baseline.zone) {
    return ChannelImageMatch.notLoaded;
  }
  final current = channelListSignature(channels, cleared);
  if (current != baseline.signature ||
      mappingSignature != baseline.mappingSignature) {
    return ChannelImageMatch.differs;
  }
  return baseline.loadedFromRadio
      ? ChannelImageMatch.matchesRadio
      : ChannelImageMatch.matchesImage;
}

/// Status-bar sentence explaining [match] to the user.
String channelImageStatusText(ChannelImageMatch match) => switch (match) {
  ChannelImageMatch.noImage =>
    'No stored radio image. Read the radio before writing channels.',
  // A CSV or edited list opened before this session's read has no radio
  // memory to go into yet. Writing it over an older stored image could send
  // another radio's settings, so the user reads first (2026-11-24 report).
  ChannelImageMatch.notLoaded =>
    'Read the radio before writing this channel list. NewChirp writes it '
        'into a fresh copy of the radio\'s memory, so the radio keeps its '
        'own settings.',
  ChannelImageMatch.matchesRadio =>
    'Channels, banks, and zones match the values last read from the radio.',
  ChannelImageMatch.matchesImage =>
    'Channels, banks, and zones match the stored radio image.',
  ChannelImageMatch.differs => 'Unsaved radio changes',
};

/// True when Write may be enabled: not busy, a port, a radio model and an
/// image that was loaded this session, and no invalid channels unless
/// [allowIncompatibleReview] is set because the caller offers a review/skip
/// step for them.
bool channelLibraryWriteReady({
  required ChannelImageMatch match,
  required bool busy,
  required int invalidCount,
  bool allowIncompatibleReview = false,
  required bool hasPort,
  required bool hasRadioModel,
  required bool hasRadioImage,
}) {
  final imageReady = switch (match) {
    ChannelImageMatch.matchesRadio ||
    ChannelImageMatch.matchesImage ||
    ChannelImageMatch.differs => true,
    ChannelImageMatch.noImage || ChannelImageMatch.notLoaded => false,
  };
  return !busy &&
      (invalidCount == 0 || allowIncompatibleReview) &&
      hasPort &&
      hasRadioModel &&
      hasRadioImage &&
      imageReady;
}

/// Channel counts and the radio-image match for one library refresh.
class ChannelLibrarySnapshot {
  const ChannelLibrarySnapshot({
    required this.match,
    required this.needsAttention,
    required this.activeCount,
    required this.scanEnabledCount,
  });

  static const empty = ChannelLibrarySnapshot(
    match: ChannelImageMatch.noImage,
    needsAttention: 0,
    activeCount: 0,
    scanEnabledCount: 0,
  );

  final ChannelImageMatch match;
  final int needsAttention;
  final int activeCount;
  final int scanEnabledCount;
}

/// Counts channels and compares with the radio image for one library refresh.
ChannelLibrarySnapshot channelLibrarySnapshot({
  required String? imagePath,
  required int? zone,
  required List<RadioChannel> channels,
  required Iterable<int> cleared,
  String mappingSignature = '',
  required ChannelImageBaseline? baseline,
  required int? memoryStart,
  required int? memoryEnd,
  int? maximumNameLength,
  required String? radioModel,
  List<double> validTuningSteps = const [],
  List<({double startMhz, double endMhz})> validBands = const [],
  List<String> validModes = const [],
  List<String> validToneModes = const [],
  List<String> validCrossModes = const [],
  bool hasTuningStep = true,
}) {
  var activeCount = 0;
  var scanEnabledCount = 0;
  var needsAttention = 0;
  for (final channel in channels) {
    if (channel.cleared) continue;
    activeCount++;
    if (channel.skip.isEmpty) scanEnabledCount++;
    if (channel
        .validate(
          minimumLocation: memoryStart,
          maximumLocation: memoryEnd,
          maximumNameLength: maximumNameLength,
          radioModel: radioModel,
          validTuningSteps: validTuningSteps,
          validBands: validBands,
          validModes: validModes,
          validToneModes: validToneModes,
          validCrossModes: validCrossModes,
          hasTuningStep: hasTuningStep,
        )
        .isNotEmpty) {
      needsAttention++;
    }
  }
  return ChannelLibrarySnapshot(
    match: channelImageMatch(
      imagePath: imagePath,
      zone: zone,
      channels: channels,
      cleared: cleared,
      mappingSignature: mappingSignature,
      baseline: baseline,
    ),
    needsAttention: needsAttention,
    activeCount: activeCount,
    scanEnabledCount: scanEnabledCount,
  );
}

/// Remembers the last library snapshot so search and row selection can skip it.
///
/// Call [markDirty] after an in-place channel edit.
/// [read] also refreshes when the image, zone, baseline, radio, memory
/// limits, channel list, or cleared-slot count changes.
class ChannelLibraryStatsCache {
  var _dirty = true;
  ChannelLibrarySnapshot _snapshot = ChannelLibrarySnapshot.empty;
  List<RadioChannel>? _channels;
  int _channelCount = -1;
  Iterable<int>? _cleared;
  int _clearedCount = -1;
  String? _imagePath;
  int? _zone;
  String _mappingSignature = '';
  ChannelImageBaseline? _baseline;
  int? _memoryStart;
  int? _memoryEnd;
  int? _maximumNameLength;
  String? _radioModel;
  int _tuningStepsHash = 0;
  int _validBandsHash = 0;
  int _validModesHash = 0;
  int _validToneModesHash = 0;
  int _validCrossModesHash = 0;

  /// Forces the next [read] to recompute (after editing a channel in place).
  void markDirty() {
    _dirty = true;
  }

  /// The cached snapshot, recomputed only when an input changed or [markDirty] was called.
  ChannelLibrarySnapshot read({
    required String? imagePath,
    required int? zone,
    required List<RadioChannel> channels,
    required Iterable<int> cleared,
    String mappingSignature = '',
    required ChannelImageBaseline? baseline,
    required int? memoryStart,
    required int? memoryEnd,
    int? maximumNameLength,
    required String? radioModel,
    List<double> validTuningSteps = const [],
    List<({double startMhz, double endMhz})> validBands = const [],
    List<String> validModes = const [],
    List<String> validToneModes = const [],
    List<String> validCrossModes = const [],
    bool hasTuningStep = true,
  }) {
    final tuningStepsHash = Object.hash(
      Object.hashAll(validTuningSteps),
      hasTuningStep,
    );
    final validBandsHash = Object.hashAll(
      validBands.map((band) => Object.hash(band.startMhz, band.endMhz)),
    );
    final validModesHash = Object.hashAll(validModes);
    final validToneModesHash = Object.hashAll(validToneModes);
    final validCrossModesHash = Object.hashAll(validCrossModes);
    final sameInputs =
        !_dirty &&
        identical(channels, _channels) &&
        channels.length == _channelCount &&
        identical(cleared, _cleared) &&
        cleared.length == _clearedCount &&
        imagePath == _imagePath &&
        zone == _zone &&
        mappingSignature == _mappingSignature &&
        identical(baseline, _baseline) &&
        memoryStart == _memoryStart &&
        memoryEnd == _memoryEnd &&
        maximumNameLength == _maximumNameLength &&
        radioModel == _radioModel &&
        tuningStepsHash == _tuningStepsHash &&
        validBandsHash == _validBandsHash &&
        validModesHash == _validModesHash &&
        validToneModesHash == _validToneModesHash &&
        validCrossModesHash == _validCrossModesHash;
    if (sameInputs) return _snapshot;

    final snapshot = channelLibrarySnapshot(
      imagePath: imagePath,
      zone: zone,
      channels: channels,
      cleared: cleared,
      mappingSignature: mappingSignature,
      baseline: baseline,
      memoryStart: memoryStart,
      memoryEnd: memoryEnd,
      maximumNameLength: maximumNameLength,
      radioModel: radioModel,
      validTuningSteps: validTuningSteps,
      validBands: validBands,
      validModes: validModes,
      validToneModes: validToneModes,
      validCrossModes: validCrossModes,
      hasTuningStep: hasTuningStep,
    );
    _dirty = false;
    _channels = channels;
    _channelCount = channels.length;
    _cleared = cleared;
    _clearedCount = cleared.length;
    _imagePath = imagePath;
    _zone = zone;
    _mappingSignature = mappingSignature;
    _baseline = baseline;
    _memoryStart = memoryStart;
    _memoryEnd = memoryEnd;
    _maximumNameLength = maximumNameLength;
    _radioModel = radioModel;
    _tuningStepsHash = tuningStepsHash;
    _validBandsHash = validBandsHash;
    _validModesHash = validModesHash;
    _validToneModesHash = validToneModesHash;
    _validCrossModesHash = validCrossModesHash;
    _snapshot = snapshot;
    return snapshot;
  }
}
