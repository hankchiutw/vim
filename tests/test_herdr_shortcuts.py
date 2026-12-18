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


class TabShortcutTest(unittest.TestCase):
    def test_move_only_created_tab_by_list_position(self):
        from unittest.mock import call, patch
        from herdr_config.new_tab import new_tab

        for ids, index in [
            (["t5", "t8", "t2", "t9"], 2),
            (["t5", "t8", "t9"], None),
            (["t5", "t2", "t9"], None),
        ]:
            with self.subTest(ids=ids), patch("herdr_config.new_tab.request") as request:
                request.side_effect = [
                    {"tab": {"tab_id": "t9"}},
                    {"tabs": [{"tab_id": tid} for tid in ids]},
                    {},
                ]
                new_tab("w1", "t8")
                calls = [call("tab.create", workspace_id="w1", focus=True),
                         call("tab.list", workspace_id="w1")]
                if index is not None:
                    calls.append(call("tab.move", tab_id="t9", insert_index=index))
                self.assertEqual(request.call_args_list, calls)
