## 1. Worktrunk configuration and tests

- [x] 1.1 Add the guarded `[post-start]` command in `worktrunk_config/config.toml`. Bind the root in `pre-start` before shell integration changes directories. Run `wt --config "$PWD/worktrunk_config/config.toml" hook post-start herdr --dry-run` and verify the root, checkout path, branch label and `--no-focus`.
- [x] 1.2 Update the exact config assertion in `tests/test_install.py` to check the existing preferences and hook without duplicating its shell code. Run `python3 -m unittest discover -s tests -p 'test_install.py'` and confirm default links, overrides and custom config protection still pass.
- [x] 1.3 Exercise the shipped config with real `wt`, a temporary Git repository with spaces in its path and a recording Herdr stub. Verify one correctly escaped request for each new checkout, including a direct `--no-cd` switch from another worktree. Verify no request for existing checkouts, plugin contexts or shells outside Herdr.
- [x] 1.4 Make the stub fail with a diagnostic. Verify the switch succeeds, the checkout remains usable, the hook log contains the error and there is no retry or trust override.

## 2. Integration and documentation

- [x] 2.1 In an isolated Herdr session with a supported Worktrunk version, compare direct creation with the workspace picker. Check parent, label, focus and one linked Space per checkout. Run the existing session migration tests and record the versions and results.
- [ ] 2.2 Update the Worktrunk section of `README.md` with the creation trigger, focus and directory behavior, plugin guard, tab-mode limit, diagnostics and rollback. Check the documented dry run and log lookup against the test checkout.

## Verification

- Worktrunk 0.48.0 and 0.60.0 passed the recording stub tests. The installer and session migration suites passed.
- In an isolated Herdr 0.9.5 session, the first Bash switch with Worktrunk 0.60.0 kept the original pane focused and opened one child named `feat/login`. From that child, `wt switch fix/menu --no-cd` opened a sibling without moving the shell. Switching to that checkout after closing its Space left it closed.
- The Worktrunk picker at `60c6306` opened and focused one `feat/picker` Space under the same parent. The background hook log was empty for the picker. Fish with Worktrunk 0.48.0 also kept the custom parent label and focus on first creation.
