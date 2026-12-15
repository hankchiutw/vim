# Spec Delta

## Purpose

Help users see which GitLab merge requests need attention and which checked-out commits have already merged, directly in Herdr Spaces.

## ADDED Requirements

### Requirement: Match the Space's checkout to a merge request

Each Space SHALL match its own checkout by GitLab host, project and exact source branch, with a same-name remote-tracking ref on `origin`. Prefer an open MR. Otherwise accept only a merged MR whose source head SHA equals local HEAD. Within either group select the most recently updated MR, breaking ties by highest project MR number.

#### Scenario: Same branch in multiple projects
- **WHEN** two projects have a branch named `fix/auth` and a fork also submits an MR from `fix/auth`
- **THEN** each Space shows only the MR originating in its own project

#### Scenario: Several MRs for a reused branch
- **WHEN** an older merge matches HEAD and two open MRs target different branches
- **THEN** only the more recently updated open MR appears

#### Scenario: The checked-out commit was merged
- **WHEN** the merged MR source head matches local HEAD and there is no open MR
- **THEN** the Space shows its MR number and `Merged`
- **AND** advancing local HEAD hides that merge at the next refresh

#### Scenario: No eligible match
- **WHEN** the checkout is missing, detached or lacks the matching remote-tracking ref, or the only results are closed or merged at another or unknown SHA
- **THEN** the Space has no MR row

### Requirement: Display one compact MR row

The expanded Spaces sidebar SHALL show the MR number, an icon and a short state label on one line between Git and agent activity. It SHALL omit empty MR rows and preserve workspace names, Git information, session counts and other metadata.

#### Scenario: A linked worktree has an MR
- **WHEN** a linked worktree with active agents and a subagent count has draft MR 421
- **THEN** `!421 📝 Draft` fits on its own line at 30 columns and the existing activity line remains intact
- **AND** its parent gains no extra line unless it has its own match

### Requirement: Distinguish MR readiness from pipeline success

An open MR SHALL show the first applicable state in this order of precedence — Draft, Conflict, CI Failed, CI Running, Ready, Open. CI reflects the MR head pipeline. Only explicit GitLab mergeability qualifies for Ready.

#### Scenario: A higher priority state applies
- **WHEN** a draft has conflicts and a failed pipeline
- **THEN** the row shows `Draft`, then `Conflict` when marked for review, then `CI Failed` after conflict resolution if the failure persists

#### Scenario: CI progress and approval
- **WHEN** the MR pipeline waits for a resource, runs, then passes while approval is pending
- **THEN** the label moves from `CI Running` to `Open` and changes to `Ready` only when GitLab confirms mergeability

### Requirement: Refresh independently and expire stale results

While enabled, the integration SHALL refresh on startup and every 60 seconds independently of agent events, grouping read-only MR lookups by GitLab project. It SHALL send MR queries only to configured GitLab hosts for eligible branches, isolate failures by project and expire rows within 180 seconds of the last successful report.

#### Scenario: An unconfigured remote or local-only branch
- **WHEN** a checkout points to an unknown host or its branch has no matching remote-tracking ref
- **THEN** the integration sends no MR query for that checkout

#### Scenario: Multiple worktrees share a project
- **WHEN** several Spaces belong to one project and their results fit in one response
- **THEN** one MR lookup covers them per refresh, even during bursts of agent activity
- **AND** an unchanged match stays visible across successful refreshes

#### Scenario: A project becomes unavailable
- **WHEN** one project times out, loses authentication or returns incomplete results
- **THEN** its previous rows for unchanged checkouts expire without renewal while other projects continue updating
- **AND** a successful refresh with no match clears the row immediately

#### Scenario: A branch changes while a request is in flight
- **WHEN** a Space switches branches before its previous lookup returns
- **THEN** the old result cannot populate the new branch's row and the stale row is cleared on detection

#### Scenario: Polling is inactive
- **WHEN** the plugin is disabled or its server stops
- **THEN** polling ends for that server and any remaining MR rows expire without affecting other metadata
