import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from workspace import ROOT, SOURCES, BRIEF

TEAMS = {f"{t}{i}": f"{folder}/{t}{i}"
         for t, folder in [("F", "02-foxtrot-research"), ("H", "03-hotel-research")]
         for i in range(1, 7)}
ROLE_WORK = {
    "main": "08-lead-summary",
    "document-retriever": "01-raw-official-documents/catalogue",
    "reviewer": "07-review/work",
    **TEAMS,
}


class Boundaries(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.content = Path(tmp).resolve() / "research-content"
        self.env = dict(os.environ, AUDIT_CONTENT_DIR=str(self.content), PRIVATE_TEST="hidden",
                        MISTRAL_API_KEY="fixture-only")
        self.runner = ["/usr/bin/python3", "-I", str(ROOT / "pipeline/workspace.py")]
        prepared = subprocess.check_output(self.runner + ["prepare"], env=self.env, text=True)
        self.assertEqual(prepared.strip(), str(self.content))
        for team in TEAMS.values():
            (self.content/team/"secret").write_text(team)
        (self.content/SOURCES/"source").write_text("public")
        (self.content/BRIEF/"README.md").write_text("brief")

    def call(self, role, cmd, action="shell"):
        return subprocess.run(self.runner + [role, action, cmd], env=self.env, text=True,
                              capture_output=True, timeout=12)

    def ok(self, role, cmd):
        proc = self.call(role, "set -eu\n" + cmd)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_isolated_scripts_use_the_trusted_layout(self):
        (self.content / "workspace_layout.py").write_text("raise AssertionError('untrusted import')")
        env = dict(self.env, PYTHONPATH=str(self.content))
        checker = ["/usr/bin/python3", "-I", str(ROOT / "pipeline/check_run.py"), "--help"]
        for command in (self.runner + ["prepare"], checker):
            subprocess.run(command, cwd=self.content, env=env, check=True, capture_output=True)

    def test_launcher_refuses_archived_workspace(self):
        # Isolate the launcher from the real harness and OMP even if the guard regresses.
        launcher = self.content.parent / "run"
        launcher.write_bytes((ROOT / "run").read_bytes())
        proc = subprocess.run(["bash", str(launcher)], env=self.env, text=True, capture_output=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Unset AUDIT_CONTENT_DIR", proc.stderr)

    def test_fixed_workspace_name(self):
        renamed = self.content.parent / "other-name"
        linked = self.content.parent / "link" / "research-content"
        linked.parent.mkdir()
        linked.symlink_to(self.content)
        for path in (renamed, linked):
            proc = subprocess.run(self.runner + ["prepare"], env=dict(self.env, AUDIT_CONTENT_DIR=str(path)),
                                  text=True, capture_output=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("named research-content", proc.stderr)
        self.assertFalse(renamed.exists())

    def test_preserve_prior_run(self):
        subprocess.run(self.runner + ["prepare"], env=self.env, check=True, capture_output=True)
        self.assertEqual((self.content/BRIEF/"README.md").read_text(), "brief")
        old = self.content.parent / "previous" / "research-content"
        (old/"06-echo-research").mkdir(parents=True)
        proc = subprocess.run(self.runner + ["prepare"], env=dict(self.env, AUDIT_CONTENT_DIR=str(old)),
                              text=True, capture_output=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Archive the contents", proc.stderr)
        self.assertEqual(list(old.iterdir()), [old/"06-echo-research"])

    def test_shared_mounts_and_own_writes(self):
        for name, folder in ROLE_WORK.items():
            with self.subTest(name=name):
                output = "test -w /output" if name == "reviewer" else "test ! -e /output"
                brief = ("test -w /brief && test -w /brief/README.md" if name == "main"
                         else "test ! -w /brief && test ! -w /brief/README.md")
                playwright = ("test -d /skills/playwright-cli && test ! -w /skills/playwright-cli"
                              if (name == "document-retriever" or name in TEAMS)
                              else "test ! -e /skills/playwright-cli")
                self.ok(name, "\n".join([
                    'test "$(cat /sources/source)" = public',
                    'test "$(cat /brief/README.md)" = brief',
                    "test -r /RULES.md",
                    "test ! -w /sources/source",
                    "test ! -w /RULES.md",
                    "test ! -w /skills",
                    "test -r /skills/audit-public-statistics/SKILL.md",
                    "for hidden in /home /run/docker.sock /sys/class/net /pipeline /.runtime /openai /gemini; do",
                    '    test ! -e "$hidden"',
                    "done",
                    'test -z "${PRIVATE_TEST:-}"',
                    'test -z "${BRAVE_API_KEY:-}"',
                    'test -z "${MISTRAL_API_KEY:-}"',
                    'test -z "${DEEPSEEK_API_KEY:-}"',
                    "python -c 'import socket; assert not any(n != \"lo\" for i,n in socket.if_nameindex())'",
                    "echo ok > /work/example",
                    output,
                    brief,
                    playwright,
                ]))
                self.assertEqual((self.content/folder/"example").read_text(), "ok\n")
                (self.content/folder/"example").unlink()

    def test_separation(self):
        for role in ROLE_WORK:
            with self.subTest(role=role):
                commands = ["test -w /brief/README.md" if role == "main" else "test ! -w /brief/README.md"]
                if role in TEAMS:
                    commands.extend(["test ! -e /review", "test ! -e /output", "test ! -e /foxtrot",
                                     "test ! -e /hotel", "test -r /team/board.jsonl", "test ! -w /team/board.jsonl"])
                    for name, folder in TEAMS.items():
                        if name[0] != role[0]:
                            commands.append(f"test ! -e /team/{name}")
                            continue
                        commands.extend([f'test "$(cat /team/{name}/secret)" = {folder}',
                                         f"test ! -w /team/{name}/secret"])
                elif role == "document-retriever":
                    commands.extend(["test ! -e /team", "test ! -e /foxtrot", "test ! -e /hotel",
                                     "test ! -e /review", "test ! -e /output"])
                else:
                    commands.append("test ! -e /team")
                    for name, folder in TEAMS.items():
                        mount = "foxtrot" if name[0] == "F" else "hotel"
                        commands.extend([f'test "$(cat /{mount}/{name}/secret)" = {folder}',
                                         f"test ! -w /{mount}/{name}/secret", f"test ! -w /{mount}/board.jsonl"])
                self.ok(role, "\n".join(commands))
        self.ok("reviewer", """
test ! -w /brief/README.md
test ! -e /review
echo checked > verify.txt
echo '[Evidence](../work/verify.txt)' > /output/review.md
test "$(cat /output/../work/verify.txt)" = checked
""")
        self.ok("main", """
test -w /brief/README.md
echo updated > /brief/plan.md
test "$(cat /review/output/review.md)" = '[Evidence](../work/verify.txt)'
test "$(cat /review/output/../work/verify.txt)" = checked
test ! -w /review/output/review.md
test ! -w /review/work/verify.txt
""")
        self.assertEqual((self.content/BRIEF/"plan.md").read_text(), "updated\n")

    def test_reviewer_cannot_bind_linked_output(self):
        output = self.content/"07-review/output"
        output.rmdir()
        output.symlink_to(self.content/"07-review/work")
        self.assertNotEqual(self.call("reviewer", "true").returncode, 0)

    def test_role_actions(self):
        for role in ROLE_WORK:
            if role == "document-retriever":
                continue
            with self.subTest(action="fetch", denied_role=role):
                denied = self.call(role, "http://example.invalid", "fetch")
                self.assertNotEqual(denied.returncode, 0)
                self.assertIn("Action unavailable", denied.stderr)
        fetched = self.call("document-retriever", "http://example.invalid", "fetch")
        self.assertNotEqual(fetched.returncode, 0)
        self.assertNotIn("Action unavailable", fetched.stderr)
        payload = json.loads(fetched.stdout)
        self.assertFalse(payload["ok"])
        self.assertIn("HTTPS hostname", payload["error"])
        self.assertTrue((self.content / SOURCES / "fetches.jsonl").is_file())

        for role in ("main", "reviewer"):
            with self.subTest(action="playwright", denied_role=role):
                denied = self.call(role, '{"url": "http://example.invalid"}', "playwright")
                self.assertNotEqual(denied.returncode, 0)
                self.assertIn("Action unavailable", denied.stderr)
        for role in ("document-retriever", *TEAMS):
            with self.subTest(action="playwright", allowed_role=role):
                inspected = self.call(role, '{"url": "http://example.invalid"}', "playwright")
                self.assertNotEqual(inspected.returncode, 0)
                self.assertNotIn("Action unavailable", inspected.stderr)
                self.assertIn("Playwright inspection failed.", inspected.stdout)
                self.assertIn("HTTPS hostname", inspected.stdout)

    def test_unknown_roles_actions_and_symlinks(self):
        self.assertNotEqual(self.call("foxtrot-research-assistant", "true").returncode, 0)
        self.assertIn("Action unavailable", self.call("document-retriever", "true", "unknown").stderr)
        source = self.content / SOURCES
        source.rename(self.content / "saved")
        source.symlink_to(self.content / TEAMS["F2"])
        self.assertNotEqual(self.call("F1", "true").returncode, 0)
        self.assertNotEqual(self.call("document-retriever", "http://example.invalid", "fetch").returncode, 0)
        proc = subprocess.run(self.runner + ["prepare"], env=self.env, capture_output=True)
        self.assertNotEqual(proc.returncode, 0)
