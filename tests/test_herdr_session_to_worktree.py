import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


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


if __name__ == "__main__":
    unittest.main()
