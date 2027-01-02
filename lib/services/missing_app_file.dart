/// Explains an error caused by one of NewChirp's own files being gone.
///
/// Returns null for any other error. Both reports behind this came from macOS
/// (mailbox UIDs 1976 and 2002): NewChirp was open while an update replaced
/// it, so files it had already listed, or expected to find, were missing.
String? missingAppFileMessage(String error, {required String resourcesPath}) {
  final asset = RegExp('Unable to load asset: "([^"]+)"').firstMatch(error);
  var name = asset?.group(1);
  if (name == null &&
      (error.contains('[Errno 2]') || error.contains('errno = 2')) &&
      resourcesPath.isNotEmpty) {
    final path = RegExp(
      '[\'"](${RegExp.escape(resourcesPath)}[^\'"]+)[\'"]',
    ).firstMatch(error);
    name = path?.group(1);
  }
  if (name == null) return null;
  return 'One of NewChirp\'s own files is missing '
      '(${name.split(RegExp(r'[/\\]')).last}). This can happen when NewChirp '
      'is updated while it is open. Save your channels, quit every NewChirp '
      'window and open NewChirp again. If the message returns, install '
      'NewChirp again from newchirp.net/download.';
}
