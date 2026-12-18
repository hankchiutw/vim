# Design

## Context
The existing worker checks the checkout again after GitLab responds.

## Goals / Non-Goals
Use that selection and the latest linked flag. Leave live token, root and sibling checks to the organizer.

## Decisions
Keep attempted MR identities in memory by workspace, pruning on each snapshot. Record the attempt after successful publication and before bounded socket I/O because a lost reply may follow a successful move.

## Risks / Trade-offs
An unavailable organizer misses the action. A restarted worker treats existing merges as first observations.
