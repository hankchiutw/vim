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

To show running Antigravity CLI subagents in Spaces, prefix the existing renderer
in agy's `statusLine.command` with `python3 /absolute/path/to/herdr_config/agy_statusline.py`.
The expanded sidebar appends `+N` for running agy subagents across panes in each workspace.
The suffix clears when the last finishes or after 15 minutes without a refresh.

For Codex, Copilot and agy session states in Spaces, run these commands from this checkout
with Herdr 0.9.5 or later on macOS or Linux. The plugin refreshes existing rows at
server startup and on session events. The last command populates an already running server.

```sh
herdr plugin link "$PWD/herdr_config/session-status"
herdr server reload-config
python3 herdr_config/session-status/sessions.py
```

One row shows the Codex, GitHub Copilot and Antigravity icons in that order for
tools with live sessions. The [Kitty font setup](#kitty-and-dotfiles) supplies the icons.
States use ✋ for blocked, 🌓 for working, 🌕 for done, ❓ for unknown, and 🌑 for idle.
In `🌓2`, the mint digit counts working sessions. The orange `+N` counts running agy
subagents. Crowded rows prioritize blocked and working sessions.

Setup installs [Auto Title](https://github.com/kryptamine/herdr-auto-title) for automatic tab/pane names,
and [Herdr Worktrunk](https://github.com/devashish2203/herdr-worktrunk) for worktree actions.
Missing Go and jq installed through system package manager; existing binaries preserved.
Auto Title needs Herdr 0.8.2+ and Go 1.24+; Go 1.21+ can download newer toolchains automatically.
Older system Go packages need an [upgrade](https://go.dev/doc/install) if the plugin build fails.
Reruns reinstall plugins from upstream, preserving plugin settings. Run setup on each machine hosting Herdr panes.
Start Auto Title in an already-running server:

```sh
herdr plugin action invoke herdr.auto-title.restart
```

Plugin registration/settings, logs, sockets, session data stay local.

### GitLab MR status

This optional plugin adds one row between the branch and agent activity in expanded Spaces.
Use Herdr 0.9.5+, Python 3.9+, Git, and [glab](https://gitlab.com/gitlab-org/cli) on macOS or Linux.
Make sure the Herdr server can find these tools on its `PATH`.

Sign in to each GitLab host with `glab auth login --hostname <host>`.
The shipped config includes the row. For a custom config, insert `["$gitlab_mr"]`
after `["branch", "git_status"]` in the `rows` array under `[ui.sidebar.spaces]`.

Run these commands from this checkout to enable the plugin on a running server.

```sh
herdr plugin link "$PWD/herdr_config/gitlab-mr-status"
herdr server reload-config
herdr plugin action invoke gitlab-mr-status.start
```

Each server starts one worker automatically on subsequent launches. It checks
authenticated hosts at startup and queries GitLab every minute, once per project
per page. The plugin never fetches Git refs or writes to GitLab.

A row such as `!421 📝 Draft` shows the open MR for the same project and branch
on `origin`. The first applicable state wins in this order.

| State | Meaning |
| --- | --- |
| 📝 Draft | The author marked the MR as a draft. |
| ⚠️ Conflict | GitLab reports a merge conflict. |
| 🔴 CI Failed | The MR head pipeline failed. |
| 🟡 CI Running | The pipeline is queued or running. |
| 🟢 Ready | GitLab reports that the MR can merge. |
| ⚪ Open | Includes passed CI with pending approval. |

Without an open MR, 🟣 Merged requires the MR source commit to match local HEAD.
Ties favor the most recently updated MR, then the highest MR number.
Detached checkouts and branches without a matching `origin` tracking ref have no row.
Pruning that ref hides even a merged MR.

To stop polling, run `herdr plugin disable gitlab-mr-status` or
`herdr plugin unlink gitlab-mr-status`. The worker exits at its next check.
Rows expire three minutes after the last successful report, including during outages.
To pick up a new host, disable the plugin, wait for the worker to exit, then run
`herdr plugin enable gitlab-mr-status` and repeat the start action.

### Worktrunk

[Worktrunk](https://github.com/max-sixty/worktrunk): system package manager first; official release installer fallback into `~/.local/bin`.
Fallback installs xz for archive extraction and leaves shell profiles unchanged.
Existing `wt` preserved; reruns skip CLI updates. Herdr Worktrunk needs Worktrunk 0.60.0+.
[Shipped config](worktrunk_config/config.toml) links to `$XDG_CONFIG_HOME/worktrunk/config.toml`, default `~/.config/worktrunk/config.toml`.
`WORKTRUNK_CONFIG_PATH` overrides destination. Commit-generation prompts disabled; merges disable squash and fast-forward.
Existing custom config blocks setup; back up or move first, then rerun.
Plugin actions appear in Herdr's command palette. Default workspace mode needs no shell integration.
For directory switching from your interactive shell, run `wt config shell install` and restart the shell.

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
