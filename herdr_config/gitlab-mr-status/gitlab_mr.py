import json
import os
import re
import subprocess
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Checkout:
    path: str
    host: str
    project: str
    branch: str
    head: str


@dataclass(frozen=True)
class MergeRequest:
    iid: int
    project: str
    branch: str
    state: str
    updated: datetime
    head: str
    draft: bool
    merge_status: str
    pipeline: str


QUERY = """query($project: ID!, $branches: [String!], $after: String) {
  project(fullPath: $project) {
    mergeRequests(sourceBranches: $branches, first: 100, after: $after) {
      nodes {
        iid sourceBranch sourceProject { fullPath } state updatedAt diffHeadSha
        draft detailedMergeStatus headPipeline { status }
      }
      pageInfo { hasNextPage endCursor }
    }
  }
}"""
ERRORS = (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError)


def command(args, *, input=None, timeout=10):
    env = {key: value for key, value in os.environ.items()
           if not key.startswith("GIT_")}
    env.update(GLAB_NO_PROMPT="1", GIT_TERMINAL_PROMPT="0", NO_COLOR="1")
    return subprocess.run(args, cwd="/", input=input, env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          timeout=timeout)


def authenticated_hosts():
    try:
        # A failed account makes glab exit nonzero even if other hosts succeed.
        result = command(["glab", "auth", "status", "--all", "--output", "json"])
        return {entry["host"].lower() for entry in json.loads(result.stdout)["hosts"]
                if entry.get("state") == "success" and isinstance(entry.get("host"), str)}
    except ERRORS:
        return set()


def remote_project(remote, hosts):
    if not remote or any(char.isspace() for char in remote):
        return None
    try:
        if "://" in remote:
            url = urlsplit(remote)
            if url.scheme not in ("https", "ssh") or url.query or url.fragment or url.password:
                return None
            host = url.hostname
            if url.scheme == "https" and url.port not in (None, 443):
                host = f"{host}:{url.port}"
            path = url.path.lstrip("/")
        else:
            match = re.fullmatch(r"(?:[^@/:]+@)?([^/:]+):(.+)", remote)
            if not match:
                return None
            host, path = match.groups()
        host = host.lower() if host else ""
        path = path.removesuffix(".git")
        parts = path.split("/")
        if host not in hosts or len(parts) < 2 or any(
            not re.fullmatch(r"[A-Za-z0-9_.-]+", part) or part in (".", "..")
            for part in parts
        ):
            return None
        return host, path
    except ValueError:
        return None


def resolve_checkout(workspace, hosts):
    path = (workspace.get("worktree") or {}).get("checkout_path")
    if not isinstance(path, str) or not os.path.isabs(path):
        return None

    def git(*args):
        result = command(["git", "-C", path, *args], timeout=3)
        result.check_returncode()
        return result.stdout.strip()

    try:
        project = remote_project(git("remote", "get-url", "--all", "origin"), hosts)
        if project is None:
            return None
        branch = git("branch", "--show-current")
        if not branch:
            return None
        head = git("rev-parse", "--verify", "HEAD")
        git("show-ref", "--verify", "--quiet", f"refs/remotes/origin/{branch}")
        return Checkout(path, *project, branch, head)
    except ERRORS:
        return None


def checkouts(snapshot, hosts):
    return {workspace["workspace_id"]: resolve_checkout(workspace, hosts)
            for workspace in snapshot["workspaces"]}


def parse_mr(node):
    iid = node["iid"]
    if not isinstance(iid, str) or not re.fullmatch(r"[1-9][0-9]*", iid):
        raise ValueError("invalid MR number")
    project = node["sourceProject"]["fullPath"] if node["sourceProject"] is not None else ""
    branch, state = node["sourceBranch"], node["state"]
    head, merge_status = node["diffHeadSha"], node["detailedMergeStatus"]
    pipeline = node["headPipeline"]["status"] if node["headPipeline"] is not None else ""
    if not all(isinstance(value, str) for value in (project, branch, state, pipeline)):
        raise ValueError("invalid MR fields")
    if not isinstance(node["draft"], bool) or any(
        value is not None and not isinstance(value, str) for value in (head, merge_status)
    ):
        raise ValueError("invalid MR status")
    updated = datetime.fromisoformat(node["updatedAt"].replace("Z", "+00:00"))
    if updated.tzinfo is None:
        raise ValueError("missing update timezone")
    return MergeRequest(int(iid), project, branch, state, updated, head or "",
                        node["draft"], merge_status or "", pipeline)


def query_project(host, project, branches):
    results, cursors, after = [], set(), None
    try:
        while True:
            payload = {"query": QUERY, "variables": {
                "project": project, "branches": sorted(branches), "after": after}}
            response = command(["glab", "api", "--hostname", host, "graphql", "--input", "-"],
                               input=json.dumps(payload), timeout=15)
            response.check_returncode()
            data = json.loads(response.stdout)
            if data.get("errors"):
                return None
            connection = data["data"]["project"]["mergeRequests"]
            if not isinstance(connection["nodes"], list):
                return None
            results.extend(parse_mr(node) for node in connection["nodes"])
            page = connection["pageInfo"]
            if page["hasNextPage"] is False:
                return results
            after = page["endCursor"]
            if page["hasNextPage"] is not True or not isinstance(after, str) or not after or after in cursors:
                return None
            cursors.add(after)
    except ERRORS:
        return None


def lookup(checkout_map):
    projects = defaultdict(set)
    for checkout in checkout_map.values():
        if checkout is not None:
            projects[checkout.host, checkout.project].add(checkout.branch)
    return {key: query_project(*key, branches) for key, branches in projects.items()}


def mr_label(checkout, results):
    eligible = [
        mr for mr in results
        if mr.project == checkout.project and mr.branch == checkout.branch
        and (mr.state == "opened" or (mr.state == "merged" and mr.head == checkout.head))
    ]
    if not eligible:
        return ""
    mr = max(eligible, key=lambda mr: (mr.state == "opened", mr.updated, mr.iid))
    if mr.state == "merged":
        status = "🟣 Merged"
    elif mr.draft or mr.merge_status == "DRAFT_STATUS":
        status = "📝 Draft"
    elif mr.merge_status == "CONFLICT":
        status = "⚠️ Conflict"
    elif mr.pipeline == "FAILED":
        status = "🔴 CI Failed"
    elif (mr.pipeline in {"CREATED", "PREPARING", "PENDING", "WAITING_FOR_RESOURCE", "RUNNING"}
          or mr.merge_status == "CI_STILL_RUNNING"):
        status = "🟡 CI Running"
    elif mr.merge_status == "MERGEABLE":
        status = "🟢 Ready"
    else:
        status = "⚪ Open"
    return f"!{mr.iid} {status}"
