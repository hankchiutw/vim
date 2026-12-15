import importlib.util
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


WRAPPER = Path(__file__).resolve().parents[1] / "herdr_config/agy_statusline.py"
spec = importlib.util.spec_from_file_location("agy_statusline", WRAPPER)
statusline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(statusline)


class AgyStatusLineTest(unittest.TestCase):
    def test_each_pane_updates_its_own_contribution(self):
        counts = {}
        displayed = []

        def herdr(argv, **kwargs):
            if argv[1:3] == ["pane", "current"]:
                return json.dumps({"result": {"pane": {"pane_id": current, "workspace_id": "w1"}}})
            if argv[1:3] == ["pane", "list"]:
                return json.dumps({"result": {"panes": [{"tokens": t} for t in counts.values()]}})
            value = argv[-1].partition("=")[2]
            if argv[1] == "pane":
                counts[argv[3]] = {"agy_subagents": value} if value else {}
            elif argv[1] == "workspace":
                displayed.append(value)
            else:
                self.fail(argv)

        with patch.object(subprocess, "check_output", side_effect=herdr):
            for current, running in [("w1:p1", 2), ("w1:p2", 1), ("w1:p1", 0), ("w1:p2", 0)]:
                agents = [{"status": s} for s in ["running"] * running + ["completed"]]
                statusline.report_activity(json.dumps({"subagents": agents}), 1)
        self.assertEqual(displayed, ["+2", "+3", "+1", ""])

    def test_renderer_keeps_input_output_and_exit_code(self):
        payload = b'{"subagents":[]}\n'
        renderer = [sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read()); sys.exit(7)"]
        for managed in ("0", "1"):
            with self.subTest(managed=managed):
                env = dict(os.environ, HERDR_ENV=managed, HERDR_PANE_ID="test",
                           HERDR_SOCKET_PATH="/missing/socket", HERDR_BIN_PATH="/missing/herdr")
                result = subprocess.run([sys.executable, WRAPPER, *renderer], input=payload,
                                        capture_output=True, env=env)
                self.assertEqual((result.stdout, result.stderr, result.returncode), (payload, b"", 7))


if __name__ == "__main__":
    unittest.main()
