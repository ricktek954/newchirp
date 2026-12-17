#!/usr/bin/env python3
"""Export the public change log (release notes) for the NewChirp website.

Each platform keeps its own version line (macOS, Windows, Linux, Android
APK, iOS App Store), so the change log lists releases per platform.

Sources:

* Release items in the driver ledger (``database/driver_work/items``) whose
  title reads ``<Platform> <x.y.z> published``. They give the date.
* ``docs/changelog_notes.json``: the hand-curated, user-facing wording. It
  may also add a release that has no ledger release item, as long as it
  names a date and evidence (a ledger item that mentions the release, a
  desktop commit, or a repository document that mentions it).

A ledger release without curated notes falls back to the short highlights
in its title's parentheses; a release with neither is skipped, because there
is nothing user-facing to say about it.

The output never carries ledger ids, commit hashes, mailbox ids, e-mail
addresses or local paths; the export refuses note text that contains them.

    python3 scripts/export_changelog.py \\
        --out /Volumes/RICKEXT/web/newchirpweb/catalog/changelog.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STORE = ROOT / "database" / "driver_work"
DEFAULT_NOTES = ROOT / "docs" / "changelog_notes.json"
SCHEMA_VERSION = 1

# Ledger title prefix -> (platform id, display name). The order is the order
# the website shows the platforms in.
PLATFORMS = (
    ("macos", "macOS", "macOS"),
    ("windows", "Windows", "Windows"),
    ("linux", "Linux", "Linux"),
    ("android", "Android", "Android"),
    ("ios", "iOS", "iOS"),
)
PLATFORM_BY_PREFIX = {prefix: pid for pid, prefix, _ in PLATFORMS}
PLATFORM_PREFIX = {pid: prefix for pid, prefix, _ in PLATFORMS}
PLATFORM_NAME = {pid: name for pid, _, name in PLATFORMS}
NOTE_TYPES = ("radio", "feature", "fix")

TITLE_RE = re.compile(
    r"^(?P<platform>macOS|Windows|Linux|Android|iOS) "
    r"(?P<version>\d+\.\d+\.\d+) published"
    r"(?: \((?P<highlights>.*)\))?\s*$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Text that must never reach the public page.
PRIVATE_PATTERNS = (
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "an e-mail address"),
    (re.compile(r"\bUIDs?\b|mailbox|msgid|Message-ID", re.I), "a mailbox id"),
    (re.compile(r"\bw-\d{8}-[0-9a-f]{4}\b"), "a ledger id"),
    (re.compile(r"\b[0-9a-f]{9,}\b"), "a commit or file hash"),
    (re.compile(r"(?:/Volumes/|/Users/|/opt/|/home/|[A-Z]:\\)"),
     "a local path"),
    (re.compile(r"\b(?:desktop|mobile|ledger|doc|asc|downloads):\S"),
     "an internal reference"),
)


class ChangelogError(Exception):
    pass


def version_key(version):
    return tuple(int(part) for part in version.split("."))


def check_public_text(text, where):
    for pattern, label in PRIVATE_PATTERNS:
        if pattern.search(text):
            raise ChangelogError("%s contains %s: %r" % (where, label, text))
    return text


def load_ledger(store):
    """Return ({uid: item}, {uid: [event, ...]}) from the JSON store."""
    store = Path(store)
    items = {}
    for path in sorted((store / "items").glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        items[str(record.get("uid", path.stem))] = record
    events = {}
    events_dir = store / "events"
    if events_dir.is_dir():
        for path in sorted(events_dir.rglob("*.json")):
            record = json.loads(path.read_text(encoding="utf-8"))
            events.setdefault(str(record.get("item", "")), []).append(record)
    return items, events


def ledger_releases(items):
    """Map (platform, version) -> release facts from ledger release items."""
    releases = {}
    for uid, item in items.items():
        if item.get("kind") != "release" or item.get("manufacturer") != "NewChirp":
            continue
        match = TITLE_RE.match(item.get("title", ""))
        if not match:
            continue
        platform = PLATFORM_BY_PREFIX[match.group("platform")]
        version = match.group("version")
        highlights = [
            part.strip() for part in (match.group("highlights") or "").split(",")
            if part.strip()
        ]
        date = (item.get("occurred_at") or item.get("created_at") or "")[:10]
        key = (platform, version)
        # Keep the earliest record if a release was logged twice.
        if key in releases and releases[key]["date"] <= date:
            continue
        releases[key] = {"date": date, "highlights": highlights, "uid": uid}
    return releases


def _item_text(uid, items, events):
    item = items.get(uid)
    if item is None:
        return None
    parts = [item.get("title", ""), item.get("summary", "")]
    for event in events.get(uid, []):
        parts.extend([event.get("summary", ""), event.get("details", "") or ""])
    return "\n".join(parts)


def _commit_exists(sha, repo):
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), "cat-file", "-e", "%s^{commit}" % sha],
            capture_output=True, check=False)
    except OSError:
        return False
    return result.returncode == 0


def check_evidence(entry, items, events, repo, commit_exists=_commit_exists):
    """Verify that an overlay-only release is substantiated."""
    platform, version = entry["platform"], entry["version"]
    mention = re.compile(
        r"\b%s `?%s\b" % (re.escape(PLATFORM_PREFIX[platform]),
                          re.escape(version)))
    refs = entry.get("evidence") or []
    if not refs:
        raise ChangelogError(
            "%s %s has no ledger release item, so it needs evidence"
            % (platform, version))
    for ref in refs:
        kind, _, value = ref.partition(":")
        if kind == "ledger":
            text = _item_text(value, items, events)
            if text is None:
                raise ChangelogError("%s %s: no ledger item %s"
                                     % (platform, version, value))
            if not mention.search(text):
                raise ChangelogError(
                    "%s %s: ledger item %s never mentions %s %s"
                    % (platform, version, value,
                       PLATFORM_PREFIX[platform], version))
        elif kind == "desktop":
            if not re.fullmatch(r"[0-9a-f]{7,40}", value) or not commit_exists(
                    value, repo):
                raise ChangelogError("%s %s: desktop commit %s not found"
                                     % (platform, version, value))
        elif kind == "doc":
            path = (repo / value).resolve()
            if repo.resolve() not in path.parents or not path.is_file():
                raise ChangelogError("%s %s: document %s not found"
                                     % (platform, version, value))
            if not mention.search(path.read_text(encoding="utf-8")):
                raise ChangelogError(
                    "%s %s: %s never mentions %s %s"
                    % (platform, version, value, PLATFORM_PREFIX[platform],
                       version))
        else:
            raise ChangelogError("%s %s: unknown evidence ref %r"
                                 % (platform, version, ref))


def _clean_notes(entry, where):
    notes = []
    for note in entry.get("notes") or []:
        kind = note.get("type")
        text = (note.get("text") or "").strip()
        if kind not in NOTE_TYPES:
            raise ChangelogError("%s: note type %r is not one of %s"
                                 % (where, kind, ", ".join(NOTE_TYPES)))
        if not text:
            raise ChangelogError("%s: empty note" % where)
        notes.append({"type": kind, "text": check_public_text(text, where)})
    return notes


def build(store=DEFAULT_STORE, notes_path=DEFAULT_NOTES, repo=ROOT,
          commit_exists=_commit_exists, per_platform=0):
    items, events = load_ledger(store)
    ledger = ledger_releases(items)
    overlay = json.loads(Path(notes_path).read_text(encoding="utf-8"))

    curated = {}
    for entry in overlay.get("releases", []):
        platform = entry.get("platform")
        version = entry.get("version", "")
        where = "%s %s" % (platform, version)
        if platform not in PLATFORM_NAME:
            raise ChangelogError("unknown platform %r" % platform)
        if not VERSION_RE.match(version):
            raise ChangelogError("%s: bad version" % where)
        key = (platform, version)
        if key in curated:
            raise ChangelogError("%s is listed twice in the notes" % where)
        if key not in ledger:
            check_evidence(entry, items, events, Path(repo), commit_exists)
            if not DATE_RE.match(entry.get("date", "")):
                raise ChangelogError("%s needs a date (YYYY-MM-DD)" % where)
        if entry.get("date") and not DATE_RE.match(entry["date"]):
            raise ChangelogError("%s: bad date" % where)
        curated[key] = entry

    by_platform = {pid: [] for pid, _, _ in PLATFORMS}
    skipped = []
    for key in sorted(set(ledger) | set(curated)):
        platform, version = key
        entry = curated.get(key, {})
        facts = ledger.get(key, {})
        where = "%s %s" % key
        if entry.get("hidden"):
            continue
        notes = _clean_notes(entry, where)
        if not notes:
            notes = [
                {"type": "fix", "text": check_public_text(text, where)}
                for text in facts.get("highlights", [])
            ]
        if not notes:
            skipped.append(where)
            continue
        release = {
            "version": version,
            "date": entry.get("date") or facts["date"],
            "anchor": "%s-%s" % (platform, version.replace(".", "-")),
            "notes": notes,
        }
        summary = (entry.get("summary") or "").strip()
        if summary:
            release["summary"] = check_public_text(summary, where)
        by_platform[platform].append(release)

    platforms = []
    for pid, _, name in PLATFORMS:
        releases = sorted(by_platform[pid], key=lambda r: version_key(r["version"]),
                          reverse=True)
        if per_platform:
            releases = releases[:per_platform]
        if releases:
            platforms.append({"id": pid, "name": name, "releases": releases})
    updated = max((r["date"] for p in platforms for r in p["releases"]),
                  default="")
    return {
        "schema": SCHEMA_VERSION,
        "updated": updated,
        "platforms": platforms,
    }, skipped


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path,
                        help="write the JSON here (default: print it)")
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE)
    parser.add_argument("--notes", type=Path, default=DEFAULT_NOTES)
    parser.add_argument("--per-platform", type=int, default=0,
                        help="keep only the newest N releases per platform")
    parser.add_argument("--check", action="store_true",
                        help="fail if --out differs from the fresh export")
    args = parser.parse_args(argv)
    try:
        data, skipped = build(args.store, args.notes,
                              per_platform=args.per_platform)
    except (ChangelogError, json.JSONDecodeError) as exc:
        print("export_changelog: %s" % exc, file=sys.stderr)
        return 1
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if skipped:
        print("Skipped %d releases with no curated notes or highlights "
              "(oldest: %s)" % (len(skipped), skipped[0]), file=sys.stderr)
    if args.check:
        if args.out is None or not args.out.is_file() or \
                args.out.read_text(encoding="utf-8") != text:
            print("export_changelog: %s is out of date" % args.out,
                  file=sys.stderr)
            return 1
        return 0
    if args.out is None:
        sys.stdout.write(text)
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        count = sum(len(p["releases"]) for p in data["platforms"])
        print("Wrote %d releases to %s" % (count, args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
