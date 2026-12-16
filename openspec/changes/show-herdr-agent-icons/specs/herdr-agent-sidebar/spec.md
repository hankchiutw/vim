# Spec Delta

## Purpose

Help users identify the tool in each expanded Herdr Agents entry while keeping its state and location visible.

## ADDED Requirements

### Requirement: Show the current tool beside the state symbol

The expanded Agents sidebar SHALL show the same icons as Spaces for Codex, GitHub Copilot, and Antigravity. Each default entry for these tools SHALL fit on one row with the state symbol, tool icon, and usual machine, workspace, and tab context. The layout SHALL preserve priority sorting, pane borders, and Spaces.

#### Scenario: Default labels in Kitty
- **WHEN** the plugin refreshes panes running `codex`, `copilot`, and `agy` with the existing Kitty font mapping
- **THEN** the entries show ♓, ♑, and ♒ respectively as color icons beside their state symbols
- **AND** each entry omits the redundant tool name and leaves no blank second row

#### Scenario: Custom name
- **WHEN** a Codex agent has the name `reviewer`
- **THEN** the entry shows the Codex icon and keeps `reviewer` visible

#### Scenario: Unsupported tool
- **WHEN** the current agent has no configured icon
- **THEN** Herdr keeps its default text layout without a tool icon

### Requirement: Keep icons accurate across pane changes

Each entry SHALL show only an icon for its current tool. The first successful refresh after startup or detection SHALL supply any missing icon. A repeat refresh with unchanged icon metadata SHALL issue no icon writes.

#### Scenario: Pane changes tools
- **WHEN** a pane switches from Codex to Copilot before the plugin refreshes
- **THEN** the Codex icon disappears as soon as Herdr selects the Copilot layout
- **AND** the next successful refresh supplies the Copilot icon without changing other pane metadata

#### Scenario: Missing icon after restart
- **WHEN** Herdr restores a supported agent before its icon arrives
- **THEN** the entry still shows its state and location without an empty separator
- **AND** the icon appears on refresh without restarting the agent
