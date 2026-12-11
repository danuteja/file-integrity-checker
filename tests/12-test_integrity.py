"""Tests for integrity.py. Run with: python3 -m unittest discover -s tests -v"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import integrity  # noqa: E402


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.folder = self.root / "data"
        self.folder.mkdir()
        (self.folder / "one.txt").write_text("first file\n", encoding="utf-8")
        (self.folder / "two.txt").write_text("second file\n", encoding="utf-8")
        (self.folder / "nested").mkdir()
        (self.folder / "nested" / "three.txt").write_text("third file\n", encoding="utf-8")
        self.baseline_path = self.root / "baseline.json"

    def tearDown(self):
        self.tmp.cleanup()

    def make_baseline(self):
        files = integrity.scan(self.folder, integrity.DEFAULT_EXCLUDES)
        integrity.write_baseline(self.folder, files, self.baseline_path)
        return integrity.read_baseline(self.baseline_path)

    def test_scan_hashes_every_file(self):
        files = integrity.scan(self.folder, integrity.DEFAULT_EXCLUDES)
        self.assertEqual(sorted(files), ["nested/three.txt", "one.txt", "two.txt"])
        self.assertEqual(len(files["one.txt"]["sha256"]), 64)

    def test_clean_folder_verifies(self):
        baseline = self.make_baseline()
        current = integrity.scan(self.folder, integrity.DEFAULT_EXCLUDES)
        result = integrity.compare(baseline, current)
        self.assertTrue(result["ok"])
        self.assertEqual(result["unchanged"], 3)

    def test_modified_file_is_reported(self):
        baseline = self.make_baseline()
        (self.folder / "two.txt").write_text("changed content\n", encoding="utf-8")
        current = integrity.scan(self.folder, integrity.DEFAULT_EXCLUDES)
        result = integrity.compare(baseline, current)
        self.assertFalse(result["ok"])
        self.assertEqual(result["modified"], ["two.txt"])

    def test_same_size_edit_is_still_caught(self):
        baseline = self.make_baseline()
        (self.folder / "one.txt").write_text("first filf\n", encoding="utf-8")
        current = integrity.scan(self.folder, integrity.DEFAULT_EXCLUDES)
        self.assertEqual(integrity.compare(baseline, current)["modified"], ["one.txt"])

    def test_added_and_missing_files_are_reported(self):
        baseline = self.make_baseline()
        (self.folder / "new.txt").write_text("added later\n", encoding="utf-8")
        (self.folder / "nested" / "three.txt").unlink()
        current = integrity.scan(self.folder, integrity.DEFAULT_EXCLUDES)
        result = integrity.compare(baseline, current)
        self.assertEqual(result["added"], ["new.txt"])
        self.assertEqual(result["missing"], ["nested/three.txt"])

    def test_baseline_file_is_not_hashed_into_itself(self):
        baseline_path = self.folder / "baseline.json"
        files = integrity.scan(self.folder, integrity.DEFAULT_EXCLUDES, skip=baseline_path)
        integrity.write_baseline(self.folder, files, baseline_path)
        reloaded = integrity.read_baseline(baseline_path)
        self.assertNotIn("baseline.json", reloaded["files"])

    def test_exclude_patterns_are_respected(self):
        (self.folder / "notes.pyc").write_text("binary-ish\n", encoding="utf-8")
        files = integrity.scan(self.folder, ("*.pyc",))
        self.assertNotIn("notes.pyc", files)

    def test_cli_exit_codes(self):
        self.assertEqual(integrity.main(["baseline", str(self.folder), "-o", str(self.baseline_path)]), 0)
        self.assertEqual(integrity.main(["verify", str(self.folder), "-f", str(self.baseline_path)]), 0)
        (self.folder / "one.txt").write_text("tampered\n", encoding="utf-8")
        self.assertEqual(integrity.main(["verify", str(self.folder), "-f", str(self.baseline_path)]), 1)

    def test_bad_baseline_file_exits_two(self):
        bad = self.root / "bad.json"
        bad.write_text(json.dumps({"hello": "world"}), encoding="utf-8")
        self.assertEqual(integrity.main(["verify", str(self.folder), "-f", str(bad)]), 2)

    def test_missing_folder_exits_two(self):
        self.assertEqual(integrity.main(["baseline", str(self.root / "nope")]), 2)


if __name__ == "__main__":
    unittest.main()
