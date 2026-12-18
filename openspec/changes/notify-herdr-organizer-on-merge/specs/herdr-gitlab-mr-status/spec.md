## ADDED Requirements

### Requirement: Notify the organizer after publishing a linked merge
The worker SHALL attempt the organizer action once per live workspace and GitLab host, project and MR IID during its lifetime. It SHALL discard records for closed workspaces and continue status reporting on organizer failure.

#### Scenario: First successful merged report
- **WHEN** the worker successfully publishes a fresh merged token for a linked worktree, including on first observation
- **THEN** it invokes `plugin.action.invoke` for `herdr-workspace-organizer` action `merged-worktree-last` with the reported workspace ID in `context.workspace_id` regardless of focus

#### Scenario: No eligible publication
- **WHEN** the workspace is primary, the selected MR is open or absent, or publication fails
- **THEN** no organizer action is attempted

#### Scenario: Refresh after a failed action
- **WHEN** the same merge is published again after renewal, expiry or an unsuccessful request
- **THEN** metadata renews without another action attempt
