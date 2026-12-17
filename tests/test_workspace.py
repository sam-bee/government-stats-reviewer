import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from workspace import ROOT, ROLE_WORK, TEAMS, SOURCES, BRIEF, ROSTER

ALIASES = ("alpha", "charlie")


class Boundaries(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.content = Path(tmp.name).resolve() / "research-content"
        self.env = dict(os.environ, AUDIT_CONTENT_DIR=str(self.content), PRIVATE_TEST="hidden")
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

    def test_layout(self):
        self.assertEqual(ROSTER["defaultContent"], "research-content")
        expected = {"alpha": "02-alpha-research", "charlie": "04-charlie-research"}
        self.assertEqual(TEAMS, expected)
        roles = {"main": "08-lead-summary", "reviewer": "07-review/work",
                 "document-retriever": "01-raw-official-documents/catalogue"}
        self.assertTrue((self.content/"07-review/output").is_dir())
        for alias, folder in expected.items():
            for child in ("plan", "tools", "misc-notes", "research-outcomes"):
                self.assertTrue((self.content/folder/child).is_dir())
            for suffix in ("researcher", "research-assistant"):
                roles[f"{alias}-{suffix}"] = folder
        self.assertEqual(ROLE_WORK, roles)
        subprocess.run(self.runner + ["prepare"], env=self.env, check=True, capture_output=True)
        self.assertEqual((self.content/BRIEF/"README.md").read_text(), "brief")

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
                skills = """test ! -w /skills
for guide in audit-public-statistics reconstruct-rates detect-mixed-periods trace-discrepancies \
             test-population-rules audit-revisions check-narrative-claims; do
    test -r "/skills/$guide/SKILL.md"
done"""
                output = "test -w /output" if name == "reviewer" else "test ! -e /output"
                guide = ("test -r /skills/playwright-cli/SKILL.md" if name == "document-retriever"
                         else "test ! -e /skills/playwright-cli")
                self.ok(name, """
test "$(cat /sources/source)" = public
test "$(cat /brief/README.md)" = brief
test -r /RULES.md
test ! -w /sources/source
test ! -w /RULES.md
test ! -e /home/me
test ! -e /run/docker.sock
test -z "${PRIVATE_TEST:-}"
test -z "${BRAVE_API_KEY:-}"
test ! -e /sys/class/net
test ! -e /openai
test ! -e /gemini
test ! -e /pipeline
test ! -e /.runtime
python -c 'import socket; assert not any(n != "lo" for i,n in socket.if_nameindex())'
echo ok > /work/example
""" + skills + "\n" + output + "\n" + guide)
                self.assertEqual((self.content/folder/"example").read_text(), "ok\n")
                (self.content/folder/"example").unlink()

    def test_separation(self):
        for role in ROLE_WORK:
            with self.subTest(role=role):
                if role in ("main", "reviewer"):
                    self.ok(role, "\n".join(
                        f'test "$(cat /{name}/secret)" = {TEAMS[name]}\ntest ! -w /{name}/secret'
                        for name in ALIASES))
                else:
                    self.ok(role, """
test ! -w /brief/README.md
test ! -e /review
for alias in alpha charlie; do
    test ! -e /"$alias"
    ln -sf /"$alias"/secret /work/link
    test ! -r /work/link
done
""")
        self.ok("reviewer", """
echo checked > verify.txt
echo '[Evidence](../work/verify.txt)' > /output/review.md
test "$(cat /output/../work/verify.txt)" = checked
""")
        self.assertEqual((self.content/"07-review/work/verify.txt").read_text(), "checked\n")
        self.ok("main", """
test -w /brief/README.md
test "$(cat /review/output/review.md)" = '[Evidence](../work/verify.txt)'
test "$(cat /review/output/../work/verify.txt)" = checked
test ! -w /review/output/review.md
test ! -w /review/work/verify.txt
""")
        self.ok("reviewer", "test ! -w /brief/README.md\ntest ! -e /review")
        self.assertNotEqual(self.call("alpha-researcher", "echo bad > /sources/source").returncode, 0)
        self.assertNotEqual(self.call("charlie-research-assistant", "cat /alpha/secret").returncode, 0)

    def test_assistants_share_only_their_own_workspace(self):
        for name in ALIASES:
            self.ok(name + "-researcher", f"echo {name} > /work/assignment")
        for name in ALIASES:
            self.ok(name + "-research-assistant", f'test "$(cat /work/assignment)" = {name}')

    def test_reviewer_cannot_bind_linked_output(self):
        output = self.content/"07-review/output"
        output.rmdir()
        output.symlink_to(self.content/"07-review/work")
        self.assertNotEqual(self.call("reviewer", "true").returncode, 0)

    def test_unknown_roles_actions_and_symlinks(self):
        for role in ("unrecognised", "openai-researcher", "gemini-research-assistant"):
            self.assertNotEqual(self.call(role, "true").returncode, 0)
        self.assertNotEqual(self.call("main", "https://example.invalid", "fetch").returncode, 0)
        denied = self.call("alpha-researcher", "{}", "playwright")
        self.assertIn("Action unavailable", denied.stderr)
        source = self.content / SOURCES
        source.rename(self.content / "saved")
        source.symlink_to(self.content / TEAMS["charlie"])
        self.assertNotEqual(self.call("alpha-researcher", "true").returncode, 0)
        proc = subprocess.run(self.runner + ["prepare"], env=self.env, capture_output=True)
        self.assertNotEqual(proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()
