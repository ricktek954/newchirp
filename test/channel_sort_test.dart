import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/models/channel_sort.dart';
import 'package:newchirp/models/radio_channel.dart';

RadioChannel ch(int location, String name, double mhz) =>
    RadioChannel(location: location, name: name, frequency: mhz);

void main() {
  test('names sort in natural order within the slots already used', () {
    // Slots 1, 2, 5 and 9 are used; 3, 4 and 6-8 are empty.
    final channels = [
      ch(1, 'CH 10', 146.52),
      ch(2, 'ch 2', 147.0),
      ch(5, 'Alpha', 145.0),
      ch(9, 'CH 1', 144.0),
    ];
    expect(sortedChannelLocations(channels, ChannelSortKey.name), {
      5: 1, // Alpha
      9: 2, // CH 1
      2: 5, // ch 2
      1: 9, // CH 10
    });
  });

  test('descending reverses the order but blank names stay last', () {
    final channels = [ch(1, '', 146.0), ch(2, 'B', 147.0), ch(3, 'A', 145.0)];
    expect(
      sortedChannelLocations(channels, ChannelSortKey.name, descending: true),
      {2: 1, 3: 2, 1: 3},
    );
    expect(sortedChannelLocations(channels, ChannelSortKey.name), {
      3: 1,
      2: 2,
      1: 3,
    });
  });

  test('frequency sort breaks ties by name and is stable', () {
    final channels = [
      ch(1, 'Z', 462.5625),
      ch(2, 'A', 462.5625),
      ch(3, 'M', 146.52),
      ch(4, 'M', 146.52),
    ];
    expect(sortedChannelLocations(channels, ChannelSortKey.frequency), {
      3: 1,
      4: 2,
      2: 3,
      1: 4,
    });
  });

  test('cleared rows are ignored', () {
    final cleared = ch(2, 'AAA', 140.0)..cleared = true;
    final channels = [ch(1, 'B', 146.0), cleared, ch(3, 'A', 145.0)];
    expect(sortedChannelLocations(channels, ChannelSortKey.name), {
      3: 1,
      1: 3,
    });
  });

  test('compareNatural treats digit runs as numbers, ignoring case', () {
    expect(compareNatural('GMRS 2', 'gmrs 10'), lessThan(0));
    expect(compareNatural('R15', 'R2'), greaterThan(0));
    expect(compareNatural('abc', 'ABC'), isNot(0));
  });
}
