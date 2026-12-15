## Purpose

Show how many agy subagents are still running in each expanded Herdr Space.

## ADDED Requirements

### Requirement: Display workspace subagent activity

The Space SHALL append the sum of running agy subagents from its reporting panes to its session row as `+N` and hide that suffix when the sum is zero.

#### Scenario: Two panes finish independently
- **WHEN** one pane has two running subagents and another in the same workspace has one
- **THEN** the suffix shows `+3`, changes to `+1` when the first pane finishes, and disappears when the second finishes

#### Scenario: A report stops refreshing
- **WHEN** a workspace stops receiving status line callbacks
- **THEN** its last activity report expires within fifteen minutes

### Requirement: Preserve the configured status line

The wrapper SHALL pass the original input to the configured renderer and preserve its output and exit status, including when Herdr is unavailable.

#### Scenario: Running outside Herdr
- **WHEN** an agy session runs outside a managed pane
- **THEN** the original renderer receives the status line input directly
