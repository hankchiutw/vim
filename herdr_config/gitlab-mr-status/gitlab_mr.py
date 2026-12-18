import fcntl
import json
import os
import re
import socket
import stat
import subprocess
import sys
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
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
            host, port = url.hostname, url.port
            if url.scheme == "https" and port not in (None, 443):
                host = f"{host}:{port}"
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


def select_mr(checkout, results):
    eligible = [
        mr for mr in results
        if mr.project == checkout.project and mr.branch == checkout.branch
        and (mr.state == "opened" or (mr.state == "merged" and mr.head == checkout.head))
    ]
    return max(eligible, key=lambda mr: (mr.state == "opened", mr.updated, mr.iid), default=None)


def mr_label(mr):
    if mr is None:
        return ""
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


PLUGIN = "gitlab-mr-status"
INTERVAL = 60
TTL_MS = 180000


def has_mr_metadata(workspace):
    tokens = workspace.get("tokens", {})
    return "gitlab_mr" in tokens or "gitlab_mr_expires_at_ms" in tokens


def socket_identity(path):
    try:
        info = os.stat(path)
        return (info.st_dev, info.st_ino) if stat.S_ISSOCK(info.st_mode) else None
    except OSError:
        return None


class Worker:
    def __init__(self, binary, socket_path, identity):
        self.binary = binary
        self.socket_path = socket_path
        self.identity = identity
        self.hosts = set()
        self.previous = {}
        self.attempted = defaultdict(set)

    def herdr(self, *args):
        response = command([self.binary, *args], timeout=4)
        response.check_returncode()
        return response.stdout

    def active(self):
        if socket_identity(self.socket_path) != self.identity:
            return False
        try:
            plugins = json.loads(self.herdr("plugin", "list", "--plugin", PLUGIN, "--json"))["result"]["plugins"]
            return any(plugin["plugin_id"] == PLUGIN and plugin["enabled"] is True for plugin in plugins)
        except ERRORS:
            return False

    def snapshot(self):
        snapshot = json.loads(self.herdr("api", "snapshot"))["result"]["snapshot"]
        live = {workspace["workspace_id"] for workspace in snapshot["workspaces"]}
        for key in self.attempted.keys() - live:
            del self.attempted[key]
        return snapshot

    def notify_organizer(self, key, checkout, mr):
        identity = (checkout.host, checkout.project, mr.iid)
        if identity in self.attempted[key] or socket_identity(self.socket_path) != self.identity:
            return
        # A lost reply may follow a successful move.
        self.attempted[key].add(identity)
        method = "plugin.action.invoke"
        message = {"id": method, "method": method, "params": {
            "plugin_id": "herdr-workspace-organizer", "action_id": "merged-worktree-last",
            "context": {"workspace_id": key}}}
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(1)
                sock.connect(self.socket_path)
                sock.sendall(json.dumps(message).encode() + b"\n")
                sock.recv(4096)
        except OSError:
            pass

    def report(self, workspace_id, value):
        if not self.active():
            return False
        if value:
            deadline = time.time_ns() // 1_000_000 + TTL_MS
            patch = ["--token", f"gitlab_mr={value}", "--token", f"gitlab_mr_expires_at_ms={deadline}"]
        else:
            patch = ["--clear-token", "gitlab_mr", "--clear-token", "gitlab_mr_expires_at_ms"]
        self.herdr("workspace", "report-metadata", workspace_id,
                   "--source", PLUGIN, "--ttl-ms", str(TTL_MS), *patch)
        return True

    def refresh(self):
        snapshot = self.snapshot()
        initial = checkouts(snapshot, self.hosts)
        for workspace in snapshot["workspaces"]:
            key = workspace["workspace_id"]
            if initial[key] is None or (key in self.previous and initial[key] != self.previous[key]):
                if has_mr_metadata(workspace) and not self.report(key, ""):
                    return
        results = lookup(initial)
        if not results:
            self.previous = initial
            return
        snapshot = self.snapshot()
        current = checkouts(snapshot, self.hosts)
        for workspace in snapshot["workspaces"]:
            key = workspace["workspace_id"]
            checkout = current[key]
            if checkout is None or checkout != initial.get(key):
                mr = None
            else:
                found = results[checkout.host, checkout.project]
                if found is None:
                    continue
                mr = select_mr(checkout, found)
            value = mr_label(mr)
            if value or has_mr_metadata(workspace):
                if not self.report(key, value):
                    return
                if mr and mr.state == "merged" and (workspace.get("worktree") or {}).get("is_linked_worktree") is True:
                    self.notify_organizer(key, checkout, mr)
        self.previous = current

    def run(self):
        while self.active():
            deadline = time.monotonic() + INTERVAL
            if not self.hosts:
                self.hosts = authenticated_hosts()
            if self.hosts:
                try:
                    self.refresh()
                except ERRORS:
                    pass
            time.sleep(max(0, deadline - time.monotonic()))


def run_worker(binary, socket_path, identity, state_dir):
    if socket_identity(socket_path) != identity:
        return
    Path(state_dir).mkdir(parents=True, exist_ok=True)
    with open(Path(state_dir) / f"{identity[0]}-{identity[1]}.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        Worker(binary, socket_path, identity).run()


def main():
    socket_path = os.environ.get("HERDR_SOCKET_PATH")
    state_dir = os.environ.get("HERDR_PLUGIN_STATE_DIR")
    if not socket_path or not state_dir:
        return
    identity = socket_identity(socket_path)
    if identity is None:
        return
    binary = os.environ.get("HERDR_BIN_PATH") or "herdr"
    if len(sys.argv) == 4 and sys.argv[1] == "worker":
        expected = (int(sys.argv[2]), int(sys.argv[3]))
        run_worker(binary, socket_path, expected, state_dir)
    elif sys.argv[1:] == ["start"]:
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "worker", *map(str, identity)],
                         start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
