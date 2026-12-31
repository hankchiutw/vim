# Neovim as an IDE

Neovim Lua setup. lazy.nvim manages plugins.

Treesitter uses the `main` branches and requires Neovim 0.12+, a C compiler,
`curl`, `tar`, and `tree-sitter-cli` 0.26.1+ on `PATH`. Run `:TSUpdate` after
plugin updates. Highlighting uses Neovim's native Treesitter API; textobject
movement mappings remain configured. Upstream removed incremental selection
(`<Space>`, `<A-k>`, `<A-j>`) and definition previews (`<C-n>`, `<C-m>`).
The configured parser list installs automatically; install additional languages
with `:TSInstall <language>`.
Requires Neovim 0.11+, Git, C compiler, Make, Node.js/npm, ripgrep for Telescope.

![screenshot](screenshot.png)

## Install

Linux: apt, dnf, pacman. macOS: [Homebrew](https://brew.sh) required.
Linux uses sudo unless root. No third-party PPAs or package-manager installers.
Old Neovim stops setup; follow [upgrade instructions](https://github.com/neovim/neovim/blob/master/INSTALL.md).

Setup installs [uv](https://docs.astral.sh/uv/getting-started/installation/) automatically: system package manager first; official curl fallback into `~/.local/bin`.
Existing uv preserved. Curl fallback leaves shell profiles unchanged. Setup adds install directory to PATH.

```sh
./install.sh
```

### Node.js and fnm

[fnm](https://github.com/Schniz/fnm#readme): system package manager first; official curl fallback into `~/.local/bin`.
Existing fnm preserved. Fallback needs unzip; shell profiles untouched.
Fish and repo Bash config automatically switch Node versions using `.nvmrc` or `.node-version` in the current directory or its parents.
Node downloads stay manual.

Detected nvm-sh (`NVM_DIR`, default `~/.nvm`): setup reinstalls installed Node versions and exact global package versions through fnm.
Bundled npm stays with runtime. Shared `~/.local` packages stay in place.
Existing fnm default preserved; otherwise resolved nvm default adopted, falling back to highest migrated version.
Identical globals skipped on reruns. Different target versions, linked/local packages, unreadable inventories, failed installs stop setup with errors.
Original nvm files/packages retained for rollback. Extra nvm aliases stay there; recreate manually with `fnm alias <version> <name>`.
Remove old nvm/Bass startup hooks from your own profiles after verifying migration.
Bass no longer installed or needed; existing Bass files preserved.

Fresh setup: Node.js/npm stay manual. Missing runtime stops before editor tools/config links.
Initialize fnm for your shell, install Node, rerun:

```fish
# Fish
fish_add_path "$HOME/.local/bin"
fnm env --shell fish --use-on-cd --version-file-strategy recursive | source
fnm install --lts
./install.sh
```

```sh
# Bash/Zsh: choose matching shell
export PATH="$HOME/.local/bin:$PATH"
eval "$(fnm env --shell bash --use-on-cd --version-file-strategy recursive)"
```

Migration uses `uv run --no-project python`; missing Python downloaded by uv without adding global Python commands.

### Tools

Setup installs Docker, LazyGit, and Yazi when their commands are missing.
Docker: `docker.io` on apt, Moby Engine + Docker CLI on dnf, `docker` on pacman,
Docker Desktop cask on macOS. Existing Docker installations preserved; no Docker repository added.
Launch Docker Desktop on macOS. On Linux, start Docker through your service manager if needed;
use `sudo docker` unless access already configured. Setup does not change group membership.

LazyGit and Yazi: native packages first. LazyGit fallback builds upstream source with Go into `~/.local/bin`.
Yazi fallback installs upstream release binaries (`yazi`, `ya`) there; needs unzip and supports x86_64/arm64 on Linux/macOS.
Existing commands preserved; reruns skip upgrades. Yazi preview helpers such as ffmpeg/poppler remain optional.

Existing npm installs TypeScript 7 (`tsc --lsp`), Biome, prettierd into `~/.local`.
Setup links Lua config and syncs plugins.
uv installs Black, isort, Ruff in isolated environments; executables use `~/.local/bin`.
Reruns keep versions. Update with `uv tool upgrade black`, `uv tool upgrade isort`, `uv tool upgrade ruff`.
uv downloads missing Python runtimes. Setup requests no Python packages explicitly and uninstalls none.
Package manager still installs Python when another package requires it.

Add `~/.local/bin` to PATH:

```sh
# Bash/Zsh
export PATH="$HOME/.local/bin:$PATH"
# Fish
fish_add_path "$HOME/.local/bin"
```

## Herdr

[Herdr](https://herdr.dev/docs/install/): system package manager first; official curl fallback installs into `~/.local/bin`.
Unavailable packages or failed installs trigger fallback. Existing PATH binaries preserved; reruns skip updates.
Run `herdr` inside Kitty or another terminal. Setup starts no sessions.
Direct installs: `herdr update`. Package installs: update through package manager.
Setup installs the bundled agent skill at `~/.agents/skills/herdr/SKILL.md` if absent.
Existing skill files are preserved on reruns.

[Shipped config](herdr_config/config.toml) links to `$XDG_CONFIG_HOME/herdr/config.toml`, default `~/.config/herdr/config.toml`.
`HERDR_CONFIG_PATH` overrides destination. Prefix: `alt+m`. Kitty graphics enabled.
Existing custom config blocks setup; back up or move first, then rerun.
Reload with `herdr server reload-config`. UI edits may change repo-backed config through symlink.

Setup also links [agy detection](herdr_config/agent-detection/agy.toml) to
`$XDG_CONFIG_HOME/herdr/agent-detection/agy.toml` (default `~/.config/herdr/agent-detection/agy.toml`).
Run `herdr server reload-agent-manifests` on an existing server. This override
recognizes the spinner above an expanded step list when a multiline status line
pushes it beyond Herdr's last 12 nonempty lines. It replaces remote agy rules.
Once upstream supports this layout, unlink the override and reload the manifests
to use the remote rules again.

Press `Alt+/` or `Alt+m` then `c` to open a focused tab immediately to the right.
The shortcut runs [new_tab.py](herdr_config/new_tab.py) beside the linked config with Python 3.

Press `Alt+\` to open a zoomed shell in the current tab.
Press `Alt+m`, then `z`, to see the new pane to the right of the original.
For a right split without zoom, press `Alt+m`, then `v`.

Press `Alt+n` for the next visible agent and `Alt+p` for the previous one.
To include idle agents, press `Alt+m` then `Shift+a`. Press `Alt+m` then `a`
to return to [active agents](#agents-sidebar).
For tabs, use `Alt+l` and `Alt+h`, or press `Alt+m` then `n` or `p`.

Setup links `session-status` and `session-to-worktree` from this checkout.
They require Herdr 0.9.5+ and Python 3.9+. Reruns preserve disabled links
and stop if either plugin points elsewhere. GitLab polling stays opt-in.
For `prefix+o`, install [Workspace Organizer](https://github.com/hankchiutw/herdr-workspace-organizer)
separately with Node.js 20+ and pnpm.

Setup installs [Auto Title](https://github.com/kryptamine/herdr-auto-title) for automatic tab/pane names,
and [Herdr Worktrunk](https://github.com/devashish2203/herdr-worktrunk) for worktree actions.
Missing Go and jq installed through system package manager; existing binaries preserved.
Auto Title needs Herdr 0.8.2+ and Go 1.24+; Go 1.21+ can download newer toolchains automatically.
Older system Go packages need an [upgrade](https://go.dev/doc/install) if the plugin build fails.
Reruns reinstall Auto Title and Worktrunk from upstream, preserving plugin settings. Run setup on each machine hosting Herdr panes.
Start Auto Title in an already-running server:

```sh
herdr plugin action invoke herdr.auto-title.restart
```

Plugin registration/settings, logs, sockets, session data stay local.

### Agents sidebar

At server startup, `session-status` sets Herdr's Agents view to `active`.
It hides only `idle`, keeping `blocked`, `done` (unseen completions), `working`,
and `unknown` in priority order. The view also applies to collapsed and mobile
agent lists and agent navigation. It leaves Spaces, notifications, and
`herdr agent list` unchanged.

| View | Shortcut | Command |
| --- | --- | --- |
| Active | `Alt+m` then `a` | `herdr plugin action invoke session-status.active-agents` |
| All | `Alt+m` then `Shift+a` | `herdr plugin action invoke session-status.all-agents` |

Herdr shares one view across clients on the server. Selecting Active replaces
the current view. Selecting All clears only the view owned by `session-status`.
Restarting the server restores Active.

The expanded Agents sidebar uses the same [Kitty icons](#kitty-and-dotfiles)
as Spaces for Codex (♓), GitHub Copilot (♑), and Antigravity (♒).
The first row shows the state, tool, machine (when applicable), and workspace.
It also shows custom agent names that differ from the tool ID and `待回覆`
for blocked agents unless they already have a blocked label.
The second row gives the pane title the full width. Auto Title supplies these
titles, or you can rename a pane with `Alt+m` then `Shift+p`. Herdr hides the
second row when the title is empty. Other tools keep their default text layout.

Drag the horizontal divider above Agents to adjust how many entries fit.
Herdr saves the split per client. On a 46-row terminal, placing the divider
on row 32 leaves room for six two-line entries.

Follow the [session-status setup](#shared-space-status) below. On upgrade,
run `python3 herdr_config/session-status/sessions.py` from this checkout
before `herdr server reload-config`. Until the plugin reports an icon,
the row still shows the state and location. If the icon stays blank, check
the plugin link and rerun the Python command. Zodiac symbols mean the Kitty
font mapping is missing.

To roll back, switch to All before restoring the previous config and plugin, then run
`herdr server reload-config`. The default layout ignores leftover icon tokens.

### Shared Space status

Expanded Spaces show activity on the left and a GitLab MR on the right below
the branch. The row disappears when both are absent. The shipped layout requires
`session-status` even for MR-only or agy-only Spaces. Use Herdr 0.9.5+ and
Python 3.9+ on macOS or Linux.

On a running server, run these commands from this checkout. Skip the link if
the plugin is already linked here. The Python command refreshes the session
and pane icon tokens along with the blocked labels. The actions start one
subscriber per server and select the active Agents view. All three run
automatically on subsequent server starts.
The subscriber reads a fresh snapshot
on metadata changes and at least every 15 seconds, since a compact session
token can hide a state change.

```sh
herdr plugin link "$PWD/herdr_config/session-status"
python3 herdr_config/session-status/sessions.py
herdr plugin action invoke session-status.start
herdr plugin action invoke session-status.active-agents
```

For running Antigravity CLI subagents, prefix the existing renderer in agy's
`statusLine.command` with `python3 /absolute/path/to/herdr_config/agy_statusline.py`.
The workspace total `+N` clears when the last subagent finishes or after 15 minutes
without a report. For MRs, enable [GitLab MR status](#gitlab-mr-status).

When upgrading, update the agy wrapper and restart the GitLab worker before
reloading the layout. The subscriber needs fresh reports with
`agy_subagents_expires_at_ms` or `gitlab_mr_expires_at_ms`. It ignores expired
values and values without a valid deadline. Check `herdr workspace list` for
the source and display tokens, then run `herdr server reload-config`.
If the subscriber stops, a mixed row expires at its earliest deadline.
Run the start action again to rebuild it.

The [Kitty font setup](#kitty-and-dotfiles) maps ♓, ♑ and ♒ to Codex, GitHub
Copilot and agy. Sessions show ✋ blocked, 🌓 working, 🌕 done, ❓ unknown or
🌑 idle. A number counts sessions in that state.

Drag the sidebar divider and release it to realign the MR. Double-click it
to reset the width. The subscriber checks the local Herdr client's saved
preferences every half second. All clients of one server share the same row.
Python 3.11+ also reads custom sidebar widths and bounds from `config.toml`.
Python 3.9–3.10 uses the shipped default of 30 and range of 18–36.

These examples assume `sidebar_width = 30`, leaving 23 cells for a primary
Space and 18 for a linked worktree. Both reserve a scrollbar cell even when
the scrollbar is hidden.

| Space | Display |
| --- | --- |
| Linked | `♓🌓2♒🌑 !1234 ⏳` |
| Linked, two idle agy sessions | `♓🌓2♒🌑2 !1234⏳` |
| Primary | `♓🌓2♑🌑♒🌓+12 !421⏳` |
| Linked, same activity | `♓🌓2♑🌑♒🌓+12⏳` |

Spaces tighten activity gaps first, then close the gap before the emoji
and finally the gap before the MR number. The whole number disappears
before session detail. Blocked and working sessions take priority.
When activity shrinks, the number and spacing return.

Herdr applies one text color per token. The row uses a single token
when an MR is present to avoid separators. Numbered rows use subdued text.
Kitty keeps emoji colors.
Without a number, session digits are mint. Without an MR, `+N` has
its own orange token.

### GitLab MR status

This optional worker supplies the MR for the [shared row](#shared-space-status).
Make sure the server can find Git and [glab](https://gitlab.com/gitlab-org/cli)
on its `PATH`. Sign in to each host with `glab auth login --hostname <host>`.
Run these commands from this checkout on a running server.

```sh
herdr plugin link "$PWD/herdr_config/gitlab-mr-status"
herdr plugin action invoke gitlab-mr-status.start
```

Each server starts one worker automatically on subsequent launches. It checks
authenticated hosts at startup and queries GitLab every minute, once per project
per page. The plugin never fetches Git refs or writes to GitLab.

An entry such as `!421 📝` shows the open MR for the same project and branch
on `origin`. The first applicable state wins.

| Icon | Meaning |
| --- | --- |
| 📝 | Draft |
| 💥 | Merge conflict |
| ❌ | Failed head pipeline |
| ⏳ | Queued or running pipeline |
| ✅ | GitLab reports that the MR can merge |
| 👀 | Other open MR, including passed CI with pending approval |
| 🔀 | No open MR and the merged MR's source commit matches local HEAD |

Ties favor the most recently updated MR, then the highest MR number.
Detached checkouts and branches without a matching `origin` tracking ref have no MR.
Pruning that ref hides even a merged MR.

To stop polling, run `herdr plugin disable gitlab-mr-status` or
`herdr plugin unlink gitlab-mr-status`. The worker exits at its next check.
MRs expire three minutes after the last successful report, including during outages.
To restart after an upgrade or host change, disable the plugin, wait for the worker
to exit, run `herdr plugin enable gitlab-mr-status` and repeat the start action.

### Restore separate status rows

Custom layouts can still use all three original tokens. To roll back, replace
the `$space_status` and `$space_subagents` row under `[ui.sidebar.spaces]`
with the following two entries after the Git row.

```toml
  ["$gitlab_mr"],
  [{ token = "$agent_sessions", fg = "#94e2d5", dim = false }, { token = "$agy_subagents", fg = "#fab387", dim = false }],
```

Run `herdr server reload-config`. If reverting the plugins too, disable them,
wait for their workers to exit and restore the scripts and manifests together.
Re-enable the plugins you use and refresh the session token.

### Worktrunk

[Worktrunk](https://github.com/max-sixty/worktrunk): system package manager first; official release installer fallback into `~/.local/bin`.
Fallback installs xz for archive extraction and leaves shell profiles unchanged.
Existing `wt` preserved; reruns skip CLI updates. Herdr Worktrunk needs Worktrunk 0.60.0+.
[Shipped config](worktrunk_config/config.toml) links to `$XDG_CONFIG_HOME/worktrunk/config.toml`, default `~/.config/worktrunk/config.toml`.
`WORKTRUNK_CONFIG_PATH` overrides destination. Commit-generation prompts disabled; merges disable squash and fast-forward.
Existing custom config blocks setup; back up or move first, then rerun.
Plugin actions appear in Herdr's command palette. Default workspace mode needs no shell integration.
For directory switching from your interactive shell, run `wt config shell install` and restart the shell.

#### New worktrees in Herdr

When `wt switch` creates a checkout in a Herdr shell, the sidebar shows a child Space named after the branch.
The current pane keeps focus. Switching to an existing checkout never reopens a closed Space.

With shell integration, the `herdr-root` pre-start hook associates the main Space with the repository before the shell changes directory.
Herdr can update an automatic Space label to match the new directory. Use `wt switch -c feat/login --no-cd` to stay in the original directory.
The `herdr` post-start hook opens the child Space in the background, even with `--no-cd`.

Both hooks contact Herdr only when `HERDR_ENV=1` and `HERDR_PLUGIN_ROOT` is empty or unset.
The picker and session migration manage their own Spaces. The picker's optional `open_mode = "tab"` runs in a regular shell and can open both a tab and a Space.

If registration fails, the checkout remains usable. In the checkout, run `wt hook post-start herdr --dry-run` to preview the request.
Run `wt config state logs get` to find `user/post-start/herdr.log`. After fixing the error, open the checkout through the picker.
To disable automatic registration, remove the `herdr-root` and `herdr` hooks from the linked Worktrunk config. Existing Spaces stay open.

### Session to worktree

This plugin moves an active `codex`, `copilot`, or `agy` session into a new clean Worktrunk worktree Space.
It requires Herdr 0.9.5+, the Worktrunk CLI `wt`, Python 3.9+, and the built-in Herdr integrations for `codex`, `copilot`, and `antigravity-cli`.

Skip the first command if setup already linked the plugin. Install the integration for each agent you use.

```sh
herdr plugin link "$PWD/herdr_config/session-to-worktree"
herdr integration install codex
herdr integration install copilot
herdr integration install antigravity-cli
herdr server reload-config
```

In Herdr, start Codex with `codex --no-daemon` so the session hook uses the current pane's ID.
The shared Codex server can inherit another pane's `HERDR_PANE_ID`.
If the integration is current but the ID is missing, check `/hooks` in Codex and review the `SessionStart` command for `herdr-agent-state.sh`.
Use `/exit`, run `codex --no-daemon resume`, and select the same conversation.
Send a message and wait for the turn to finish before moving it.

After you install `antigravity-cli`, restart existing `agy` sessions so Herdr receives `agent_session` IDs.

To move a session, focus an `idle` or `done` `codex`, `copilot`, or `agy` pane in a Git repository.
Press `prefix+shift+s`, or invoke `session-to-worktree.move` from the Herdr command palette.
The prompt suggests a branch name with a `feat/`, `fix/`, or `chore/` prefix derived from the Herdr pane or tab title.
Press Enter to accept the suggested name, type a custom branch name to override it, or press Ctrl+C to cancel.
Worktrunk creates a clean worktree from its default base branch and leaves uncommitted changes in the source checkout.
Herdr opens the new Space, or creates a new tab if that Space is already open.
The plugin stops the source agent and resumes the session in the new worktree.
Once the resumed agent is ready, the plugin closes the source pane.
If the source pane is the last pane in a primary workspace with linked worktrees, the empty parent shell stays open.
The plugin does not close the workspace group.

For `agy`, `agy --conversation <id>` adds the new worktree to `Active Workspaces` but keeps the original conversation's `Command Working Directory`.

To roll back, run `herdr plugin unlink session-to-worktree`, remove the `prefix+shift+s` entry from `herdr_config/config.toml`, and run `herdr server reload-config`.

## Shared OpenWiki MCP installation (optional)

To enable the launcher on Linux with Fish and Bash 4+, run these commands from this checkout.
The launcher forwards Bun commands to the next Bun executable on `PATH`. For `bun x --bun openwiki@<version> mcp`,
it uses `jq` to check the global Bun installation of OpenWiki and runs it directly on an exact
version match. Otherwise Bun gets the original arguments and a shared temporary directory
at `~/.cache/openwiki-mcp`, even when Copilot sets a private `TMPDIR`.

```fish
install -Dm755 openwiki-mcp/bun ~/.local/share/openwiki-mcp/bin/bun
fish_add_path --universal --prepend ~/.local/share/openwiki-mcp/bin
```

Start new agent sessions from Fish. To undo, remove the launcher with
`rm ~/.local/share/openwiki-mcp/bin/bun` and remove its directory from `fish_user_paths`.

## Kitty and dotfiles

Setup installs Fish, fzf, eza, gawk, Tig, Delta, zoxide; Linux also gets xclip.
Fish initializes zoxide: use `z` to jump to visited directories and `zi` to choose interactively.
Debian/Ubuntu packages may lag upstream; see [zoxide installation](https://github.com/ajeetdsouza/zoxide#getting-started) for alternatives.
tmux uses login shell. Clipboard: pbcopy on macOS, xclip on Linux. xclip requires X display.

Kitty: Linux package manager, macOS Homebrew cask.
`kitty.conf` links to `$XDG_CONFIG_HOME/kitty/kitty.conf`, default `~/.config/kitty/kitty.conf`.
Existing custom config stays protected; back up or move first, then rerun.
Open Kitty after setup. Install JetBrainsMono Nerd Font manually or choose installed font in Kitty settings.
No fonts or legacy Alacritty config installed automatically.

For color icons, extract `AISymbols-Regular.ttf` from
[AI Symbols v3.5](https://github.com/hjmeneses/IAPatchedNerdFonts/releases/download/v3.5/AISymbols-v3.5.zip).
Save Devicon's [GitHub Copilot SVG](https://raw.githubusercontent.com/devicons/devicon/32fe1d3b3f36ad11f90ab94f7db59738139c2bf6/icons/githubcopilot/githubcopilot-original.svg)
as `githubcopilot-original.svg` next to it. Run this from the checkout with the extracted font's path.

```sh
uv run --no-project --with fonttools --with skia-pathops python herdr_config/build_icons.py /path/to/AISymbols-Regular.ttf
```

The script writes `HerdrColorIcons-Regular.ttf` beside the source file. Install it in your
user fonts directory (`~/Library/Fonts` on macOS), then reload Kitty. The mapping replaces
Capricorn (U+2651) with GitHub Copilot, Aquarius (U+2652) with Antigravity and Pisces
(U+2653) with Codex throughout Kitty. Clients without the mapping show zodiac signs.

Setup links `.gitconfig`, `.tigrc`, `.tmux.conf`, Fish config.
Review first: `.gitconfig` contains personal identity and aliases.
Custom files/directories block setup. Back up or move first, then rerun. Correct links stay unchanged.
Absolute links support any working directory; keep source checkout available.

## Neovim config only

Install dependencies first:

```sh
./install_nvim.sh
```

`XDG_CONFIG_HOME` respected; default `~/.config`.
First startup: lazy.nvim downloads plugins; Mason installs configured language servers, including Pyright.
Check `:checkhealth`, `:Mason`. Install optional StyLua through Mason. Black, isort, Ruff use uv.
Mason appends executable directory to PATH; shell/project tools take priority. Existing Mason installs preserved.
AI plugins require separate authentication.

## Migration

Python projects: uv replaces pyenv initialization and automatic environment creation.
Run `uv python install <version>`, `uv python pin <version>` for chosen Python version.
Add dependencies: `uv add <package>`. Create/update `.venv`: `uv sync`.
Run project commands: `uv run <command>`.
Commit `pyproject.toml`, `uv.lock`, `.python-version`; ignore `.venv/`. See [uv project guide](https://docs.astral.sh/uv/guides/projects/).
Fish activates existing `.venv` in directories containing `pyproject.toml`; deactivates elsewhere.
Prompt hooks never create/sync environments. Existing pyenv installs and project environments preserved.

Deprecated: `ble.sh`, `init.vim`, vim-plug. Legacy `init.vim` stays for reference; setup uses `init.lua`, `lua/`.
Remove ble.sh source/attach lines from existing shell startup files manually. Repo `bashrc` already omits them.
Setup removes Neovim `init.vim` symlink only when pointing to this checkout's legacy file.
Custom `init.vim` stays protected and blocks setup; Neovim cannot use both entry points.
Existing `~/.vimrc`, Vim plugin data preserved. No TSLint, ESLint bundles, vim-plug, vimpager, showlinenum setup.

colordiff/Ctags deprecated. No packages installed; no `.colordiffrc`, `default.ctags` links created.
Repo configs stay for reference. Existing packages/home configs stay unchanged and do not block setup.
`git dic` retired; use `git di` with Delta.

## Verify installer

```sh
uv run --no-project python -B -m unittest discover -s tests -v
```

Tests use temporary homes and mocked package managers. No real packages/plugins installed.
