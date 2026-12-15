import runpy
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "herdr_config/session-status/sessions.py"
changes = runpy.run_path(str(SCRIPT))["changes"]


class SessionStatusTest(unittest.TestCase):
    def test_idle_agy_session_without_subagents(self):
        snapshot = {
            "agents": [{"workspace_id": "w1", "agent": "agy", "agent_status": "idle"}],
            "workspaces": [{"workspace_id": "w1", "worktree": None}],
        }
        self.assertEqual(dict(changes(snapshot)), {"w1": ["--token", "agent_sessions=♒🌑"]})

    def test_nested_color_icons_leave_room_for_the_subagent_count(self):
        snapshot = {
            "agents": [
                {"workspace_id": "w", "agent": tool, "agent_status": "working"}
                for tool in ("codex", "codex", "copilot", "agy")
            ],
            "workspaces": [{"workspace_id": "w", "worktree": {"is_linked_worktree": True},
                            "tokens": {"agy_subagents": "+12"}}],
        }
        self.assertEqual(dict(changes(snapshot))["w"],
                         ["--token", "agent_sessions=♓🌓2♑🌓♒🌓"])
        snapshot["workspaces"][0]["worktree"] = None
        self.assertEqual(dict(changes(snapshot))["w"],
                         ["--token", "agent_sessions=♓🌓2 ♑🌓 ♒🌓"])

    def test_states_stay_in_their_workspace_and_only_changed_rows_are_written(self):
        snapshot = {
            "agents": [
                {"workspace_id": "parent", "agent": "codex", "agent_status": "done"},
                {"workspace_id": "child", "agent": "codex", "agent_status": "working"},
                {"workspace_id": "child", "agent": "codex", "agent_status": "working"},
                {"workspace_id": "child", "agent": "codex", "agent_status": "blocked"},
                {"workspace_id": "child", "agent": "copilot", "agent_status": "idle"},
                {"workspace_id": "child", "agent": "copilot", "agent_status": "unknown"},
                {"workspace_id": "child", "agent": "agy", "agent_status": "working"},
            ],
            "workspaces": [
                {"workspace_id": "parent", "tokens": {"agent_sessions": "♓🌕"}},
                {"workspace_id": "child", "tokens": {"agent_sessions": "\ue021🌓", "topic": "review"}},
                {"workspace_id": "empty", "tokens": {"agent_sessions": "\ue011🌕", "agy_subagents": "+2"}},
            ],
        }
        self.assertEqual(dict(changes(snapshot)), {
            "child": ["--token", "agent_sessions=♓✋🌓2♑❓🌑♒🌓"],
            "empty": ["--clear-token", "agent_sessions"],
        })
        snapshot["workspaces"][1]["worktree"] = {"is_linked_worktree": True}
        self.assertEqual(dict(changes(snapshot))["child"],
                         ["--token", "agent_sessions=♓✋♑❓♒🌓"])
