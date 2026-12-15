# Spec Delta

## Purpose

Let users scan session activity and GitLab merge request state together across expanded Herdr Spaces without losing a row per matching worktree.

## ADDED Requirements

### Requirement: Share one status line per Space

The shipped expanded sidebar SHALL place at most one status line below Git information. Each Space SHALL show only its own activity on the left and its eligible MR on the right. With both present, plain spacing SHALL separate the groups where space permits. Without an MR, the existing tool order, state symbols, counts and distinct colors for session digits and agy subagents SHALL remain.

#### Scenario: Activity and an MR coexist
- **WHEN** the parent and its linked worktree have different sessions and different MRs
- **THEN** each shows its own activity and MR on one line with no separate MR row
- **AND** their workspace names, branches and Git indicators stay unchanged

#### Scenario: Only one group remains
- **WHEN** the last session and subagent finish while an MR is present
- **THEN** the MR stays aligned on the right
- **WHEN** another Space has only running agy subagents
- **THEN** its line shows only the orange `+N` at the left

#### Scenario: No status to show
- **WHEN** a Space has no live sessions, running subagents or eligible MR
- **THEN** the line takes up no space

### Requirement: Identify an MR by number and semantic emoji

The shared line SHALL show the GitLab project number as `!<iid>` before one emoji when space permits. It SHALL omit state words. For the selected open MR the first applicable state SHALL win in this order — 📝 draft, 💥 conflict, ❌ failed head pipeline, ⏳ queued or running CI, ✅ explicitly mergeable, 👀 other open. Only an eligible merged MR matching checkout HEAD SHALL show 🔀.

#### Scenario: Several conditions apply
- **WHEN** draft MR 421 also has conflicts and failed CI
- **THEN** the full form is `!421 📝`, followed by `!421 💥` when opened for review and `!421 ❌` once conflicts clear if CI still fails

#### Scenario: Passing CI with pending approval
- **WHEN** MR 421 progresses from running CI to passed CI with approval pending and then becomes mergeable
- **THEN** its icon progresses from ⏳ to 👀 to ✅

#### Scenario: Reused branch
- **WHEN** the only published match is merged MR 418 with a source SHA equal to HEAD
- **THEN** the full form is `!418 🔀`
- **AND** advancing HEAD removes that match at the next refresh

### Requirement: Fit the available terminal cells

After resize or reset, the MR emoji SHALL align on the right, reserving a scrollbar cell. Primary and linked rows SHALL fit the sidebar width minus 7 and 12 cells respectively. Reduce padding and activity gaps, then close the number-to-emoji gap, then drop the entire number before reducing activity detail. Keep the emoji, prioritize blocked and working sessions, and preserve whole counts whenever they fit. Never split a glyph or number.

#### Scenario: Resize with no activity changes
- **WHEN** the user releases the divider at width 36, then 18, then resets to 30
- **THEN** both mixed and MR-only rows end at columns 32, 14 and 26 respectively without waiting for a metadata event
- **AND** the original expiry stays unchanged and hidden detail returns as space permits

#### Scenario: Full and compact forms fit exactly
- **WHEN** a linked Space has two working Codex sessions, one idle agy session and running CI for MR 1234
- **THEN** the line reads `♓🌓2♒🌑 !1234 ⏳` in 18 cells
- **WHEN** a second idle agy session appears
- **THEN** it reads `♓🌓2♒🌑2 !1234⏳` in 18 cells

#### Scenario: Hide the number before session detail
- **WHEN** two working Codex sessions, one idle Copilot session, one working agy session, twelve subagents and MR 421 with running CI share a linked Space
- **THEN** the line reads `♓🌓2♑🌑♒🌓+12⏳` without clipping
- **AND** the same activity fits `♓🌓2♑🌑♒🌓+12 !421⏳` in a primary Space

#### Scenario: Activity shrinks
- **WHEN** only one working Codex session remains with MR 421 in the linked Space
- **THEN** the full `!421 ⏳` returns at the same right edge, with seven spaces after `♓🌓`

### Requirement: Keep the inputs independent

The line SHALL reflect changes, clears and expiry of each input without waiting for an unrelated event. Layout changes SHALL leave the 60-second GitLab polling cadence and the original expiry deadlines intact. Custom layouts SHALL retain access to the original activity, agy and MR tokens.

#### Scenario: A GitLab outage overlaps session changes
- **WHEN** the last successful MR report ages out after 180 seconds while agent events continue
- **THEN** the MR disappears, live activity remains and the events cause no extra GitLab requests

#### Scenario: The workspace stays idle
- **WHEN** an MR changes or a lookup confirms no match without any pane event
- **THEN** the displayed MR updates or clears on that refresh
- **AND** a running subagent count expires independently after 900 seconds without a report even while MR reports continue

#### Scenario: Activity changes during a lookup
- **WHEN** a pane moves during an MR lookup and a subagent finishes
- **THEN** the updated lines reflect the latest workspace membership and totals, with no stale activity restored by the lookup
