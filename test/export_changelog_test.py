"""Tests for the public change log export (scripts/export_changelog.py)."""

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parent.parent


def _load():
    spec = importlib.util.spec_from_file_location(
        "newchirp_export_changelog", ROOT / "scripts/export_changelog.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


exporter = _load()


def _write(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record), encoding="utf-8")


class ExportChangelogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = self.root / "store"
        (self.root / "docs").mkdir()
        self.notes = self.root / "docs" / "notes.json"
        self._item("w-20261201-aaaa", "macOS 1.0.90 published",
                   "2026-12-01 10:00:00")
        self._item("w-20261202-bbbb",
                   "macOS 1.0.91 published (FT-991A modes, TK-863G retry)",
                   "2026-12-02 10:00:00")
        self._item("w-20261203-cccc", "Linux 1.0.80 published",
                   "2026-12-03 10:00:00")
        self._item("w-20261204-dddd", "Mobile cable bug",
                   "2026-12-04 10:00:00", kind="bug", model="Android app")
        _write(self.store / "events" / "w-20261204-dddd" / "e.json", {
            "item": "w-20261204-dddd",
            "summary": "Android 1.0.33 (+32) uploaded",
            "details": "",
        })

    def tearDown(self):
        self.tmp.cleanup()

    def _item(self, uid, title, created, kind="release", model="macOS desktop"):
        _write(self.store / "items" / ("%s.json" % uid), {
            "uid": uid, "kind": kind, "manufacturer": "NewChirp",
            "model": model, "title": title, "created_at": created,
            "occurred_at": None, "summary": "SHA-256 deadbeefdeadbeef",
        })

    def _build(self, releases, commits=()):
        self.notes.write_text(json.dumps({"releases": releases}),
                              encoding="utf-8")
        return exporter.build(
            self.store, self.notes, repo=self.root,
            commit_exists=lambda sha, repo: sha in commits)

    def test_curated_notes_win_and_highlights_fill_in(self):
        data, skipped = self._build([{
            "platform": "macos", "version": "1.0.90",
            "summary": "Small fixes.",
            "notes": [{"type": "fix", "text": "VX-3 banks fixed."}],
        }])
        macos = data["platforms"][0]
        self.assertEqual(macos["id"], "macos")
        self.assertEqual([r["version"] for r in macos["releases"]],
                         ["1.0.91", "1.0.90"])
        newest, older = macos["releases"]
        self.assertEqual(newest["anchor"], "macos-1-0-91")
        self.assertEqual(newest["date"], "2026-12-02")
        self.assertEqual([n["text"] for n in newest["notes"]],
                         ["FT-991A modes", "TK-863G retry"])
        self.assertEqual(older["summary"], "Small fixes.")
        self.assertEqual(older["notes"],
                         [{"type": "fix", "text": "VX-3 banks fixed."}])
        # Linux 1.0.80 has neither notes nor highlights.
        self.assertEqual(skipped, ["linux 1.0.80"])
        self.assertEqual(data["updated"], "2026-12-02")

    def test_output_has_no_internal_references(self):
        data, _ = self._build([])
        text = json.dumps(data)
        for needle in ("w-2026", "deadbeef", "desktop:", "uid"):
            self.assertNotIn(needle, text)

    def test_overlay_release_needs_evidence_and_date(self):
        entry = {"platform": "android", "version": "1.0.33",
                 "notes": [{"type": "fix", "text": "PL2303GC cables work."}]}
        with self.assertRaisesRegex(exporter.ChangelogError, "evidence"):
            self._build([entry])
        entry["evidence"] = ["ledger:w-20261204-dddd"]
        with self.assertRaisesRegex(exporter.ChangelogError, "date"):
            self._build([entry])
        entry["date"] = "2026-12-05"
        data, _ = self._build([entry])
        android = [p for p in data["platforms"] if p["id"] == "android"][0]
        self.assertEqual(android["releases"][0]["date"], "2026-12-05")

    def test_evidence_must_mention_the_release(self):
        entry = {"platform": "android", "version": "1.0.34",
                 "date": "2026-12-06",
                 "evidence": ["ledger:w-20261204-dddd"],
                 "notes": [{"type": "fix", "text": "Fixed."}]}
        with self.assertRaisesRegex(exporter.ChangelogError, "never mentions"):
            self._build([entry])
        entry["evidence"] = ["ledger:w-20990101-ffff"]
        with self.assertRaisesRegex(exporter.ChangelogError, "no ledger item"):
            self._build([entry])

    def test_commit_and_document_evidence(self):
        (self.root / "docs" / "STATE.md").write_text(
            "- Windows `1.0.88` is live.\n", encoding="utf-8")
        entry = {"platform": "windows", "version": "1.0.88",
                 "date": "2026-12-06",
                 "evidence": ["desktop:01e7878ee", "doc:docs/STATE.md"],
                 "notes": [{"type": "feature", "text": "Tabs reopen."}]}
        with self.assertRaisesRegex(exporter.ChangelogError, "commit"):
            self._build([entry])
        data, _ = self._build([entry], commits={"01e7878ee"})
        self.assertEqual(data["platforms"][1]["id"], "windows")
        entry["evidence"] = ["doc:../outside.md"]
        with self.assertRaisesRegex(exporter.ChangelogError, "not found"):
            self._build([entry])

    def test_private_text_is_refused(self):
        for text in ("Thanks to ham@example.com", "See mailbox UID 1285",
                     "Ledger w-20261206-0028", "Built from 9b42c7d8c",
                     "File in /Volumes/RICKEXT/x", "ref desktop:abc"):
            with self.subTest(text=text):
                with self.assertRaisesRegex(exporter.ChangelogError,
                                            "contains"):
                    self._build([{"platform": "macos", "version": "1.0.90",
                                  "notes": [{"type": "fix", "text": text}]}])

    def test_rejects_unknown_note_type_and_duplicates(self):
        note = {"platform": "macos", "version": "1.0.90",
                "notes": [{"type": "misc", "text": "x"}]}
        with self.assertRaisesRegex(exporter.ChangelogError, "note type"):
            self._build([note])
        note["notes"][0]["type"] = "fix"
        with self.assertRaisesRegex(exporter.ChangelogError, "twice"):
            self._build([note, dict(note)])

    def test_hidden_and_per_platform_limit(self):
        self.notes.write_text(json.dumps({"releases": [
            {"platform": "macos", "version": "1.0.91", "hidden": True}]}),
            encoding="utf-8")
        data, _ = exporter.build(self.store, self.notes, repo=self.root)
        self.assertEqual(data["platforms"], [])
        self.notes.write_text(json.dumps({"releases": [
            {"platform": "macos", "version": "1.0.90",
             "notes": [{"type": "fix", "text": "x"}]}]}), encoding="utf-8")
        data, _ = exporter.build(self.store, self.notes, repo=self.root,
                                 per_platform=1)
        self.assertEqual([r["version"] for r in data["platforms"][0]["releases"]],
                         ["1.0.91"])

    def test_checked_in_notes_export_cleanly(self):
        data, _ = exporter.build()
        ids = [platform["id"] for platform in data["platforms"]]
        self.assertEqual(ids, ["macos", "windows", "linux", "android", "ios"])
        for platform in data["platforms"]:
            versions = [r["version"] for r in platform["releases"]]
            self.assertEqual(
                versions,
                sorted(versions, key=exporter.version_key, reverse=True))
            anchors = {r["anchor"] for r in platform["releases"]}
            self.assertEqual(len(anchors), len(versions))
            for release in platform["releases"]:
                self.assertNotIn(".", release["anchor"])


if __name__ == "__main__":
    unittest.main()
