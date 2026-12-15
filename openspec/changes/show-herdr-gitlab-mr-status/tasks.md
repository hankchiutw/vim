# Tasks

## 1. Match GitLab MRs to worktrees

- [x] 1.1 Resolve eligible checkouts from Herdr snapshots in `herdr_config/gitlab-mr-status/`. In `tests/test_herdr_gitlab_mr.py`, cover SSH and HTTPS subgroup paths, mixed host authentication, missing checkouts, detached HEAD, pruned refs and exclusion of unknown hosts and local-only branches.
- [x] 1.2 Batch read-only GraphQL queries by host and project through `glab`. Mock the CLI to verify deduplicated branches, one request per page, pagination and isolation of timeouts, authentication failures and partial responses.
- [x] 1.3 Select and format one MR per Space. Test identical branch names across projects and forks, open MR priority and ties, closed MRs, matching and mismatching merge SHAs, and every label in the design including a green pipeline awaiting approval.

## 2. Refresh and display the MR row

- [x] 2.1 Add the plugin manifest, startup hook and start action. Test immediate startup, 60-second polling independent of agent activity, repeated starts, separate servers and worker exit on disable, unlink or socket replacement.
- [x] 2.2 Report only `gitlab_mr` with a 180-second lease. Verify with mocked Herdr calls that unchanged matches renew, stale responses are discarded after branch changes, confirmed misses clear, failed queries do not renew and unrelated tokens survive.
- [x] 2.3 Add the optional row in `herdr_config/config.toml`. Document prerequisites, authentication, activation, states, pruning limits and rollback in `README.md`. Run `python3 -m unittest discover -s tests -p 'test_herdr*.py'` and `python3 -m unittest discover -s tests -p 'test_agy_statusline.py'` to check the new and existing reporters.

## 3. Verify the complete integration

- [x] 3.1 Follow the README in an isolated named Herdr session with controlled GitLab responses. Check the 30-column parent and linked Space layouts, MR transitions, empty rows, agent counts, repeated starts, failure expiry and rollback. Record observations in this change.
- [x] 3.2 Compare a read-only project refresh against GitLab for available worktrees. Record aggregate request counts and match outcomes without private identifiers. Run `openspec validate show-herdr-gitlab-mr-status --strict` and record the test and validation results.

## Verification

- 1.1–1.3 passed all nine checkout, GraphQL and label tests. A real Git fixture with a tag named after the branch caught an ambiguous ref. Missing fields in a pipeline or source project fail that lookup without clearing the MR or blocking other projects.
- 2.1 to 2.3 passed 22 Herdr tests and two agy status line tests. The manifest starts the same command on startup and manual invocation. Parsing the sidebar TOML confirmed that removing the new row restores the previous config exactly. The worker uses a monotonic deadline to include query time in each minute.
- 3.2 passed on macOS with Herdr 0.9.5 and glab 1.128.0. The read-only check at 76df88c found 26 available GitLab checkouts and 11 eligible branches in one project. After one authentication check, one successful GraphQL page returned 11 MRs. Independent filtering of that response agreed with all ten matches (three open, seven merged) and one omitted branch. No live metadata was written. Strict OpenSpec validation passed.
- 3.1 passed in two isolated Herdr 0.9.5 sessions with controlled glab responses. Three start actions produced one poller. At 30 columns the linked Space moved from Draft to CI Running while the parent gained Merged. The agent icons, repeated count, +12 and topic survived three failed queries. Both rows expired after the 180-second lease, restoring the original layout. The second server started automatically, displayed Ready and Merged, then cleared both on a successful empty response. Disabling and unlinking the plugin or stopping the test server ended both workers without further requests.
