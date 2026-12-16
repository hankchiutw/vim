from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SourceSession:
    pane_id: str
    workspace_id: str
    agent: str
    session_id: str
    status: str
    checkout_path: str
    repo_root: str = ""


@dataclass(frozen=True)
class AgentSpec:
    kind: str
    missing_session_hint: str


class MigrationError(Exception):
    def __init__(self, message: str, *, recovery_command: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.recovery_command = recovery_command


AGENTS: dict[str, AgentSpec] = {
    "codex": AgentSpec(
        kind="codex",
        missing_session_hint=(
            "Herdr did not report a Codex session ID. "
            "Run `herdr integration install codex` and restart codex."
        ),
    ),
    "copilot": AgentSpec(
        kind="copilot",
        missing_session_hint=(
            "Herdr did not report a Copilot session ID. "
            "Run `herdr integration install copilot` and restart copilot."
        ),
    ),
    "agy": AgentSpec(
        kind="agy",
        missing_session_hint=(
            "Herdr did not report an agy session ID. "
            "Run `herdr integration install antigravity-cli` and restart agy."
        ),
    ),
}

READY_STATUSES = frozenset({"idle", "done"})
BUSY_STATUSES = frozenset({"working", "blocked"})

def _non_empty_str(value: Any) -> str | None:
    if isinstance(value, str):
        stripped = value.strip()
        if stripped:
            return stripped
    return None


def _try_parse_json(raw: str) -> Any:
    text = raw.strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def extract_focused_pane_id(
    env: Mapping[str, str],
    snapshot: Mapping[str, Any] | None = None,
) -> str:
    pane_id = _non_empty_str(env.get("SOURCE_PANE_ID"))
    if pane_id:
        return pane_id

    raw_context = env.get("HERDR_PLUGIN_CONTEXT_JSON")
    if isinstance(raw_context, str) and raw_context.strip():
        context = _try_parse_json(raw_context)
        if isinstance(context, Mapping):
            pane_id = _non_empty_str(context.get("focused_pane_id"))
            if pane_id:
                return pane_id

    if isinstance(snapshot, Mapping):
        pane_id = _non_empty_str(snapshot.get("focused_pane_id"))
        if pane_id:
            return pane_id

    raise MigrationError("Could not determine the focused Herdr pane ID.")


def git_toplevel(path: str) -> str | None:
    if not path or not os.path.isdir(path):
        return None
    proc = subprocess.run(
        ["git", "-C", path, "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    return _non_empty_str(proc.stdout)


def resolve_git_checkout(
    workspace: Mapping[str, Any] | None,
    pane: Mapping[str, Any],
    git_toplevel_fn: Callable[[str], str | None] | None = None,
) -> str:
    resolver = git_toplevel_fn or git_toplevel
    candidates: list[str] = []

    worktree = workspace.get("worktree") if isinstance(workspace, Mapping) else None
    if isinstance(worktree, Mapping):
        wt_checkout = _non_empty_str(worktree.get("checkout_path"))
        if wt_checkout:
            candidates.append(wt_checkout)

    for key in ("foreground_cwd", "cwd"):
        candidate = _non_empty_str(pane.get(key))
        if candidate and candidate not in candidates:
            candidates.append(candidate)

    for candidate in candidates:
        resolved = _non_empty_str(resolver(candidate))
        if resolved:
            return resolved

    raise MigrationError(
        "A Git repository is required to create a worktree; the source pane is not inside a Git checkout."
    )


def resolve_repo_root(
    workspace: Mapping[str, Any] | None,
    checkout_path: str,
    git_toplevel_fn: Callable[[str], str | None] | None = None,
) -> str:
    worktree = workspace.get("worktree") if isinstance(workspace, Mapping) else None
    if isinstance(worktree, Mapping):
        wt_repo_root = _non_empty_str(worktree.get("repo_root"))
        if wt_repo_root:
            resolver = git_toplevel_fn or git_toplevel
            resolved = _non_empty_str(resolver(wt_repo_root))
            if resolved:
                return resolved
    return checkout_path


def resolve_source_session(
    snapshot: Mapping[str, Any],
    pane_id: str,
    git_toplevel_fn: Callable[[str], str | None] | None = None,
) -> SourceSession:
    panes = snapshot.get("panes")
    pane = next(
        (
            item
            for item in (panes if isinstance(panes, Sequence) else ())
            if isinstance(item, Mapping) and item.get("pane_id") == pane_id
        ),
        None,
    )
    if pane is None:
        raise MigrationError(f"Source pane '{pane_id}' was not found in the Herdr snapshot.")

    agent = _non_empty_str(pane.get("agent"))
    if not agent:
        supported = ", ".join(AGENTS)
        raise MigrationError(
            f"The focused pane is not running a supported AI coding agent ({supported})."
        )
    spec = AGENTS.get(agent)
    if spec is None:
        supported = ", ".join(AGENTS)
        raise MigrationError(f"Unsupported agent '{agent}'. Supported agents: {supported}.")

    status = _non_empty_str(pane.get("agent_status")) or "unknown"
    if status in BUSY_STATUSES:
        raise MigrationError(
            f"Cannot migrate while {agent} is {status}. Wait until the agent is idle or done."
        )

    agent_session = pane.get("agent_session")
    session_id = (
        _non_empty_str(agent_session.get("value"))
        if isinstance(agent_session, Mapping)
        else None
    )
    if not session_id:
        raise MigrationError(spec.missing_session_hint)

    if status not in READY_STATUSES:
        raise MigrationError(
            f"Cannot migrate while {agent} status is '{status}'. Wait until the agent is idle or done."
        )

    workspace_id = _non_empty_str(pane.get("workspace_id"))
    if not workspace_id:
        raise MigrationError(f"Source pane '{pane_id}' has no workspace_id.")

    workspaces = snapshot.get("workspaces")
    workspace = next(
        (
            item
            for item in (workspaces if isinstance(workspaces, Sequence) else ())
            if isinstance(item, Mapping) and item.get("workspace_id") == workspace_id
        ),
        None,
    )
    checkout_path = resolve_git_checkout(workspace, pane, git_toplevel_fn=git_toplevel_fn)
    repo_root = resolve_repo_root(workspace, checkout_path, git_toplevel_fn=git_toplevel_fn)

    return SourceSession(
        pane_id=pane_id,
        workspace_id=workspace_id,
        agent=agent,
        session_id=session_id,
        status=status,
        checkout_path=checkout_path,
        repo_root=repo_root,
    )
