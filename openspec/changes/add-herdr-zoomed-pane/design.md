# Design

## Context

Herdr 0.9.5 gives detached shell shortcuts `HERDR_ACTIVE_PANE_ID`. The shortcut environment lacks the caller's `HERDR_PANE_ID` used by `--current`.

## Goals / Non-Goals

Keep both operations tied to the panes involved in the shortcut. Leave tab creation, the sidebar, and terminal fullscreen unchanged.

## Decisions

Use one `keys.command` shell binding. A temporary command pane would close when the command exits. Split the active pane to the right with focus. Read the new pane ID from `.result.pane.pane_id` with jq and request `zoom --on` for that ID. Looking up focus again could target a different pane.

## Risks / Trade-offs

Stop on split failure or a missing or empty ID. If zoom fails, leave the new shell open so the user can zoom it manually.
