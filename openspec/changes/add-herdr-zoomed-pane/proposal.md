# Proposal

## Why

Opening a full-size shell in the current Herdr tab takes a split shortcut followed by the zoom sequence. A single shortcut can keep the existing panes available while giving the new shell the full pane area.

## What Changes

- Bind `Alt+\` to open a right split, focus it, and zoom it in the current tab.
- Keep `Alt+m` then `v` for a plain right split and `Alt+m` then `z` to toggle zoom. Leave `Alt+z` unbound in Herdr.

## Capabilities

### New Capabilities

- `herdr-pane-shortcuts` covers opening and zooming a pane from the keyboard.

### Modified Capabilities

None.

## Impact

Update `herdr_config/config.toml` and the Herdr section of `README.md`. The installer already provides Herdr and jq.
