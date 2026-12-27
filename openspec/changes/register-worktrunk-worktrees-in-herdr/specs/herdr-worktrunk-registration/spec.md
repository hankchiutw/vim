## Purpose

Make new Worktrunk checkouts visible under their repository in Herdr while keeping each plugin in control of its own workspaces.

## ADDED Requirements

### Requirement: Register a new checkout without moving focus

When a direct `wt switch` in a Herdr shell creates a worktree with hooks enabled, the shipped configuration SHALL request one linked Space in the background. It SHALL use the repository root, new checkout path and resolved branch label, preserve focus and leave directory switching to Worktrunk.

#### Scenario: Create a branch in a repository with spaces in its path

- **WHEN** `wt switch -c feat/login` creates a checkout from the main Space
- **THEN** Herdr shows one child Space named `feat/login` under that repository, rooted at the new checkout
- **AND** the invoking pane retains focus and normal Worktrunk shell integration can change its directory

#### Scenario: Check out an existing branch from another linked worktree

- **WHEN** `wt switch fix/menu --no-cd` creates the first checkout for the existing branch `fix/menu` from a linked Space
- **THEN** the new Space appears alongside the invoking Space under the same repository
- **AND** the invoking pane keeps its directory and focus

### Requirement: Leave other workflows in control

The hook SHALL issue no Herdr request outside Herdr, in a Herdr plugin context, or when a switch creates no checkout.

#### Scenario: A Herdr plugin creates a checkout

- **WHEN** the Worktrunk picker in workspace mode or the session migration plugin creates a checkout with `HERDR_PLUGIN_ROOT` set
- **THEN** only the invoking plugin registers the Space and controls focus

#### Scenario: Switch to an existing checkout

- **WHEN** a shell switches to an existing worktree whose Space is closed, or stays on its current checkout
- **THEN** the hook leaves the sidebar unchanged

#### Scenario: Run outside Herdr

- **WHEN** Worktrunk creates a checkout with `HERDR_ENV` unset or different from `1`
- **THEN** the hook skips Herdr entirely, even if the CLI is installed

### Requirement: Keep a successful checkout on registration failure

Registration failure SHALL leave the new worktree usable and the successful switch result intact. The failure SHALL be diagnosable from the Worktrunk hook log.

#### Scenario: Herdr rejects the open request

- **WHEN** the Herdr command reports an error after checkout creation
- **THEN** the checkout remains on disk and Worktrunk records the diagnostic
- **AND** the hook makes no retry and grants no repository trust
