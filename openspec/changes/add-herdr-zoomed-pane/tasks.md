# Tasks

## 1. Open a zoomed pane

- [x] 1.1 Bind `Alt+\` in `herdr_config/config.toml`. Check the configured command with a stub CLI for correct targeting and no zoom on split failure or missing ID.
- [x] 1.2 Document the shortcut in `README.md`. Check focus, zoom, layout restoration, plain right splits, and `Alt+z` passthrough in an isolated Herdr session.

## Verification

- 1.1 The shortcut test passed for a successful split, a failed split, a missing ID, and an empty ID.
- 1.2 In Herdr 0.9.5 with Fish, `Alt+\` opened a focused, zoomed shell in the same tab. `Alt+m` then `z` restored the right split. `Alt+m` then `v` opened a plain right split. The terminal received `Alt+z` as ESC followed by `z` with no layout change.
