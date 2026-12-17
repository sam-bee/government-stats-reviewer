import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from check_run import ROOT, artefacts, check


class Handoffs(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.trace = self.root / "run.jsonl"
        self.names = ["alpha", "charlie"]
        researchers = [name + "-researcher" for name in self.names]
        self.first_pass = ["main", "document-retriever", *researchers]
        self.roles = [*self.first_pass, *researchers, "reviewer"]
        self.write_trace()
        files = ["00-research-brief/README.md", "01-raw-official-documents/catalogue/index.md",
                 "01-raw-official-documents/fetches.jsonl", "07-review/output/review.md",
                 "08-lead-summary/stages.md", "08-lead-summary/summary.md"]
        for i, name in zip((2, 4), self.names, strict=True):
            for item in ("plan/coverage.md", "research-outcomes/draft.md", "research-outcomes/final.md"):
                files.append(f"{i:02}-{name}-research/{item}")
        self.expected = set(files)
        for name in files:
            path = self.root / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text("Example")
        self.summary = self.root / "08-lead-summary/summary.md"
        self.summary.write_text("# Complete\nThe archive was incomplete.")

    def write_trace(self, *extra):
        start = "2020-01-01T00:00:00Z"
        with self.trace.open("w") as f:
            for role in self.roles:
                print(json.dumps({"event": "start", "role": role, "utc": start}), file=f)
            for event in extra:
                print(json.dumps(event), file=f)

    def cli(self):
        return subprocess.run(["python3", "-I", str(ROOT / "pipeline/check_run.py"),
                               "--content", self.root, "--events", self.trace],
                              capture_output=True, text=True)

    def test_review_work_and_output(self):
        review = self.root / "07-review"
        work = review / "work"
        work.mkdir()
        (work / "verify.txt").write_text("Calculations")
        self.assertEqual(set(artefacts()), self.expected)
        self.assertEqual(list(check(self.root, self.trace)), [])
        extra = review / "output/verify.txt"
        extra.write_text("Misplaced")
        self.assertIn("Unexpected 07-review/output/verify.txt", next(check(self.root, self.trace)))
        extra.unlink()
        (review / "output/review.md").rename(work / "review.md")
        self.assertEqual(list(check(self.root, self.trace)), ["Missing 07-review/output/review.md"])
        (review / "output/review.md").symlink_to(work / "review.md")
        self.assertEqual(list(check(self.root, self.trace)), ["Unexpected link 07-review/output/review.md"])

    def test_missing_lead_skips_stage_and_file_checks(self):
        self.roles = []
        self.write_trace({"event": "blocked", "role": "reviewer"})
        self.summary.unlink()
        self.assertEqual(list(check(self.root, self.trace)), [
            "Inspect blocked event for reviewer",
            "No Lead session in event log",
        ])

    def test_interrupted_before_second_passes_and_review(self):
        self.roles = self.first_pass
        self.summary.write_text("# Incomplete")
        self.write_trace({"event": "delegate", "role": "main", "child": "charlie-researcher"})
        issues = list(check(self.root, self.trace))
        for name in self.names:
            self.assertIn(f"Missing stage for {name}-researcher (1/2 starts)", issues)
        self.assertIn("Missing stage for reviewer (0/1 starts)", issues)
        self.assertIn("Lead summary marked incomplete", issues)

    def test_early_review_and_invalid_events(self):
        self.roles[-2:] = ["reviewer", "charlie-researcher", "reviewer"]
        self.write_trace({"event": "start", "role": "bravo-research-assistant"},
                         {"event": "skills-blocked", "role": "charlie-researcher"},
                         {"event": "provider-blocked", "role": "alpha-researcher"})
        issues = list(check(self.root, self.trace))
        self.assertIn("Unexpected role bravo-research-assistant", issues)
        self.assertIn("Review started before the second pass for charlie-researcher", issues)
        self.assertIn("Inspect skills-blocked event for charlie-researcher", issues)
        self.assertIn("Inspect provider-blocked event for alpha-researcher", issues)

    def test_missing_misfiled_and_old(self):
        (self.root/"04-charlie-research/research-outcomes/final.md").unlink()
        (self.root/"02-alpha-research/research-outcomes/dump.csv").touch()
        os.utime(self.root/"02-alpha-research/research-outcomes/final.md", (1, 1))
        result = self.cli()
        self.assertEqual(result.returncode, 1)
        for expected in ("Missing 04-charlie", "02-alpha-research/research-outcomes has", "Predates this run 02-alpha"):
            self.assertIn(expected, result.stdout)

    def test_token_totals_group_assistants_by_team(self):
        usage = dict(input=12, cacheRead=20, cacheWrite=0, output=8, totalTokens=40, reasoningTokens=3)
        roles = ("main", "alpha-researcher", "alpha-research-assistant", "charlie-researcher")
        self.write_trace(*[dict(event="usage", role=name, usage=usage) for name in roles],
                         dict(event="usage", role="reviewer", usage={}))
        result = self.cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = [" ".join(line.split()) for line in result.stdout.splitlines()]
        self.assertIn("alpha 24 40 0 16 80", lines)
        self.assertIn("charlie 12 20 0 8 40", lines)
        self.assertIn("Total 48 80 0 32 160", lines)
        self.assertIn("Responses excluded for incomplete usage data: 1", lines)
