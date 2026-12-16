# Design

## Context

See [proposal.md](proposal.md) for motivation and [spec.md](specs/herdr-session-worktree-migration/spec.md) for required behavior.

Verified runtime constraints on this machine (Herdr `0.9.5`, Worktrunk `wt`, `codex-cli 0.177.4`, `copilot 1.0.126`, `agy 1.5.31`):

- `herdr pane move` relocates a pane across Spaces without changing the running process's `cwd`.
- `herdr api snapshot` exposes each pane's `agent`, `agent_session.value`, `agent_status`, `cwd`, `foreground_cwd`, `workspace_id`, and each workspace's `worktree.checkout_path`.
- `herdr integration status` shows official Herdr hooks are installed for `codex` (v10) and `copilot` (v4), while `antigravity-cli` (`agy`) is not yet installed.
- `wt -C <checkout> switch --create <branch> [--base <ref>] --no-cd --format json` writes a single JSON object (`action`, `branch`, `path`, `created_branch`, `base_branch`) to stdout and human progress/errors to stderr.
- `herdr worktree open --path <wt_path> --focus` returns `already_open`, `workspace`, `tab`, and `root_pane`.
- Empirically observed with `agy 1.5.31`: resuming a conversation with `agy --conversation <id>` from a newly created linked worktree adds the worktree to `Active Workspaces`, while retaining the original conversation's `Command Working Directory`.

## Goals / Non-Goals

**Goals:**

- One-shortcut migration of a settled `codex`, `copilot`, or `agy` session into a clean Worktrunk worktree Space.
- Zero external Python dependencies (stdlib only), matching `herdr_config/session-status/` and `herdr_config/gitlab-mr-status/`.
- Never lose an active session or close the source pane unless the resumed session is confirmed running in the target Space.

**Non-Goals:**

- Moving uncommitted files, stashes, or untracked changes into the new worktree.
- Migrating non-AI shell panes, multi-pane layouts, or forked sessions.
- Forking or modifying the upstream `herdr-worktrunk` plugin, `worktrunk_config/config.toml`, or `install.sh`.

## Decisions

### Two-stage plugin action + interactive overlay pane

Place the plugin under `herdr_config/session-to-worktree/` with `herdr-plugin.toml` and `migrate.py`.

1. The keybinding invokes a plugin action (`session-to-worktree.move`). Before opening any overlay UI, the action captures `focused_pane_id` from the Herdr plugin invocation context (falling back to `herdr api snapshot`'s `focused_pane_id`) so focus changes caused by the overlay cannot misidentify the source pane.
2. The action validates prerequisites up front or opens an interactive `placement = "overlay"` plugin pane (`herdr plugin pane open --plugin session-to-worktree --entrypoint migrate --placement overlay --focus --env SOURCE_PANE_ID=<pane_id>`).
3. Inside the overlay pane, `migrate.py` displays the detected agent and source checkout, suggests a semantic branch name (`feat/`, `fix/`, or `chore/`) derived from the Herdr pane/tab title (falling back to `chore/<agent>-<sid[:6]>` when no usable ASCII title exists and avoiding local branch collisions), prompts once for the branch name (Enter accepts the suggested default, typing overrides it, Ctrl+C/EOF cancels) while always using Worktrunk's default base branch, streams `wt` stderr live so hooks and errors stay visible, and holds on error until the user presses Enter.

*Alternative considered:* Running as a headless `type = "shell"` command with `fzf` or hardcoded branch names. Rejected because prompting for a new branch name and displaying `wt` hook output or recovery instructions requires an interactive terminal surface.

### Clean worktree creation via `wt` and Herdr Space registration

Resolve the Git checkout root from the source workspace's `worktree.checkout_path`, falling back to `git -C <pane_cwd> rev-parse --show-toplevel`. Refuse non-Git directories before prompting or running `wt`.

Invoke:

```sh
wt -C <checkout_path> switch --create <branch> --no-cd --format json
```

Keep stdout captured for JSON parsing (`path`, `branch`) while allowing stderr and stdin to connect to the overlay terminal so Worktrunk hook output and prompts work normally. Do not stash or copy dirty changes; the new worktree is always clean.

Register the created worktree in Herdr with:

```sh
herdr worktree open --cwd <repo_root> --path <wt_path> --focus
```

Passing `--cwd <repo_root>` ensures `herdr worktree open` resolves the primary repository workspace even when migrating from an existing linked worktree Space (avoiding `linked_worktree_source`). Inspect `.result.already_open`:

- When `false`, target `.result.root_pane.pane_id`.
- When `true`, open a fresh tab via `herdr tab create --workspace <workspace_id> --cwd <wt_path> --focus` and target `.result.root_pane.pane_id` so existing panes in that Space are untouched.

*Alternative considered:* Using `herdr worktree create` directly. Rejected because the user standardized on Worktrunk (`wt`) for path templates and lifecycle hooks.

### Uniform graceful-exit then resume handoff per agent

Refuse migration if `agent_status` is `working` or `blocked` so in-flight turns or approval dialogs are never interrupted.

Before launching the resumed agent in the target pane, stop the source agent process so two processes never contend on the same session store:

- Send the agent's clean exit input (`codex`: `/exit` + Enter, fallback `ctrl+c`; `copilot`: `/exit` + Enter; `agy`: `/exit` + Enter) via `herdr agent send-keys` / `herdr pane send-text`.
- Poll `herdr pane get <source_pane_id>` until `agent` clears (returning to the interactive shell prompt) within a bounded timeout (default 10s). If the source agent does not exit cleanly, abort before starting the target session.

Once the source agent has exited, start the resumed session in `<target_pane_id>` (whose shell `cwd` is `<wt_path>`):

| Agent | Resume command in target pane |
| --- | --- |
| `codex` | `herdr agent start <name> --kind codex --pane <target_pane_id> -- resume -C <wt_path> <session_id>` |
| `copilot` | `herdr pane run <target_pane_id> "env COPILOT_DISABLE_RESUME_AUTO_CD=1 copilot --resume=<quoted_sid>"` followed by polling `herdr pane get` for `copilot` readiness (`idle`/`done`) |
| `agy` | `herdr agent start <name> --kind agy --pane <target_pane_id> -- --conversation <session_id>` |

Using `env COPILOT_DISABLE_RESUME_AUTO_CD=1 ...` works identically across Fish, Bash, and Zsh and prevents Copilot from auto-`cd`ing back to the source path stored in `workspace.yaml`.

*Alternative considered:* Using `herdr pane move` plus Copilot's `/cd <wt_path>` without restarting. Rejected because the underlying pane shell retains the old `cwd` after Copilot exits and diverges from the uniform lifecycle used by `codex` and `agy`.

### Close source pane only after confirmed readiness, respecting workspace groups

Close `<source_pane_id>` via `herdr pane close <source_pane_id>` only after the target pane confirms the resumed agent is running and waiting for input: either `herdr agent start` succeeds, `herdr agent start` reports `agent_not_ready` while `herdr pane get` confirms the expected agent is running in `blocked` (e.g., folder-trust prompt in a brand-new worktree path), or readiness polling detects the expected agent in `idle`/`done`/`blocked` within the 30s timeout. Folder-trust prompts are never auto-approved; focusing the target pane lets the user confirm directly.

If `herdr pane close` fails because closing the sole pane of a primary workspace would close its linked worktree group (reported by Herdr 0.9.5 `pane close` as `code = "confirmation_required"` with `"closing this pane would close a worktree group"`, or `workspace_group_close_required`), do **not** pass `--group` (that would destroy the newly opened worktree Space). Treat that error as non-fatal because the source agent has already exited, focus the target pane, and inform the user why the empty parent workspace shell remained open.

### Keybinding placement

Add `prefix+shift+s` in `herdr_config/config.toml` invoking `session-to-worktree.move`, grouping it alongside the existing `prefix+shift+g` (`worktrunk.open`), `prefix+shift+d` (`worktrunk.remove`), and `prefix+shift+m` (`worktrunk.merge`) shortcuts.

## Risks / Trade-offs

- **`agy` retains original `Command Working Directory` on `--conversation` resume** → Empirically observed in `agy 1.5.31`: the new worktree is added to `Active Workspaces`, while shell commands still default to the original directory. Document this upstream limit clearly in `README.md` and verify whether future `agy` releases or flags resolve it.
- **Source agent exits, then target resume fails** → The source pane is left at a shell prompt while the session itself remains intact on disk. Print the exact manual resume command (including `<session_id>` and `<wt_path>`) in the overlay before waiting for keypress so recovery takes one copy-paste.
- **Missing `antigravity-cli` Herdr integration** → Without `herdr integration install antigravity-cli`, Herdr reports no `agent_session` for `agy`. Detect `agent == "agy"` with missing `agent_session` and print the exact `herdr integration install antigravity-cli` command.
- **Primary workspace last-pane close protection** → Closing the sole pane of a parent Space with linked worktrees triggers `workspace_group_close_required`. Never force `--group`; preserve the empty parent shell and report it cleanly.
- **Shell quoting and canonical line-length limits on macOS** → Use `shlex.quote` for `<wt_path>` and `<session_id>` and keep `pane run` commands short so macOS canonical line limits are never exceeded.

## Migration Plan

1. Link the plugin with `herdr plugin link "$PWD/herdr_config/session-to-worktree"`.
2. For `agy` users, run `herdr integration install antigravity-cli` once and restart running `agy` sessions so Herdr receives `agent_session` IDs.
3. Reload Herdr config with `herdr server reload-config`.
4. To roll back, run `herdr plugin unlink session-to-worktree`, remove the `prefix+shift+s` binding from `herdr_config/config.toml`, and reload config.
