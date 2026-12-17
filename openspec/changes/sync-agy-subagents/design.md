## Decisions

Use the documented agy status line JSON and Herdr metadata commands. Each callback patches its pane's count, reads the panes in its workspace, and publishes their total with a sequence number. Herdr owns the state and isolates servers. Only counts are sent to Herdr.

Run the configured status line renderer with its original input and output. Herdr reporting is best effort and bounded in time.

For agy, Codex and Copilot, use a local Herdr plugin. Read Herdr's agent and workspace snapshot at startup and on detection, state, focus, move and close events. Focus can mark a completion as seen. Serialize refreshes and patch only changed workspace tokens. Combine the three tools into a single token to save separator space. Keep the wrapper's expiring `agy_subagents` count on the same line with its own lifetime.

Kitty 0.50 on macOS renders color layers for emoji. Build Herdr Color Icons from AI Symbols Regular with Antigravity (U+E011) mapped to U+2652 and Codex (U+E021) to U+2653. Add Devicon's GitHub Copilot gradient at U+2651 using 20 overlapping COLR layers. Each icon occupies two cells. Use mint for session digits and orange for the independent agy count. Set the expanded sidebar to 30 columns to fit three icons, a repeated state and a two-digit subagent count in a linked worktree.

## Risks

Herdr 0.9.5 checks the last 12 nonempty lines for a spinner. With six steps, three prompt lines and four status lines, the spinner is 14 lines from the bottom. Use a local agy detection manifest to recognize the step spinner and checklist above the prompt. Keep the ordinary spinner window, blocker priority and independent subagent count. The override shadows remote agy updates, so remove it once upstream handles this layout.

The three zodiac symbols change appearance throughout this Kitty configuration. Other clients without the mapping display the zodiac signs. Keep the original font intact and document the mapping.

agy may exit without a final callback. Give reports a fifteen-minute expiry, refreshed on callbacks, so an abandoned workspace eventually clears. A completely silent session can also expire until its next callback.
