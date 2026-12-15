"""Run agy's configured status line renderer and update its Herdr Space."""

import json
import os
import subprocess
import sys
import time
from threading import Thread


TOKEN = "agy_subagents"


def report_activity(payload, sequence):
    def herdr(*args):
        return subprocess.check_output(
            [os.environ.get("HERDR_BIN_PATH") or "herdr", *args],
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=0.4,
        )

    def report(scope, target, value, seq):
        patch = ["--clear-token", TOKEN] if value is None else ["--token", f"{TOKEN}={value}"]
        herdr(scope, "report-metadata", target, "--source", "agy-subagents",
              "--seq", str(seq), "--ttl-ms", "900000", *patch)

    try:
        agents = json.loads(payload).get("subagents") or []
        count = sum(agent.get("status") == "running" for agent in agents)
        current = json.loads(herdr("pane", "current", "--current"))["result"]["pane"]
        report("pane", current["pane_id"], count or None, sequence)

        # Sequence the aggregate before reading it so a slow writer cannot undo a newer total.
        workspace = current["workspace_id"]
        sequence = time.time_ns()
        panes = json.loads(herdr("pane", "list", "--workspace", workspace))["result"]["panes"]
        total = sum(int(pane.get("tokens", {}).get(TOKEN, 0)) for pane in panes)
        report("workspace", workspace, f"+{total}" if total else None, sequence)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
        # Sidebar reporting must never interrupt the local status line.
        return


if __name__ == "__main__":
    renderer = sys.argv[1:]
    if not renderer:
        sys.exit("usage: agy_statusline.py RENDERER [ARG ...]")
    if os.environ.get("HERDR_ENV") != "1" or not all(
        os.environ.get(key) for key in ("HERDR_SOCKET_PATH", "HERDR_PANE_ID")
    ):
        os.execvp(renderer[0], renderer)

    sequence = time.time_ns()
    payload = sys.stdin.buffer.read()
    Thread(target=report_activity, args=(payload, sequence)).start()
    sys.exit(subprocess.run(renderer, input=payload).returncode)
