## Context

`install.sh` links `worktrunk_config/config.toml` as the user config. The Worktrunk picker and `herdr_config/session-to-worktree/migrate.py` both run `wt switch --no-cd` and then open the resulting checkout themselves. Migration creates an extra tab if it finds the Space already open.

## Goals / Non-Goals

**Goals**

Keep the integration in Worktrunk's user config, independent of shell and repository. Preserve the existing merge settings, prompt preferences and installer safeguards for custom configs.

**Non-Goals**

No changes to plugin code, shell wrappers, keybindings, removal or merge actions. No scanning for existing checkouts, handling plain `git worktree add` or coordinating the picker's optional tab mode.

## Decisions

1. Use [Worktrunk creation hooks](https://github.com/max-sixty/worktrunk/blob/v0.60.0/docs/content/hook.md) only when `HERDR_ENV=1` and `HERDR_PLUGIN_ROOT` is empty or unset. A `post-switch` hook would reopen existing checkouts. Checking for an open Space would race the plugin's own request.
2. When the shell supplies `WORKTRUNK_DIRECTIVE_CD_FILE`, run `herdr-root` in `pre-start` to associate the primary Space with the repository root before the shell changes directory. Without that step, Herdr 0.9.5 can return `already_open` for the invoking pane and relabel the primary Space. Omit the root label to preserve custom names. A failed root request prints its error and lets the switch continue.
3. Use the session's `HERDR_BIN_PATH` when set, falling back to `herdr` on PATH. Pass `worktree open --cwd {{ repo_path }} --path {{ worktree_path }} --label {{ branch }} --no-focus`. The repository root identifies the parent even from another linked checkout. Worktrunk shell-escapes each template value. Keep the executable path quoted and avoid extra quotes around template variables.
4. Run the linked checkout request once in `post-start` so Worktrunk captures errors in the background log. Avoid automatic retries, trust overrides and cleanup. Users can open the existing checkout through the picker after resolving the error.

## Risks / Trade-offs

- The sidebar can update after the command returns → wait for the hook to finish before checking the linked Space.
- A plugin launching an ordinary shell without its plugin environment looks like a direct switch → document the limit for `open_mode = "tab"`. The shipped workflow uses workspace mode.
- Shell integration waits for one root lookup, even with `--no-cd` → limit this step to shells that supply the directory directive file. Other callers only need the background request.

## Migration Plan

Test with `wt --config` pointing at this checkout. Existing links pick up the hooks when their target changes. Remove `herdr-root` and `herdr` to roll back. Already opened Spaces and Git worktrees remain intact.
