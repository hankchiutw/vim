## 1. Integration

- [x] 1.1 Add the renderer wrapper and Space row. Test count transitions and renderer compatibility.
- [x] 1.2 Activate the local configuration and verify the sidebar in an isolated Herdr session.

## 2. Codex and Copilot

- [ ] 2.1 Display live states grouped by tool and Space, with tests for mixed states and removal.
- [ ] 2.2 Check lifecycle events and nested Spaces in an isolated Herdr session, then link the plugin and verify the current sessions.
- [ ] 2.3 Use ASCII symbols and counts for Codex and Copilot, then verify nested rows and refresh the active session.
- [ ] 2.4 Replace the ASCII labels with action emoji, align agy counts, and verify nested and live rows.

## 3. agy session visibility

- [ ] 3.1 Include agy in the session rows and verify that an idle session stays visible when its subagent count clears. Check the active Spaces after reload.

## 4. Compact activity row

- [x] 4.1 Install the icon font and verify Kitty resolves all three brand glyphs.
- [ ] 4.2 Combine sessions and the independent agy count on one line. Verify nested layouts, transitions and live workspaces.

## 5. Color icons in Kitty

- [x] 5.1 Build and install the local color font and verify the Kitty glyphs and cell widths.
- [ ] 5.2 Fit the new icons and separately styled counts on one line. Verify nested layout and live session data.
- [ ] 5.3 Install the two-cell Devicon GitHub Copilot gradient, verify the Kitty rendering, nested counts and live sessions.
- [ ] 5.4 Use 🌑 for idle, 🌓 for working and 🌕 for done. Verify the nested row and active sessions.

## Verification

- The installed Herdr Icons font retained 48 COLR layers per brand. Kitty 0.50 on macOS rendered multicolor Codex and Antigravity in two cells each and monochrome Copilot in one. The builder rejected the Mono source and refused to overwrite an existing output.

- Verified the AI Symbols v3.5 archive against the release SHA-256. Kitty 0.50.0 resolved both symbol maps and rendered distinct Codex, GitHub Copilot and Antigravity glyphs. The renderer used monochrome brand glyphs and color state emoji.

- The wrapper tests cover independent pane completion, original stdin and stdout, renderer exit status, and unavailable Herdr.
- In an isolated Herdr 0.9.5 desktop session, concurrent sample callbacks produced `3 running` in one Space and `4 running` in another. The first went to one and then cleared while the other still showed four. The installed powerline emitted identical bytes with and without the wrapper.
- A fresh agy 1.5.28 process loaded the saved command and cleared seeded activity on startup. The live Herdr config reload returned `applied` with zero diagnostics.
- Both metadata updates requested 900000 ms. Shortening those leases in an isolated test made both values expire in Herdr.
