import 'radio_channel.dart';

/// What the Sort channels action orders by.
enum ChannelSortKey { name, frequency }

/// New slot for each sorted channel, keyed by its current slot.
///
/// The channels keep the set of slots they already use; only their order
/// within those slots changes. Empty slots, and channels that are not being
/// sorted, stay where they are. Cleared rows are ignored. The sort is stable,
/// so channels that compare equal keep their current order.
///
/// 2026-12-21 request (mailbox UID 1625): sort the Channel Library by name.
Map<int, int> sortedChannelLocations(
  Iterable<RadioChannel> channels,
  ChannelSortKey key, {
  bool descending = false,
}) {
  final chosen = channels.where((channel) => !channel.cleared).toList()
    ..sort((left, right) => left.location.compareTo(right.location));
  final slots = [for (final channel in chosen) channel.location];
  final indexed = [
    for (var index = 0; index < chosen.length; index++) (index, chosen[index]),
  ];
  indexed.sort((left, right) {
    if (key == ChannelSortKey.name) {
      // Unnamed channels go last in either direction.
      final leftBlank = left.$2.name.trim().isEmpty;
      final rightBlank = right.$2.name.trim().isEmpty;
      if (leftBlank != rightBlank) return leftBlank ? 1 : -1;
    }
    var order = _compare(left.$2, right.$2, key);
    if (descending) order = -order;
    return order != 0 ? order : left.$1.compareTo(right.$1);
  });
  return {
    for (var index = 0; index < indexed.length; index++)
      indexed[index].$2.location: slots[index],
  };
}

int _compare(RadioChannel left, RadioChannel right, ChannelSortKey key) {
  switch (key) {
    case ChannelSortKey.name:
      return _compareNames(left.name, right.name);
    case ChannelSortKey.frequency:
      final byFrequency = left.frequency.compareTo(right.frequency);
      return byFrequency != 0
          ? byFrequency
          : _compareNames(left.name, right.name);
  }
}

/// Case-insensitive natural order ("CH 2" before "CH 10"); blank names
/// sort after named ones.
int _compareNames(String left, String right) {
  final a = left.trim();
  final b = right.trim();
  if (a.isEmpty || b.isEmpty) {
    if (a.isEmpty && b.isEmpty) return 0;
    return a.isEmpty ? 1 : -1;
  }
  return compareNatural(a, b);
}

final _chunk = RegExp(r'\d+|\D+');

/// Compares text case-insensitively, treating runs of digits as numbers.
int compareNatural(String left, String right) {
  final a = _chunk.allMatches(left.toLowerCase()).map((m) => m[0]!).toList();
  final b = _chunk.allMatches(right.toLowerCase()).map((m) => m[0]!).toList();
  for (var index = 0; index < a.length && index < b.length; index++) {
    final x = a[index];
    final y = b[index];
    final xNumber = int.tryParse(x);
    final yNumber = int.tryParse(y);
    final order = xNumber != null && yNumber != null
        ? xNumber.compareTo(yNumber)
        : x.compareTo(y);
    if (order != 0) return order;
  }
  final byLength = a.length.compareTo(b.length);
  return byLength != 0 ? byLength : left.compareTo(right);
}
