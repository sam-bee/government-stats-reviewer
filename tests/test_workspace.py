import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from workspace import ROOT, ROLE_WORK, TEAMS, SOURCES, BRIEF


class Boundaries(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.content = Path(tmp.name)
        self.env = dict(os.environ, AUDIT_CONTENT_DIR=tmp.name, PRIVATE_TEST="hidden")
        self.runner = ["/usr/bin/python3", "-I", str(ROOT / "pipeline/workspace.py")]
        subprocess.run(self.runner + ["prepare"], env=self.env, check=True)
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

    def test_shared_mounts_and_own_writes(self):
        for name, folder in ROLE_WORK.items():
            with self.subTest(name=name):
                self.ok(name, """
test "$(cat /sources/source)" = public
test "$(cat /brief/README.md)" = brief
test -r /RULES.md
test -r /skills/audit-public-statistics/SKILL.md
test ! -w /sources/source
test ! -w /RULES.md
test ! -e /home/me
test ! -e /run/docker.sock
test -z "${PRIVATE_TEST:-}"
test -z "${BRAVE_API_KEY:-}"
test ! -e /sys/class/net
python -c 'import socket; assert not any(n != "lo" for i,n in socket.if_nameindex())'
echo ok > /work/example
""")
                self.assertEqual((self.content/folder/"example").read_text(), "ok\n")

    def test_separation(self):
        for role in ROLE_WORK:
            if role not in ("main","reviewer"):
                self.ok(role, """
test ! -w /brief/README.md
test ! -e /review
test ! -e /openai
test ! -e /gemini
ln -sf /gemini/secret /work/link
test ! -r /work/link
""")
            else:
                self.ok(role, """
test -r /openai/secret
test -r /gemini/secret
test ! -w /openai/secret
test ! -w /gemini/secret
""")
        self.ok("main", "test -w /brief/README.md && test ! -w /review")
        self.ok("reviewer","test ! -w /brief/README.md")
        self.assertNotEqual(self.call("openai-researcher", "echo bad > /sources/source").returncode, 0)
        self.assertNotEqual(self.call("gemini-research-assistant", "cat /openai/secret").returncode, 0)

    def test_unknown_roles_actions_and_symlinks(self):
        self.assertNotEqual(self.call("unrecognised", "true").returncode, 0)
        self.assertNotEqual(self.call("main", "https://example.invalid", "fetch").returncode, 0)
        source = self.content / SOURCES
        source.rename(self.content / "saved")
        source.symlink_to(self.content / TEAMS["gemini"])
        self.assertNotEqual(self.call("openai-researcher", "true").returncode, 0)


if __name__ == "__main__":
    unittest.main()
