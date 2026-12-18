## ADDED Requirements

### Requirement: Open a neighboring tab
The existing prefix+c and Alt+/ shortcuts SHALL create exactly one focused tab immediately after the invoking tab in its workspace, preserving the relative order of existing tabs and the configured working directory policy.

#### Scenario: Middle tab
- **WHEN** the user presses Alt+/ from B in A B C
- **THEN** the order becomes A B New C with New focused

#### Scenario: Last tab
- **WHEN** the user presses prefix+c from the last tab
- **THEN** the new tab is focused at the end
