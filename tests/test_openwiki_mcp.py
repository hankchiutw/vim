import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class OpenWikiLauncherTest(unittest.TestCase):
    def test_version_pin_and_passthrough(self):
        launcher = Path(__file__).resolve().parents[1] / "openwiki-mcp"
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            wiki = home / ".bun/install/global/node_modules/openwiki"
            cli = wiki / "dist/cli/cli.js"
            cli.parent.mkdir(parents=True)
            (wiki / "package.json").write_text('{"name":"openwiki","version":"0.9.0"}')
            for exe in (cli, home / "bun"):
                exe.write_text('#!/bin/sh\nprintf "%s\\n" "$0" "$TMPDIR" "$@"\ncat\n')
                exe.chmod(0o755)

            env = dict(os.environ, HOME=tmp, TMPDIR=tmp, PATH=f"{launcher}:{home}:{os.environ['PATH']}")

            def check(args, expected):
                output = subprocess.check_output(
                    ["bun", *args], env=env, text=True, input="stdin", timeout=5
                )
                self.assertEqual(output.splitlines(), [*map(str, expected), "stdin"])

            args = ["x", "--bun", "openwiki@0.9.0", "mcp", "--host", "copilot"]
            check(args, [cli, tmp, *args[3:]])
            args[2] = "openwiki@0.9.1"
            check(args, [home / "bun", home / ".cache/openwiki-mcp", *args])
            check(["run", "two words"], [home / "bun", tmp, "run", "two words"])
