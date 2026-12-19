from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest

from board import BOARD, SLOTS, SWARM, replay, transact


class Board(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / BOARD
        self.path.parent.mkdir()
        self.path.touch()

    def issue(self, who, op, key="revision", text="Compare editions"):
        return transact(self.root, who, dict(op=op, key=key, text=text, actor="R4"))

    def test_race_and_handoff(self):
        self.issue("R6", "offer")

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
        self.assertIn("Can you", self.issue("R3", "list"))
        with self.path.open() as f:
            self.assertEqual(replay(f)["revision"]["owner"], other)

    def test_reject_untrusted_content(self):
        for args in [("main", "claim"), ("R1", "delete"), ("R1", "claim", "../thing"),
                     ("R1", "claim", "key", "two\nlines")]:
            with self.assertRaises(ValueError):
                self.issue(*args)
        self.assertFalse(self.path.stat().st_size)
        self.issue("R1", "claim")
        report = self.root / SWARM / "R1/outcomes/revision.md"
        report.parent.mkdir(parents=True)
        report.symlink_to("/etc/passwd")
        with self.assertRaises(ValueError):
            self.issue("R1", "blocked")
        self.path.unlink()
        self.path.symlink_to("/etc/passwd")
        with self.assertRaises(ValueError):
            self.issue("R1", "claim")
