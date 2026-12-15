"""Refresh the shared activity row in Herdr Spaces on session events."""

import fcntl
import json
import os
import subprocess
from collections import Counter, defaultdict


# Kitty maps these zodiac emoji to Herdr Color Icons.
TOOLS = {"codex": "♓", "copilot": "♑", "agy": "♒"}
STATES = {
    "blocked": "✋",
    "working": "🌓",
    "done": "🌕",
    "unknown": "❓",
    "idle": "🌑",
}


def activity(counts, nested):
    groups = {}
    for tool in TOOLS:
        labels = []
        for state, emoji in STATES.items():
            count = counts[tool, state]
            if count:
                suffix = str(count) if count > 1 else ""
                labels.append(emoji + suffix)
        if labels:
            groups[tool] = labels

    # shortcut: measured at sidebar_width = 30, revisit if the sidebar is resized.
    budget = 19 if nested else 24
    # Reserve " · +99" because the agy count updates independently.
    if "agy" in groups:
        budget -= 6
    width = 2 * len(groups)
    width += sum(len(label) + 1 for labels in groups.values() for label in labels)
    if width > budget:
        return "".join(TOOLS[tool] + labels[0] for tool, labels in groups.items())
    gap = " " if width + len(groups) - 1 <= budget else ""
    return gap.join(TOOLS[tool] + "".join(labels) for tool, labels in groups.items())


def changes(snapshot):
    sessions = defaultdict(Counter)
    for agent in snapshot["agents"]:
        tool = agent["agent"]
        if tool in TOOLS:
            state = agent["agent_status"]
            sessions[agent["workspace_id"]][tool, state if state in STATES else "unknown"] += 1

    for workspace in snapshot["workspaces"]:
        workspace_id = workspace["workspace_id"]
        nested = (workspace.get("worktree") or {}).get("is_linked_worktree", False)
        value = activity(sessions[workspace_id], nested)
        if workspace.get("tokens", {}).get("agent_sessions", "") == value:
            continue
        if value:
            yield workspace_id, ["--token", f"agent_sessions={value}"]
        else:
            yield workspace_id, ["--clear-token", "agent_sessions"]


if __name__ == "__main__":
    herdr = os.environ.get("HERDR_BIN_PATH") or "herdr"
    # A later event must read the snapshot after earlier writes have finished.
    with open(__file__, "rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        raw = subprocess.check_output([herdr, "api", "snapshot"], timeout=4)
        for workspace_id, patch in changes(json.loads(raw)["result"]["snapshot"]):
            subprocess.run([herdr, "workspace", "report-metadata", workspace_id,
                            "--source", "session-status", *patch], timeout=2, check=True)
