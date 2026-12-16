# Tasks

## 1. Publish tool icons

- [x] 1.1 Extend `herdr_config/session-status/sessions.py` to report the corresponding `TOOLS` glyph per pane on the existing refresh path. In `tests/test_herdr_sessions.py`, verify missing and incorrect icons, unchanged values, unknown tools, and two agents in the same workspace.
- [x] 1.2 Test a tool switch and a pane closing during updates. Verify remaining reports still run, failures are visible, and unrelated metadata stays intact. Run `python3 -m unittest discover -s tests -p 'test_herdr_sessions.py'`.

## 2. Configure the expanded Agents panel

- [x] 2.1 Add per-tool layouts to `herdr_config/config.toml`. Check that Herdr 0.9.5 loads the config, hides only each default tool label, and keeps `status_indicators` and priority sorting under `[ui]`.
- [x] 2.2 Document the icon mapping, plugin refresh, missing-icon behavior, and rollback in `README.md`. Run the documented steps in an isolated session and confirm the original layout returns on rollback.

## 3. Verify the rendered sidebar

- [x] 3.1 Capture an isolated Herdr session at the shipped sidebar width. Check all three icons, state symbols, single-line default entries, custom names, unsupported tools, and unchanged pane borders and Spaces. Record the results here.
- [x] 3.2 Switch tools in the same pane before refreshing metadata. Verify the previous icon disappears immediately and the correct icon appears after refresh. Record the result and run `openspec validate show-herdr-agent-icons --strict`.

## Verification

- 1.1 and 1.2 passed the 27 session tests on Python 3.9.6 and 3.15.2. The new cases check missing, incorrect, matching, and unsupported icons in one workspace. A failed pane report still permits the next tool switch and raises the error afterward.
- 2.1 and 2.2 passed in an isolated Herdr 0.9.5 session. The README link, refresh, start, and reload steps worked. Reload returned no diagnostics. Restoring the plugin and config from ff09bd8 reproduced the original sidebar text with icon tokens still present.
- 3.1 passed in a tmux capture at 30 columns. The Agents panel showed `× ♑ · demo`, `◐ ♓ · demo`, and `○ ♒ · docs` on single lines. The custom label `reviewer` and unsupported tool `claude` kept their second lines. Priority order, Spaces, and both split borders matched the baseline. Kitty 0.50.0 separately rendered each glyph in color across two cells with the repository symbol map.
- 3.2 passed with the hook temporarily unlinked. Switching the same pane from Codex to Copilot left `◐ demo` until refresh, then showed `◐ ♑ · demo`. The pane retained its unrelated `topic` token. With hooks linked, a new agy agent and its switch to Copilot updated automatically. Strict OpenSpec validation passed.
