## Why

An interactive agy prompt can be idle while its subagents keep working. Show that activity in the expanded Herdr Spaces sidebar.

## What Changes

Wrap the local agy status line command and sum running subagents across reporting panes in each workspace.

Keep foreground agy steps visible as working when an expanded checklist pushes the spinner above Herdr's usual detection window.

Show Codex, GitHub Copilot and agy session states with two-cell color icons in Kitty on one line per Space, including linked worktrees. Append the agy subagent count in a separate color on the same line.

## Capabilities

### New Capabilities

- `herdr-agy-activity` displays background subagent activity from interactive agy sessions.
- `herdr-session-status` shows agy, Codex and Copilot activity from Herdr's live sessions.

## Impact

The dotfiles own the Herdr layout, wrapper and Kitty font mapping. The local agy settings select the wrapper and pass the existing renderer as its arguments.
