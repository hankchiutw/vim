import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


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


if __name__ == "__main__":
    unittest.main()
