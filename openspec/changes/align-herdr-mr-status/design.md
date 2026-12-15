# Design

## Context

Herdr 0.9.5 [inserts ` · ` between custom tokens](https://github.com/herdrdev/herdr/blob/v0.9.5/src/ui/sidebar/tokens.rs#L180) and [shares scarce width between them](https://github.com/herdrdev/herdr/blob/v0.9.5/src/ui/sidebar.rs#L107-L217). Each token has one text style. Putting the three current tokens on one config line consumes six cells in separators and can truncate the status itself.

The GitLab worker owns `gitlab_mr`, the agy wrapper owns `agy_subagents`, and session hooks refresh `agent_sessions` from snapshots. Their updates are independent. See the [Herdr socket contract](https://github.com/herdrdev/herdr/blob/v0.9.5/docs/next/website/src/content/docs/socket-api.mdx#L757-L819) for token normalization, expiry and recovery.

## Goals / Non-Goals

**Goals** — Keep the same scan column across primary and linked worktrees. Give one local renderer control of spacing. Keep GitLab credentials and network work inside the existing poller.

**Non-goals** — Per-client rendering of shared metadata, collapsed views, custom fonts, an upstream Herdr patch, new dependencies, extra GitLab queries and changes to the agy renderer.

## Decisions

### Use one token when the MR is present

Configure one row containing `$space_status` and `$space_subagents`. With an MR, the first contains the entire line and the second is absent. Without an MR, use the first for mint activity and the second for orange `+N`, letting Herdr drop missing values. Clear both when empty. Retain the original three source tokens for custom layouts.

Prioritize plain spacing and the IID. Use the existing mint foreground (`#94e2d5`) and a whole-token rule for `!` to give numbered lines subdued text (`#7f849c`). All text on that numbered line shares the color, including session counts and `+N`. Emoji retain Kitty's color glyphs. The separate orange count (`#fab387`) returns without an MR. Independent colors on a mixed line would force separators. Control codes are stripped.

### Fit complete pieces in terminal cells

The [renderer](https://github.com/herdrdev/herdr/blob/v0.9.5/src/client/shell/sidebar.rs#L705-L768) indents continuation lines by three or eight cells. At `sidebar_width = 30`, reserve one cell for a possible scrollbar. Use 23 cells for a primary Space and 18 for a linked worktree, leaving one unused cell when there is no scrollbar. The server snapshot omits the width. Use the local client's [saved preferences](https://github.com/herdrdev/herdr/blob/v0.9.5/src/client/shell/preferences.rs) keyed by the FNV-1a hash of the client socket path. Herdr saves on mouse release and clears the override on double-click. Watch the preference and config files during the existing subscription wait without extra idle CLI calls. Prefer the saved width over the configured width and use the shipped defaults if unavailable. All clients on one server share the same tokens.

Reuse the session grouping and priority in `sessions.py`. Count each known tool, state and MR glyph as two cells, ASCII digits, punctuation and spaces as one. Validate the existing MR token against its numeric IID and seven known labels, mapping only the selected state to the spec's emoji. Keep GitLab selection in `mr_label`. Accept only a positive decimal `+N` from agy. Omit malformed inputs.

1. Try full activity with a single space between groups and `!421 ⏳`. Use all spare cells between activity and MR. Keep one separating cell while tightening activity gaps, including the gap before `+N`.
2. Try `!421⏳` with compact activity. Release the last separating cell if necessary. If this still overflows, remove the whole IID and restore as much activity spacing as fits next to ⏳.
3. Only then reduce session detail. Keep each tool's highest-priority state first, favor blocked and working, and preserve `+N`. Drop lower-priority detail and then whole counts if needed. Never emit partial counts, a bare `!` or an ellipsis. Recalculate from the latest inputs as space returns.
4. For MR-only alignment, start the padding with one blank braille cell (U+2800) followed by ordinary spaces. Herdr trims leading whitespace. Verify the blank survives normalization and renders invisibly in Kitty before shipping.

Kitty's `wcswidth` measured all seven MR icons at two cells and U+2800 at one. The spec's examples measure 18 and 23 cells. Actual Herdr rendering remains an implementation check.

### Reconcile on source changes and expiry

Keep existing session hooks and their serialized snapshot updates. Add a single local metadata subscriber to `session-status` as the sole writer of the two display keys. Use the GitLab plugin's startup/action and per-server lock pattern. Subscribe to `workspace.metadata_updated` before taking an initial authoritative snapshot. Herdr emits this event on reports and expiry and excludes it from manifest hooks. Reformatting only on pane events or on the minute poll would miss independent changes.

Use events as signals to reread the latest snapshot. Coalesce bursts, serialize writes and reread after any intervening event. Use the workspace's source values and nesting, with the existing session grouping from the snapshot for width choices. Compare intended text and absolute deadlines to the last successful output and current display tokens. Skip unchanged writes, including echoes of the subscriber's own patches. Resubscribe and reconcile after lost events or transient disconnects. Stop on plugin disable, unlink or socket replacement. Bound CLI calls and use inherited socket and binary paths.

### Preserve the lifetime of each input

Herdr exposes token values without their remaining TTL. A fresh 180-second TTL on every redraw could keep a stale MR visible indefinitely. Have the MR worker and agy wrapper include a companion expiry time in epoch milliseconds with the same workspace patch, sequence where applicable, TTL and clear operation as their source token. Keep the original 180-second and 900-second leases. An unchanged successful report advances its deadline. Failed lookups leave it untouched.

Derive the mixed token's TTL from the earliest included deadline minus current time. For activity alone keep sessions independent of the expiring `+N` key. Ignore expired, missing or invalid deadlines for expiring inputs. Reconcile surviving inputs on expiry, including expiry of the display key itself. This bounds stale data even if the subscriber stops. Never copy credentials, project names or arbitrary MR text into display metadata.

## Risks / Trade-offs

- **Terminal differences** → Check both nesting levels, scrollbar states and MR-only leading padding in an isolated Herdr 0.9.5 session with Kitty. Check the shipped 18–36 column range and document the local preference dependency.
- **Subscriber failure** → A mixed row may disappear at its earliest deadline until the subscriber restarts. Rebuild from authoritative sources on startup. Keep the original tokens usable for fallback.
- **Migration order** → Old reporters lack deadlines. Update the reporters and restart the existing worker before switching the config. The next successful reports populate the new fields.

## Migration Plan

Document linking and starting `session-status` for the shipped shared row, even on an MR-only installation. Keep GitLab and agy optional. Verify source and display tokens before reloading the new config. To roll back, restore the original two rows, reload, and revert the plugin scripts and manifest together. Preserve user metadata and credentials.

At spec sync, reconcile the older MR row and state-word examples, session-only visibility and color expectations with this shared layout. Retain the original token contracts, matching rules and refresh requirements. Keep both earlier change histories intact.
