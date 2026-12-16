# Spec Delta

## Purpose

Let users open a zoomed shell in the current Herdr tab and return to the split layout with the keyboard.

## ADDED Requirements

### Requirement: Open a zoomed pane

In terminal mode, `Alt+\` SHALL create one right split in the current tab, focus it, and zoom only that new pane.

#### Scenario: Open a shell and restore the layout

- **WHEN** the user presses `Alt+\` in a pane
- **THEN** the new shell fills the tab's pane area and receives keyboard input
- **AND** pressing `Alt+m` then `z` shows the new shell to the right of the original pane with all previous panes intact

#### Scenario: Split fails or returns no pane ID

- **WHEN** the split fails or the shortcut cannot identify the new pane
- **THEN** the shortcut does not zoom an existing pane

#### Scenario: Keep the plain split available

- **WHEN** the user presses `Alt+m` then `v`
- **THEN** Herdr opens a right split without zooming

#### Scenario: Release Alt+z

- **WHEN** the user presses `Alt+z` in terminal mode
- **THEN** Herdr passes the keystroke to the active terminal without changing the layout
