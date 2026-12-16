# Spec Delta

## Purpose

Migrates an active Herdr AI coding session (`codex`, `copilot`, or `agy`) into a newly created clean Worktrunk Git worktree Space and closes the original pane after verified handoff.

## ADDED Requirements

### Requirement: Validate active AI session before migration
The migration action SHALL inspect the source Herdr pane and verify a supported agent kind (`codex`, `copilot`, or `agy`), a reported session ID, a Git checkout path, and a settled agent state before creating any worktree or modifying panes.

#### Scenario: Supported idle agent in a Git repository
- **WHEN** the user triggers the migration action from a pane running an `idle` or `done` `codex`, `copilot`, or `agy` session with a reported `agent_session` ID inside a Git repository
- **THEN** the action captures the pane ID, agent kind, session ID, and checkout path and proceeds to prompt for a new branch name

#### Scenario: Missing session ID or unsupported pane
- **WHEN** the user triggers the migration action from a plain shell pane, an unsupported agent, or an agent without a reported `agent_session` ID
- **THEN** the action displays an actionable error (including the missing Herdr integration hint for `agy`) and leaves all worktrees and panes unchanged

#### Scenario: Source agent is currently working or blocked
- **WHEN** the user triggers the migration action while the source pane's agent status is `working` or `blocked`
- **THEN** the action refuses to interrupt the active turn, reports the busy state, and leaves all worktrees and panes unchanged

#### Scenario: Source pane is outside a Git repository
- **WHEN** the user triggers the migration action from a pane whose checkout path is not inside a Git repository
- **THEN** the action reports that a Git repository is required and creates no worktree or Space

### Requirement: Create clean worktree via Worktrunk and open Herdr Space
The migration action SHALL suggest a semantic branch name (`feat/`, `fix/`, or `chore/`) derived from the Herdr session pane or tab title, prompt once for confirmation or override (defaulting to Worktrunk's default base branch), create a clean worktree via Worktrunk (`wt`) without carrying uncommitted changes from the source checkout, and open that worktree in Herdr.

#### Scenario: Accept suggested branch name or enter custom branch from default base
- **WHEN** the user presses Enter to accept the suggested semantic branch name or enters a custom branch name in the single prompt
- **THEN** the action runs `wt` from the source checkout using Worktrunk's default base branch to create a clean worktree and branch without transferring dirty files, and opens it as a focused linked-worktree Herdr Space

#### Scenario: User cancels the branch prompt
- **WHEN** the user cancels the prompt with Ctrl+C or EOF
- **THEN** the action exits cleanly without invoking `wt`, opening a Space, or altering the source pane

#### Scenario: Worktrunk creation fails
- **WHEN** `wt` exits non-zero because the branch already exists, the target path is occupied, or a Worktrunk hook fails
- **THEN** the action displays the Worktrunk error output and keeps the source pane open and untouched

#### Scenario: Target worktree Space is already open
- **WHEN** Herdr reports that the target worktree Space is already open
- **THEN** the action opens a new tab in that Space at the worktree path instead of reusing an existing pane

### Requirement: Resume session in the new worktree checkout
The migration action SHALL stop the source agent process cleanly and launch the matching agent in the target worktree Space's shell pane using the captured session ID and the new worktree path.

#### Scenario: Migrate a Codex session
- **WHEN** the source pane runs `codex` with a reported session ID
- **THEN** the action gracefully exits the source Codex process and starts `codex resume -C <worktree_path> <session_id>` in the target pane

#### Scenario: Migrate a Copilot session
- **WHEN** the source pane runs `copilot` with a reported session ID
- **THEN** the action gracefully exits the source Copilot process and starts `copilot --resume=<session_id>` in the target pane with `COPILOT_DISABLE_RESUME_AUTO_CD=1` so Copilot stays in `<worktree_path>`

#### Scenario: Migrate an Antigravity CLI session
- **WHEN** the source pane runs `agy` with a reported session ID
- **THEN** the action gracefully exits the source `agy` process and starts `agy --conversation <session_id>` in the target pane whose working directory is `<worktree_path>`

### Requirement: Close source pane only after verified handoff
The migration action SHALL close the source pane only after the resumed agent in the target worktree Space is detected ready for input, preserving the source pane on any earlier failure.

#### Scenario: Verified handoff closes source pane
- **WHEN** the resumed agent reaches ready state in the target worktree pane
- **THEN** the action closes the original source pane and leaves focus on the resumed agent pane in the new worktree Space

#### Scenario: Source agent fails to exit cleanly
- **WHEN** the source agent process does not return to an interactive shell prompt within the shutdown timeout
- **THEN** the action aborts before starting the resumed session in the target pane, reports the timeout, and leaves the source pane open

#### Scenario: Resumed agent fails to start in target pane
- **WHEN** the resumed agent fails to become ready in the target worktree pane within the startup timeout
- **THEN** the action reports the failure and leaves both the source pane and the newly opened worktree Space open for manual recovery
