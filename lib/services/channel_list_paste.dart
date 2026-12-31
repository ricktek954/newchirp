/// Reads a list copied from a text file or spreadsheet so it can be pasted
/// down one column of the channel table.
library;

/// The lines of a pasted list, one per channel.
class PastedList {
  const PastedList({required this.values, required this.hasMoreColumns});

  /// Trimmed text of each line. A blank line inside the list stays as '' so
  /// the lines below it keep their place; blank lines at the end are dropped.
  final List<String> values;

  /// Whether the text had more than one spreadsheet column (only the first
  /// is in [values]).
  final bool hasMoreColumns;

  bool get isEmpty => values.isEmpty;
}

/// Most lines taken from one paste; no supported radio has this many channels.
const maxPastedListLines = 10000;

/// Splits clipboard [text] into one value per line.
PastedList parsePastedList(String text) {
  final values = <String>[];
  var hasMoreColumns = false;
  for (final line in text.split(RegExp(r'\r\n|\r|\n'))) {
    final cells = line.split('\t');
    if (cells.skip(1).any((cell) => cell.trim().isNotEmpty)) {
      hasMoreColumns = true;
    }
    values.add(cells.first.trim());
    if (values.length >= maxPastedListLines) break;
  }
  while (values.isNotEmpty && values.last.isEmpty) {
    values.removeLast();
  }
  return PastedList(values: values, hasMoreColumns: hasMoreColumns);
}

/// A frequency in MHz as people write it: `146.52`, `146,520`, `146.520 MHz`.
/// Null when it is not one plain number, such as `1,146.520`.
double? parsePastedMegahertz(String text) {
  final number = text
      .trim()
      .replaceFirst(RegExp(r'\s*mhz$', caseSensitive: false), '')
      .replaceFirst(',', '.');
  if (!RegExp(r'^(\d+(\.\d*)?|\.\d+)$').hasMatch(number)) return null;
  return double.parse(number);
}

/// What pasting one line does to its channel.
enum PasteListAction { change, create, same, blank, problem }

/// One line of the preview shown before a list is pasted.
class PasteListRow {
  const PasteListRow({
    required this.channel,
    required this.action,
    this.before = '',
    this.after = '',
    this.problem,
  });

  /// Channel number as shown in the table.
  final String channel;
  final PasteListAction action;
  final String before;
  final String after;

  /// Why the line can't be used, for [PasteListAction.problem].
  final String? problem;
}
