import importlib.util
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import tomllib
except ModuleNotFoundError:
    tomllib = None


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "herdr_config/session-to-worktree/migrate.py"
spec = importlib.util.spec_from_file_location("session_to_worktree_migrate", SCRIPT)
migrate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = migrate
spec.loader.exec_module(migrate)


def make_snapshot(
    *,
    pane_id="pane-1",
    workspace_id="ws-1",
    agent="codex",
    session_id="sess-123",
    status="idle",
    cwd="/tmp",
    foreground_cwd=None,
    checkout_path=None,
    repo_root=None,
    focused_pane_id="pane-1",
    label=None,
    title=None,
    terminal_title_stripped=None,
    tab_id="tab-1",
    tab_label=None,
    tabs=None,
):
    pane = {
        "pane_id": pane_id,
        "workspace_id": workspace_id,
        "tab_id": tab_id,
        "agent": agent,
        "agent_session": {"value": session_id} if session_id is not None else None,
        "agent_status": status,
        "cwd": cwd,
        "foreground_cwd": foreground_cwd if foreground_cwd is not None else cwd,
    }
    if label is not None:
        pane["label"] = label
    if title is not None:
        pane["title"] = title
    if terminal_title_stripped is not None:
        pane["terminal_title_stripped"] = terminal_title_stripped
    worktree = None
    if checkout_path is not None or repo_root is not None:
        worktree = {}
        if checkout_path is not None:
            worktree["checkout_path"] = checkout_path
        if repo_root is not None:
            worktree["repo_root"] = repo_root
    workspace = {
        "workspace_id": workspace_id,
        "worktree": worktree,
    }
    snapshot = {
        "focused_pane_id": focused_pane_id,
        "panes": [pane],
        "workspaces": [workspace],
    }
    if tabs is not None:
        snapshot["tabs"] = tabs
    elif tab_label is not None:
        snapshot["tabs"] = [{"tab_id": tab_id, "label": tab_label}]
    return snapshot


class FocusedPaneExtractionTest(unittest.TestCase):
    def test_prefers_source_pane_id_over_context_and_snapshot(self):
        env = {
            "SOURCE_PANE_ID": "pane-env",
            "HERDR_PLUGIN_CONTEXT_JSON": json.dumps({"focused_pane_id": "pane-ctx"}),
        }
        snapshot = {"focused_pane_id": "pane-snap"}
        self.assertEqual(migrate.extract_focused_pane_id(env, snapshot), "pane-env")

    def test_falls_back_to_plugin_context_then_snapshot(self):
        env = {
            "SOURCE_PANE_ID": "   ",
            "HERDR_PLUGIN_CONTEXT_JSON": json.dumps({"focused_pane_id": "pane-ctx"}),
        }
        self.assertEqual(
            migrate.extract_focused_pane_id(env, {"focused_pane_id": "pane-snap"}),
            "pane-ctx",
        )
        self.assertEqual(
            migrate.extract_focused_pane_id(
                {"HERDR_PLUGIN_CONTEXT_JSON": "not-json"},
                {"focused_pane_id": "pane-snap"},
            ),
            "pane-snap",
        )

    def test_raises_when_no_focused_pane_id_exists(self):
        with self.assertRaises(migrate.MigrationError):
            migrate.extract_focused_pane_id({}, {})


class SourceSessionResolutionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        base = Path(cls._tmp.name)
        cls.repo_dir = base / "repo"
        cls.repo_sub = cls.repo_dir / "nested" / "dir"
        cls.repo_sub.mkdir(parents=True)
        subprocess.run(
            ["git", "init", str(cls.repo_dir)],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            [
                "git",
                "-C",
                str(cls.repo_dir),
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.com",
                "commit",
                "--allow-empty",
                "-m",
                "init",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        cls.linked_wt_dir = base / "repo.linked"
        subprocess.run(
            [
                "git",
                "-C",
                str(cls.repo_dir),
                "worktree",
                "add",
                "-b",
                "linked-wt",
                str(cls.linked_wt_dir),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        cls.repo_real = os.path.realpath(cls.repo_dir)
        cls.linked_wt_real = os.path.realpath(cls.linked_wt_dir)
        cls.non_git_dir = base / "not-a-repo"
        cls.non_git_dir.mkdir()

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_supported_agents_in_idle_and_done_states_succeed(self):
        for agent in ("codex", "copilot", "agy"):
            for status in ("idle", "done"):
                with self.subTest(agent=agent, status=status):
                    snapshot = make_snapshot(
                        agent=agent,
                        status=status,
                        session_id=f"{agent}-sid",
                        checkout_path=str(self.repo_dir),
                        cwd=str(self.non_git_dir),
                    )
                    session = migrate.resolve_source_session(snapshot, "pane-1")
                    self.assertEqual(
                        session,
                        migrate.SourceSession(
                            pane_id="pane-1",
                            workspace_id="ws-1",
                            agent=agent,
                            session_id=f"{agent}-sid",
                            status=status,
                            checkout_path=self.repo_real,
                            repo_root=self.repo_real,
                        ),
                    )

    def test_plain_shell_and_unsupported_agent_fail(self):
        for agent in (None, "", "claude"):
            with self.subTest(agent=agent):
                snapshot = make_snapshot(agent=agent, checkout_path=str(self.repo_dir))
                with self.assertRaises(migrate.MigrationError):
                    migrate.resolve_source_session(snapshot, "pane-1")

    def test_missing_session_id_fails_with_agy_integration_hint(self):
        for agent in ("codex", "copilot", "agy"):
            with self.subTest(agent=agent):
                snapshot = make_snapshot(
                    agent=agent,
                    session_id=None,
                    checkout_path=str(self.repo_dir),
                )
                with self.assertRaises(migrate.MigrationError) as ctx:
                    migrate.resolve_source_session(snapshot, "pane-1")
                if agent == "codex":
                    self.assertIn("/hooks", ctx.exception.message)
                    self.assertIn("codex --no-daemon resume", ctx.exception.message)
                if agent == "agy":
                    self.assertIn("herdr integration install antigravity-cli", ctx.exception.message)

        agy_unknown = make_snapshot(
            agent="agy",
            status="unknown",
            session_id=None,
            checkout_path=str(self.repo_dir),
        )
        with self.assertRaises(migrate.MigrationError) as ctx:
            migrate.resolve_source_session(agy_unknown, "pane-1")
        self.assertIn("herdr integration install antigravity-cli", ctx.exception.message)

    def test_working_blocked_and_unknown_states_fail(self):
        for status in ("working", "blocked", "unknown"):
            with self.subTest(status=status):
                snapshot = make_snapshot(
                    agent="codex",
                    status=status,
                    checkout_path=str(self.repo_dir),
                )
                with self.assertRaises(migrate.MigrationError):
                    migrate.resolve_source_session(snapshot, "pane-1")

    def test_missing_pane_in_snapshot_fails(self):
        snapshot = make_snapshot(pane_id="pane-1", checkout_path=str(self.repo_dir))
        with self.assertRaises(migrate.MigrationError):
            migrate.resolve_source_session(snapshot, "pane-missing")

    def test_non_git_directory_fails(self):
        snapshot = make_snapshot(
            checkout_path=str(self.non_git_dir),
            cwd=str(self.non_git_dir),
            foreground_cwd=str(self.non_git_dir),
        )
        with self.assertRaises(migrate.MigrationError):
            migrate.resolve_source_session(snapshot, "pane-1")

    def test_falls_back_from_missing_or_stale_worktree_checkout_to_git_rev_parse(self):
        snapshot = make_snapshot(
            checkout_path=None,
            cwd=str(self.non_git_dir),
            foreground_cwd=str(self.repo_sub),
        )
        session = migrate.resolve_source_session(snapshot, "pane-1")
        self.assertEqual(session.checkout_path, self.repo_real)

        snapshot_cwd = make_snapshot(
            checkout_path=str(self.non_git_dir / "deleted"),
            cwd=str(self.repo_sub),
            foreground_cwd=str(self.non_git_dir),
        )
        session_cwd = migrate.resolve_source_session(snapshot_cwd, "pane-1")
        self.assertEqual(session_cwd.checkout_path, self.repo_real)

    def test_resolves_repo_root_from_linked_worktree_and_falls_back_when_stale(self):
        snapshot = make_snapshot(
            checkout_path=str(self.linked_wt_dir),
            repo_root=str(self.repo_dir),
            cwd=str(self.linked_wt_dir),
        )
        session = migrate.resolve_source_session(snapshot, "pane-1")
        self.assertEqual(session.checkout_path, self.linked_wt_real)
        self.assertEqual(session.repo_root, self.repo_real)

        stale_snapshot = make_snapshot(
            checkout_path=str(self.linked_wt_dir),
            repo_root=str(self.non_git_dir / "deleted"),
            cwd=str(self.linked_wt_dir),
        )
        stale_session = migrate.resolve_source_session(stale_snapshot, "pane-1")
        self.assertEqual(stale_session.checkout_path, self.linked_wt_real)
        self.assertEqual(stale_session.repo_root, self.linked_wt_real)


class BranchSuggestionTest(unittest.TestCase):
    def _make_source(
        self,
        *,
        pane_id="pane-1",
        agent="codex",
        session_id="abc123def456",
        checkout_path="/tmp/repo",
        repo_root="/tmp/repo",
    ):
        return migrate.SourceSession(
            pane_id=pane_id,
            workspace_id="ws-1",
            agent=agent,
            session_id=session_id,
            status="idle",
            checkout_path=checkout_path,
            repo_root=repo_root,
        )

    def test_classifies_semantic_prefixes_and_deduplicates_leading_tokens(self):
        cases = [
            ("Fix login timeout", "fix/login-timeout"),
            ("Login crash on startup", "fix/login-crash-on-startup"),
            ("Resolve token error", "fix/resolve-token-error"),
            ("chore: bump deps", "chore/bump-deps"),
            ("Refactor auth middleware", "chore/refactor-auth-middleware"),
            ("Update docs for install", "chore/update-docs-for-install"),
            ("feat: add oauth", "feat/add-oauth"),
            ("feature: dark mode", "feat/dark-mode"),
            ("feat: fix display glitch", "feat/fix-display-glitch"),
            ("Add dark mode toggle", "feat/add-dark-mode-toggle"),
        ]
        source = self._make_source()
        for raw_title, expected in cases:
            with self.subTest(title=raw_title):
                snapshot = make_snapshot(pane_id="pane-1", label=raw_title)
                actual = migrate.suggest_branch_name(
                    snapshot,
                    source,
                    branch_exists_fn=lambda _path, _branch: False,
                )
                self.assertEqual(actual, expected)

    def test_candidate_priority_and_repo_suffix_stripping(self):
        source = self._make_source(checkout_path="/work/repo.wt-1", repo_root="/work/repo")

        snap_label = make_snapshot(
            label="Fix crash | repo",
            title="Add other feature",
            terminal_title_stripped="Refactor stuff",
            tab_label="Tab fallback",
        )
        self.assertEqual(
            migrate.suggest_branch_name(snap_label, source, branch_exists_fn=lambda _p, _b: False),
            "fix/crash",
        )

        snap_title = make_snapshot(
            label="",
            title="Reply OK | REPO",
            terminal_title_stripped="Refactor stuff",
            tab_label="Tab fallback",
        )
        self.assertEqual(
            migrate.suggest_branch_name(snap_title, source, branch_exists_fn=lambda _p, _b: False),
            "feat/reply-ok",
        )

        snap_term = make_snapshot(
            label="   ",
            title="codex",
            terminal_title_stripped="Cleanup cache | repo.wt-1",
            tab_label="Tab fallback",
        )
        self.assertEqual(
            migrate.suggest_branch_name(snap_term, source, branch_exists_fn=lambda _p, _b: False),
            "chore/cleanup-cache",
        )

        snap_tab = make_snapshot(
            label="1",
            title="GitHub Copilot",
            terminal_title_stripped="repo",
            tab_id="tab-9",
            tabs=[
                {"tab_id": "tab-other", "label": "Wrong tab"},
                {"tab_id": "tab-9", "label": "Add search index"},
            ],
        )
        self.assertEqual(
            migrate.suggest_branch_name(snap_tab, source, branch_exists_fn=lambda _p, _b: False),
            "feat/add-search-index",
        )

    def test_ignores_generic_numeric_repo_and_empty_prefix_titles(self):
        source = self._make_source(agent="copilot", session_id="9f8e7d6c", checkout_path="/code/repo", repo_root="/code/repo")
        ignored = [
            "1",
            "42",
            "repo",
            "REPO",
            "codex",
            "Copilot",
            "agy",
            "GitHub Copilot",
            "Antigravity",
            "Antigravity CLI",
            "codex | repo",
            "Fix",
            "chore:",
            "feat",
        ]
        for candidate in ignored:
            with self.subTest(candidate=candidate):
                snapshot = make_snapshot(label=candidate, tab_label="Repair build script")
                self.assertEqual(
                    migrate.suggest_branch_name(snapshot, source, branch_exists_fn=lambda _p, _b: False),
                    "fix/repair-build-script",
                )

                snapshot_no_fallback = make_snapshot(label=candidate)
                self.assertEqual(
                    migrate.suggest_branch_name(
                        snapshot_no_fallback,
                        source,
                        branch_exists_fn=lambda _p, _b: False,
                    ),
                    "chore/copilot-9f8e7d",
                )

    def test_non_ascii_title_uses_next_english_candidate_or_session_fallback(self):
        source = self._make_source(agent="agy", session_id="a1b2c3d4")

        with_tab_english = make_snapshot(label="修正登入問題", tab_label="Fix auth flow")
        self.assertEqual(
            migrate.suggest_branch_name(with_tab_english, source, branch_exists_fn=lambda _p, _b: False),
            "fix/auth-flow",
        )

        only_cjk = make_snapshot(label="修正登入問題", tab_label="開發新功能")
        self.assertEqual(
            migrate.suggest_branch_name(only_cjk, source, branch_exists_fn=lambda _p, _b: False),
            "chore/agy-a1b2c3",
        )

        empty_sid_source = self._make_source(agent="codex", session_id="---")
        self.assertEqual(
            migrate.suggest_branch_name(only_cjk, empty_sid_source, branch_exists_fn=lambda _p, _b: False),
            "chore/codex-session",
        )

    def test_truncates_slug_at_40_chars_on_word_boundary_or_hard_slices_long_token(self):
        source = self._make_source()
        long_title = "Add extremely comprehensive session migration handler for linked worktrees"
        snapshot = make_snapshot(label=long_title)
        suggested = migrate.suggest_branch_name(
            snapshot,
            source,
            branch_exists_fn=lambda _p, _b: False,
        )
        prefix, slug = suggested.split("/", 1)
        self.assertEqual(prefix, "feat")
        self.assertLessEqual(len(slug), 40)
        self.assertEqual(slug, "add-extremely-comprehensive-session")

        single_long_token = "a" * 55
        single_token_snap = make_snapshot(label=single_long_token)
        single_suggested = migrate.suggest_branch_name(
            single_token_snap,
            source,
            branch_exists_fn=lambda _p, _b: False,
        )
        self.assertEqual(single_suggested, f"feat/{'a' * 40}")

    def test_avoids_local_branch_collisions_with_fake_predicate(self):
        source = self._make_source(agent="codex", session_id="abc123def")
        snapshot = make_snapshot(label="Fix login timeout")

        existing = {"fix/login-timeout"}
        self.assertEqual(
            migrate.suggest_branch_name(
                snapshot,
                source,
                branch_exists_fn=lambda _p, b: b in existing,
            ),
            "fix/login-timeout-abc123",
        )

        existing_with_sid = {"fix/login-timeout", "fix/login-timeout-abc123"}
        self.assertEqual(
            migrate.suggest_branch_name(
                snapshot,
                source,
                branch_exists_fn=lambda _p, b: b in existing_with_sid,
            ),
            "fix/login-timeout-2",
        )

        existing_with_2 = {"fix/login-timeout", "fix/login-timeout-abc123", "fix/login-timeout-2"}
        self.assertEqual(
            migrate.suggest_branch_name(
                snapshot,
                source,
                branch_exists_fn=lambda _p, b: b in existing_with_2,
            ),
            "fix/login-timeout-3",
        )

        fallback_snapshot = make_snapshot(label="修正問題")
        existing_fallback = {"chore/codex-abc123"}
        self.assertEqual(
            migrate.suggest_branch_name(
                fallback_snapshot,
                source,
                branch_exists_fn=lambda _p, b: b in existing_fallback,
            ),
            "chore/codex-abc123-2",
        )

    def test_avoids_local_branch_collisions_against_real_git_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo_dir = Path(tmp) / "repo"
            repo_dir.mkdir()
            subprocess.run(["git", "init", str(repo_dir)], check=True, capture_output=True, text=True)
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(repo_dir),
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=test@example.com",
                    "commit",
                    "--allow-empty",
                    "-m",
                    "init",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "-C", str(repo_dir), "branch", "fix/login-timeout"],
                check=True,
                capture_output=True,
                text=True,
            )

            source = self._make_source(
                session_id="deadbeef",
                checkout_path=str(repo_dir),
                repo_root=str(repo_dir),
            )
            snapshot = make_snapshot(label="Fix login timeout")
            self.assertEqual(
                migrate.suggest_branch_name(snapshot, source),
                "fix/login-timeout-deadbe",
            )

            subprocess.run(
                ["git", "-C", str(repo_dir), "branch", "fix/login-timeout-deadbe"],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                migrate.suggest_branch_name(snapshot, source),
                "fix/login-timeout-2",
            )


class WorktreeCreationAndSpaceOpeningTest(unittest.TestCase):
    def test_prompt_branch_name_accepts_default_overrides_and_cancels(self):
        prompts = []

        def accept_empty(prompt):
            prompts.append(prompt)
            return ""

        self.assertEqual(
            migrate.prompt_branch_name(
                "fix/login-timeout",
                input_fn=accept_empty,
                output_stream=io.StringIO(),
            ),
            "fix/login-timeout",
        )
        self.assertEqual(
            prompts,
            ["Branch name [fix/login-timeout] (Enter to accept, Ctrl+C to cancel): "],
        )

        self.assertEqual(
            migrate.prompt_branch_name(
                "fix/login-timeout",
                input_fn=lambda _: "   \t ",
                output_stream=io.StringIO(),
            ),
            "fix/login-timeout",
        )

        self.assertEqual(
            migrate.prompt_branch_name(
                "fix/login-timeout",
                input_fn=lambda _: "  feat/custom-branch  ",
                output_stream=io.StringIO(),
            ),
            "feat/custom-branch",
        )

        for exc_type in (EOFError, KeyboardInterrupt):
            out = io.StringIO()

            def raising_input(_prompt):
                raise exc_type()

            self.assertIsNone(
                migrate.prompt_branch_name(
                    "fix/login-timeout",
                    input_fn=raising_input,
                    output_stream=out,
                )
            )
            self.assertEqual(out.getvalue(), "\n")

    def test_parse_worktree_json_valid_and_invalid(self):
        raw = json.dumps(
            {
                "action": "created",
                "branch": "feat/clean",
                "path": "/tmp/repo.feat-clean",
                "created_branch": True,
                "base_branch": "main",
            }
        )
        self.assertEqual(migrate.parse_worktree_json(raw), ("feat/clean", "/tmp/repo.feat-clean"))

        for bad in ("", "not-json", "[]", json.dumps({"branch": "feat/clean"}), json.dumps({"path": "/a"})):
            with self.subTest(bad=bad):
                with self.assertRaises(migrate.MigrationError):
                    migrate.parse_worktree_json(bad)

    def test_create_clean_worktree_uses_default_base(self):
        recorded_cmds = []

        def fake_wt(cmd):
            recorded_cmds.append(cmd)
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=json.dumps({"branch": "feat/x", "path": "/repo.feat-x"}),
                stderr="",
            )

        self.assertEqual(
            migrate.create_clean_worktree("/repo", "feat/x", run_wt=fake_wt),
            ("feat/x", "/repo.feat-x"),
        )
        self.assertEqual(
            recorded_cmds[-1],
            ["wt", "-C", "/repo", "switch", "--create", "feat/x", "--no-cd", "--format", "json"],
        )

    def test_create_clean_worktree_nonzero_exit_raises_without_touching_herdr(self):
        def failing_wt(cmd):
            return subprocess.CompletedProcess(
                cmd,
                1,
                stdout="",
                stderr="error: branch 'feat/x' already exists",
            )

        with patch.object(migrate, "run_herdr_json") as herdr_mock:
            with self.assertRaises(migrate.MigrationError) as ctx:
                migrate.create_clean_worktree("/repo", "feat/x", run_wt=failing_wt)
            self.assertIn("already exists", ctx.exception.message)
            herdr_mock.assert_not_called()

    def test_open_worktree_target_uses_root_pane_when_not_already_open(self):
        calls = []

        def fake_herdr(args):
            calls.append(list(args))
            return {
                "result": {
                    "already_open": False,
                    "workspace": {"workspace_id": "ws-new"},
                    "tab": {"tab_id": "tab-1"},
                    "root_pane": {"pane_id": "pane-new"},
                }
            }

        target = migrate.open_worktree_target("/repo.feat-x", "feat/x", run_herdr=fake_herdr)
        self.assertEqual(
            target,
            migrate.WorktreeTarget(
                branch="feat/x",
                path="/repo.feat-x",
                workspace_id="ws-new",
                tab_id="tab-1",
                pane_id="pane-new",
                opened_new_tab=False,
            ),
        )
        self.assertEqual(calls, [["worktree", "open", "--path", "/repo.feat-x", "--focus"]])

    def test_open_worktree_target_passes_cwd_when_repo_root_is_provided(self):
        calls = []

        def fake_herdr(args):
            calls.append(list(args))
            return {
                "result": {
                    "already_open": False,
                    "workspace": {"workspace_id": "ws-new"},
                    "tab": {"tab_id": "tab-1"},
                    "root_pane": {"pane_id": "pane-new"},
                }
            }

        target = migrate.open_worktree_target(
            "/repo.feat-x",
            "feat/x",
            repo_root="/repo",
            run_herdr=fake_herdr,
        )
        self.assertEqual(target.pane_id, "pane-new")
        self.assertEqual(
            calls,
            [["worktree", "open", "--cwd", "/repo", "--path", "/repo.feat-x", "--focus"]],
        )

    def test_open_worktree_target_opens_new_tab_when_already_open(self):
        calls = []

        def fake_herdr(args):
            calls.append(list(args))
            if args[:2] == ["worktree", "open"]:
                return {
                    "result": {
                        "already_open": True,
                        "workspace": {"workspace_id": "ws-existing"},
                        "tab": {"tab_id": "tab-old"},
                        "root_pane": {"pane_id": "pane-old"},
                    }
                }
            if args[:2] == ["tab", "create"]:
                return {
                    "result": {
                        "tab": {"tab_id": "tab-fresh"},
                        "root_pane": {"pane_id": "pane-fresh"},
                    }
                }
            raise AssertionError(f"Unexpected herdr call: {args}")

        target = migrate.open_worktree_target("/repo.feat-x", "feat/x", run_herdr=fake_herdr)
        self.assertEqual(
            target,
            migrate.WorktreeTarget(
                branch="feat/x",
                path="/repo.feat-x",
                workspace_id="ws-existing",
                tab_id="tab-fresh",
                pane_id="pane-fresh",
                opened_new_tab=True,
            ),
        )
        self.assertEqual(
            calls,
            [
                ["worktree", "open", "--path", "/repo.feat-x", "--focus"],
                ["tab", "create", "--workspace", "ws-existing", "--cwd", "/repo.feat-x", "--focus"],
            ],
        )

    def test_run_herdr_json_parses_success_and_structured_errors(self):
        ok_proc = subprocess.CompletedProcess(
            ["/bin/herdr", "api", "snapshot"],
            0,
            stdout=json.dumps({"result": {"snapshot": {"panes": []}}}),
            stderr="",
        )
        with patch.object(subprocess, "run", return_value=ok_proc) as run_mock:
            data = migrate.run_herdr_json(["api", "snapshot"], herdr_bin="/bin/herdr")
        self.assertEqual(data, {"result": {"snapshot": {"panes": []}}})
        self.assertEqual(run_mock.call_args.args[0], ["/bin/herdr", "api", "snapshot"])

        err_proc = subprocess.CompletedProcess(
            ["herdr", "pane", "close", "pane-1"],
            1,
            stdout="",
            stderr=json.dumps(
                {
                    "error": {
                        "code": "workspace_group_close_required",
                        "message": "pass --group to close linked worktrees",
                    }
                }
            ),
        )
        with patch.object(subprocess, "run", return_value=err_proc):
            with self.assertRaises(migrate.HerdrCommandError) as ctx:
                migrate.run_herdr_json(["pane", "close", "pane-1"])
        self.assertEqual(ctx.exception.code, "workspace_group_close_required")
        self.assertIn("--group", ctx.exception.message)

    def test_run_herdr_json_accepts_empty_stdout_and_rejects_malformed_stdout_on_exit_zero(self):
        for empty_stdout in ("", "  \n\t "):
            with self.subTest(stdout=empty_stdout):
                empty_proc = subprocess.CompletedProcess(
                    ["herdr", "pane", "send-text", "pane-1", "/exit"],
                    0,
                    stdout=empty_stdout,
                    stderr="",
                )
                with patch.object(subprocess, "run", return_value=empty_proc):
                    self.assertEqual(
                        migrate.run_herdr_json(["pane", "send-text", "pane-1", "/exit"]),
                        {},
                    )

        for bad_stdout in ("not-json", "[]"):
            with self.subTest(stdout=bad_stdout):
                bad_proc = subprocess.CompletedProcess(
                    ["herdr", "pane", "get", "pane-1"],
                    0,
                    stdout=bad_stdout,
                    stderr="",
                )
                with patch.object(subprocess, "run", return_value=bad_proc):
                    with self.assertRaises(migrate.HerdrCommandError):
                        migrate.run_herdr_json(["pane", "get", "pane-1"])


class FakeClock:
    def __init__(self, start=0.0):
        self.now = start

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class AgentHandoffAndCloseTest(unittest.TestCase):
    def _make_source(
        self,
        *,
        agent="codex",
        pane_id="pane-src",
        workspace_id="ws-src",
        session_id="sess-123",
        checkout_path="/repo",
    ):
        return migrate.SourceSession(
            pane_id=pane_id,
            workspace_id=workspace_id,
            agent=agent,
            session_id=session_id,
            status="idle",
            checkout_path=checkout_path,
        )

    def _make_target(
        self,
        *,
        branch="feat/clean",
        path="/repo.feat-clean",
        workspace_id="ws-wt",
        tab_id="tab-wt",
        pane_id="pane-wt",
    ):
        return migrate.WorktreeTarget(
            branch=branch,
            path=path,
            workspace_id=workspace_id,
            tab_id=tab_id,
            pane_id=pane_id,
            opened_new_tab=False,
        )

    def test_agent_instance_name_is_valid_and_unique_per_pane(self):
        pattern = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
        for agent in ("codex", "copilot", "agy"):
            for pane_id in (
                "pane-1",
                "Pane:42/Root",
                "pane-00000000-0000-0000-0000-000000000001",
                "pane-00000000-0000-0000-0000-000000000002",
                "!!!",
            ):
                name = migrate.agent_instance_name(agent, pane_id)
                self.assertRegex(name, pattern)

        long_a = migrate.agent_instance_name("codex", "pane-" + "0" * 30 + "1")
        long_b = migrate.agent_instance_name("codex", "pane-" + "0" * 30 + "2")
        self.assertNotEqual(long_a, long_b)

    def test_format_recovery_command_quotes_paths_and_session_ids(self):
        tricky_path = "/tmp/my repo/feat's $(touch pwn)"
        tricky_sid = "sid'$(touch pwn); echo bad"
        q_path = shlex.quote(tricky_path)
        q_sid = shlex.quote(tricky_sid)

        self.assertEqual(
            migrate.format_recovery_command("codex", tricky_path, tricky_sid),
            f"cd {q_path} && codex --no-daemon resume -C {q_path} {q_sid}",
        )
        self.assertEqual(
            migrate.format_recovery_command("copilot", tricky_path, tricky_sid),
            f"cd {q_path} && env COPILOT_DISABLE_RESUME_AUTO_CD=1 copilot --resume={q_sid}",
        )
        self.assertEqual(
            migrate.format_recovery_command("agy", tricky_path, tricky_sid),
            f"cd {q_path} && agy --conversation {q_sid}",
        )

    def test_full_handoff_for_all_three_agents(self):
        tricky_path = "/tmp/my repo/worktree $(safe)"
        tricky_sid = "sess'$(touch pwn)"

        for agent in ("codex", "copilot", "agy"):
            with self.subTest(agent=agent):
                calls = []
                clock = FakeClock()
                source_polls = 0
                target_polls = 0
                snapshot = make_snapshot(
                    pane_id="pane-src",
                    workspace_id="ws-src",
                    agent=agent,
                    session_id=tricky_sid,
                    status="idle",
                    checkout_path="/repo",
                )

                def fake_herdr(args):
                    nonlocal source_polls, target_polls
                    cmd = list(args)
                    calls.append(cmd)
                    if cmd == ["api", "snapshot"]:
                        return {"result": {"snapshot": snapshot}}
                    if cmd[:2] == ["worktree", "open"]:
                        return {
                            "result": {
                                "already_open": False,
                                "workspace": {"workspace_id": "ws-wt"},
                                "tab": {"tab_id": "tab-wt"},
                                "root_pane": {"pane_id": "pane-wt"},
                            }
                        }
                    if cmd[:2] == ["pane", "send-text"]:
                        return {"result": {"ok": True}}
                    if cmd[:2] == ["pane", "send-keys"]:
                        return {"result": {"ok": True}}
                    if cmd == ["pane", "get", "pane-src"]:
                        source_polls += 1
                        return {"result": {"pane": {"pane_id": "pane-src", "agent": agent if source_polls == 1 else None}}}
                    if cmd[:2] == ["agent", "start"]:
                        return {"result": {"ok": True}}
                    if cmd[:2] == ["pane", "run"]:
                        return {"result": {"ok": True}}
                    if cmd == ["pane", "get", "pane-wt"]:
                        target_polls += 1
                        if target_polls == 1:
                            return {"result": {"pane": {"pane_id": "pane-wt", "agent": None, "agent_status": None}}}
                        if target_polls == 2:
                            return {"result": {"pane": {"pane_id": "pane-wt", "agent": "copilot", "agent_status": "working"}}}
                        return {"result": {"pane": {"pane_id": "pane-wt", "agent": "copilot", "agent_status": "idle"}}}
                    if cmd == ["pane", "close", "pane-src"]:
                        return {"result": {"ok": True}}
                    if cmd == ["agent", "focus", "pane-wt"]:
                        return {"result": {"ok": True}}
                    raise AssertionError(f"Unexpected herdr call: {cmd}")

                def fake_wt(cmd):
                    return subprocess.CompletedProcess(
                        cmd,
                        0,
                        stdout=json.dumps({"branch": "feat/wt", "path": tricky_path}),
                        stderr="",
                    )

                answers = iter(["feat/wt"])
                out = io.StringIO()
                outcome = migrate.migrate_session(
                    env={"SOURCE_PANE_ID": "pane-src"},
                    run_herdr=fake_herdr,
                    run_wt=fake_wt,
                    git_toplevel_fn=lambda p: p,
                    branch_exists_fn=lambda _p, _b: False,
                    input_fn=lambda _: next(answers),
                    output_stream=out,
                    sleep_fn=clock.sleep,
                    monotonic_fn=clock.monotonic,
                )

                self.assertEqual(
                    outcome,
                    migrate.HandoffOutcome(
                        target=self._make_target(branch="feat/wt", path=tricky_path),
                        source_closed=True,
                        warning=None,
                    ),
                )

                self.assertIn(
                    ["worktree", "open", "--cwd", "/repo", "--path", tricky_path, "--focus"],
                    calls,
                )

                send_text_idx = calls.index(["pane", "send-text", "pane-src", "/exit"])
                send_enter_idx = calls.index(["pane", "send-keys", "pane-src", "enter"])
                self.assertLess(send_text_idx, send_enter_idx)

                if agent == "codex":
                    start_cmd = next(c for c in calls if c[:2] == ["agent", "start"])
                    self.assertEqual(
                        start_cmd,
                        [
                            "agent",
                            "start",
                            "codex-pane-wt",
                            "--kind",
                            "codex",
                            "--pane",
                            "pane-wt",
                            "--timeout",
                            "30000",
                            "--",
                            "--no-daemon",
                            "resume",
                            "-C",
                            tricky_path,
                            tricky_sid,
                        ],
                    )
                    ready_idx = calls.index(start_cmd)
                elif agent == "agy":
                    start_cmd = next(c for c in calls if c[:2] == ["agent", "start"])
                    self.assertEqual(
                        start_cmd,
                        [
                            "agent",
                            "start",
                            "agy-pane-wt",
                            "--kind",
                            "agy",
                            "--pane",
                            "pane-wt",
                            "--timeout",
                            "30000",
                            "--",
                            "--conversation",
                            tricky_sid,
                        ],
                    )
                    ready_idx = calls.index(start_cmd)
                else:
                    run_cmd = next(c for c in calls if c[:2] == ["pane", "run"])
                    self.assertEqual(
                        run_cmd,
                        [
                            "pane",
                            "run",
                            "pane-wt",
                            f"env COPILOT_DISABLE_RESUME_AUTO_CD=1 copilot --resume={shlex.quote(tricky_sid)}",
                        ],
                    )
                    self.assertEqual(
                        shlex.split(run_cmd[3]),
                        ["env", "COPILOT_DISABLE_RESUME_AUTO_CD=1", "copilot", f"--resume={tricky_sid}"],
                    )
                    ready_idx = max(i for i, c in enumerate(calls) if c == ["pane", "get", "pane-wt"])

                close_idx = calls.index(["pane", "close", "pane-src"])
                focus_idx = calls.index(["agent", "focus", "pane-wt"])
                self.assertLess(send_enter_idx, ready_idx)
                self.assertLess(ready_idx, close_idx)
                self.assertLess(close_idx, focus_idx)

    def test_migrate_from_linked_worktree_passes_repo_root_to_worktree_open(self):
        calls = []
        wt_cmds = []
        clock = FakeClock()
        snapshot = make_snapshot(
            pane_id="pane-src",
            workspace_id="ws-linked",
            agent="codex",
            session_id="sid-linked",
            status="idle",
            checkout_path="/repo.wt-1",
            repo_root="/repo",
        )

        def fake_herdr(args):
            cmd = list(args)
            calls.append(cmd)
            if cmd == ["api", "snapshot"]:
                return {"result": {"snapshot": snapshot}}
            if cmd[:2] == ["worktree", "open"]:
                return {
                    "result": {
                        "already_open": False,
                        "workspace": {"workspace_id": "ws-wt"},
                        "tab": {"tab_id": "tab-wt"},
                        "root_pane": {"pane_id": "pane-wt"},
                    }
                }
            if cmd == ["pane", "get", "pane-src"]:
                return {"result": {"pane": {"pane_id": "pane-src", "agent": None}}}
            return {"result": {"ok": True}}

        def fake_wt(cmd):
            wt_cmds.append(list(cmd))
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=json.dumps({"branch": "feat/wt2", "path": "/repo.feat-wt2"}),
                stderr="",
            )

        answers = iter(["feat/wt2"])
        outcome = migrate.migrate_session(
            env={"SOURCE_PANE_ID": "pane-src"},
            run_herdr=fake_herdr,
            run_wt=fake_wt,
            git_toplevel_fn=lambda p: p,
            branch_exists_fn=lambda _p, _b: False,
            input_fn=lambda _: next(answers),
            output_stream=io.StringIO(),
            sleep_fn=clock.sleep,
            monotonic_fn=clock.monotonic,
        )

        self.assertEqual(outcome.target.path, "/repo.feat-wt2")
        self.assertTrue(outcome.source_closed)
        self.assertEqual(wt_cmds[0][:3], ["wt", "-C", "/repo.wt-1"])
        self.assertIn(
            ["worktree", "open", "--cwd", "/repo", "--path", "/repo.feat-wt2", "--focus"],
            calls,
        )

    def test_start_target_agent_codex_accepts_blocked_on_agent_not_ready_and_rejects_unstarted(self):
        source = self._make_source(agent="codex", session_id="sid-trust")
        target = self._make_target(path="/repo.feat-trust")
        expected_recovery = migrate.format_recovery_command("codex", target.path, source.session_id)

        blocked_calls = []

        def fake_herdr_blocked(args):
            cmd = list(args)
            blocked_calls.append(cmd)
            if cmd[:2] == ["agent", "start"]:
                raise migrate.HerdrCommandError(
                    "agent did not become ready before timeout",
                    code="agent_not_ready",
                )
            if cmd == ["pane", "get", target.pane_id]:
                return {
                    "result": {
                        "pane": {
                            "pane_id": target.pane_id,
                            "agent": "codex",
                            "agent_status": "blocked",
                        }
                    }
                }
            raise AssertionError(f"Unexpected herdr call: {cmd}")

        migrate.start_target_agent(source, target, run_herdr=fake_herdr_blocked)
        self.assertEqual(blocked_calls[-1], ["pane", "get", target.pane_id])
        self.assertFalse(
            any(c[:2] in (["pane", "send-text"], ["pane", "send-keys"], ["agent", "send-keys"]) for c in blocked_calls)
        )

        failing_cases = [
            ("missing_agent", {"pane_id": target.pane_id, "agent": None, "agent_status": None}),
            ("unknown_status", {"pane_id": target.pane_id, "agent": "codex", "agent_status": "unknown"}),
            ("wrong_agent", {"pane_id": target.pane_id, "agent": "agy", "agent_status": "blocked"}),
            ("pane_get_error", None),
        ]
        for case_name, pane_payload in failing_cases:
            with self.subTest(case=case_name):
                def fake_herdr_fail(args, payload=pane_payload):
                    cmd = list(args)
                    if cmd[:2] == ["agent", "start"]:
                        raise migrate.HerdrCommandError(
                            "agent did not become ready",
                            code="agent_not_ready",
                        )
                    if cmd == ["pane", "get", target.pane_id]:
                        if payload is None:
                            raise migrate.HerdrCommandError("pane gone", code="pane_not_found")
                        return {"result": {"pane": payload}}
                    raise AssertionError(f"Unexpected herdr call: {cmd}")

                with self.assertRaises(migrate.MigrationError) as ctx:
                    migrate.start_target_agent(source, target, run_herdr=fake_herdr_fail)
                self.assertEqual(ctx.exception.recovery_command, expected_recovery)

    def test_copilot_blocked_target_completes_handoff_while_blocked_source_is_rejected(self):
        blocked_source_snapshot = make_snapshot(
            pane_id="pane-src",
            workspace_id="ws-src",
            agent="copilot",
            session_id="cop-blocked",
            status="blocked",
            checkout_path="/repo",
        )
        with self.assertRaises(migrate.MigrationError):
            migrate.resolve_source_session(
                blocked_source_snapshot,
                "pane-src",
                git_toplevel_fn=lambda p: p,
            )

        calls = []
        clock = FakeClock()
        target_polls = 0
        snapshot = make_snapshot(
            pane_id="pane-src",
            workspace_id="ws-src",
            agent="copilot",
            session_id="cop-trust",
            status="idle",
            checkout_path="/repo",
        )

        def fake_herdr(args):
            nonlocal target_polls
            cmd = list(args)
            calls.append(cmd)
            if cmd == ["api", "snapshot"]:
                return {"result": {"snapshot": snapshot}}
            if cmd[:2] == ["worktree", "open"]:
                return {
                    "result": {
                        "already_open": False,
                        "workspace": {"workspace_id": "ws-wt"},
                        "tab": {"tab_id": "tab-wt"},
                        "root_pane": {"pane_id": "pane-wt"},
                    }
                }
            if cmd == ["pane", "get", "pane-src"]:
                return {"result": {"pane": {"pane_id": "pane-src", "agent": None}}}
            if cmd == ["pane", "get", "pane-wt"]:
                target_polls += 1
                if target_polls == 1:
                    return {"result": {"pane": {"pane_id": "pane-wt", "agent": None, "agent_status": None}}}
                if target_polls == 2:
                    return {"result": {"pane": {"pane_id": "pane-wt", "agent": "copilot", "agent_status": "working"}}}
                return {"result": {"pane": {"pane_id": "pane-wt", "agent": "copilot", "agent_status": "blocked"}}}
            return {"result": {"ok": True}}

        def fake_wt(cmd):
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=json.dumps({"branch": "feat/cop", "path": "/repo.feat-cop"}),
                stderr="",
            )

        answers = iter(["feat/cop"])
        outcome = migrate.migrate_session(
            env={"SOURCE_PANE_ID": "pane-src"},
            run_herdr=fake_herdr,
            run_wt=fake_wt,
            git_toplevel_fn=lambda p: p,
            branch_exists_fn=lambda _p, _b: False,
            input_fn=lambda _: next(answers),
            output_stream=io.StringIO(),
            sleep_fn=clock.sleep,
            monotonic_fn=clock.monotonic,
        )

        self.assertEqual(
            outcome,
            migrate.HandoffOutcome(
                target=self._make_target(branch="feat/cop", path="/repo.feat-cop"),
                source_closed=True,
                warning=None,
            ),
        )
        close_idx = calls.index(["pane", "close", "pane-src"])
        focus_idx = calls.index(["agent", "focus", "pane-wt"])
        self.assertLess(close_idx, focus_idx)
        self.assertFalse(
            any(
                len(c) >= 3 and c[2] == "pane-wt" and c[:2] in (["pane", "send-text"], ["pane", "send-keys"], ["agent", "send-keys"])
                for c in calls
            )
        )

    def test_codex_sends_ctrl_c_fallback_once_past_half_timeout(self):
        source = self._make_source(agent="codex")
        clock = FakeClock()
        calls = []
        fallback_received = False

        def fake_herdr(args):
            nonlocal fallback_received
            cmd = list(args)
            calls.append(cmd)
            if cmd == ["agent", "send-keys", "pane-src", "ctrl+c"]:
                fallback_received = True
                return {"result": {"ok": True}}
            if cmd == ["pane", "get", "pane-src"]:
                return {
                    "result": {
                        "pane": {
                            "pane_id": "pane-src",
                            "agent": None if fallback_received else "codex",
                        }
                    }
                }
            return {"result": {"ok": True}}

        migrate.stop_source_agent(
            source,
            run_herdr=fake_herdr,
            timeout=2.0,
            poll_interval=0.5,
            sleep_fn=clock.sleep,
            monotonic_fn=clock.monotonic,
        )

        fallback_calls = [c for c in calls if c[:2] == ["agent", "send-keys"]]
        self.assertEqual(fallback_calls, [["agent", "send-keys", "pane-src", "ctrl+c"]])

    def test_source_exit_timeout_aborts_before_starting_target_or_closing_source(self):
        clock = FakeClock()
        calls = []
        snapshot = make_snapshot(
            pane_id="pane-src",
            workspace_id="ws-src",
            agent="copilot",
            session_id="cop-1",
            status="idle",
            checkout_path="/repo",
        )

        def fake_herdr(args):
            cmd = list(args)
            calls.append(cmd)
            if cmd == ["api", "snapshot"]:
                return {"result": {"snapshot": snapshot}}
            if cmd[:2] == ["worktree", "open"]:
                return {
                    "result": {
                        "already_open": False,
                        "workspace": {"workspace_id": "ws-wt"},
                        "tab": {"tab_id": "tab-wt"},
                        "root_pane": {"pane_id": "pane-wt"},
                    }
                }
            if cmd == ["pane", "get", "pane-src"]:
                return {"result": {"pane": {"pane_id": "pane-src", "agent": "copilot"}}}
            return {"result": {"ok": True}}

        def fake_wt(cmd):
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=json.dumps({"branch": "feat/wt", "path": "/repo.feat-wt"}),
                stderr="",
            )

        answers = iter(["feat/wt"])
        with self.assertRaises(migrate.MigrationError):
            migrate.migrate_session(
                env={"SOURCE_PANE_ID": "pane-src"},
                run_herdr=fake_herdr,
                run_wt=fake_wt,
                git_toplevel_fn=lambda p: p,
                branch_exists_fn=lambda _p, _b: False,
                input_fn=lambda _: next(answers),
                output_stream=io.StringIO(),
                stop_timeout=1.0,
                poll_interval=0.5,
                sleep_fn=clock.sleep,
                monotonic_fn=clock.monotonic,
            )

        self.assertFalse(any(c[:2] == ["agent", "send-keys"] for c in calls))
        self.assertFalse(any(c[:2] == ["agent", "start"] for c in calls))
        self.assertFalse(any(c[:2] == ["pane", "run"] for c in calls))
        self.assertFalse(any(c[:2] == ["pane", "close"] for c in calls))

    def test_start_target_agent_uses_subprocess_timeout_larger_than_herdr_timeout(self):
        source = self._make_source(agent="codex")
        target = self._make_target()
        with patch.object(migrate, "run_herdr_json", return_value={"result": {"ok": True}}) as mock_run:
            migrate.start_target_agent(source, target, timeout=25.0)
        self.assertGreater(mock_run.call_args.kwargs["timeout"], 25.0)
        self.assertIn("25000", mock_run.call_args.args[0])

    def test_target_startup_failure_preserves_source_pane_and_prints_recovery_command(self):
        tricky_path = "/tmp/my repo/wt"
        tricky_sid = "sid'123"

        expected_recoveries = {
            "codex": f"cd {shlex.quote(tricky_path)} && codex --no-daemon resume -C {shlex.quote(tricky_path)} {shlex.quote(tricky_sid)}",
            "agy": f"cd {shlex.quote(tricky_path)} && agy --conversation {shlex.quote(tricky_sid)}",
            "copilot": f"cd {shlex.quote(tricky_path)} && env COPILOT_DISABLE_RESUME_AUTO_CD=1 copilot --resume={shlex.quote(tricky_sid)}",
        }

        for agent, expected_recovery in expected_recoveries.items():
            with self.subTest(agent=agent):
                clock = FakeClock()
                calls = []
                prompts = []
                snapshot = make_snapshot(
                    pane_id="pane-src",
                    workspace_id="ws-src",
                    agent=agent,
                    session_id=tricky_sid,
                    status="idle",
                    checkout_path="/repo",
                )

                def fake_herdr(args):
                    cmd = list(args)
                    calls.append(cmd)
                    if cmd == ["api", "snapshot"]:
                        return {"result": {"snapshot": snapshot}}
                    if cmd[:2] == ["worktree", "open"]:
                        return {
                            "result": {
                                "already_open": False,
                                "workspace": {"workspace_id": "ws-wt"},
                                "tab": {"tab_id": "tab-wt"},
                                "root_pane": {"pane_id": "pane-wt"},
                            }
                        }
                    if cmd == ["pane", "get", "pane-src"]:
                        return {"result": {"pane": {"pane_id": "pane-src", "agent": None}}}
                    if cmd[:2] == ["agent", "start"]:
                        raise migrate.HerdrCommandError("agent failed to become ready")
                    if cmd[:2] == ["pane", "run"]:
                        return {"result": {"ok": True}}
                    if cmd == ["pane", "get", "pane-wt"]:
                        return {"result": {"pane": {"pane_id": "pane-wt", "agent": None, "agent_status": None}}}
                    return {"result": {"ok": True}}

                def fake_wt(cmd):
                    return subprocess.CompletedProcess(
                        cmd,
                        0,
                        stdout=json.dumps({"branch": "feat/wt", "path": tricky_path}),
                        stderr="",
                    )

                responses = iter(["feat/wt", ""])

                def fake_input(prompt):
                    prompts.append(prompt)
                    return next(responses)

                out = io.StringIO()
                code = migrate.run_overlay(
                    env={"SOURCE_PANE_ID": "pane-src"},
                    run_herdr=fake_herdr,
                    run_wt=fake_wt,
                    git_toplevel_fn=lambda p: p,
                    branch_exists_fn=lambda _p, _b: False,
                    input_fn=fake_input,
                    output_stream=out,
                    start_timeout=1.0,
                    poll_interval=0.5,
                    sleep_fn=clock.sleep,
                    monotonic_fn=clock.monotonic,
                )

                self.assertEqual(code, 1)
                self.assertFalse(any(c[:2] == ["pane", "close"] for c in calls))
                self.assertIn(f"Manual recovery: {expected_recovery}", out.getvalue())
                self.assertEqual(prompts[-1], "Press Enter to close...")

    def test_workspace_group_close_required_is_non_fatal_without_group_flag(self):
        self.assertTrue(
            migrate.is_workspace_group_close_error(
                migrate.HerdrCommandError("needs group", code="workspace_group_close_required")
            )
        )
        self.assertTrue(
            migrate.is_workspace_group_close_error(
                migrate.HerdrCommandError("error: workspace_group_close_required")
            )
        )
        self.assertFalse(
            migrate.is_workspace_group_close_error(
                migrate.HerdrCommandError("pane not found", code="pane_not_found")
            )
        )

        with self.assertRaises(migrate.HerdrCommandError):
            migrate.close_source_pane(
                self._make_source(),
                self._make_target(),
                run_herdr=lambda _args: (_ for _ in ()).throw(
                    migrate.HerdrCommandError("pane missing", code="pane_not_found")
                ),
            )

        clock = FakeClock()
        calls = []
        prompts = []
        snapshot = make_snapshot(
            pane_id="pane-src",
            workspace_id="ws-src",
            agent="codex",
            session_id="sid-grp",
            status="idle",
            checkout_path="/repo",
        )

        def fake_herdr(args):
            cmd = list(args)
            calls.append(cmd)
            if cmd == ["api", "snapshot"]:
                return {"result": {"snapshot": snapshot}}
            if cmd[:2] == ["worktree", "open"]:
                return {
                    "result": {
                        "already_open": False,
                        "workspace": {"workspace_id": "ws-wt"},
                        "tab": {"tab_id": "tab-wt"},
                        "root_pane": {"pane_id": "pane-wt"},
                    }
                }
            if cmd == ["pane", "get", "pane-src"]:
                return {"result": {"pane": {"pane_id": "pane-src", "agent": None}}}
            if cmd == ["pane", "close", "pane-src"]:
                raise migrate.HerdrCommandError(
                    "pass --group to close linked worktrees",
                    code="workspace_group_close_required",
                )
            if cmd == ["agent", "focus", "pane-wt"]:
                raise migrate.HerdrCommandError("agent focus unavailable")
            if cmd == ["tab", "focus", "tab-wt"]:
                return {"result": {"ok": True}}
            return {"result": {"ok": True}}

        def fake_wt(cmd):
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=json.dumps({"branch": "feat/wt", "path": "/repo.feat-wt"}),
                stderr="",
            )

        responses = iter(["feat/wt", ""])

        def fake_input(prompt):
            prompts.append(prompt)
            return next(responses)

        out = io.StringIO()
        code = migrate.run_overlay(
            env={"SOURCE_PANE_ID": "pane-src"},
            run_herdr=fake_herdr,
            run_wt=fake_wt,
            git_toplevel_fn=lambda p: p,
            branch_exists_fn=lambda _p, _b: False,
            input_fn=fake_input,
            output_stream=out,
            sleep_fn=clock.sleep,
            monotonic_fn=clock.monotonic,
        )

        self.assertEqual(code, 0)
        close_calls = [c for c in calls if c[:2] == ["pane", "close"]]
        self.assertEqual(close_calls, [["pane", "close", "pane-src"]])
        self.assertFalse(any("--group" in c for c in calls))
        self.assertIn(["agent", "focus", "pane-wt"], calls)
        self.assertIn(["tab", "focus", "tab-wt"], calls)
        self.assertIn("Warning:", out.getvalue())
        self.assertIn("linked worktrees", out.getvalue())
        self.assertEqual(prompts[-1], "Press Enter to close...")

    def test_close_source_pane_handles_worktree_group_confirmation_error_non_fatally(self):
        source = self._make_source()
        target = self._make_target()
        calls = []

        def fake_herdr_worktree_group(args):
            cmd = list(args)
            calls.append(cmd)
            if cmd == ["pane", "close", source.pane_id]:
                raise migrate.HerdrCommandError(
                    "closing this pane would close a worktree group",
                    code="confirmation_required",
                )
            if cmd == ["agent", "focus", target.pane_id]:
                return {"result": {"ok": True}}
            raise AssertionError(f"Unexpected herdr call: {cmd}")

        outcome = migrate.close_source_pane(source, target, run_herdr=fake_herdr_worktree_group)
        self.assertEqual(outcome.target, target)
        self.assertFalse(outcome.source_closed)
        self.assertIsNotNone(outcome.warning)
        self.assertIn("linked worktrees", outcome.warning)
        self.assertEqual(
            calls,
            [
                ["pane", "close", source.pane_id],
                ["agent", "focus", target.pane_id],
            ],
        )

        unrelated_calls = []

        def fake_herdr_other_confirmation(args):
            cmd = list(args)
            unrelated_calls.append(cmd)
            raise migrate.HerdrCommandError(
                "confirm closing running process",
                code="confirmation_required",
            )

        with self.assertRaises(migrate.HerdrCommandError) as ctx:
            migrate.close_source_pane(source, target, run_herdr=fake_herdr_other_confirmation)
        self.assertEqual(ctx.exception.code, "confirmation_required")
        self.assertEqual(unrelated_calls, [["pane", "close", source.pane_id]])

    def test_run_action_captures_focused_pane_from_context_and_snapshot_fallback(self):
        ctx_calls = []

        def fake_herdr_ctx(args):
            ctx_calls.append(list(args))
            return {"result": {"ok": True}}

        rc = migrate.run_action(
            env={"HERDR_PLUGIN_CONTEXT_JSON": json.dumps({"focused_pane_id": "pane-42"})},
            run_herdr=fake_herdr_ctx,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(
            ctx_calls,
            [
                [
                    "plugin",
                    "pane",
                    "open",
                    "--plugin",
                    "session-to-worktree",
                    "--entrypoint",
                    "migrate",
                    "--placement",
                    "overlay",
                    "--focus",
                    "--env",
                    "SOURCE_PANE_ID=pane-42",
                ]
            ],
        )

        snap_calls = []

        def fake_herdr_snap(args):
            cmd = list(args)
            snap_calls.append(cmd)
            if cmd == ["api", "snapshot"]:
                return {"result": {"snapshot": {"focused_pane_id": "pane-99"}}}
            return {"result": {"ok": True}}

        rc_snap = migrate.run_action(env={}, run_herdr=fake_herdr_snap)
        self.assertEqual(rc_snap, 0)
        self.assertEqual(
            snap_calls,
            [
                ["api", "snapshot"],
                [
                    "plugin",
                    "pane",
                    "open",
                    "--plugin",
                    "session-to-worktree",
                    "--entrypoint",
                    "migrate",
                    "--placement",
                    "overlay",
                    "--focus",
                    "--env",
                    "SOURCE_PANE_ID=pane-99",
                ],
            ],
        )

    def test_migrate_accepts_suggested_branch_on_enter_and_preserves_explicit_existing_branch(self):
        snapshot = make_snapshot(
            pane_id="pane-src",
            workspace_id="ws-src",
            agent="codex",
            session_id="abc123def",
            status="idle",
            checkout_path="/repo",
            label="Fix login timeout | repo",
        )

        def run_case(user_input, existing_branches):
            wt_cmds = []
            prompts = []
            clock = FakeClock()

            def fake_herdr(args):
                cmd = list(args)
                if cmd == ["api", "snapshot"]:
                    return {"result": {"snapshot": snapshot}}
                if cmd[:2] == ["worktree", "open"]:
                    return {
                        "result": {
                            "already_open": False,
                            "workspace": {"workspace_id": "ws-wt"},
                            "tab": {"tab_id": "tab-wt"},
                            "root_pane": {"pane_id": "pane-wt"},
                        }
                    }
                if cmd == ["pane", "get", "pane-src"]:
                    return {"result": {"pane": {"pane_id": "pane-src", "agent": None}}}
                return {"result": {"ok": True}}

            def fake_wt(cmd):
                wt_cmds.append(list(cmd))
                branch = cmd[cmd.index("--create") + 1]
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=json.dumps({"branch": branch, "path": f"/repo.{branch.replace('/', '-')}"}),
                    stderr="",
                )

            def fake_input(prompt):
                prompts.append(prompt)
                return user_input

            outcome = migrate.migrate_session(
                env={"SOURCE_PANE_ID": "pane-src"},
                run_herdr=fake_herdr,
                run_wt=fake_wt,
                git_toplevel_fn=lambda p: p,
                branch_exists_fn=lambda _p, b: b in existing_branches,
                input_fn=fake_input,
                output_stream=io.StringIO(),
                sleep_fn=clock.sleep,
                monotonic_fn=clock.monotonic,
            )
            return outcome, prompts, wt_cmds

        outcome_default, prompts_default, wt_cmds_default = run_case("", set())
        self.assertEqual(outcome_default.target.branch, "fix/login-timeout")
        self.assertEqual(
            prompts_default,
            ["Branch name [fix/login-timeout] (Enter to accept, Ctrl+C to cancel): "],
        )
        self.assertEqual(
            wt_cmds_default,
            [["wt", "-C", "/repo", "switch", "--create", "fix/login-timeout", "--no-cd", "--format", "json"]],
        )

        outcome_explicit, prompts_explicit, wt_cmds_explicit = run_case(
            "existing/branch",
            {"existing/branch", "fix/login-timeout"},
        )
        self.assertEqual(outcome_explicit.target.branch, "existing/branch")
        self.assertEqual(
            prompts_explicit,
            ["Branch name [fix/login-timeout-abc123] (Enter to accept, Ctrl+C to cancel): "],
        )
        self.assertEqual(
            wt_cmds_explicit,
            [["wt", "-C", "/repo", "switch", "--create", "existing/branch", "--no-cd", "--format", "json"]],
        )

    def test_run_overlay_cancellation_exits_cleanly_without_waiting(self):
        snapshot = make_snapshot(
            pane_id="pane-src",
            workspace_id="ws-src",
            agent="codex",
            session_id="sid-1",
            status="idle",
            checkout_path="/repo",
            label="Fix crash",
        )
        for exc_type in (KeyboardInterrupt, EOFError):
            with self.subTest(exc_type=exc_type.__name__):
                prompts = []
                calls = []

                def fake_herdr(args):
                    cmd = list(args)
                    calls.append(cmd)
                    if cmd == ["api", "snapshot"]:
                        return {"result": {"snapshot": snapshot}}
                    raise AssertionError(f"Unexpected herdr call after cancel: {cmd}")

                def fake_input(prompt):
                    prompts.append(prompt)
                    raise exc_type()

                with patch.object(migrate, "create_clean_worktree") as wt_mock:
                    rc = migrate.run_overlay(
                        env={"SOURCE_PANE_ID": "pane-src"},
                        run_herdr=fake_herdr,
                        git_toplevel_fn=lambda p: p,
                        branch_exists_fn=lambda _p, _b: False,
                        input_fn=fake_input,
                        output_stream=io.StringIO(),
                    )

                self.assertEqual(rc, 0)
                wt_mock.assert_not_called()
                self.assertEqual(
                    prompts,
                    ["Branch name [fix/crash] (Enter to accept, Ctrl+C to cancel): "],
                )
                self.assertEqual(calls, [["api", "snapshot"]])

    def test_main_dispatches_action_and_run_commands(self):
        with patch.object(migrate, "run_action", return_value=0) as action_mock:
            self.assertEqual(migrate.main(["action"]), 0)
            action_mock.assert_called_once_with()

        with patch.object(migrate, "run_overlay", return_value=0) as run_mock:
            self.assertEqual(migrate.main(["run"]), 0)
            self.assertEqual(migrate.main([]), 0)
            self.assertEqual(run_mock.call_count, 2)


class PluginManifestAndConfigWiringTest(unittest.TestCase):
    def setUp(self):
        if tomllib is None:
            self.skipTest("tomllib requires Python 3.11+")

    def test_plugin_manifest_declares_action_and_overlay_pane(self):
        manifest_path = ROOT / "herdr_config/session-to-worktree/herdr-plugin.toml"
        with manifest_path.open("rb") as fh:
            manifest = tomllib.load(fh)

        self.assertEqual(manifest["id"], "session-to-worktree")
        self.assertEqual(manifest["name"], "Session to Worktree")
        self.assertEqual(manifest["min_herdr_version"], "0.9.5")
        self.assertEqual(manifest["platforms"], ["macos", "linux"])

        actions = {action["id"]: action for action in manifest.get("actions", [])}
        self.assertIn("move", actions)
        self.assertEqual(actions["move"]["contexts"], ["global", "pane"])
        self.assertEqual(actions["move"]["command"], ["python3", "migrate.py", "action"])

        panes = {pane["id"]: pane for pane in manifest.get("panes", [])}
        self.assertIn("migrate", panes)
        self.assertEqual(panes["migrate"]["placement"], "overlay")
        self.assertEqual(panes["migrate"]["command"], ["python3", "migrate.py", "run"])

    def test_herdr_config_binds_prefix_shift_s_to_plugin_action(self):
        config_path = ROOT / "herdr_config/config.toml"
        with config_path.open("rb") as fh:
            config = tomllib.load(fh)

        commands = config.get("keys", {}).get("command", [])
        matching = [
            entry
            for entry in commands
            if entry.get("key") == "prefix+shift+s"
            and entry.get("type") == "plugin_action"
            and entry.get("command") == "session-to-worktree.move"
        ]
        self.assertEqual(len(matching), 1)


if __name__ == "__main__":
    unittest.main()
