import 'dart:convert';

class RadioMappingEntry {
  const RadioMappingEntry({
    required this.index,
    required this.name,
    required this.channelLocations,
    required this.nameEditable,
  });

  final String index;
  final String name;
  final List<int> channelLocations;
  final bool nameEditable;

  factory RadioMappingEntry.fromJson(Map<String, dynamic> json) =>
      RadioMappingEntry(
        index: '${json['index'] ?? ''}',
        name: '${json['name'] ?? ''}',
        channelLocations: (json['channelLocations'] as List? ?? const [])
            .map((value) => (value as num).toInt())
            .toList(),
        nameEditable: json['nameEditable'] as bool? ?? false,
      );

  /// Copy with a new name and/or channel list.
  RadioMappingEntry copyWith({String? name, List<int>? channelLocations}) =>
      RadioMappingEntry(
        index: index,
        name: name ?? this.name,
        channelLocations: List.of(channelLocations ?? this.channelLocations),
        nameEditable: nameEditable,
      );

  /// Serialized form sent to and from the Python bridge.
  Map<String, Object?> toJson() => {
    'index': index,
    'name': name,
    'channelLocations': channelLocations,
    'nameEditable': nameEditable,
  };
}

class RadioMappingModel {
  const RadioMappingModel({
    required this.index,
    required this.name,
    required this.editable,
    required this.multiple,
    required this.mappings,
  });

  final int index;
  final String name;
  final bool editable;
  final bool multiple;
  final List<RadioMappingEntry> mappings;

  factory RadioMappingModel.fromJson(Map<String, dynamic> json) =>
      RadioMappingModel(
        index: (json['index'] as num?)?.toInt() ?? 0,
        name: '${json['name'] ?? 'Banks'}',
        editable: json['editable'] as bool? ?? false,
        multiple: json['multiple'] as bool? ?? false,
        mappings: (json['mappings'] as List? ?? const [])
            .map(
              (entry) => RadioMappingEntry.fromJson(
                (entry as Map).cast<String, dynamic>(),
              ),
            )
            .toList(),
      );

  /// Zones/banks that hold at least one channel. Some drivers offer an empty
  /// spare entry (the DM-32UV's "New zone") that only becomes a zone once a
  /// channel is added, so it must not count.
  int get usedMappingCount =>
      mappings.where((mapping) => mapping.channelLocations.isNotEmpty).length;

  /// Copy with a new list of mappings (zones/banks).
  RadioMappingModel copyWith({List<RadioMappingEntry>? mappings}) =>
      RadioMappingModel(
        index: index,
        name: name,
        editable: editable,
        multiple: multiple,
        mappings: List.of(mappings ?? this.mappings),
      );

  /// Copy that keeps only channels still present in [activeLocations].
  RadioMappingModel retainingChannels(Set<int> activeLocations) => copyWith(
    mappings: [
      for (final mapping in mappings)
        mapping.copyWith(
          channelLocations: mapping.channelLocations
              .where(activeLocations.contains)
              .toList(),
        ),
    ],
  );

  /// Serialized form sent to and from the Python bridge.
  Map<String, Object?> toJson() => {
    'index': index,
    'name': name,
    'editable': editable,
    'multiple': multiple,
    'mappings': mappings.map((mapping) => mapping.toJson()).toList(),
  };
}

/// Parses the bridge's mapping list, skipping entries that aren't objects.
List<RadioMappingModel> radioMappingsFromJson(List<dynamic> values) => values
    .whereType<Map>()
    .map((entry) => RadioMappingModel.fromJson(entry.cast<String, dynamic>()))
    .toList();

/// Mapping models as JSON for the bridge.
List<Map<String, Object?>> radioMappingsToJson(
  Iterable<RadioMappingModel> models,
) => models.map((model) => model.toJson()).toList();

/// Fixed (non-editable) zone models are derived from channel numbers by the
/// radio, so they never count as a user change.
String radioMappingsSignature(Iterable<RadioMappingModel> models) =>
    jsonEncode(radioMappingsToJson(models.where((model) => model.editable)));

({int start, int end})? mappingRangeAt(
  Iterable<RadioMappingModel> models,
  int location,
) {
  ({int start, int end})? best;
  for (final model in models) {
    for (final mapping in model.mappings) {
      if (!mapping.channelLocations.contains(location)) continue;
      final start = mapping.channelLocations.reduce(
        (current, value) => value < current ? value : current,
      );
      final end = mapping.channelLocations.reduce(
        (current, value) => value > current ? value : current,
      );
      if (best == null || end - start < best.end - best.start) {
        best = (start: start, end: end);
      }
    }
  }
  return best;
}

/// Updates zone/bank membership after channels move. [locations] maps old ->
/// new location (null = channel deleted).
List<RadioMappingModel> remapRadioMappingLocations(
  Iterable<RadioMappingModel> models,
  Map<int, int?> locations,
) {
  return models
      .map(
        // A fixed zone follows the channel number, not the channel, so moving
        // a channel must not move its zone membership.
        (model) => !model.editable
            ? model
            : model.copyWith(
                mappings: [
                  for (final mapping in model.mappings)
                    mapping.copyWith(
                      channelLocations: _remapLocations(
                        mapping.channelLocations,
                        locations,
                      ),
                    ),
                ],
              ),
      )
      .toList();
}

/// Applies [locations] to a list of channel numbers, dropping deleted ones and duplicates.
List<int> _remapLocations(Iterable<int> source, Map<int, int?> locations) {
  final seen = <int>{};
  final remapped = <int>[];
  for (final location in source) {
    final next = locations.containsKey(location)
        ? locations[location]
        : location;
    if (next != null && seen.add(next)) remapped.add(next);
  }
  return remapped;
}
