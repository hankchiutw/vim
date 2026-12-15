import sys
import unittest
from collections import Counter
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "herdr_config/session-status"))
import display
from sessions import changes
sys.path.pop(0)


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


NOW = 1000000


def source(mr="!421 🟡 CI Running", subagents=""):
    return {"gitlab_mr": mr, "gitlab_mr_expires_at_ms": str(NOW + 180000),
            "agy_subagents": subagents, "agy_subagents_expires_at_ms": str(NOW + 900000)}


class DisplayTest(unittest.TestCase):
    def render(self, counts=None, nested=True, tokens=None, now=NOW):
        return display.display(Counter(counts or {}), nested, source() if tokens is None else tokens, now)

    def test_all_seven_states_and_mr_only_alignment(self):
        for label, icon in [("📝 Draft", "📝"), ("⚠️ Conflict", "💥"), ("🔴 CI Failed", "❌"),
                            ("🟡 CI Running", "⏳"), ("🟢 Ready", "✅"), ("⚪ Open", "👀"), ("🟣 Merged", "🔀")]:
            for nested, budget in [(True, 18), (False, 23)]:
                with self.subTest(label=label, nested=nested):
                    text, deadline = self.render(nested=nested, tokens=source("!421 " + label))["space_status"]
                    self.assertEqual(text, "⠀" + " " * (budget - 8) + "!421 " + icon)
                    self.assertEqual(display.cells(text), budget)
                    self.assertEqual(deadline, NOW + 180000)
                    self.assertEqual(text.strip(), text)

    def test_exact_full_compact_and_one_cell_overflow(self):
        counts = {("codex", "working"): 2, ("agy", "idle"): 1}
        tokens = source("!1234 🟡 CI Running")
        self.assertEqual(self.render(counts, tokens=tokens)["space_status"][0], "♓🌓2♒🌑 !1234 ⏳")
        counts["agy", "idle"] = 2
        self.assertEqual(self.render(counts, tokens=tokens)["space_status"][0], "♓🌓2♒🌑2 !1234⏳")
        tokens["gitlab_mr"] = "!12345 🟡 CI Running"
        self.assertEqual(self.render(counts, tokens=tokens)["space_status"][0], "♓🌓2♒🌑2!12345⏳")
        tokens["gitlab_mr"] = "!123456 🟡 CI Running"
        self.assertEqual(self.render(counts, tokens=tokens)["space_status"][0], "♓🌓2 ♒🌑2     ⏳")

    def test_mr_alone_exactly_fills_the_row(self):
        tokens = source("!12345678901234 🟡 CI Running")
        self.assertEqual(self.render(tokens=tokens)["space_status"][0], "!12345678901234 ⏳")

    def test_crowded_examples_and_restoration(self):
        counts = {("codex", "working"): 2, ("copilot", "idle"): 1, ("agy", "working"): 1}
        self.assertEqual(self.render(counts, tokens=source(subagents="+12"))["space_status"][0],
                         "♓🌓2♑🌑♒🌓+12⏳")
        self.assertEqual(self.render(counts, nested=False, tokens=source(subagents="+12"))["space_status"][0],
                         "♓🌓2♑🌑♒🌓+12 !421⏳")
        self.assertEqual(self.render({("codex", "working"): 1})["space_status"][0],
                         "♓🌓       !421 ⏳")

    def test_icon_only_restores_partial_activity_gaps(self):
        counts = {("codex", "working"): 2, ("copilot", "idle"): 1, ("agy", "working"): 1}
        text = self.render(counts, tokens=source("!123456789 🟡 CI Running", "+1"))["space_status"][0]
        self.assertEqual(text, "♓🌓2 ♑🌑♒🌓+1⏳")

    def test_activity_agy_and_empty_keep_independent_tokens(self):
        counts = {("agy", "idle"): 1, ("copilot", "done"): 2, ("codex", "blocked"): 1}
        self.assertEqual(self.render(counts, nested=False, tokens={}), {
            "space_status": ("♓✋ ♑🌕2 ♒🌑", None), "space_subagents": ("", None)})
        self.assertEqual(self.render(tokens=source("", "+12")), {
            "space_status": ("", None), "space_subagents": ("+12", NOW + 900000)})
        self.assertEqual(self.render(tokens={}), {"space_status": ("", None), "space_subagents": ("", None)})
        mixed = self.render(counts, tokens=source("", "+12"))
        self.assertLessEqual(display.cells(mixed["space_status"][0]) + 3 + 3, 18)
        self.assertIsNone(mixed["space_status"][1])

    def test_invalid_tokens_are_never_copied(self):
        invalid = ["!0 🟡 CI Running", "!421 arbitrary", "!421 🟡 CI Running\n", "\x1b[31m!421 🟡 CI Running",
                   "!١ 🟡 CI Running", "!421 🟡 CI Running private-project", "!421\t🟡 CI Running"]
        for value in invalid:
            self.assertEqual(self.render(tokens=source(value))["space_status"], ("", None))
        for value in ["+0", "+01", "1", "+-1", "+١", "+1\n", "+2 private"]:
            self.assertEqual(self.render(tokens=source("", value))["space_subagents"], ("", None))

    def test_invalid_deadlines_leave_activity_intact(self):
        for value in [None, "", "bad", "1.0", str(NOW), str(NOW - 1), str(NOW + 180001), 123, "9" * 100]:
            tokens = source()
            tokens["gitlab_mr_expires_at_ms"] = value
            self.assertEqual(self.render({("codex", "working"): 1}, tokens=tokens)["space_status"], ("♓🌓", None))

    def test_deadlines_never_extend_with_unrelated_updates(self):
        tokens = source(subagents="+2")
        for seconds in (0, 60, 179):
            result = self.render({("codex", "working"): seconds + 1}, tokens=tokens, now=NOW + seconds * 1000)
            self.assertEqual(result["space_status"][1], NOW + 180000)
        expired = self.render({("codex", "working"): 1}, tokens=tokens, now=NOW + 180000)
        self.assertEqual(expired, {"space_status": ("♓🌓", None), "space_subagents": ("+2", NOW + 900000)})
        for seconds in (800, 899):
            tokens["gitlab_mr_expires_at_ms"] = str(NOW + seconds * 1000 + 180000)
            self.assertEqual(self.render(tokens=tokens, now=NOW + seconds * 1000)["space_status"][1], NOW + 900000)
        expired = self.render(tokens=tokens, now=NOW + 900000)
        self.assertNotIn("+2", expired["space_status"][0])

    def test_priority_and_whole_counts(self):
        counts = {(tool, state): 99 for tool in display.TOOLS for state in display.STATES}
        text = self.render(counts, tokens=source(subagents="+12"))["space_status"][0]
        self.assertEqual(text, "♓✋ ♑✋♒✋+12⏳")
        counts = {("codex", "idle"): 15, ("copilot", "working"): 12, ("agy", "blocked"): 3}
        text = self.render(counts, tokens=source(subagents="+1"))["space_status"][0]
        self.assertEqual(text, "♓🌑 ♑🌓♒✋3+1⏳")
        text = self.render({("codex", "working"): 10**30})["space_status"][0]
        self.assertIn("♓🌓", text)
        self.assertNotIn("1000", text)
        self.assertNotIn("…", text)
