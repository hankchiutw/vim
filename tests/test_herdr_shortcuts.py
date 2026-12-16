import os
import subprocess
import sys
import unittest
from pathlib import Path


class PaneShortcutTest(unittest.TestCase):
    @unittest.skipUnless(sys.version_info >= (3, 11), "tomllib requires Python 3.11")
    def test_zoom_only_the_new_pane(self):
        import tomllib

        config = Path(__file__).resolve().parents[1] / "herdr_config/config.toml"
        keys = tomllib.loads(config.read_text())["keys"]
        self.assertEqual(keys["split_vertical"], "prefix+v")
        self.assertNotIn("alt+z", [c["key"] for c in keys["command"]])
        (binding,) = [c for c in keys["command"] if c["key"] == "alt+\\"]
        self.assertEqual(binding["type"], "shell")
        stub = """
herdr() {
    echo "$*" >&2
    if [ "$2" = split ]; then
        echo "$REPLY"
        return "$STATUS"
    fi
}
"""
        created = '{"result":{"pane":{"pane_id":"w1:p9"}}}'
        cases = [(0, created), (1, created), (0, "{}"), (0, created.replace("w1:p9", ""))]
        for status, reply in cases:
            with self.subTest(status=status, reply=reply):
                result = subprocess.run(
                    ["sh", "-c", stub + binding["command"]], text=True, capture_output=True,
                    env=dict(PATH=os.environ["PATH"], HERDR_ACTIVE_PANE_ID="w1:p2",
                             REPLY=reply, STATUS=str(status)),
                )
                calls = ["pane split w1:p2 --direction right --focus"]
                if status == 0 and reply == created:
                    calls.append("pane zoom w1:p9 --on")
                self.assertEqual(result.stderr.splitlines(), calls)
