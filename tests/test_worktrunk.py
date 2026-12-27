import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest


@unittest.skipUnless(shutil.which("wt"), "requires Worktrunk")
class HerdrWorktreeTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="worktrunk test ")
        self.addCleanup(directory.cleanup)
        home = Path(directory.name).resolve()
        self.repo = home / "repo"
        self.repo.mkdir()
        self.directive = home / "cd"
        self.calls = home / "calls"
        self.calls.touch()
        self.herdr = home / "herdr"
        self.herdr.write_text("""#!/bin/sh
if [ -n "$DENY" ]; then echo "registration denied" >&2; fi
printf '%s\\n' "$0" "$@" >> "$HOME/calls"
test -z "$DENY"
""")
        self.herdr.chmod(0o755)
        config = Path(__file__).resolve().parents[1] / "worktrunk_config/config.toml"
        self.env = dict(HOME=str(home), PATH=f"{home}:{os.environ['PATH']}",
                        GIT_CONFIG_NOSYSTEM="1", WORKTRUNK_CONFIG_PATH=str(config))
        self.command("git", "init", "-q", "-b", "main")
        self.command("git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                     "commit", "--allow-empty", "-qm", "initial")

    def command(self, *args, cwd=None, **env):
        return subprocess.check_output(args, cwd=cwd or self.repo, env={**self.env, **env},
                                       text=True, stderr=subprocess.PIPE)

    def switch(self, branch, *flags, cwd=None, **env):
        result = self.command("wt", "switch", *flags, branch, "--format=json",
                              cwd=cwd, HERDR_ENV="1", **env)
        path = json.loads(result)["path"]
        request = [env.get("HERDR_BIN_PATH", str(self.herdr)), "worktree", "open",
                   "--cwd", str(self.repo), "--path"]
        expected = []
        if env.get("WORKTRUNK_DIRECTIVE_CD_FILE"):
            self.assertEqual(self.directive.read_text().strip(), path)
            expected = request + [str(self.repo), "--no-focus"]
        expected += request + [path, "--label", branch, "--no-focus"]
        deadline = time.monotonic() + 5
        while self.calls.read_text().splitlines() != expected and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertEqual(self.calls.read_text().splitlines(), expected)
        return path

    def test_register_only_new_checkouts_under_repository_root(self):
        self.command("git", "branch", "fix/menu")
        session = self.herdr.with_name("session herdr")
        session.symlink_to(self.herdr)
        first = self.switch("feat/login", "-c", HERDR_BIN_PATH=str(session),
                            WORKTRUNK_DIRECTIVE_CD_FILE=self.directive)
        self.calls.write_text("")
        self.command("wt", "switch", "feat/login", HERDR_ENV="1")
        self.command("wt", "switch", "feat/login", cwd=first, HERDR_ENV="1")
        self.assertEqual(self.calls.read_text(), "")
        self.switch("fix/menu", "--no-cd", cwd=first)

    def test_skip_plugins_and_non_herdr_shells(self):
        for env in ({}, {"HERDR_ENV": "0"}, {"HERDR_ENV": "1", "HERDR_PLUGIN_ROOT": "/plugin"}):
            with self.subTest(env=env):
                for hook in ("pre-start", "post-start"):
                    self.command("wt", "hook", hook, "--foreground",
                                 WORKTRUNK_DIRECTIVE_CD_FILE=self.directive, **env)
                self.assertEqual(self.calls.read_text(), "")

    def test_rejected_registration_preserves_the_checkout(self):
        path = self.switch("rejected", "-c", DENY="1", WORKTRUNK_DIRECTIVE_CD_FILE=self.directive)
        self.assertEqual(self.command("git", "branch", "--show-current", cwd=path), "rejected\n")
        logs = json.loads(self.command("wt", "config", "state", "logs", "--format=json"))
        log, = [Path(entry["path"]) for entry in logs["hook_output"] if entry["name"] == "herdr"]
        self.assertIn("registration denied", log.read_text())
