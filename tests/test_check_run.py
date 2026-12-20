"""Offline post-run summary, token accounting, and key artefact checks."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from check_run import artefacts, check, usage_summary
from workspace_layout import RETRIEVER, ROOT, SLOTS, WORKSPACES


def make_row(event, role, **extra):
    row = dict(event=event, role=role)
    if event == "usage":
        row.setdefault("stopReason", "stop")
        row.setdefault("usage", dict(input=12, cacheRead=20, cacheWrite=0, output=8, totalTokens=40))
    row.update(extra)
    return row


class CheckRunTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root, self.trace = tmp / "research-content", tmp / "events.jsonl"
        for name in artefacts():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("objects/test: OK\nexit=0\n" if name.endswith("hash_check.txt") else "OK\n")
        self.summary = self.root / "08-lead-summary/summary.md"
        self.hash_check = self.root / "07-review/work/hash_check.txt"
        self.rows = [make_row("start", "main")]
        for role in ["main", RETRIEVER, *SLOTS, "reviewer"]:
            self.rows.append(make_row("usage", role))

    def issues(self, usage_rows=None):
        self.trace.write_text("".join(json.dumps(r) + "\n" for r in self.rows))
        return list(check(self.root, self.trace, usage_rows=usage_rows))

    def test_valid_run_and_usage_summary(self):
        usage = []
        self.assertEqual(self.issues(usage_rows=usage), [])
        self.assertEqual(len(usage), 15)
        lines = [" ".join(line.split()) for line in usage_summary(usage)]
        self.assertIn("main 12 20 0 8 40", lines)
        self.assertIn(f"{RETRIEVER} 12 20 0 8 40", lines)
        self.assertIn("F1 12 20 0 8 40", lines)
        self.assertIn("H6 12 20 0 8 40", lines)
        self.assertIn("reviewer 12 20 0 8 40", lines)
        self.assertIn("Foxtrot 72 120 0 48 240", lines)
        self.assertIn("Hotel 72 120 0 48 240", lines)
        self.assertIn("Total 180 300 0 120 600", lines)
        self.assertFalse(any("excluded" in line for line in lines))

    def test_missing_symlink_empty_summary_and_hash_check(self):
        (self.root / WORKSPACES["H6"] / "handoff.md").unlink()
        link = self.root / WORKSPACES["F1"] / "handoff.md"
        target = self.root / "target.md"
        target.write_text("OK\n")
        link.unlink()
        link.symlink_to(target)
        (self.root / "07-review/output/review.md").write_text("")
        self.summary.write_text("# INCOMPLETE run\ndetails\n")
        self.hash_check.write_text("objects/test: FAILED\nexit=1\n")
        issues = self.issues()
        self.assertIn(f"Missing {WORKSPACES['H6']}/handoff.md", issues)
        self.assertIn(f"Unexpected link {WORKSPACES['F1']}/handoff.md", issues)
        self.assertIn("Empty or invalid 07-review/output/review.md", issues)
        self.assertIn("Lead summary marked incomplete", issues)
        self.assertIn("Reviewer receipt check requires inspection", issues)
        self.assertEqual(len(issues), 5)

    def test_summary_incomplete_only_checked_on_first_line(self):
        self.summary.write_text("# Final Summary\nSome dataset remained incomplete.\n")
        self.assertEqual(self.issues(), [])

    def test_trace_problems_and_incomplete_usage(self):
        self.rows = [r for r in self.rows if r["event"] != "start"]
        self.rows.extend([
            make_row("blocked", "F2"),
            make_row("denied", "H3"),
            make_row("provider-blocked", "F4"),
            make_row("quota-exhausted", "H5"),
            make_row("setup-blocked", "main"),
            make_row("effort-blocked", "reviewer"),
            make_row("usage", "F1", stopReason="error"),
            make_row("usage", "H1", stopReason="aborted"),
            make_row("usage", "F3", usage={}),
            make_row("usage", "H2", usage=dict(input=0, cacheRead=0, cacheWrite=0, output=0, totalTokens=0)),
            make_row("usage", "H4", usage=dict(input=10, cacheRead=0, cacheWrite=0, output=5, totalTokens=99)),
        ])
        usage = []
        issues = self.issues(usage_rows=usage)
        self.assertIn("No Lead session in event log", issues)
        for event, role in [("blocked", "F2"), ("denied", "H3"), ("provider-blocked", "F4"),
                            ("quota-exhausted", "H5"), ("setup-blocked", "main"), ("effort-blocked", "reviewer")]:
            self.assertIn(f"Inspect {event} for {role}", issues)
        self.assertTrue(any("Inspect error for F1" in i for i in issues))
        self.assertTrue(any("Inspect aborted for H1" in i for i in issues))
        self.assertEqual(sum("Incomplete or inconsistent usage" in i for i in issues), 3)
        summary_lines = list(usage_summary(usage))
        self.assertIn("Responses excluded for incomplete usage data: 1", summary_lines)

    def test_cli_exit_codes_with_Es(self):
        self.trace.write_text("".join(json.dumps(r) + "\n" for r in self.rows))
        cmd = [sys.executable, "-Es", str(ROOT / "pipeline/check_run.py"),
               "--content", str(self.root), "--events", str(self.trace)]
        ok = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn(f"Checking {self.root} against {self.trace.name}", ok.stdout)
        self.assertIn("Total", ok.stdout)
        self.summary.write_text("Incomplete\n")
        bad = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(bad.returncode, 1)
        self.assertIn("- Lead summary marked incomplete", bad.stdout)
