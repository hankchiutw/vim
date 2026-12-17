## 1. Integration

- [x] 1.1 Add the renderer wrapper and Space row. Test count transitions and renderer compatibility.
- [x] 1.2 Activate the local configuration and verify the sidebar in an isolated Herdr session.

## 2. Codex and Copilot

- [x] 2.1 Display live states grouped by tool and Space, with tests for mixed states and removal.
- [x] 2.2 Check lifecycle events and nested Spaces in an isolated Herdr session, then link the plugin and verify the current sessions.
- [x] 2.3 Use ASCII symbols and counts for Codex and Copilot, then verify nested rows and refresh the active session.
- [x] 2.4 Replace the ASCII labels with action emoji, align agy counts, and verify nested and live rows.

## 3. agy session visibility

- [x] 3.1 Include agy in the session rows and verify that an idle session stays visible when its subagent count clears. Check the active Spaces after reload.

## 4. Compact activity row

- [x] 4.1 Install the icon font and verify Kitty resolves all three brand glyphs.
- [x] 4.2 Combine sessions and the independent agy count on one line. Verify nested layouts, transitions and live workspaces.

## 5. Color icons in Kitty

- [x] 5.1 Build and install the local color font and verify the Kitty glyphs and cell widths.
- [x] 5.2 Fit the new icons and separately styled counts on one line. Verify nested layout and live session data.
- [x] 5.3 Install the two-cell Devicon GitHub Copilot gradient, verify the Kitty rendering, nested counts and live sessions.
- [x] 5.4 Use 🌑 for idle, 🌓 for working and 🌕 for done. Verify the nested row and active sessions.

## 6. Expanded agy steps

- [x] 6.1 Install a local agy detection rule and replay working, idle and blocked screens through Herdr. Check safe installation and the active configuration.

## Verification

- 6.1 — In agy 1.5.32 the live `5/6 steps` spinner was 14 nonempty lines from the bottom. Herdr 0.9.5 fell back to idle. Both `1/5` and `2/5` failed before the change. After loading the override, file replays of all three layouts matched `step_list_working` and rendered ♒🌓. Removing the list restored ♒🌑. Permission prompts still reported blocked. All 30 session and wrapper tests passed. Installer checks passed for reruns and conflicts. The running server loaded the local rule without warnings via `herdr server reload-agent-manifests`.

- All five sidebar tests passed. Kitty rendered each moon in two cells. A nested Herdr row showed 🌓2, ✋ and 🌑 with +12 on one line and changed to 🌕 on completion. The live rows matched all 52 sessions in 23 Spaces.
- Kitty loaded Herdr Color Icons and rendered all three brands in two cells each. Both normal and compact test images matched the selected preview byte for byte. The Copilot glyph retained 20 distinct colors from #93F5EC to #9BC8EE. The builder rejected a mismatched SVG. All five sidebar tests passed. At 30 columns, an isolated linked worktree showed all three icons and the repeated Codex count while the suffix changed from `+12` to `+3`, `+1` and hidden. Herdr applied the config without diagnostics. All 52 sessions matched across 23 Spaces, including nine Copilot sessions.

- All five sidebar tests passed. At 29 columns, an isolated linked worktree showed three tools and two working Codex sessions while the suffix changed from `+12` to `+3`, `+1`, then hidden. Captured terminal colors matched mint session digits and orange subagent counts. The live reload reported no diagnostics. All 52 sessions matched across 23 Spaces, including 18 linked worktrees.
- The installed Herdr Icons font retained 48 COLR layers per brand. Kitty 0.50 on macOS rendered multicolor Codex and Antigravity in two cells each and monochrome Copilot in one. The builder rejected the Mono source and refused to overwrite an existing output.

- All four sidebar tests passed. In a linked worktree, Herdr rendered all three icons on one line while the agy count went from `+3` to `+1` to hidden. Idle agy stayed visible until release, then the row disappeared. After a clean config reload, the combined rows matched 30 Codex, 9 Copilot and 13 agy sessions in 23 Spaces, including 18 linked worktrees. Clearing the old session tokens preserved all 22 topics.
- Verified the AI Symbols v3.5 archive against the release SHA-256. Kitty 0.50.0 resolved both symbol maps and rendered distinct Codex, GitHub Copilot and Antigravity glyphs. The renderer used monochrome brand glyphs and color state emoji.

- Before the fix Herdr reported 13 agy sessions across 12 Spaces with zero session rows. The idle-session regression test failed before and passed after the fix. All four sidebar tests passed. An actual agy launch in a linked worktree rendered `agy 💤`. Simulated callbacks verified subagent counts and independent clearing. After reload the live rows matched all 50 sessions, including the 13 agy sessions.

- All three sidebar tests passed. An isolated Herdr worktree rendered all five emoji with aligned sidebar borders. Sample agy callbacks showed `agy ⚡3`, then `agy ⚡`, then cleared the row. After refresh, the live rows matched all 37 Codex and Copilot sessions in 21 Spaces.
- The nested sidebar rendered all five ASCII symbols, including `Codex >x2` and then `Codex > +`. The live rows matched all 37 sessions across 21 Spaces after refresh. The session row test passed.
- On the live server the config reload applied with zero diagnostics. The Space tokens matched all 28 Codex and 9 Copilot sessions across 21 Spaces, including 17 linked worktrees. Focus and status event commands succeeded.
- The session row test covers mixed states, separate workspaces, removal, and preserving unrelated metadata. Both agy tests also passed.
- In an isolated Herdr 0.9.5 session, a linked worktree rendered `Codex 執行中×2`, `Copilot 待確認`, and `2 running` together, while its parent showed `Copilot 閒置`. Reported state changes, viewing a completion, releasing an agent, closing a pane and moving a pane updated the expected rows. A new server ran the startup hook successfully.

- The wrapper tests cover independent pane completion, original stdin and stdout, renderer exit status, and unavailable Herdr.
- In an isolated Herdr 0.9.5 desktop session, concurrent sample callbacks produced `3 running` in one Space and `4 running` in another. The first went to one and then cleared while the other still showed four. The installed powerline emitted identical bytes with and without the wrapper.
- A fresh agy 1.5.28 process loaded the saved command and cleared seeded activity on startup. The live Herdr config reload returned `applied` with zero diagnostics.
- Both metadata updates requested 900000 ms. Shortening those leases in an isolated test made both values expire in Herdr.
