# Proposal

## Why

Herdr shows a branch and its local Git status, but users have to open GitLab to see which worktrees need attention or have already merged. A reused branch name can also point to a merge request (MR) for older work.

## What Changes

- Show one optional MR row between the branch and agent activity in each expanded Space. Keep workspace labels, existing tokens and the 30-column layout intact.
- Show the MR number and its draft, conflict, CI or merge readiness state. Show `Merged` only when the MR source commit matches the current checkout.
- Use the checkout's GitLab project and published branch to match MRs. Hide the row when there is no eligible match, including after pruning the matching remote-tracking ref.
- Refresh independently of agent activity every 60 seconds. Batch lookups by project and expire unrefreshed rows after three minutes.

## Capabilities

### New Capabilities

- `herdr-gitlab-mr-status` covers per-Space GitLab MR selection, display and refresh.

### Modified Capabilities

## Impact

The change adds an opt-in local plugin under `herdr_config/gitlab-mr-status/`, a workspace token in `herdr_config/config.toml`, Python tests and setup instructions in `README.md`. It uses the existing Herdr 0.9.5 metadata API, Git, Python 3 and an authenticated `glab` CLI for read-only GitLab GraphQL queries. The installer, existing session plugin and agy wrapper stay unchanged.
