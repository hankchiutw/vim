import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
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
        return mr.mr_label(checkout, [mr.parse_mr(value) for value in nodes])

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


if __name__ == "__main__":
    unittest.main()
