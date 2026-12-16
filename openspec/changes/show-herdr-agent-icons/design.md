# Design

## Context

Herdr 0.9.5 selects [rows by canonical agent ID](https://github.com/herdrdev/herdr/blob/v0.9.5/src/client/shell/agent_sidebar.rs#L275-L310). The visible `agent` label can instead come from a display override or a custom name. [Pane tokens](https://github.com/herdrdev/herdr/blob/v0.9.5/docs/next/website/src/content/docs/socket-api.mdx#L753-L769) survive tool switches. Herdr ignores the agent guard for token writes.

## Goals / Non-Goals

Keep the tool identity local to the Agents layout. Reuse the existing session snapshot and Kitty glyphs. Leave agent detection, display names, workspace aggregation, and the subscriber unchanged.

## Decisions

### Select one icon key per tool

Use `[ui.sidebar.agents.rows_by_agent]` after all top-level UI settings. Keep the default layout for unmatched agents. Each supported layout uses `state_icon`, its own pane token, `machine`, `workspace`, and `tab` in that order. On the second line, hide `agent` only if it equals that layout's canonical ID. Herdr removes empty rows.

| Agent | Pane token | Kitty glyph |
| --- | --- | --- |
| `codex` | `$tool_icon_codex` | ♓ |
| `copilot` | `$tool_icon_copilot` | ♑ |
| `agy` | `$tool_icon_agy` | ♒ |

A shared key can show the previous tool until the next report. A tool-specific key makes a late write harmless. Changing `display_agent` would override custom names and could change pane borders.

### Publish only missing or incorrect values

In `sessions.py`, use the locked snapshot already read by startup and event hooks. For each supported agent, compare its pane token with `TOOLS[agent]`. Report only a mismatch to that pane through `pane report-metadata`. Process workspace updates first. If a pane closes during the refresh, continue with the other panes and surface failures.

Each key always represents the same tool. Leave inactive keys unused until the pane closes. This costs at most three of Herdr's 32 token slots per pane and avoids clearing a key needed by a newer occupant.

## Risks / Trade-offs

- Missing report → The state and location remain visible. Herdr cannot condition label visibility on a separate token. Run the refresh again after fixing the plugin.
- Matching custom label → Herdr cannot distinguish a custom name identical to the canonical ID. The layout suppresses that exact string.
- Missing Kitty mapping → The terminal shows zodiac symbols. Link the existing font setup in the README.

## Migration Plan

Refresh the linked plugin with `python3 herdr_config/session-status/sessions.py` before reloading the config with `herdr server reload-config`. Check the layout in an isolated Herdr session. To roll back, restore the previous config and plugin and reload the config. The default layout ignores leftover icon keys.
