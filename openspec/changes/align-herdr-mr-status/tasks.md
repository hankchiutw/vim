# Tasks

## 1. Fit the status line

- [x] 1.1 Verify the proposed leading blank and all seven MR glyphs in an isolated Herdr 0.9.5 session with Kitty. Record the round-tripped token, visible right edge and cell widths for primary and linked MR-only rows.
- [x] 1.2 Reuse the grouping in `herdr_config/session-status/sessions.py` and map the existing MR labels to semantic icons for display. Cover all seven states, invalid inputs, tool order, counts, activity-only, MR-only, agy-only and empty rows in `tests/test_herdr_sessions.py`.
- [x] 1.3 Implement the spacing and overflow order. Assert the spec's exact 23- and 18-cell examples, one-cell overflow, longer IIDs, crowded blocked and working states, whole counts and restoration when activity shrinks.

## 2. Preserve input lifetimes

- [x] 2.1 Include the MR expiry time with each workspace report and clear in `herdr_config/gitlab-mr-status/gitlab_mr.py`. Extend `tests/test_herdr_gitlab_mr.py` to verify unchanged successes renew both fields, failures renew neither and checkout changes clear both. Retain selection and polling tests.
- [x] 2.2 Include the agy expiry time in the same sequenced workspace patch in `herdr_config/agy_statusline.py`. Extend `tests/test_agy_statusline.py` to check the 900-second lifetime, aggregation, clears, unchanged pane reports and renderer input, output and exit status.
- [x] 2.3 Derive display expiry from the earliest valid input deadline. Use a fake clock to prove agent events cannot extend MR visibility past 180 seconds, MR renewals cannot extend agy visibility past 900 seconds and expired or malformed inputs leave valid activity intact.

## 3. Refresh the shared row

- [x] 3.1 Add the metadata subscription and startup and start-action entries under `herdr_config/session-status/`. Test initial reconciliation, repeated starts, two server sockets, disable, unlink, socket replacement and recovery after a lost event stream.
- [x] 3.2 Serialize display updates from authoritative snapshots and skip unchanged patches. Test interleaved pane moves, MR changes, agy clears, unchanged source renewals, expiry without pane events and the subscriber's own writes. Assert convergence without repeated writes or extra GitLab requests.
- [x] 3.3 Document the shared row's dependency on `session-status`, fresh reporter deadlines and startup order in `README.md`. Exercise the documented commands against an isolated running server and check that the original custom tokens remain available.

## 4. Switch the shipped layout

- [x] 4.1 Replace the two status rows in `herdr_config/config.toml` with the shared row and conditional styling. Verify Herdr loads it, missing groups leave no separator or empty row, and workspace, Git and sidebar width settings remain intact.
- [x] 4.2 Update the README examples, emoji legend, spacing order, color trade-off, width limit and rollback instructions. Compare the examples with the tested output and verify restoring the original configuration works in the isolated session.

## 5. Integration verification

- [x] 5.1 Run `python3 -m unittest discover -s tests` and `openspec validate align-herdr-mr-status --strict`. Record results and any unrelated failures in this change.
- [x] 5.2 In isolated Herdr and Kitty at 30 columns, compare primary and linked rows with and without a scrollbar. Exercise mixed, compact, emoji-only, MR-only, activity-only and empty states. Record alignment, colors, expiry and recovery evidence with synthetic workspace data.

## 6. Follow local sidebar resizes

- [x] 6.1 Recompute the shared row from the local endpoint's saved or configured width. Test widening, narrowing, reset, idle refresh, fallback, socket isolation and unchanged expiry.
- [x] 6.2 Document resize behavior, verify divider changes in isolated Herdr, and run the suite and strict validation.

## Verification

- 1.1 passed in a named Herdr 0.9.5 session with a disposable Git repository and linked worktree. Kitty 0.50.0 measured U+2800 at one cell and each of 📝 💥 ❌ ⏳ ✅ 👀 🔀 at two. For each icon, the snapshot preserved U+2800 followed by 15 or 10 spaces and `!421 <icon>`. Kitty's screen contained the same tokens after 3 or 8 indentation cells. Both rows ended at column 26, with 23 and 18 cells of content respectively.
- 2.1 and 2.2 passed 20 GitLab tests and two agy wrapper tests. The fake clock advanced across unchanged successes. Failed lookups kept the original deadline, checkout changes cleared both keys, and pane patches and renderer bytes stayed unchanged.
- 1.2, 1.3 and 2.3 passed 13 session and display tests. Exact strings cover both budgets, a one-cell overflow, partial spacing, whole counts and restoration. With a fake clock, fresh session activity left the MR deadline unchanged and MR renewals left the agy deadline unchanged.
- 3.1 and 3.2 passed the 22-test session suite. It covers two socket identities, replacement, a lost stream followed by a new subscription, failed writes, echo suppression, and changes during a write. Three start actions left one subscriber. A second named server ran both startup entries and rendered its own MR. Unlink stopped its subscriber while the first kept running.
- Herdr emitted no metadata event for an identical token. The subscriber also checks the snapshot every 15 seconds in case the compact source hides a change. The synthetic GitLab log showed one project query per minute. A real pane move and agy clear left the MR in the parent and moved Codex activity to the child without a GitLab call.
- 3.3, 4.1 and 4.2 passed on the running test server. The README link, refresh and action commands produced `agent_sessions`, `gitlab_mr`, `agy_subagents`, both expiry fields and the shared row. All four examples match tested strings. The rollback snippet restored the original config byte for byte. Reload showed `!421 📝 Draft` above `♓🌓 · +12`. Applying the new config again showed one row. Both reloads returned no diagnostics.
- 5.1 passed `openspec validate align-herdr-mr-status --strict`. With `TMPDIR="$(cd "$TMPDIR" && pwd -P)"`, `python3 -m unittest discover -s tests` ran 87 tests, 86 passed and the zoxide test skipped because the binary was unavailable. The default macOS /var symlink caused the legacy init.vim migration test to fail on both c12c0b1 and this branch. The physical temporary directory fixed the test setup without installer changes. All 44 Herdr and agy tests passed again after review.
- 5.2 passed with controlled input in Herdr 0.9.5 and Kitty 0.50.0 at sidebar width 30. With two Spaces and again with 16 extra Spaces forcing a scrollbar, Kitty captured the mixed, compact, icon-only and MR-only rows ending at column 26. ANSI output showed #7f849c for numbered text, #94e2d5 for activity and #fab387 for separate +12. A lone group had no separator and empty rows disappeared. Workspace names, the main branch and linked indentation were unchanged.
- With short synthetic TTLs, an unchanged MR renewal survived its old deadline. On expiry the row became `♓🌓 · +12`, then `♓🌓` without a pane event. With the subscriber disabled, the mixed token expired at the earlier agy deadline. Restart rebuilt the row with the newer draft MR.
- 6.1 passed all 25 session tests under Python 3.9.6 and 3.15.2. Tests cover every shipped width (18–36), endpoint-specific preferences, reset and invalid values. The idle subscriber test observed 180, 179 and 178 seconds remaining across redraws without any event.
- 6.2 passed on isolated Herdr 0.9.5 in tmux. Mouse drags to 36 and 18 and a double-click reset to 30 put both the primary mixed row and linked MR-only row at columns 32, 14 and 26 respectively, with and without a scrollbar. After restarting only the local subscriber, all ten linked MR rows measured 24 cells at width 36. With a physical TMPDIR, the full unittest suite ran 90 tests, 89 passed and one skipped. Strict OpenSpec validation passed.
