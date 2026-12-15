# Proposal

## Why

A Space with a GitLab merge request currently needs separate MR and session rows. Sharing a line saves one row per matching Space and keeps the MR state in the same column as users scan related worktrees.

## What Changes

- Combine activity on the left with a right-aligned MR number and one semantic emoji on the right, for example `!421 ⏳`. Remove English state labels from the shared row.
- Fit each row to the local sidebar width after a drag or reset. Tighten spacing first, then hide the complete MR number before giving up session detail. Preserve the status emoji.
- Show activity alone when there is no MR, the aligned MR alone when there is no activity, and no row when both are absent.
- Keep GitLab matching, state precedence, polling, session events and the independent lifetimes of MR and agy data intact.

## Capabilities

### New Capabilities

- `herdr-space-status` defines how expanded Spaces combine live activity and GitLab state within the available cells.

### Modified Capabilities

## Impact

The shipped `herdr_config/config.toml` will use the `session-status` plugin for the shared row, including Spaces with only an MR or agy count. Document that setup dependency, custom layouts and rollback in `README.md`. Preserve existing source tokens for custom configurations. Changes cover the local Python reporters, presentation, plugin lifecycle and their tests. No Herdr fork, new GitLab access or installer change is needed.

There are no published specs under `openspec/specs/`. The unarchived `show-herdr-gitlab-mr-status` change requires a separate, labelled row. `sync-agy-subagents` assumes separate text colors and hides the line when activity ends. This proposal supersedes those presentation rules for the shared layout only. Reconcile the earlier deltas during spec sync before archiving.
