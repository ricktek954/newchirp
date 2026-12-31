import 'package:flutter/material.dart';

import '../l10n/l10n.dart';
import '../services/channel_list_paste.dart';

/// Shows what pasting a list into [column] will do, before anything changes.
/// Pops true to apply the lines that have no problem.
class PasteListDialog extends StatelessWidget {
  const PasteListDialog({
    super.key,
    required this.column,
    required this.rows,
    this.notes = const [],
  });

  final String column;
  final List<PasteListRow> rows;

  /// Extra lines to show above the list.
  final List<String> notes;

  int _count(PasteListAction action) =>
      rows.where((row) => row.action == action).length;

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final scheme = Theme.of(context).colorScheme;
    final changed = _count(PasteListAction.change);
    final created = _count(PasteListAction.create);
    final problems = _count(PasteListAction.problem);
    final usable = changed + created;
    return AlertDialog(
      title: Text(l10n.pasteListInto(column)),
      content: SizedBox(
        width: 560,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              l10n.pasteListSummary(
                rows.first.channel,
                rows.last.channel,
                changed,
                created,
              ),
              key: const ValueKey('paste-list-summary'),
            ),
            if (problems > 0) ...[
              const SizedBox(height: 8),
              Text(
                l10n.pasteListProblems(problems),
                key: const ValueKey('paste-list-problems'),
                style: TextStyle(color: scheme.error),
              ),
            ],
            for (final note in notes) ...[
              const SizedBox(height: 8),
              Text(note),
            ],
            const SizedBox(height: 12),
            Flexible(
              child: SizedBox(
                height: (rows.length * 44.0).clamp(44.0, 360.0),
                child: ListView.builder(
                  itemCount: rows.length,
                  itemBuilder: (context, index) => _row(context, rows[index]),
                ),
              ),
            ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context, false),
          child: Text(l10n.cancel),
        ),
        FilledButton(
          key: const ValueKey('paste-list-apply'),
          onPressed: usable == 0 ? null : () => Navigator.pop(context, true),
          child: Text(l10n.pasteListApply(usable)),
        ),
      ],
    );
  }

  Widget _row(BuildContext context, PasteListRow row) {
    final l10n = context.l10n;
    final scheme = Theme.of(context).colorScheme;
    final muted = TextStyle(color: scheme.onSurfaceVariant);
    final status = switch (row.action) {
      PasteListAction.change => row.before,
      PasteListAction.create => l10n.pasteListNewChannel,
      PasteListAction.same => l10n.pasteListSame,
      PasteListAction.blank => l10n.pasteListBlank,
      PasteListAction.problem => row.problem ?? '',
    };
    final isProblem = row.action == PasteListAction.problem;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(width: 72, child: Text(row.channel, style: muted)),
          SizedBox(
            width: 180,
            child: Text(
              row.after,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              row.action == PasteListAction.change
                  ? l10n.pasteListWas(status)
                  : status,
              style: isProblem ? TextStyle(color: scheme.error) : muted,
            ),
          ),
        ],
      ),
    );
  }
}
