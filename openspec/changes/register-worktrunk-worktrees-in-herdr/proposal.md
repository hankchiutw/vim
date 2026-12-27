## Why

Creating a worktree with `wt switch` in a Herdr shell leaves it out of the sidebar. The Worktrunk picker and session migration already open linked Spaces, so running the same registration from their hooks could race them.

## What Changes

- Register newly created Worktrunk checkouts under the repository’s main Space in the background. Use the resolved branch as the label and keep focus in the invoking pane.
- Skip registration outside Herdr and when a Herdr plugin owns the operation. Leave existing checkouts and shell directory switching alone.
- Document how to verify registration and diagnose failures without recreating the worktree.

## Capabilities

### New Capabilities

- `herdr-worktrunk-registration` covers automatic sidebar registration after worktree creation and coexistence with Herdr plugins.

### Modified Capabilities

None.

## Impact

The hook applies to all repositories using the linked `worktrunk_config/config.toml`. Update the configuration checks in `tests/test_install.py`, add focused hook coverage and document the behavior in `README.md`. Keep the installer, plugin code, shortcuts and dependencies unchanged.
