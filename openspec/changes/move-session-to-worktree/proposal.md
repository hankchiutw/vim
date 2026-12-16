# Proposal

## Why

Users often start an AI coding session (`codex`, `copilot`, or `agy`) in a repository checkout before deciding the task belongs in an isolated branch. Moving a pane with `herdr pane move` relocates only the Herdr UI while leaving the running process in the original checkout, forcing manual Worktrunk creation, Space opening, session ID lookup, resume flags, and pane cleanup.

## What Changes

- Add an opt-in local Herdr plugin under `herdr_config/session-to-worktree/` triggered from a Herdr keybinding or command palette action.
- Capture the active pane's agent kind, reported `agent_session` ID, and repository checkout path, then suggest a semantic branch name (`feat/`, `fix/`, `chore/`) from the Herdr pane/tab title in a single interactive overlay prompt using Worktrunk's default base branch.
- Create a clean Git worktree via Worktrunk (`wt switch --create ... --no-cd --format json`) without transferring uncommitted changes from the source checkout, and open it as a linked-worktree Herdr Space via `herdr worktree open`.
- Hand off the active AI session into the new worktree Space using agent-specific resume commands (`codex`, `copilot`, `agy`), gracefully stopping the source agent when required and closing the source pane only after the resumed agent starts in the target Space.
- Preserve the source pane untouched and surface a clear error in the overlay whenever prerequisites, worktree creation, or session resumption fail.
- Bind the plugin action in `herdr_config/config.toml` and document prerequisites (including `herdr integration install antigravity-cli`), activation, and known limits in `README.md`.

## Capabilities

### New Capabilities

- `herdr-session-worktree-migration`: covers creating a clean Worktrunk worktree Space from an active Herdr AI session pane, resuming that session in the new checkout, and closing the original pane after verified handoff.

### Modified Capabilities

## Impact

The change adds a local Python 3 plugin under `herdr_config/session-to-worktree/`, a `[[keys.command]]` entry in `herdr_config/config.toml`, unit tests in `tests/test_herdr_session_to_worktree.py`, and setup instructions in `README.md`. It relies on Herdr 0.9.5+, Worktrunk (`wt`), Python 3.9+, and Herdr's built-in agent integrations (`codex`, `copilot`, `antigravity-cli`). Existing plugins (`session-status`, `gitlab-mr-status`), `worktrunk_config/config.toml`, and `install.sh` remain unchanged.
