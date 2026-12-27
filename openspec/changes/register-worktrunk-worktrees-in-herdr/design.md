## Context

`install.sh` links `worktrunk_config/config.toml` as the user config. The Worktrunk picker and `herdr_config/session-to-worktree/migrate.py` both run `wt switch --no-cd` and then open the resulting checkout themselves. Migration creates an extra tab if it finds the Space already open.

## Goals / Non-Goals

**Goals**

Keep the integration in one user hook, independent of shell and repository. Preserve the existing merge settings, prompt preferences and installer safeguards for custom configs.

**Non-Goals**

No changes to plugin code, shell wrappers, keybindings, removal or merge actions. No scanning for existing checkouts, handling plain `git worktree add` or coordinating the picker's optional tab mode.

## Decisions

1. Add a named `herdr` command under `[post-start]`. [Worktrunk runs it once per new checkout](https://github.com/max-sixty/worktrunk/blob/v0.60.0/docs/content/hook.md) in the background. A `post-switch` hook would reopen existing checkouts. A shell wrapper would miss callers using the binary directly.
2. Run only when `HERDR_ENV=1` and `HERDR_PLUGIN_ROOT` is empty or unset. The plugin environment distinguishes the two existing plugin flows from a direct `--no-cd` switch. Checking whether a Space already exists would race the plugin's own open request.
3. Use the session's `HERDR_BIN_PATH` when set, falling back to `herdr` on PATH. Pass `worktree open --cwd {{ repo_path }} --path {{ worktree_path }} --label {{ branch }} --no-focus`. The repository root identifies the parent even from another linked checkout. Worktrunk shell-escapes each template value. Keep the executable path quoted and avoid extra quotes around template variables.
4. Let Worktrunk capture command errors in the background log. Avoid automatic retries, trust overrides and cleanup. Users can open the existing checkout through the picker after resolving the error.

## Risks / Trade-offs

- The sidebar can update after the command returns → wait for the hook to finish before checking the linked Space.
- A plugin launching an ordinary shell without its plugin environment looks like a direct switch → document the limit for `open_mode = "tab"`. The shipped workflow uses workspace mode.
- The local CLI is 0.48.0 and the README lists 0.60.0+ for the picker → record the tested versions and check the picker on a supported version before claiming compatibility.

## Migration Plan

Test with `wt --config` pointing at this checkout. Existing links pick up the hook when their target changes. Remove only the named hook to roll back. Already opened Spaces and Git worktrees remain intact.
