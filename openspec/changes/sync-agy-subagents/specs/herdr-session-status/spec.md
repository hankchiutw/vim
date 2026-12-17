## Purpose

Show the state of live agy, Codex and Copilot sessions in the expanded Herdr Spaces sidebar.

## ADDED Requirements

### Requirement: Reflect session activity within the owning Space

Each Space SHALL show one activity row with icons for Codex, Copilot and agy in that order, omitting tools without live sessions. Each state SHALL use one emoji (✋ blocked, 🌓 working, 🌕 done, ❓ unknown, 🌑 idle) followed by the count only when it exceeds one. The row SHALL prioritize blocked and working sessions when space is tight and disappear when all activity ends.

#### Scenario: Color icons in Kitty
- **WHEN** the local icon font and Kitty symbol map are active
- **THEN** Codex, GitHub Copilot and Antigravity use two-cell color glyphs, Copilot has a mint-to-blue gradient, and session digits have a different foreground from the agy subagent count

#### Scenario: Expanded agy steps
- **WHEN** an active agy step spinner appears above an expanded checklist and four status lines
- **THEN** Herdr reports working and the Space shows 🌓 even when the spinner is above the last 12 nonempty lines
- **AND** a permission prompt still takes priority and a plain step count without a spinner does not indicate work

#### Scenario: Idle agy session
- **WHEN** an idle agy session has no running subagents
- **THEN** its Space shows the Antigravity icon with 🌑 and hides the subagent count

#### Scenario: Mixed sessions in a worktree
- **WHEN** a linked worktree has two working Codex sessions and one blocked Copilot session
- **THEN** its row shows the Codex icon with 🌓2 and the GitHub Copilot icon with ✋ independently of its parent

#### Scenario: Session lifecycle
- **WHEN** a session starts, changes state, moves, or exits
- **THEN** the affected rows reflect the latest Herdr snapshot, including any remaining sessions
