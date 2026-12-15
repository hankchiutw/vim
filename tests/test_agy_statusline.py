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
            if argv[1] == "pane":
                self.assertEqual(argv[3:10], [current, "--source", "agy-subagents", "--seq", "1", "--ttl-ms", "900000"])
                expected = ["--token", f"agy_subagents={running}"] if running else ["--clear-token", "agy_subagents"]
                self.assertEqual(argv[10:], expected)
                counts[current] = {"agy_subagents": str(running)} if running else {}
            elif argv[1] == "workspace":
                displayed.append(argv[1:])
            else:
                self.fail(argv)

        cases = [("w1:p1", 2, "+2"), ("w1:p1", 2, "+2"), ("w1:p2", 1, "+3"),
                 ("w1:p1", 0, "+1"), ("w1:p2", 0, "")]
        with patch.object(subprocess, "check_output", side_effect=herdr), \
             patch.object(statusline.time, "time_ns") as clock:
            for second, (current, running, total) in enumerate(cases, 1):
                clock.return_value = second * 1_000_000_000
                agents = [{"status": s} for s in ["running"] * running + ["completed"]]
                statusline.report_activity(json.dumps({"subagents": agents}), 1)
                if total:
                    expected = ["--token", f"agy_subagents={total}", "--token",
                                f"agy_subagents_expires_at_ms={900000 + second * 1000}"]
                else:
                    expected = ["--clear-token", "agy_subagents", "--clear-token", "agy_subagents_expires_at_ms"]
                self.assertEqual(displayed.pop(), ["workspace", "report-metadata", "w1", "--source",
                                                   "agy-subagents", "--seq", str(clock.return_value),
                                                   "--ttl-ms", "900000", *expected])
        self.assertEqual(displayed, [])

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
