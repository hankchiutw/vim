# Design

## Context

Herdr 0.9.5 exposes a checkout path in the workspace snapshot and accepts expiring workspace metadata. The existing `session-status` plugin serializes local updates on agent events and skips unchanged values. GitLab can change without an agent event. A read-only trial retrieved nine MRs in one project query. One of seven historical merges had a different source head from the checkout.

## Goals / Non-Goals

**Goals** — Keep network work independent of agent reporting, associate each result with the correct checkout and bound how long an old answer can remain visible.

**Non-goals** — Cross-project fork matching, branch discovery after pruning, Git fetches, GitLab writes, workspace renames, clickable actions and changes to collapsed or mobile layouts.

## Decisions

### Give the MR its own row and lifetime

Insert `["$gitlab_mr"]` immediately after `["branch", "git_status"]` in `[ui.sidebar.spaces]`. Herdr hides an empty row. Sharing either adjacent line risks clipping long branches or agent counts in linked worktrees.

Use `workspace report-metadata` with source `gitlab-mr-status` and a 180000 ms TTL. Renew the token on every complete positive result, including identical values. Clear only `gitlab_mr` on a confirmed miss or checkout change. A failed lookup for the same checkout leaves its existing lease untouched. Publish only the numeric IID and fixed display text.

### Run a single poller per Herdr server

Use a local Python 3 plugin with a short startup hook and a start action for already running servers. Herdr startup hooks are one-shot. Launch the same detached worker from either entry point with closed standard streams. Use a nonblocking file lock in `HERDR_PLUGIN_STATE_DIR` keyed by the inherited server socket identity. Keep the existing session plugin and its lock independent.

Refresh immediately, then every 60 seconds without overlapping cycles. Check socket identity and plugin enablement before polling and publishing. Exit when the server disappears, the socket is replaced or the plugin is disabled or unlinked. Bound subprocess time and use the inherited Herdr binary and socket. This avoids an OS-specific scheduler and frequent queries on focus changes.

### Batch matching by trusted host and project

- Discover configured hosts from `glab auth status --all --output json` at worker startup. This checks configured accounts. Keep only successful host names, including when another host fails. Retry discovery if none succeed. Run `glab` non-interactively outside the target checkout and keep credentials in `glab`.
- Use each Space's `worktree.checkout_path` to read its branch, HEAD and `origin` via Git. Parse HTTPS and SSH remotes, including scp-style paths. Preserve subgroups, strip the terminal `.git` suffix and require an exact host match. Skip ambiguous remotes and branches without `refs/remotes/origin/<branch>`. A pane's working directory can point to another project.
- Deduplicate branches per host and project. Use `glab api --hostname … graphql --input -` with JSON variables for `project(fullPath: …).mergeRequests(sourceBranches: …)`. Read up to 100 results per page and follow cursors until complete. Per-branch CLI calls multiply requests with every worktree.
- Filter by exact source project and branch. Rank eligible MRs as specified using `state`, `updatedAt` and numeric `iid`. Compare `diffHeadSha` with local HEAD for merges because squash merges can change the target commit. An open MR describes the published branch even with unpushed local commits.
- Track the checkout identity per workspace in memory. Recheck the workspace, project, branch and HEAD before publishing after network I/O. Discard a result for a changed checkout. Treat GraphQL errors, missing project data and interrupted pagination as failures for that project.

### Render a predictable state

Use the first matching row for the selected MR. Prefix the label with `!<iid>`. The text remains readable without color.

| GitLab signal | Label |
| --- | --- |
| Eligible merged MR | 🟣 Merged |
| `draft` or `DRAFT_STATUS` | 📝 Draft |
| `detailedMergeStatus` is `CONFLICT` | ⚠️ Conflict |
| `headPipeline.status` is `FAILED` | 🔴 CI Failed |
| Pipeline is created, preparing, pending, waiting for a resource or running, or GitLab reports `CI_STILL_RUNNING` | 🟡 CI Running |
| `detailedMergeStatus` is `MERGEABLE` | 🟢 Ready |
| Other open MR, including pending approval or unknown mergeability | ⚪ Open |

The MR head pipeline covers MR-only CI. A branch pipeline can describe a different run.

## Risks / Trade-offs

- **Deleted remote branch** → A pruned ref loses its row. Document this limit so an empty row cannot be taken as proof that work is unmerged.
- **Stale or unavailable service** → Keep failures local to each project, allow old values to expire and avoid logging private responses or credentials. Restart the worker after adding a new authenticated host.
- **Terminal width** → Check the longest label and the existing activity line together in a 30-column linked Space.

## Migration Plan

Document how to authenticate, link the optional plugin, reload the sidebar and invoke the start action for a running server. Verify in an isolated named session. To roll back, disable or unlink the plugin and let its token expire. The empty row occupies no space.
