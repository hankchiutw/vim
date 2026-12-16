# Proposal

## Why

Herdr shows the tool name on a second line in the expanded Agents sidebar. Reusing the icons from Spaces lets users identify the tool and see more agents at once.

## What Changes

- Put the Codex, GitHub Copilot, or Antigravity icon beside the state symbol on the first line. Keep machine, workspace, and tab context.
- Hide the redundant tool label. Keep custom names and the default text layout for other tools.
- Follow the current tool when a pane changes hands. Keep pane borders, priority order, and Spaces unchanged.

## Capabilities

### New Capabilities

- `herdr-agent-sidebar` covers tool icons and label visibility in the expanded Agents panel.

### Modified Capabilities

None.

## Impact

Update `herdr_config/config.toml`, the existing `session-status` plugin, `tests/test_herdr_sessions.py`, and the Herdr instructions in `README.md`. Use Herdr 0.9.5 pane metadata and the existing Kitty font mapping. No new dependency or Herdr patch is required.
