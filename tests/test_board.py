from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest

from board import replay, transact

SWARM = "02-foxtrot-research"
BOARD = SWARM + "/board.jsonl"
SLOTS = [f"F{i}" for i in range(1, 7)]


class Board(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / BOARD
        self.path.parent.mkdir()
        self.path.touch()

    def issue(self, who, op, key="revision", text="Compare editions"):
        return transact(self.root, who, dict(op=op, key=key, text=text, actor="F4"))

    def test_race_and_handoff(self):
        self.issue("F6", "offer")

        def take(who):
            try:
                self.issue(who, "claim", text="")
                return who
            except ValueError:
                return None

        with ThreadPoolExecutor(max_workers=6) as workers:
            winner, = filter(None, workers.map(take, SLOTS))
        other = next(x for x in SLOTS if x != winner)
        self.issue(other, "note", text="Can you check the definition?")
        with self.assertRaises(ValueError):
            self.issue(other, "release")
        with self.assertRaises(ValueError):
            self.issue(winner, "claim", "something-else")
        self.issue(winner, "release")
        self.issue(other, "claim")
        with self.assertRaises(ValueError):
            self.issue(other, "done")
        report = self.root / SWARM / other / "outcomes/revision.md"
        report.parent.mkdir(parents=True)
        report.write_text("Results")
        self.issue(other, "done")
        with self.assertRaises(ValueError):
            self.issue(winner, "claim")
        self.assertIn("Can you", self.issue("F3", "list"))
        with self.path.open() as f:
            self.assertEqual(replay(f, "foxtrot")["revision"]["owner"], other)

    def test_independent_boards_and_replay(self):
        other = self.root / "03-hotel-research/board.jsonl"
        other.parent.mkdir()
        other.touch()
        self.issue("F1", "claim", text="Private Foxtrot topic")
        self.assertIn("Empty board", self.issue("H2", "list", key=""))
        transact(self.root, "H1", dict(op="claim", key="revision", text="Other topic", team="foxtrot", actor="F1"))
        self.assertNotIn("Other topic", self.issue("F1", "list"))
        self.assertNotIn("Foxtrot", self.issue("H2", "list"))
        with self.assertRaises(ValueError), other.open() as stream:
            replay(stream, "foxtrot")
        with self.assertRaises(ValueError):
            self.issue("F2", "done")
        report = self.root / "02-foxtrot-research/F1/outcomes/revision.md"
        report.parent.mkdir(parents=True)
        report.write_text("Results")
        self.issue("F1", "done")
        with self.assertRaises(ValueError):
            self.issue("H1", "done")

    def test_reject_untrusted_content(self):
        for args in [("main", "claim"), ("F1", "delete"), ("F1", "claim", "../thing"),
                     ("F1", "claim", "key", "two\nlines")]:
            with self.assertRaises(ValueError):
                self.issue(*args)
        self.assertFalse(self.path.stat().st_size)
        self.issue("F1", "claim")
        report = self.root / SWARM / "F1/outcomes/revision.md"
        report.parent.mkdir(parents=True)
        report.symlink_to("/etc/passwd")
        with self.assertRaises(ValueError):
            self.issue("F1", "blocked")
        self.path.unlink()
        self.path.symlink_to("/etc/passwd")
        with self.assertRaises(ValueError):
            self.issue("F1", "claim")
