import importlib.util
import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "herdr_config/gitlab-mr-status/gitlab_mr.py"
spec = importlib.util.spec_from_file_location("gitlab_mr", SCRIPT)
mr = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mr
spec.loader.exec_module(mr)


def result(data, code=0):
    return subprocess.CompletedProcess([], code, json.dumps(data))


def node(**changes):
    data = dict(iid="421", sourceBranch="fix/auth", sourceProject={"fullPath": "group/sub/repo"},
                state="opened", updatedAt="2026-12-15T01:00:00Z", diffHeadSha="abc",
                draft=False, detailedMergeStatus="MERGEABLE", headPipeline={"status": "SUCCESS"})
    data.update(changes)
    return data


def page(nodes=(), more=False, cursor=None):
    return {"data": {"project": {"mergeRequests": {
        "nodes": list(nodes), "pageInfo": {"hasNextPage": more, "endCursor": cursor}}}}}


CHECKOUT = mr.Checkout("/repo", "git.example.com", "group/sub/repo", "fix/auth", "abc")


class CheckoutTest(unittest.TestCase):
    def test_ssh_https_subgroups_and_unknown_or_ambiguous_remotes(self):
        for remote in ("https://git.example.com/group/sub/repo.git",
                       "ssh://git@git.example.com:2222/group/sub/repo.git",
                       "git@git.example.com:group/sub/repo.git"):
            with self.subTest(remote=remote):
                self.assertEqual(mr.remote_project(remote, {"git.example.com"}),
                                 ("git.example.com", "group/sub/repo"))
        for remote in ("https://unknown.com/group/repo", "/local/repo", "git://git.example.com/g/r",
                       "ssh://git@git.example.com:bad/group/repo.git",
                       "https://git.example.com/g/r?secret=x", "git@git.example.com:../repo",
                       "git@git.example.com:group/repo\ngit@git.example.com:group/other"):
            with self.subTest(remote=remote):
                self.assertIsNone(mr.remote_project(remote, {"git.example.com"}))

    def test_mixed_authentication_keeps_successful_hosts_on_nonzero_exit(self):
        with patch.object(mr, "command", return_value=result({"hosts": [
            {"host": "git.example.com", "state": "success"},
            {"host": "bad.example.com", "state": "error"}]}, code=1)):
            self.assertEqual(mr.authenticated_hosts(), {"git.example.com"})
        for response in (result({}), result({"hosts": []})):
            with patch.object(mr, "command", return_value=response):
                self.assertEqual(mr.authenticated_hosts(), set())

    def test_checkout_uses_git_not_pane_cwd_and_requires_published_ref(self):
        with tempfile.TemporaryDirectory() as path:
            def git(*args):
                return subprocess.check_output(["git", "-C", path, *args], stderr=subprocess.DEVNULL).decode().strip()
            git("init", "-q")
            git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "--allow-empty", "-qm", "initial")
            git("checkout", "-qb", "fix/auth")
            git("remote", "add", "origin", "git@git.example.com:group/sub/repo.git")
            workspace = {"workspace_id": "w1", "cwd": "/elsewhere", "worktree": {"checkout_path": path}}
            self.assertIsNone(mr.resolve_checkout(workspace, {"git.example.com"}))
            git("update-ref", "refs/remotes/origin/fix/auth", "HEAD")
            git("tag", "fix/auth")
            head = git("rev-parse", "HEAD")
            self.assertEqual(mr.resolve_checkout(workspace, {"git.example.com"}),
                             mr.Checkout(path, "git.example.com", "group/sub/repo", "fix/auth", head))
            self.assertIsNone(mr.resolve_checkout(workspace, {"another.example.com"}))
            git("update-ref", "-d", "refs/remotes/origin/fix/auth")
            self.assertIsNone(mr.resolve_checkout(workspace, {"git.example.com"}))
            git("update-ref", "refs/remotes/origin/fix/auth", "HEAD")
            git("checkout", "--detach", "-q")
            self.assertIsNone(mr.resolve_checkout(workspace, {"git.example.com"}))
        self.assertIsNone(mr.resolve_checkout(workspace, {"git.example.com"}))
        self.assertIsNone(mr.resolve_checkout({"worktree": None}, {"git.example.com"}))


class LookupTest(unittest.TestCase):
    def test_batch_deduplicates_branches_and_follows_each_page(self):
        other = mr.Checkout("/other", CHECKOUT.host, CHECKOUT.project, "feature", "def")
        with patch.object(mr, "command", side_effect=[result(page([node()], True, "next")),
                                                     result(page([node(iid="422")]))]) as cli:
            found = mr.lookup({"parent": CHECKOUT, "child": CHECKOUT, "other": other, "local": None})
        self.assertEqual([item.iid for item in found[CHECKOUT.host, CHECKOUT.project]], [421, 422])
        self.assertEqual(cli.call_count, 2)
        self.assertEqual([json.loads(call.kwargs["input"])["variables"] for call in cli.call_args_list], [
            {"project": CHECKOUT.project, "branches": ["feature", "fix/auth"], "after": None},
            {"project": CHECKOUT.project, "branches": ["feature", "fix/auth"], "after": "next"}])
        self.assertEqual(cli.call_args.args[0], ["glab", "api", "--hostname", CHECKOUT.host, "graphql", "--input", "-"])

    def test_failures_are_not_empty_results_and_other_projects_continue(self):
        other = mr.Checkout("/other", CHECKOUT.host, "other/repo", CHECKOUT.branch, "abc")
        for bad in (subprocess.TimeoutExpired("glab", 15), result({}, 1), result({"errors": [{}]}),
                    result({"data": {"project": None}}), result(page([{"iid": "421"}])),
                    result(page([node(headPipeline={})])), result(page([node(sourceProject={})]))):
            with self.subTest(bad=bad), patch.object(mr, "command", side_effect=[bad, result(page())]):
                found = mr.lookup({"bad": CHECKOUT, "good": other})
                self.assertIsNone(found[CHECKOUT.host, CHECKOUT.project])
                self.assertEqual(found[other.host, other.project], [])
        with patch.object(mr, "command", side_effect=[result(page([node()], True, "next")), result({}, 1)]):
            self.assertIsNone(mr.query_project(CHECKOUT.host, CHECKOUT.project, {CHECKOUT.branch}))
        with patch.object(mr, "command", return_value=result(page([], True, "same"))) as cli:
            self.assertIsNone(mr.query_project(CHECKOUT.host, CHECKOUT.project, {CHECKOUT.branch}))
            self.assertEqual(cli.call_count, 2)

    def test_subprocess_is_noninteractive_outside_checkout(self):
        with patch.dict(os.environ, {"GIT_DIR": "/wrong", "GIT_WORK_TREE": "/wrong"}), patch.object(mr.subprocess, "run") as run:
            mr.command(["glab", "auth", "status"])
        self.assertEqual(run.call_args.kwargs["cwd"], "/")
        self.assertNotIn("GIT_DIR", run.call_args.kwargs["env"])
        self.assertEqual(run.call_args.kwargs["env"]["GLAB_NO_PROMPT"], "1")
        self.assertGreater(run.call_args.kwargs["timeout"], 0)


class LabelTest(unittest.TestCase):
    def label(self, *nodes, checkout=CHECKOUT):
        return mr.mr_label(mr.select_mr(checkout, [mr.parse_mr(value) for value in nodes]))

    def test_source_project_branch_and_open_priority_then_updated_and_iid(self):
        self.assertEqual(self.label(
            node(iid="900", sourceProject={"fullPath": "fork/repo"}),
            node(iid="901", sourceBranch="another"),
            node(iid="902", state="merged", updatedAt="2026-12-16T01:00:00Z"),
            node(iid="420", updatedAt="2026-12-14T01:00:00Z"), node(iid="421"), node(iid="422")),
            "!422 🟢 Ready")
        other = mr.Checkout("/other", CHECKOUT.host, "other/repo", CHECKOUT.branch, "abc")
        self.assertEqual(self.label(node(), node(iid="8", sourceProject={"fullPath": "other/repo"}), checkout=other), "!8 🟢 Ready")

    def test_only_matching_merged_source_sha_is_eligible(self):
        self.assertEqual(self.label(node(state="merged")), "!421 🟣 Merged")
        for changes in ({"state": "closed"}, {"state": "merged", "diffHeadSha": "other"},
                        {"state": "merged", "diffHeadSha": None}):
            self.assertEqual(self.label(node(**changes)), "")
        self.assertEqual(self.label(node(diffHeadSha="published")), "!421 🟢 Ready")

    def test_labels_and_precedence(self):
        cases = [
            ({"draft": True, "detailedMergeStatus": "CONFLICT", "headPipeline": {"status": "FAILED"}}, "📝 Draft"),
            ({"detailedMergeStatus": "DRAFT_STATUS"}, "📝 Draft"),
            ({"detailedMergeStatus": "CONFLICT", "headPipeline": {"status": "FAILED"}}, "⚠️ Conflict"),
            ({"headPipeline": {"status": "FAILED"}}, "🔴 CI Failed"),
            ({"detailedMergeStatus": "CI_STILL_RUNNING", "headPipeline": None}, "🟡 CI Running"),
            ({}, "🟢 Ready"),
            ({"detailedMergeStatus": "NOT_APPROVED"}, "⚪ Open"),
            ({"detailedMergeStatus": None, "headPipeline": None}, "⚪ Open"),
        ]
        cases.extend(({"headPipeline": {"status": state}}, "🟡 CI Running")
                     for state in ("CREATED", "PREPARING", "PENDING", "WAITING_FOR_RESOURCE", "RUNNING"))
        for changes, expected in cases:
            with self.subTest(changes=changes):
                self.assertEqual(self.label(node(**changes)), f"!421 {expected}")


class FakeCLI:
    def __init__(self):
        self.workspace = {"workspace_id": "w1", "worktree": {"checkout_path": "/repo"},
                          "tokens": {"agent_sessions": "♓🌓2", "agy_subagents": "+3"}}
        self.workspaces = [self.workspace]
        self.branch = "fix/auth"
        self.head = "abc"
        self.enabled = True
        self.linked = True
        self.auth = True
        self.response = page([node()])
        self.in_flight = None
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append((args, kwargs))
        if args[0] == "git":
            if args[3] == "remote":
                output = "git@git.example.com:group/sub/repo.git"
            elif args[3] == "branch":
                output = self.branch
            elif args[3] == "rev-parse":
                output = self.head
            else:
                output = ""
            return subprocess.CompletedProcess(args, 0, output)
        if args[0] == "glab":
            if args[1] == "auth":
                return result({"hosts": [{"host": "git.example.com", "state": "success"}] if self.auth else []})
            if self.in_flight:
                self.in_flight()
            if isinstance(self.response, Exception):
                raise self.response
            return result(self.response)
        if args[1:3] == ["plugin", "list"]:
            plugins = [{"plugin_id": mr.PLUGIN, "enabled": self.enabled}] if self.linked else []
            return result({"result": {"plugins": plugins}})
        if args[1:3] == ["api", "snapshot"]:
            return result({"result": {"snapshot": {"workspaces": self.workspaces}}})
        if args[1:3] == ["workspace", "report-metadata"]:
            workspace = next(w for w in self.workspaces if w["workspace_id"] == args[3])
            for index, arg in enumerate(args):
                if arg == "--token":
                    key, value = args[index + 1].split("=", 1)
                    workspace["tokens"][key] = value
                elif arg == "--clear-token":
                    workspace["tokens"].pop(args[index + 1], None)
            return result({})
        raise AssertionError(args)

    @property
    def reports(self):
        return [args for args, _ in self.calls if args[1:3] == ["workspace", "report-metadata"]]


class WorkerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.socket_path = str(Path(self.temp.name) / "server.sock")
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.bind(self.socket_path)
        self.addCleanup(self.sock.close)
        self.cli = FakeCLI()
        self.worker = mr.Worker("/inherited/herdr", self.socket_path, mr.socket_identity(self.socket_path))
        self.worker.hosts = {CHECKOUT.host}
        cli = patch.object(mr, "command", side_effect=self.cli)
        cli.start()
        self.addCleanup(cli.stop)

    def test_first_linked_merge_targets_reported_workspace_and_error_does_not_retry(self):
        target = {"workspace_id": "w2", "tokens": {},
                  "worktree": {"checkout_path": "/linked", "is_linked_worktree": True}}
        self.cli.workspaces.insert(0, target)
        self.cli.response = page([node(state="merged")])
        self.sock.listen()
        self.sock.settimeout(2)
        with ThreadPoolExecutor(1) as pool:
            refresh = pool.submit(self.worker.refresh)
            with self.sock.accept()[0] as client:
                client.settimeout(2)
                with client.makefile("rb") as stream:
                    message = json.loads(stream.readline())
                self.assertEqual(target["tokens"]["gitlab_mr"], "!421 🟣 Merged")
                self.assertIn("gitlab_mr_expires_at_ms", target["tokens"])
                self.assertEqual(message["method"], "plugin.action.invoke")
                self.assertEqual(message["params"], {
                    "plugin_id": "herdr-workspace-organizer", "action_id": "merged-worktree-last",
                    "context": {"workspace_id": "w2"}})
                client.sendall(b'{"error":"unavailable"}\n')
            refresh.result()
        self.assertEqual(self.cli.workspace["tokens"]["gitlab_mr"], "!421 🟣 Merged")
        target["tokens"].clear()
        self.worker.refresh()
        self.assertEqual(len(self.cli.reports), 4)
        self.sock.setblocking(False)
        with self.assertRaises(BlockingIOError):
            self.sock.accept()

    def test_unavailable_socket_deduplicates_per_workspace_and_mr_until_closed(self):
        self.cli.workspace["worktree"]["is_linked_worktree"] = True
        with patch.object(mr.socket, "socket", side_effect=OSError) as connect:
            for iid in ("421", "422", "421"):
                self.cli.response = page([node(state="merged", iid=iid)])
                self.worker.refresh()
            self.assertEqual(connect.call_count, 2)
            self.cli.workspaces.clear()
            self.worker.refresh()
            self.cli.workspaces.append(self.cli.workspace)
            self.worker.refresh()
            self.assertEqual(connect.call_count, 3)
        self.assertEqual(len(self.cli.reports), 4)

    def test_only_successful_linked_merged_publication_triggers_action(self):
        self.cli.workspace["worktree"]["is_linked_worktree"] = True
        merged = node(state="merged")
        with patch.object(self.worker, "notify_organizer") as notify:
            self.cli.response = page([merged, node(iid="422")])
            self.worker.refresh()
            self.cli.response = page([merged])
            with patch.object(self.worker, "report", return_value=False):
                self.worker.refresh()
            self.cli.in_flight = lambda: setattr(self.cli, "head", "new-head")
            self.worker.refresh()
            notify.assert_not_called()

    def test_unchanged_results_renew_lease_and_keep_agent_tokens(self):
        with patch.object(mr.time, "time_ns", side_effect=[1000000000, 61000000000]):
            self.worker.refresh()
            self.worker.refresh()
        self.assertEqual(len(self.cli.reports), 2)
        for report, deadline in zip(self.cli.reports, (181000, 241000)):
            self.assertEqual(report, ["/inherited/herdr", "workspace", "report-metadata", "w1",
                                     "--source", "gitlab-mr-status", "--ttl-ms", "180000",
                                     "--token", "gitlab_mr=!421 🟢 Ready", "--token",
                                     f"gitlab_mr_expires_at_ms={deadline}"])
        self.assertEqual(self.cli.workspace["tokens"],
                         {"agent_sessions": "♓🌓2", "agy_subagents": "+3", "gitlab_mr": "!421 🟢 Ready",
                          "gitlab_mr_expires_at_ms": "241000"})

    def test_failed_lookup_keeps_lease_but_confirmed_miss_clears(self):
        self.worker.refresh()
        tokens = self.cli.workspace["tokens"].copy()
        self.cli.response = subprocess.TimeoutExpired("glab", 15)
        self.worker.refresh()
        self.assertEqual(len(self.cli.reports), 1)
        self.assertEqual(self.cli.workspace["tokens"], tokens)
        self.cli.response = page()
        self.worker.refresh()
        self.assertEqual(self.cli.reports[-1][-4:], ["--clear-token", "gitlab_mr", "--clear-token", "gitlab_mr_expires_at_ms"])
        self.assertEqual(self.cli.workspace["tokens"], {"agent_sessions": "♓🌓2", "agy_subagents": "+3"})

    def test_branch_or_head_change_during_lookup_discards_old_result(self):
        for attribute, changed in (("branch", "new-branch"), ("head", "new-head")):
            with self.subTest(attribute=attribute):
                self.cli.branch, self.cli.head = "fix/auth", "abc"
                self.cli.in_flight = None
                self.worker.refresh()
                self.cli.in_flight = lambda: setattr(self.cli, attribute, changed)
                self.worker.refresh()
                self.assertNotIn("gitlab_mr", self.cli.workspace["tokens"])
                self.assertNotIn("gitlab_mr_expires_at_ms", self.cli.workspace["tokens"])
                self.assertEqual(self.cli.reports[-1][-4:], ["--clear-token", "gitlab_mr", "--clear-token", "gitlab_mr_expires_at_ms"])

    def test_changed_checkout_clears_before_failed_network_request(self):
        self.worker.refresh()
        self.cli.branch = "new-branch"
        self.cli.response = subprocess.TimeoutExpired("glab", 15)
        self.worker.refresh()
        self.assertNotIn("gitlab_mr", self.cli.workspace["tokens"])
        self.assertNotIn("gitlab_mr_expires_at_ms", self.cli.workspace["tokens"])
        reports = [index for index, (args, _) in enumerate(self.cli.calls) if args[1:3] == ["workspace", "report-metadata"]]
        queries = [index for index, (args, _) in enumerate(self.cli.calls) if args[:2] == ["glab", "api"]]
        self.assertLess(reports[-1], queries[-1])

    def test_orphaned_deadline_clears_on_confirmed_miss(self):
        self.cli.workspace["tokens"]["gitlab_mr_expires_at_ms"] = "181000"
        self.cli.response = page()
        self.worker.refresh()
        self.assertNotIn("gitlab_mr_expires_at_ms", self.cli.workspace["tokens"])
        self.assertEqual(self.cli.reports[-1][-4:], ["--clear-token", "gitlab_mr", "--clear-token", "gitlab_mr_expires_at_ms"])

    def test_disable_or_unlink_during_request_prevents_publishing(self):
        for attribute in ("enabled", "linked"):
            with self.subTest(attribute=attribute):
                self.cli.enabled = self.cli.linked = True
                self.cli.in_flight = lambda: setattr(self.cli, attribute, False)
                self.worker.refresh()
                self.assertEqual(self.cli.reports, [])
                self.assertFalse(self.worker.active())

    def test_socket_replacement_or_removal_stops_worker(self):
        self.assertTrue(self.worker.active())
        os.unlink(self.socket_path)
        self.assertFalse(self.worker.active())
        with socket.socket(socket.AF_UNIX) as replacement:
            replacement.bind(self.socket_path)
            self.assertFalse(self.worker.active())
            self.worker.refresh()
        self.assertEqual(self.cli.reports, [])

    def test_immediate_poll_and_60_second_cycles_without_agent_events(self):
        waits = []
        def sleep(seconds):
            waits.append(seconds)
            self.assertEqual(len(self.cli.reports), len(waits))
            if len(waits) == 2:
                self.cli.enabled = False
        with patch.object(mr.time, "sleep", side_effect=sleep), \
             patch.object(mr.time, "monotonic", side_effect=[0, 4, 60, 63]):
            self.worker.run()
        self.assertEqual(waits, [56, 57])
        self.assertEqual(len(self.cli.reports), 2)
        self.assertEqual(sum(args[:2] == ["glab", "api"] for args, _ in self.cli.calls), 2)

    def test_empty_authentication_is_retried(self):
        self.worker.hosts = set()
        self.cli.auth = False
        self.cli.workspace["tokens"]["gitlab_mr"] = "!421 🟢 Ready"
        waits = []
        def sleep(seconds):
            waits.append(seconds)
            if len(waits) == 1:
                self.assertEqual(self.cli.reports, [])
                self.assertEqual(self.cli.workspace["tokens"]["gitlab_mr"], "!421 🟢 Ready")
                self.assertFalse(any(args[:2] == ["glab", "api"] for args, _ in self.cli.calls))
                self.cli.auth = True
            else:
                self.cli.enabled = False
        with patch.object(mr.time, "sleep", side_effect=sleep):
            self.worker.run()
        self.assertEqual(len(self.cli.reports), 1)
        self.assertEqual(sum(args[:2] == ["glab", "auth"] for args, _ in self.cli.calls), 2)

    def test_repeated_start_excludes_same_server_but_allows_other_server(self):
        other_path = str(Path(self.temp.name) / "other.sock")
        with socket.socket(socket.AF_UNIX) as other:
            other.bind(other_path)
            identity = mr.socket_identity(self.socket_path)
            def run():
                if runner.call_count == 1:
                    mr.run_worker("herdr", self.socket_path, identity, self.temp.name)
                    mr.run_worker("herdr", other_path, mr.socket_identity(other_path), self.temp.name)
            with patch.object(mr.Worker, "run", side_effect=run) as runner:
                mr.run_worker("herdr", self.socket_path, identity, self.temp.name)
                self.assertEqual(runner.call_count, 2)
                mr.run_worker("herdr", self.socket_path, identity, self.temp.name)
                self.assertEqual(runner.call_count, 3)

    def test_launcher_detaches_and_passes_socket_identity(self):
        with patch.dict(os.environ, {"HERDR_SOCKET_PATH": self.socket_path,
                                    "HERDR_PLUGIN_STATE_DIR": self.temp.name}), \
             patch.object(sys, "argv", [str(SCRIPT), "start"]), \
             patch.object(mr.subprocess, "Popen") as spawn:
            mr.main()
        self.assertEqual(spawn.call_args.args[0],
                         [sys.executable, str(SCRIPT.resolve()), "worker", *map(str, mr.socket_identity(self.socket_path))])
        self.assertTrue(spawn.call_args.kwargs["start_new_session"])
        for stream in ("stdin", "stdout", "stderr"):
            self.assertEqual(spawn.call_args.kwargs[stream], subprocess.DEVNULL)


if __name__ == "__main__":
    unittest.main()
