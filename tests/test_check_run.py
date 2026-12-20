"""Offline trace accounting and archive handoff checks."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from check_run import artefacts, check, expected_tools, usage_summary
from prepare_run import validate
from workspace_layout import BOARDS, RETRIEVER, SLOTS, TEAMS, WORKSPACES, SOURCES, effort, model


def make_row(event, role, *, row_id=None):
    provider, name = model(role).split("/")
    return dict(
        utc="2020-01-01T00:00:00Z", event=event, id=row_id or role,
        parent="main", role=role, provider=provider, model=name,
        tools=sorted(expected_tools(role)), level=effort(role), wire=effort(role),
        actualModel=name, actualProvider=provider, accurate=True, stopReason="stop",
        usage=dict(input=12, cacheRead=20, cacheWrite=0, output=8, totalTokens=40, reasoningTokens=3),
    )


class Handoffs(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root, self.trace = tmp/"research-content", tmp/"events.jsonl"
        for name in artefacts():
            f = self.root / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("exit=0\n" if name.endswith("hash_check.txt") else "OK")
        (self.root/SOURCES/"objects").mkdir(parents=True, exist_ok=True)
        (self.root/SOURCES/"objects/test").write_text("OK")
        (self.root/SOURCES/"fetches.jsonl").write_text(
            json.dumps(dict(ok=True, path="objects/test", size=2, sha256="a"*64)) + "\n"
        )
        (self.root/"07-review/work/hash_check.txt").write_text("objects/test: OK\nexit=0\n")
        self.summary = self.root / "08-lead-summary/summary.md"
        for board, team in BOARDS.items():
            with (self.root/board).open("w") as stream:
                for slot in TEAMS[team]["slots"]:
                    report = self.root/WORKSPACES[slot]/"outcomes"/(slot.lower()+".md")
                    report.parent.mkdir()
                    report.write_text("Test")
                    for op in ("claim", "done"):
                        print(json.dumps(dict(actor=slot, op=op, key=slot.lower(), text="example")), file=stream)
        self.rows = []
        for group in [["main"], [RETRIEVER], SLOTS, ["reviewer"]]:
            for event in ("start", "prompt", "usage"):
                for role in group:
                    self.rows.append(make_row(event, role, row_id="Retrieve" if role == RETRIEVER else role))
        self.rows.append(self.rows.pop(2))

    def issues(self):
        self.trace.write_text("".join(json.dumps(x)+"\n" for x in self.rows))
        return list(check(self.root,self.trace))

    def test_handoffs_and_totals(self):
        self.assertEqual(self.issues(), [])
        usage = [r for r in self.rows if r["event"]=="usage"]
        lines = [" ".join(line.split()) for line in usage_summary(usage)]
        self.assertIn(f"{RETRIEVER} 12 20 0 8 40", lines)
        self.assertIn("Foxtrot 72 120 0 48 240", lines)
        self.assertIn("Hotel 72 120 0 48 240", lines)
        self.assertIn("Total 180 300 0 120 600", lines)
        self.rows[-1]["usage"] = {}
        self.assertIn("inconsistent usage", self.issues()[0])

    def test_retriever_repeatable_optional_and_ordered(self):
        # A second sequential retrieval call before research is valid.
        extra = [make_row(e, RETRIEVER, row_id="Retrieve-2") for e in ("start", "prompt", "usage")]
        first_slot = next(i for i, r in enumerate(self.rows) if r["role"] in SLOTS)
        self.rows[first_slot:first_slot] = extra
        self.assertEqual(self.issues(), [])
        # Retrieval overlapping or running after research starts is rejected.
        late = [make_row(e, RETRIEVER, row_id="Late") for e in ("start", "prompt", "usage")]
        self.rows[first_slot + 4:first_slot + 4] = late
        self.assertIn("Retrieval did not finish before research", self.issues())
        # Pre-staged run without document-retriever is also accepted.
        self.rows = [r for r in self.rows if r["role"] != RETRIEVER]
        self.assertEqual(self.issues(), [])

    def test_missing_or_stale_files(self):
        self.summary.write_text("Incomplete")
        (self.root/WORKSPACES["H6"]/"handoff.md").unlink()
        os.utime(self.root/WORKSPACES["F1"]/"outcomes/f1.md",(1,1))
        (self.root/"07-review/output/another.txt").touch()
        self.assertEqual(len(self.issues()),4)

    def test_wrong_provider_duplicate_start_and_effort(self):
        self.rows[6]["provider"] = "wrong"
        for row in self.rows:
            if row["event"] == "prompt" and row["role"] == "H3":
                row["wire"] = "high"
            if row["event"] == "prompt" and row["role"] == "F3":
                del row["wire"]
            if row["event"] == "prompt" and row["role"] == RETRIEVER:
                row["level"] = "high"
            if row["event"] == "usage" and row["role"] == "H2":
                row["level"] = "max"
        self.rows.append(self.rows[6])
        msgs = "\n".join(self.issues())
        for kind in ["Unexpected assignment", "Duplicate start", "prompt or effort for H3",
                     "prompt or effort for F3", f"prompt or effort for {RETRIEVER}",
                     "model or effort for H2"]:
            self.assertIn(kind,msgs)

    def test_late_first_request_despite_early_session_start(self):
        first = next(i for i, row in enumerate(self.rows) if row["role"] == "H6" and row["event"] == "prompt")
        self.rows.insert(first + 1, self.rows.pop(first))
        self.assertEqual(self.issues(), ["Twelve-way overlap unconfirmed"])

    def test_early_summary_zero_usage_and_incomplete_receipts(self):
        self.rows.insert(2, self.rows.pop())
        self.rows[2]["usage"] = {k:0 for k in self.rows[2]["usage"]}
        (self.root/"07-review/work/hash_check.txt").write_text("exit=0")
        issues = self.issues()
        self.assertEqual(len(issues), 3)
        self.assertIn("Lead did not finish after review", issues)

    def test_workspace_hygiene_and_bad_sources_rejected(self):
        # Empty/absent workspace and resumable same-roster workspace are both valid.
        validate(self.root.parent / "not-created-yet")
        validate(self.root)
        # Foreign team folder is rejected.
        foreign = self.root / "06-echo-research"
        foreign.mkdir()
        with self.assertRaises(ValueError):
            validate(self.root)
        foreign.rmdir()
        # Receipt checks accept failed/duplicate rows and reject tampered objects.
        bare = self.root.parent/"fresh"
        for name in ("00-research-brief/README.md",f"{SOURCES}/catalogue/index.md",f"{SOURCES}/objects/document"):
            p=bare/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text("OK")
        rec = dict(ok=True, path="objects/document", size=2, sha256="a"*64)
        failed = dict(ok=False, error="HTTP 404")
        dup = dict(ok=True, duplicate=True, path="objects/document", size=2, sha256="a"*64)
        receipts = bare/SOURCES/"fetches.jsonl"
        receipts.write_text("\n".join(json.dumps(r) for r in (rec, failed, dup)) + "\n")
        validate(bare)
        rec["size"] = 3
        receipts.write_text(json.dumps(rec) + "\n")
        with self.assertRaises(ValueError):
            validate(bare)
