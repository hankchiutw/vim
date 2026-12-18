# Proposal

## Why
The MR worker already knows when a linked checkout has merged. A second watcher would duplicate that work.

## What Changes
Notify the optional organizer once per workspace and merged MR after publishing fresh metadata.

## Capabilities

### Modified Capabilities
- `herdr-gitlab-mr-status` gains a targeted post-publication action.

## Impact
Only the GitLab worker and its tests change. The organizer owns ordering and live validation.
