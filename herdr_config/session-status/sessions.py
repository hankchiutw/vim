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


def groups(counts):
    result = {}
    for tool in TOOLS:
        labels = []
        for state, emoji in STATES.items():
            count = counts[tool, state]
            if count:
                suffix = str(count) if count > 1 else ""
                labels.append(emoji + suffix)
        if labels:
            result[tool] = labels
    return result


def activity(counts, nested):
    grouped = groups(counts)
    # shortcut: measured at sidebar_width = 30, revisit if the sidebar is resized.
    budget = 19 if nested else 24
    # Reserve " · +99" because the agy count updates independently.
    if "agy" in grouped:
        budget -= 6
    width = 2 * len(grouped)
    width += sum(len(label) + 1 for labels in grouped.values() for label in labels)
    if width > budget:
        return "".join(TOOLS[tool] + labels[0] for tool, labels in grouped.items())
    gap = " " if width + len(grouped) - 1 <= budget else ""
    return gap.join(TOOLS[tool] + "".join(labels) for tool, labels in grouped.items())


def session_counts(snapshot):
    sessions = defaultdict(Counter)
    for agent in snapshot["agents"]:
        tool = agent["agent"]
        if tool in TOOLS:
            state = agent["agent_status"]
            sessions[agent["workspace_id"]][tool, state if state in STATES else "unknown"] += 1

    return sessions


def changes(snapshot):
    sessions = session_counts(snapshot)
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


def report_agent_metadata(herdr, agents):
    failure = None
    for agent in agents:
        tool = agent["agent"]
        icon = TOOLS.get(tool)
        if not icon:
            continue
        key = f"tool_icon_{tool}"
        patch = []
        if agent.get("tokens", {}).get(key) != icon:
            patch.extend(["--token", f"{key}={icon}"])
        if not agent.get("state_labels", {}).get("blocked"):
            patch.extend(["--state-label", "blocked=待回覆"])
        if not patch:
            continue
        try:
            subprocess.run([herdr, "pane", "report-metadata", agent["pane_id"],
                            "--source", "session-status", "--agent", tool, *patch],
                           timeout=2, check=True)
        except (OSError, subprocess.SubprocessError) as error:
            failure = error
    if failure:
        raise failure


if __name__ == "__main__":
    herdr = os.environ.get("HERDR_BIN_PATH") or "herdr"
    # A later event must read the snapshot after earlier writes have finished.
    with open(__file__, "rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        raw = subprocess.check_output([herdr, "api", "snapshot"], timeout=4)
        snapshot = json.loads(raw)["result"]["snapshot"]
        for workspace_id, patch in changes(snapshot):
            subprocess.run([herdr, "workspace", "report-metadata", workspace_id,
                            "--source", "session-status", *patch], timeout=2, check=True)
        report_agent_metadata(herdr, snapshot["agents"])
