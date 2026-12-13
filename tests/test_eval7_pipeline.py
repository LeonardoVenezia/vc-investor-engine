"""The eval7 pipeline must be safe to have around: no network without --authorized, no scoring
of an empty or half-labelled set, and saved real pages scored as-is (already pruned text)."""
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).parent / "fixtures" / "extract" / "eval7"
TESTS = Path(__file__).parent


def run(script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TESTS / script), *args],
                          capture_output=True, text=True, timeout=60)


class Eval7PipelineTest(unittest.TestCase):
    def test_capture_refuses_without_authorization(self):
        import tempfile

        before = sorted((BASE / "pages").glob("*.txt"))
        with tempfile.TemporaryDirectory() as d:
            urls = Path(d) / "urls.txt"
            urls.write_text("1 https://example.test/team\n")
            r = run("capture_real_pages.py", "--urls-file", str(urls))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("negado", r.stdout)
        self.assertEqual(sorted((BASE / "pages").glob("*.txt")), before)

    def test_check_refuses_empty_set(self):
        import tempfile

        import label_real_pages as lr

        with tempfile.TemporaryDirectory() as d:
            empty = Path(d) / "labels.json"
            empty.write_text("{}")
            with mock.patch.object(lr, "LABELS", empty):
                self.assertEqual(lr.check(), 1)

    def test_check_refuses_unlabelled_case(self):
        import tempfile

        import label_real_pages as lr

        with tempfile.TemporaryDirectory() as d:
            labels_path = Path(d) / "labels.json"
            labels = {"p1.txt": {"people": [["Ana Ruiz", "Socia"]],
                                 "attribution": {"fund": [], "other": []}, "labelled": False}}
            labels_path.write_text(json.dumps(labels))
            with mock.patch.object(lr, "LABELS", labels_path):
                self.assertEqual(lr.check(), 1)
                labels["p1.txt"]["labelled"] = True
                labels_path.write_text(json.dumps(labels))
                self.assertEqual(lr.check(), 0)

    def test_saved_real_page_is_scored_as_text(self):
        import tempfile

        import bench_extract as be

        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "labels.json").write_text(json.dumps({
                "p1.txt": {"people": [["Ana Ruiz", "Socia"]], "emails": [],
                           "attribution": {"fund": [], "other": []}}}))
            (folder / "p1.txt").write_text("## Equipo\nAna Ruiz, Socia\n")
            t = be.score(folder, verbose=False)
        self.assertEqual(t["name_tp"], 1)
        self.assertEqual(t["name_fp"], 0)


if __name__ == "__main__":
    unittest.main()
