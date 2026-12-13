import '../l10n/l10n.dart';

import 'package:flutter/material.dart';

import '../models/channel_image_baseline.dart';

/// Bottom bar on the Channel Library, matching the Radio settings image bar.
class ChannelLibraryImageBar extends StatelessWidget {
  const ChannelLibraryImageBar({
    super.key,
    required this.match,
    required this.canDiscard,
    required this.canWrite,
    required this.showConnect,
    required this.onDiscard,
    required this.onWrite,
    required this.onConnect,
    this.issueCount = 0,
    this.onReviewIssues,
    this.compatibilityChecked = true,
  });

  final ChannelImageMatch match;
  final bool canDiscard;
  final bool canWrite;
  final bool showConnect;
  final VoidCallback onDiscard;
  final VoidCallback onWrite;
  final VoidCallback onConnect;
  final int issueCount;
  final VoidCallback? onReviewIssues;
  final bool compatibilityChecked;

  /// Card showing whether the channel list matches the radio image, with its action buttons.
  @override
  Widget build(BuildContext context) {
    final differs = match == ChannelImageMatch.differs;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            if (!compatibilityChecked)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                // One line, so a longer translation cannot push the bar
                // past the bottom of the window; the tooltip has it all.
                child: Tooltip(
                  message: context.l10n.channelLibraryCompatibilityUnchecked,
                  child: Text(
                    context.l10n.channelLibraryCompatibilityUnchecked,
                    key: const Key('channel-library-compatibility-unknown'),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(color: Color(0xFF9B5B18)),
                  ),
                ),
              ),
            if (issueCount > 0)
              Row(
                children: [
                  const Icon(
                    Icons.warning_amber_rounded,
                    color: Color(0xFFC46A15),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      context.l10n.channelLibraryNeedsAttention(issueCount),
                      key: const Key('channel-library-write-issues'),
                    ),
                  ),
                  TextButton(
                    key: const Key('channel-library-review-issues'),
                    onPressed: onReviewIssues,
                    child: Text(context.l10n.reviewChannels),
                  ),
                ],
              ),
            Row(
              children: [
                Expanded(
                  child: Text(
                    channelImageStatusText(match),
                    key: const Key('channel-library-image-status'),
                    style: TextStyle(
                      color: differs ? const Color(0xFFC46A15) : Colors.black54,
                      fontWeight: differs ? FontWeight.w700 : FontWeight.w400,
                    ),
                  ),
                ),
                TextButton(
                  key: const Key('channel-library-discard'),
                  onPressed: canDiscard ? onDiscard : null,
                  child: Text(context.l10n.discardChanges),
                ),
                const SizedBox(width: 10),
                if (showConnect)
                  OutlinedButton.icon(
                    key: const Key('channel-library-connect'),
                    onPressed: onConnect,
                    icon: const Icon(Icons.cable),
                    label: Text(context.l10n.connectRadioToWrite),
                  )
                else
                  FilledButton.icon(
                    key: const Key('channel-library-write'),
                    onPressed: canWrite ? onWrite : null,
                    icon: const Icon(Icons.save_outlined),
                    label: Text(context.l10n.uiWriteChannelsToRadio),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
