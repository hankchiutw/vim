from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, TextIO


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
class WorktreeTarget:
    branch: str
    path: str
    workspace_id: str
    tab_id: str
    pane_id: str
    opened_new_tab: bool


@dataclass(frozen=True)
class HandoffOutcome:
    target: WorktreeTarget
    source_closed: bool
    warning: str | None = None


@dataclass(frozen=True)
class AgentSpec:
    kind: str
    exit_input: str
    exit_fallback_keys: tuple[str, ...]
    start_mode: str
    missing_session_hint: str
    resume_command_builder: Callable[[WorktreeTarget, str, int], list[str]]
    recovery_command_builder: Callable[[str, str], str]


class MigrationError(Exception):
    def __init__(self, message: str, *, recovery_command: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.recovery_command = recovery_command


class HerdrCommandError(MigrationError):
    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        recovery_command: str | None = None,
    ) -> None:
        super().__init__(message, recovery_command=recovery_command)
        self.code = code


WORKSPACE_GROUP_CLOSE_ERROR = "workspace_group_close_required"
AGENT_NOT_READY_ERROR = "agent_not_ready"
HERDR_TIMEOUT_GRACE_SECONDS = 10.0


def agent_instance_name(agent: str, target_pane_id: str) -> str:
    prefix = re.sub(r"[^a-z0-9_-]+", "-", agent.lower()).strip("-") or "agent"
    if not ("a" <= prefix[0] <= "z"):
        prefix = f"a-{prefix}"
    suffix = re.sub(r"[^a-z0-9_-]+", "-", target_pane_id.lower()).strip("-") or "pane"
    candidate = f"{prefix}-{suffix}"
    if len(candidate) <= 32:
        return candidate
    digest = hashlib.sha1(target_pane_id.encode("utf-8")).hexdigest()[:6]
    max_suffix = max(0, 32 - len(prefix) - 1 - 1 - len(digest))
    trimmed_suffix = suffix[:max_suffix].rstrip("-")
    if trimmed_suffix:
        return f"{prefix}-{trimmed_suffix}-{digest}"[:32]
    return f"{prefix}-{digest}"[:32]


def _codex_start_command(target: WorktreeTarget, session_id: str, timeout_ms: int) -> list[str]:
    return [
        "agent",
        "start",
        agent_instance_name("codex", target.pane_id),
        "--kind",
        "codex",
        "--pane",
        target.pane_id,
        "--timeout",
        str(timeout_ms),
        "--",
        "--no-daemon",
        "resume",
        "-C",
        target.path,
        session_id,
    ]


def _copilot_start_command(target: WorktreeTarget, session_id: str, timeout_ms: int) -> list[str]:
    del timeout_ms
    return [
        "pane",
        "run",
        target.pane_id,
        f"env COPILOT_DISABLE_RESUME_AUTO_CD=1 copilot --resume={shlex.quote(session_id)}",
    ]


def _agy_start_command(target: WorktreeTarget, session_id: str, timeout_ms: int) -> list[str]:
    return [
        "agent",
        "start",
        agent_instance_name("agy", target.pane_id),
        "--kind",
        "agy",
        "--pane",
        target.pane_id,
        "--timeout",
        str(timeout_ms),
        "--",
        "--conversation",
        session_id,
    ]


def _codex_recovery_command(wt_path: str, session_id: str) -> str:
    q_path = shlex.quote(wt_path)
    q_sid = shlex.quote(session_id)
    return f"cd {q_path} && codex --no-daemon resume -C {q_path} {q_sid}"


def _copilot_recovery_command(wt_path: str, session_id: str) -> str:
    q_path = shlex.quote(wt_path)
    q_sid = shlex.quote(session_id)
    return f"cd {q_path} && env COPILOT_DISABLE_RESUME_AUTO_CD=1 copilot --resume={q_sid}"


def _agy_recovery_command(wt_path: str, session_id: str) -> str:
    q_path = shlex.quote(wt_path)
    q_sid = shlex.quote(session_id)
    return f"cd {q_path} && agy --conversation {q_sid}"


AGENTS: dict[str, AgentSpec] = {
    "codex": AgentSpec(
        kind="codex",
        exit_input="/exit",
        exit_fallback_keys=("ctrl+c",),
        start_mode="agent_start",
        missing_session_hint=(
            "Herdr did not report a Codex session ID. "
            "If missing, run `herdr integration install codex`. Review herdr-agent-state.sh in Codex /hooks. "
            "Exit Codex, run `codex --no-daemon resume`, select this session, "
            "send a message and wait for it to finish."
        ),
        resume_command_builder=_codex_start_command,
        recovery_command_builder=_codex_recovery_command,
    ),
    "copilot": AgentSpec(
        kind="copilot",
        exit_input="/exit",
        exit_fallback_keys=(),
        start_mode="pane_run",
        missing_session_hint=(
            "Herdr did not report a Copilot session ID. "
            "Run `herdr integration install copilot` and restart copilot."
        ),
        resume_command_builder=_copilot_start_command,
        recovery_command_builder=_copilot_recovery_command,
    ),
    "agy": AgentSpec(
        kind="agy",
        exit_input="/exit",
        exit_fallback_keys=(),
        start_mode="agent_start",
        missing_session_hint=(
            "Herdr did not report an agy session ID. "
            "Run `herdr integration install antigravity-cli` and restart agy."
        ),
        resume_command_builder=_agy_start_command,
        recovery_command_builder=_agy_recovery_command,
    ),
}

READY_STATUSES = frozenset({"idle", "done"})
STARTED_STATUSES = READY_STATUSES | frozenset({"blocked"})
BUSY_STATUSES = frozenset({"working", "blocked"})

MAX_BRANCH_SLUG_LENGTH = 40
BRANCH_PREFIX_RULES: tuple[tuple[str, frozenset[str]], ...] = (
    (
        "fix",
        frozenset({"fix", "bug", "hotfix", "patch", "crash", "error", "debug", "repair", "resolve"}),
    ),
    (
        "chore",
        frozenset(
            {
                "chore",
                "refactor",
                "clean",
                "cleanup",
                "docs",
                "doc",
                "test",
                "tests",
                "ci",
                "deps",
                "bump",
                "upgrade",
                "lint",
                "format",
                "config",
                "setup",
                "migrate",
            }
        ),
    ),
)
LEADING_PREFIX_TOKENS = frozenset({"feat", "feature", "fix", "chore"})
GENERIC_TITLE_VALUES = frozenset(
    {"codex", "copilot", "agy", "github copilot", "antigravity", "antigravity cli"}
)


def _non_empty_str(value: Any) -> str | None:
    if isinstance(value, str):
        stripped = value.strip()
        if stripped:
            return stripped
    return None


def _extract_herdr_error(payload: Any, fallback_text: str) -> tuple[str | None, str]:
    if isinstance(payload, Mapping):
        err = payload.get("error")
        if isinstance(err, Mapping):
            code = _non_empty_str(err.get("code"))
            msg = _non_empty_str(err.get("message")) or fallback_text or "Herdr command failed."
            return code, msg
        if isinstance(err, str) and err.strip():
            code = _non_empty_str(payload.get("code"))
            return code, err.strip()
        if payload.get("code") is not None or payload.get("message") is not None:
            code = _non_empty_str(payload.get("code"))
            msg = _non_empty_str(payload.get("message")) or fallback_text or "Herdr command failed."
            return code, msg
    return None, fallback_text or "Herdr command failed."


def _try_parse_json(raw: str) -> Any:
    text = raw.strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def run_herdr_json(
    args: Sequence[str],
    herdr_bin: str | None = None,
    *,
    timeout: float | None = 15.0,
) -> dict[str, Any]:
    binary = herdr_bin or os.environ.get("HERDR_BIN_PATH") or "herdr"
    cmd = [binary, *args]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise HerdrCommandError(f"Herdr binary '{binary}' was not found in PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise HerdrCommandError(f"Herdr command timed out: {' '.join(args)}") from exc

    stdout = proc.stdout or ""
    stderr = proc.stderr or ""
    payload = _try_parse_json(stdout)

    if proc.returncode != 0:
        if not isinstance(payload, Mapping):
            payload = _try_parse_json(stderr)
        fallback = stderr.strip() or stdout.strip() or f"Herdr exited with status {proc.returncode}."
        code, message = _extract_herdr_error(payload, fallback)
        raise HerdrCommandError(message, code=code)

    if not stdout.strip():
        return {}

    if not isinstance(payload, dict):
        raise HerdrCommandError(f"Herdr returned invalid JSON for `{' '.join(args)}`.")

    if payload.get("error") or payload.get("ok") is False:
        code, message = _extract_herdr_error(payload, stderr.strip() or stdout.strip())
        raise HerdrCommandError(message, code=code)

    return payload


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


def git_branch_exists(checkout_path: str, branch: str) -> bool:
    if not checkout_path or not os.path.isdir(checkout_path):
        return False
    proc = subprocess.run(
        ["git", "-C", checkout_path, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0


def _short_session_id(session_id: str) -> str:
    alnum = re.sub(r"[^a-z0-9]+", "", session_id.lower())
    return alnum[:6] or "session"


def _repo_basenames(source: SourceSession) -> set[str]:
    names: set[str] = set()
    for path in (source.checkout_path, source.repo_root):
        if path:
            base = os.path.basename(path.rstrip("/\\"))
            if base:
                names.add(base.lower())
    return names


def _extract_title_candidates(snapshot: Mapping[str, Any], pane_id: str) -> list[str]:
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
        return []

    candidates: list[str] = []
    for key in ("label", "title", "terminal_title_stripped"):
        value = _non_empty_str(pane.get(key))
        if value:
            candidates.append(value)

    tab_id = _non_empty_str(pane.get("tab_id"))
    if tab_id:
        tabs = snapshot.get("tabs")
        tab = next(
            (
                item
                for item in (tabs if isinstance(tabs, Sequence) else ())
                if isinstance(item, Mapping) and item.get("tab_id") == tab_id
            ),
            None,
        )
        if tab is not None:
            tab_label = _non_empty_str(tab.get("label"))
            if tab_label:
                candidates.append(tab_label)

    return candidates


def _clean_title_candidate(candidate: str, repo_names: set[str]) -> str | None:
    cleaned = candidate.strip()
    match = re.match(r"^(.*?)\s+\|\s+([^|]+)$", cleaned)
    if match and match.group(2).strip().lower() in repo_names:
        cleaned = match.group(1).strip()

    if not cleaned or cleaned.isdigit():
        return None
    lowered = cleaned.lower()
    if lowered in GENERIC_TITLE_VALUES or lowered in repo_names:
        return None
    return cleaned


def _classify_prefix(tokens: Sequence[str]) -> str:
    first = tokens[0]
    if first in {"feat", "feature"}:
        return "feat"
    for prefix, keywords in BRANCH_PREFIX_RULES:
        if first in keywords:
            return prefix
    token_set = set(tokens)
    for prefix, keywords in BRANCH_PREFIX_RULES:
        if token_set & keywords:
            return prefix
    return "feat"


def _build_branch_slug(tokens: Sequence[str], max_length: int = MAX_BRANCH_SLUG_LENGTH) -> str:
    if len(tokens[0]) > max_length:
        return tokens[0][:max_length]
    parts: list[str] = []
    length = 0
    for token in tokens:
        next_length = len(token) if not parts else length + 1 + len(token)
        if next_length > max_length:
            break
        parts.append(token)
        length = next_length
    return "-".join(parts)


def suggest_branch_name(
    snapshot: Mapping[str, Any],
    source: SourceSession,
    *,
    branch_exists_fn: Callable[[str, str], bool] | None = None,
) -> str:
    short_sid = _short_session_id(source.session_id)
    repo_names = _repo_basenames(source)

    base_candidate: str | None = None
    for raw_candidate in _extract_title_candidates(snapshot, source.pane_id):
        cleaned = _clean_title_candidate(raw_candidate, repo_names)
        if not cleaned:
            continue
        tokens = re.findall(r"[a-z0-9]+", cleaned.lower())
        if not tokens:
            continue
        prefix = _classify_prefix(tokens)
        if tokens[0] in LEADING_PREFIX_TOKENS:
            tokens = tokens[1:]
        if not tokens:
            continue
        slug = _build_branch_slug(tokens)
        if slug:
            base_candidate = f"{prefix}/{slug}"
            break

    candidate = base_candidate or f"chore/{source.agent}-{short_sid}"
    exists = branch_exists_fn or git_branch_exists
    if not exists(source.checkout_path, candidate):
        return candidate

    if not candidate.endswith(f"-{short_sid}"):
        with_sid = f"{candidate}-{short_sid}"
        if not exists(source.checkout_path, with_sid):
            return with_sid

    suffix = 2
    while True:
        numbered = f"{candidate}-{suffix}"
        if not exists(source.checkout_path, numbered):
            return numbered
        suffix += 1


def prompt_branch_name(
    default_branch: str,
    *,
    input_fn: Callable[[str], str] = input,
    output_stream: TextIO | None = None,
) -> str | None:
    stream = output_stream if output_stream is not None else sys.stdout
    try:
        raw_branch = input_fn(
            f"Branch name [{default_branch}] (Enter to accept, Ctrl+C to cancel): "
        )
    except (EOFError, KeyboardInterrupt):
        stream.write("\n")
        return None

    return raw_branch.strip() or default_branch


def parse_worktree_json(raw_stdout: str) -> tuple[str, str]:
    text = raw_stdout.strip()
    if not text:
        raise MigrationError("Worktrunk returned empty output; expected JSON with branch and path.")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise MigrationError(f"Failed to parse Worktrunk JSON output: {exc}") from exc

    if not isinstance(data, Mapping):
        raise MigrationError("Worktrunk JSON output must be a JSON object.")

    branch = _non_empty_str(data.get("branch"))
    path = _non_empty_str(data.get("path"))
    if not branch or not path:
        raise MigrationError("Worktrunk JSON output is missing required 'branch' or 'path' fields.")
    return branch, path


def _default_run_wt(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=None,
            stdin=None,
            text=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise MigrationError("Worktrunk (`wt`) was not found in PATH.") from exc


def create_clean_worktree(
    checkout_path: str,
    branch: str,
    *,
    run_wt: Callable[[list[str]], subprocess.CompletedProcess[str]] | None = None,
) -> tuple[str, str]:
    cmd = ["wt", "-C", checkout_path, "switch", "--create", branch, "--no-cd", "--format", "json"]

    runner = run_wt or _default_run_wt
    proc = runner(cmd)
    if proc.returncode != 0:
        detail = (proc.stderr or "").strip()
        if detail:
            raise MigrationError(f"Worktrunk failed (exit {proc.returncode}): {detail}")
        raise MigrationError(
            f"Worktrunk failed (exit {proc.returncode}). See output above for details."
        )

    return parse_worktree_json(proc.stdout or "")


def _require_nested_id(container: Mapping[str, Any], section: str, field: str, context: str) -> str:
    nested = container.get(section)
    value = _non_empty_str(nested.get(field)) if isinstance(nested, Mapping) else None
    if not value:
        raise HerdrCommandError(f"Unexpected response from `{context}`: missing `{section}.{field}`.")
    return value


def open_worktree_target(
    wt_path: str,
    branch: str,
    *,
    repo_root: str | None = None,
    run_herdr: Callable[[Sequence[str]], Mapping[str, Any]] | None = None,
) -> WorktreeTarget:
    herdr = run_herdr or run_herdr_json
    open_cmd = ["worktree", "open"]
    if repo_root:
        open_cmd.extend(["--cwd", repo_root])
    open_cmd.extend(["--path", wt_path, "--focus"])
    open_resp = herdr(open_cmd)
    result = open_resp.get("result")
    if not isinstance(result, Mapping):
        raise HerdrCommandError("Unexpected response from `herdr worktree open`: missing `result`.")

    workspace_id = _require_nested_id(result, "workspace", "workspace_id", "herdr worktree open")
    already_open = bool(result.get("already_open", False))

    if already_open:
        tab_resp = herdr(["tab", "create", "--workspace", workspace_id, "--cwd", wt_path, "--focus"])
        tab_result = tab_resp.get("result")
        if not isinstance(tab_result, Mapping):
            raise HerdrCommandError(
                "Unexpected response from `herdr tab create`: missing `result`."
            )
        tab_id = _require_nested_id(tab_result, "tab", "tab_id", "herdr tab create")
        pane_id = _require_nested_id(tab_result, "root_pane", "pane_id", "herdr tab create")
        return WorktreeTarget(
            branch=branch,
            path=wt_path,
            workspace_id=workspace_id,
            tab_id=tab_id,
            pane_id=pane_id,
            opened_new_tab=True,
        )

    tab_id = _require_nested_id(result, "tab", "tab_id", "herdr worktree open")
    pane_id = _require_nested_id(result, "root_pane", "pane_id", "herdr worktree open")
    return WorktreeTarget(
        branch=branch,
        path=wt_path,
        workspace_id=workspace_id,
        tab_id=tab_id,
        pane_id=pane_id,
        opened_new_tab=False,
    )


def _require_agent_spec(agent: str) -> AgentSpec:
    spec = AGENTS.get(agent)
    if spec is None:
        supported = ", ".join(AGENTS)
        raise MigrationError(f"Unsupported agent '{agent}'. Supported agents: {supported}.")
    return spec


def _invoke_herdr(
    args: Sequence[str],
    run_herdr: Callable[[Sequence[str]], Mapping[str, Any]] | None,
    *,
    timeout: float | None = None,
) -> Mapping[str, Any]:
    if run_herdr is None or run_herdr is run_herdr_json:
        if timeout is not None:
            return run_herdr_json(args, timeout=timeout)
        return run_herdr_json(args)
    return run_herdr(args)


def _extract_pane_from_get(resp: Mapping[str, Any], pane_id: str) -> Mapping[str, Any]:
    result = resp.get("result")
    pane = result.get("pane") if isinstance(result, Mapping) else None
    if not isinstance(pane, Mapping):
        raise HerdrCommandError(
            f"Unexpected response from `herdr pane get {pane_id}`: missing `result.pane`."
        )
    return pane


def _extract_snapshot(resp: Mapping[str, Any]) -> Mapping[str, Any]:
    result = resp.get("result")
    if isinstance(result, Mapping):
        nested = result.get("snapshot")
        if isinstance(nested, Mapping):
            return nested
        if "panes" in result or "focused_pane_id" in result:
            return result
    if "panes" in resp or "focused_pane_id" in resp:
        return resp
    raise HerdrCommandError("Unexpected response from `herdr api snapshot`: missing snapshot.")


def format_recovery_command(agent: str, wt_path: str, session_id: str) -> str:
    spec = _require_agent_spec(agent)
    return spec.recovery_command_builder(wt_path, session_id)


def stop_source_agent(
    source: SourceSession,
    *,
    run_herdr: Callable[[Sequence[str]], Mapping[str, Any]] | None = None,
    timeout: float = 10.0,
    poll_interval: float = 0.25,
    sleep_fn: Callable[[float], None] = time.sleep,
    monotonic_fn: Callable[[], float] = time.monotonic,
) -> None:
    spec = _require_agent_spec(source.agent)
    _invoke_herdr(["pane", "send-text", source.pane_id, spec.exit_input], run_herdr)
    sleep_fn(min(0.05, poll_interval))
    _invoke_herdr(["pane", "send-keys", source.pane_id, "enter"], run_herdr)

    start = monotonic_fn()
    deadline = start + timeout
    fallback_at = start + (timeout / 2.0)
    fallback_sent = False

    while True:
        resp = _invoke_herdr(["pane", "get", source.pane_id], run_herdr)
        pane = _extract_pane_from_get(resp, source.pane_id)
        if not _non_empty_str(pane.get("agent")):
            return

        now = monotonic_fn()
        if now >= deadline:
            raise MigrationError(
                f"Timed out after {timeout:.1f}s waiting for {source.agent} in pane "
                f"'{source.pane_id}' to exit cleanly. Source pane was left open."
            )

        if spec.exit_fallback_keys and not fallback_sent and now >= fallback_at:
            _invoke_herdr(
                ["agent", "send-keys", source.pane_id, *spec.exit_fallback_keys],
                run_herdr,
            )
            fallback_sent = True

        remaining = deadline - now
        sleep_fn(min(poll_interval, remaining) if remaining > 0 else poll_interval)


def _is_target_agent_started(pane: Mapping[str, Any], expected_agent: str) -> bool:
    return (
        _non_empty_str(pane.get("agent")) == expected_agent
        and _non_empty_str(pane.get("agent_status")) in STARTED_STATUSES
    )


def start_target_agent(
    source: SourceSession,
    target: WorktreeTarget,
    *,
    run_herdr: Callable[[Sequence[str]], Mapping[str, Any]] | None = None,
    timeout: float = 30.0,
    poll_interval: float = 0.25,
    sleep_fn: Callable[[float], None] = time.sleep,
    monotonic_fn: Callable[[], float] = time.monotonic,
) -> None:
    spec = _require_agent_spec(source.agent)
    recovery = format_recovery_command(source.agent, target.path, source.session_id)
    timeout_ms = max(1, int(timeout * 1000))
    launch_cmd = spec.resume_command_builder(target, source.session_id, timeout_ms)
    subprocess_timeout = (
        timeout + HERDR_TIMEOUT_GRACE_SECONDS if spec.start_mode == "agent_start" else None
    )

    try:
        _invoke_herdr(launch_cmd, run_herdr, timeout=subprocess_timeout)
    except HerdrCommandError as exc:
        if spec.start_mode == "agent_start" and exc.code == AGENT_NOT_READY_ERROR:
            try:
                resp = _invoke_herdr(["pane", "get", target.pane_id], run_herdr)
                pane = _extract_pane_from_get(resp, target.pane_id)
            except HerdrCommandError:
                pane = None
            if pane is not None and _is_target_agent_started(pane, spec.kind):
                return
        raise MigrationError(
            f"Failed to start {source.agent} in worktree '{target.path}': {exc.message}",
            recovery_command=recovery,
        ) from exc

    if spec.start_mode == "agent_start":
        return

    deadline = monotonic_fn() + timeout
    while True:
        try:
            resp = _invoke_herdr(["pane", "get", target.pane_id], run_herdr)
            pane = _extract_pane_from_get(resp, target.pane_id)
        except HerdrCommandError as exc:
            raise MigrationError(
                f"Failed to verify {source.agent} readiness in pane '{target.pane_id}': "
                f"{exc.message}",
                recovery_command=recovery,
            ) from exc

        if _is_target_agent_started(pane, spec.kind):
            return

        now = monotonic_fn()
        if now >= deadline:
            raise MigrationError(
                f"Timed out after {timeout:.1f}s waiting for {source.agent} to become ready "
                f"in worktree '{target.path}'.",
                recovery_command=recovery,
            )

        remaining = deadline - now
        sleep_fn(min(poll_interval, remaining) if remaining > 0 else poll_interval)


def is_workspace_group_close_error(exc: HerdrCommandError) -> bool:
    message = exc.message.lower()
    if exc.code == WORKSPACE_GROUP_CLOSE_ERROR or WORKSPACE_GROUP_CLOSE_ERROR in message:
        return True
    return exc.code == "confirmation_required" and "worktree group" in message


def _focus_target(
    target: WorktreeTarget,
    run_herdr: Callable[[Sequence[str]], Mapping[str, Any]] | None,
) -> None:
    try:
        _invoke_herdr(["agent", "focus", target.pane_id], run_herdr)
    except HerdrCommandError:
        try:
            _invoke_herdr(["tab", "focus", target.tab_id], run_herdr)
        except HerdrCommandError:
            pass


def close_source_pane(
    source: SourceSession,
    target: WorktreeTarget,
    *,
    run_herdr: Callable[[Sequence[str]], Mapping[str, Any]] | None = None,
) -> HandoffOutcome:
    try:
        _invoke_herdr(["pane", "close", source.pane_id], run_herdr)
    except HerdrCommandError as exc:
        if not is_workspace_group_close_error(exc):
            raise
        _focus_target(target, run_herdr)
        return HandoffOutcome(
            target=target,
            source_closed=False,
            warning=(
                f"Migrated {source.agent} to '{target.branch}' ({target.path}). "
                "The source agent exited, but the parent workspace shell remained open "
                "because it owns linked worktrees."
            ),
        )

    _focus_target(target, run_herdr)
    return HandoffOutcome(target=target, source_closed=True, warning=None)


def migrate_session(
    *,
    env: Mapping[str, str] | None = None,
    run_herdr: Callable[[Sequence[str]], Mapping[str, Any]] | None = None,
    run_wt: Callable[[list[str]], subprocess.CompletedProcess[str]] | None = None,
    git_toplevel_fn: Callable[[str], str | None] | None = None,
    branch_exists_fn: Callable[[str, str], bool] | None = None,
    input_fn: Callable[[str], str] = input,
    output_stream: TextIO | None = None,
    stop_timeout: float = 10.0,
    start_timeout: float = 30.0,
    poll_interval: float = 0.25,
    sleep_fn: Callable[[float], None] = time.sleep,
    monotonic_fn: Callable[[], float] = time.monotonic,
) -> HandoffOutcome | None:
    effective_env = os.environ if env is None else env
    stream = output_stream if output_stream is not None else sys.stdout

    snapshot_resp = _invoke_herdr(["api", "snapshot"], run_herdr)
    snapshot = _extract_snapshot(snapshot_resp)
    pane_id = extract_focused_pane_id(effective_env, snapshot)
    source = resolve_source_session(snapshot, pane_id, git_toplevel_fn=git_toplevel_fn)

    stream.write(
        f"Migrating {source.agent} session {source.session_id}\n"
        f"Source checkout: {source.checkout_path}\n"
    )
    stream.flush()

    suggested_branch = suggest_branch_name(
        snapshot,
        source,
        branch_exists_fn=branch_exists_fn,
    )
    requested_branch = prompt_branch_name(
        suggested_branch,
        input_fn=input_fn,
        output_stream=stream,
    )
    if requested_branch is None:
        return None

    branch, wt_path = create_clean_worktree(
        source.checkout_path,
        requested_branch,
        run_wt=run_wt,
    )
    target = open_worktree_target(
        wt_path,
        branch,
        repo_root=source.repo_root or source.checkout_path,
        run_herdr=run_herdr,
    )
    stop_source_agent(
        source,
        run_herdr=run_herdr,
        timeout=stop_timeout,
        poll_interval=poll_interval,
        sleep_fn=sleep_fn,
        monotonic_fn=monotonic_fn,
    )
    start_target_agent(
        source,
        target,
        run_herdr=run_herdr,
        timeout=start_timeout,
        poll_interval=poll_interval,
        sleep_fn=sleep_fn,
        monotonic_fn=monotonic_fn,
    )
    return close_source_pane(source, target, run_herdr=run_herdr)


def run_action(
    env: Mapping[str, str] | None = None,
    run_herdr: Callable[[Sequence[str]], Mapping[str, Any]] | None = None,
) -> int:
    effective_env = os.environ if env is None else env
    pane_id: str | None = None
    try:
        pane_id = extract_focused_pane_id(effective_env)
    except MigrationError:
        try:
            snapshot_resp = _invoke_herdr(["api", "snapshot"], run_herdr)
            snapshot = _extract_snapshot(snapshot_resp)
            pane_id = extract_focused_pane_id(effective_env, snapshot)
        except MigrationError:
            pane_id = None

    cmd = [
        "plugin",
        "pane",
        "open",
        "--plugin",
        "session-to-worktree",
        "--entrypoint",
        "migrate",
        "--placement",
        "overlay",
        "--focus",
    ]
    if pane_id:
        cmd.extend(["--env", f"SOURCE_PANE_ID={pane_id}"])

    _invoke_herdr(cmd, run_herdr)
    return 0


def _wait_for_enter(input_fn: Callable[[str], str], output_stream: TextIO) -> None:
    try:
        input_fn("Press Enter to close...")
    except (EOFError, KeyboardInterrupt):
        output_stream.write("\n")


def run_overlay(
    *,
    env: Mapping[str, str] | None = None,
    run_herdr: Callable[[Sequence[str]], Mapping[str, Any]] | None = None,
    run_wt: Callable[[list[str]], subprocess.CompletedProcess[str]] | None = None,
    git_toplevel_fn: Callable[[str], str | None] | None = None,
    branch_exists_fn: Callable[[str, str], bool] | None = None,
    input_fn: Callable[[str], str] = input,
    output_stream: TextIO | None = None,
    stop_timeout: float = 10.0,
    start_timeout: float = 30.0,
    poll_interval: float = 0.25,
    sleep_fn: Callable[[float], None] = time.sleep,
    monotonic_fn: Callable[[], float] = time.monotonic,
) -> int:
    stream = output_stream if output_stream is not None else sys.stdout
    try:
        outcome = migrate_session(
            env=env,
            run_herdr=run_herdr,
            run_wt=run_wt,
            git_toplevel_fn=git_toplevel_fn,
            branch_exists_fn=branch_exists_fn,
            input_fn=input_fn,
            output_stream=stream,
            stop_timeout=stop_timeout,
            start_timeout=start_timeout,
            poll_interval=poll_interval,
            sleep_fn=sleep_fn,
            monotonic_fn=monotonic_fn,
        )
    except MigrationError as exc:
        stream.write(f"Error: {exc.message}\n")
        if exc.recovery_command:
            stream.write(f"Manual recovery: {exc.recovery_command}\n")
        stream.flush()
        _wait_for_enter(input_fn, stream)
        return 1

    if outcome is None:
        return 0

    if outcome.warning:
        stream.write(f"Warning: {outcome.warning}\n")
        stream.flush()
        _wait_for_enter(input_fn, stream)
        return 0

    stream.write(f"Migrated session to '{outcome.target.branch}' ({outcome.target.path}).\n")
    stream.flush()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    command = args[0] if args else "run"
    if command == "action":
        try:
            return run_action()
        except MigrationError as exc:
            sys.stderr.write(f"Error: {exc.message}\n")
            return 1
    if command == "run":
        return run_overlay()
    sys.stderr.write(f"Unknown command '{command}'. Expected 'action' or 'run'.\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
