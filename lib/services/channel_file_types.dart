import 'dart:io';

/// File types the Open channel file dialog accepts.
///
/// 'dat': Quansheng UV-K10 Pro CPS backups, recognised by the driver.
const channelFileExtensions = [
  'csv',
  'img',
  'icf',
  'itm',
  'd72',
  'xml',
  'dat',
];

/// Whether [path] can be handed to the channel-file importers.
///
/// macOS documents such as Pages, Numbers and Keynote files are folders
/// (packages), and the open dialog can still return one. Passed on, the
/// CHIRP bridge failed with "[Errno 21] Is a directory" (2026-12-17,
/// mailbox UID 1553). Folders and unlisted extensions are refused before
/// anything is read.
Future<bool> isOpenableChannelFile(String path) async {
  if (await FileSystemEntity.isDirectory(path)) return false;
  final name = path.split(RegExp(r'[\\/]')).last.toLowerCase();
  final dot = name.lastIndexOf('.');
  if (dot < 0) return false;
  return channelFileExtensions.contains(name.substring(dot + 1));
}
