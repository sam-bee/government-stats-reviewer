from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import unittest

from check_run import artefacts, check


class Handoffs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.trace = self.root / "run.jsonl"
        start = datetime.fromtimestamp(1000, timezone.utc).isoformat()
        with self.trace.open("w") as f:
            for role in ["main", "document-retriever", "openai-researcher", "gemini-researcher",
                         "openai-researcher", "gemini-researcher", "reviewer"]:
                print(json.dumps({"event": "start", "role": role, "utc": start}), file=f)
        for name in artefacts():
            path = self.root / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text("Example")
        self.summary = self.root / "05-lead-summary/summary.md"
        self.outcomes = self.root / "02-openai-research/research-outcomes"

    def test_complete(self):
        self.assertEqual(list(check(self.root, self.trace)), [])

    def test_interruption(self):
        self.trace.write_text("\n".join(self.trace.read_text().splitlines()[:-1]))
        (self.root / "04-deepseek-review/review.md").unlink()
        self.summary.write_text("# Incomplete")
        issues = list(check(self.root, self.trace))
        self.assertEqual(len(issues), 3)
        for expected in ("reviewer", "review.md", "incomplete"):
            self.assertTrue(any(expected in row for row in issues))

    def test_misfiled_and_old(self):
        (self.outcomes / "dump.csv").touch()
        os.utime(self.outcomes / "final.md", (1, 1))
        self.assertEqual(len(list(check(self.root, self.trace))), 2)

    def test_linked_report(self):
        self.summary.unlink()
        self.summary.symlink_to(self.trace)
        self.assertIn("Unexpected link", next(check(self.root, self.trace)))
