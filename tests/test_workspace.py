import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from workspace import BRIEF, ROOT, SOURCES

REPS = {"document-retriever": "01-raw-official-documents/catalogue", "F1": "02-foxtrot-research/F1",
        "H1": "03-hotel-research/H1", "reviewer": "07-review/work", "main": "08-lead-summary"}
SHARED_RO = "/sources/source /RULES.md /skills /skills/audit-public-statistics/SKILL.md"
LEAD = ("/skills/playwright-cli /team", "/foxtrot/F1/secret /hotel/H1/secret /foxtrot/board.jsonl /hotel/board.jsonl",
        "eq /foxtrot/F1/secret 02-foxtrot-research/F1 && eq /hotel/H1/secret 03-hotel-research/H1")
WORKER = ("/output /foxtrot /hotel /review", "/brief /brief/README.md /skills/playwright-cli",
          "test -d /skills/playwright-cli")
SPEC = {
    "document-retriever": ("/team", "", ""),
    **{f"{p}1": (f"/team/{o}1", f"/team/{p}1/secret /team/{p}2/secret /team/board.jsonl",
                 f"eq /team/{p}1/secret {d}/{p}1 && eq /team/{p}2/secret {d}/{p}2")
       for p, o, d in (("F", "H", "02-foxtrot-research"), ("H", "F", "03-hotel-research"))},
    "reviewer": ("/review", "/brief /brief/README.md", """test -w /output && echo checked > verify.txt
echo '[Evidence](../work/verify.txt)' > /output/review.md && eq /output/../work/verify.txt checked"""),
    "main": ("/output", "/review/output/review.md /review/work/verify.txt", """echo updated > /brief/plan.md
test -w /brief && test -w /brief/README.md && eq /review/output/review.md '[Evidence](../work/verify.txt)'
eq /review/work/verify.txt checked && eq /review/output/../work/verify.txt checked"""),
}


class Boundaries(unittest.TestCase):
    def setUp(self):
        self.content = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / "research-content"
        self.env = os.environ | dict(AUDIT_CONTENT_DIR=str(self.content), PRIVATE_TEST="hidden",
                                     BRAVE_API_KEY="fixture", MISTRAL_API_KEY="fixture", DEEPSEEK_API_KEY="fixture")
        self.runner = ["/usr/bin/python3", "-Es", str(ROOT / "pipeline/workspace.py")]
        self.assertEqual(self.broker("prepare", check=True).stdout.strip(), str(self.content))
        for team in (REPS["F1"], "02-foxtrot-research/F2", REPS["H1"], "03-hotel-research/H2"):
            (self.content / team / "secret").write_text(team)
        (self.content / SOURCES / "source").write_text("public")
        (self.content / BRIEF / "README.md").write_text("brief")

    def broker(self, *args, content=None, check=False):
        env = self.env | ({"AUDIT_CONTENT_DIR": str(content)} if content else {})
        return subprocess.run([*self.runner, *args], env=env, text=True, capture_output=True, check=check, timeout=12)

    def reject(self, proc, msg):
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(msg, proc.stderr)

    def test_fixed_workspace_name(self):
        renamed, linked = self.content.parent / "other-name", self.content.parent / "link/research-content"
        linked.parent.mkdir()
        linked.symlink_to(self.content)
        for path in (renamed, linked):
            self.reject(self.broker("prepare", content=path), "named research-content")
        self.assertFalse(renamed.exists())

    def test_preserve_prior_run(self):
        self.broker("prepare", check=True)
        self.assertEqual((self.content / BRIEF / "README.md").read_text(), "brief")
        old = self.content.parent / "previous/research-content"
        (old / "06-echo-research").mkdir(parents=True)
        self.reject(self.broker("prepare", content=old), "Archive the contents")
        self.assertEqual(list(old.iterdir()), [old / "06-echo-research"])
        (self.content / REPS["F1"] / "notes/link").symlink_to("/etc/hosts")
        self.reject(self.broker("prepare"), "Unexpected symlink")

    def test_mounts_and_isolation(self):
        for role, folder in REPS.items():
            a0, r0, e0 = LEAD if role in ("reviewer", "main") else WORKER
            a1, r1, e1 = SPEC[role]
            with self.subTest(role=role):
                proc = self.broker(role, "shell", f"""set -eu; eq() {{ test "$(cat "$1")" = "$2"; }}
eq /sources/source public && eq /brief/README.md brief && echo ok > /work/example && {e0}
for p in {SHARED_RO} {r0} {r1}; do test -r "$p" && test ! -w "$p"; done
for p in /home /run/docker.sock /sys/class/net /pipeline /.runtime /openai /gemini {a0} {a1}; do test ! -e "$p"; done
for v in PRIVATE_TEST BRAVE_API_KEY MISTRAL_API_KEY DEEPSEEK_API_KEY; do test -z "${{!v:-}}"; done
python -c 'import socket; assert not any(n != "lo" for _, n in socket.if_nameindex())'
{e1}""")
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual((self.content / folder / "example").read_text(), "ok\n")
        self.assertEqual((self.content / BRIEF / "plan.md").read_text(), "updated\n")

    def test_rejects_bad_roles_actions_and_symlinks(self):
        self.reject(self.broker("foxtrot-research-assistant", "shell", "true"), "Unknown role")
        for role in REPS:
            for action, val in (("fetch", "http://example.invalid"),
                                ("playwright", '{"url": "http://example.invalid"}'), ("unknown", "true")):
                with self.subTest(role=role, action=action):
                    self.reject(self.broker(role, action, val), "Action unavailable")
        output = self.content / "07-review/output"
        output.rmdir()
        output.symlink_to(self.content / "07-review/work")
        self.reject(self.broker("reviewer", "shell", "true"), "Missing or linked workspace: 07-review/output")
        output.unlink()
        output.mkdir()
        source = self.content / SOURCES
        source.rename(self.content / "saved")
        source.symlink_to(self.content / "02-foxtrot-research/F2")
        self.reject(self.broker("F1", "shell", "true"), "Missing or linked workspace: 01-raw-official-documents")
        self.reject(self.broker("prepare"), "Unexpected symlink")
