import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "herdr_config/session-status"))
import display
import subscriber
from sessions import changes, report_agent_metadata
sys.path.pop(0)


class SessionStatusTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("herdr"), "requires Herdr agent explain")
    def test_expanded_agy_steps_above_four_status_lines(self):
        footer = "─────\n>\n─────\nGemini | project\nQuota\nTokens\nSandbox\n"
        steps = "  ⎿  ✓ First\n     ● Next\n" + "     ○ Pending\n" * 3
        active = "⣽  1/5 steps · Editing files...\n" + steps + footer
        cases = [
            (active, "working"),
            (active.replace("1/5", "2/5"), "working"),
            (active.replace("⣽", ""), "idle"),
            (active.replace("⣽  1/5 steps", "⣽  Earlier output"), "idle"),
            (active + "↑/↓ Navigate · tab Amend\nesc to cancel\n", "blocked"),
            ("⣽  Thinking...\n" + footer, "working"),
        ]
        with tempfile.TemporaryDirectory() as home:
            config = Path(__file__).resolve().parents[1] / "herdr_config"
            (Path(home) / "herdr").symlink_to(config)
            screen = Path(home) / "screen.txt"
            for text, expected in cases:
                with self.subTest(text=text):
                    screen.write_text(text)
                    result = subprocess.check_output(
                        ["herdr", "agent", "explain", "--agent", "agy", "--file", screen, "--json"],
                        env=dict(os.environ, XDG_CONFIG_HOME=home, XDG_STATE_HOME=home),
                    )
                    self.assertEqual(json.loads(result)["state"], expected)

    @mock.patch("subprocess.run")
    def test_only_missing_labels_and_changed_icons_are_reported(self, run):
        report_agent_metadata("herdr", [
            {"pane_id": "w:p1", "agent": "codex"},
            {"pane_id": "w:p2", "agent": "copilot", "tokens": {"tool_icon_copilot": "wrong"},
             "state_labels": {"blocked": "Approval needed"}},
            {"pane_id": "w:p3", "agent": "agy", "tokens": {"tool_icon_agy": "♒"}},
            {"pane_id": "w:p4", "agent": "other"},
            {"pane_id": "w:p5", "agent": "codex", "tokens": {"tool_icon_codex": "♓"},
             "state_labels": {"blocked": "待回覆"}},
        ])
        self.assertEqual([call.args[0] for call in run.call_args_list], [
            ["herdr", "pane", "report-metadata", "w:p1", "--source", "session-status",
             "--agent", "codex", "--token", "tool_icon_codex=♓", "--state-label", "blocked=待回覆"],
            ["herdr", "pane", "report-metadata", "w:p2", "--source", "session-status",
             "--agent", "copilot", "--token", "tool_icon_copilot=♑"],
            ["herdr", "pane", "report-metadata", "w:p3", "--source", "session-status",
             "--agent", "agy", "--state-label", "blocked=待回覆"],
        ])

    @mock.patch("subprocess.run")
    def test_closed_pane_does_not_block_a_tool_switch_elsewhere(self, run):
        run.side_effect = [subprocess.CalledProcessError(1, "herdr"), None]
        with self.assertRaises(subprocess.CalledProcessError):
            report_agent_metadata("herdr", [
                {"pane_id": "closed", "agent": "codex"},
                {"pane_id": "switched", "agent": "agy",
                 "tokens": {"tool_icon_codex": "♓", "topic": "review"}},
            ])
        self.assertEqual(run.call_args.args[0], [
            "herdr", "pane", "report-metadata", "switched", "--source", "session-status",
            "--agent", "agy", "--token", "tool_icon_agy=♒", "--state-label", "blocked=待回覆",
        ])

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
    def render(self, counts=None, nested=True, tokens=None, now=NOW, width=30):
        return display.display(Counter(counts or {}), nested, source() if tokens is None else tokens, now, width)

    def test_resize_keeps_mixed_and_mr_only_rows_at_the_same_edge(self):
        for counts in (None, {("codex", "working"): 1}):
            for nested, indent in [(True, 8), (False, 3)]:
                for width in range(18, 37):
                    text, deadline = self.render(counts, nested, width=width)["space_status"]
                    self.assertEqual(indent + display.cells(text), width - 4)
                    self.assertTrue(text.endswith("⏳"))
                    self.assertEqual(deadline, NOW + 180000)
        self.assertEqual(self.render({("codex", "working"): 1}, width=18)["space_status"][0], "♓🌓⏳")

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


class FakeWorker(subscriber.Worker):
    def __init__(self, root):
        super().__init__("herdr-test", "/fake/socket", (1, 2), root / "plugins/session-status")
        self.config = root / "config.toml"
        self.snapshot = {"agents": [], "workspaces": [{"workspace_id": "w", "tokens": source()}]}
        self.reports = []
        self.plugins = [{"plugin_id": "session-status", "enabled": True}]
        self.after_report = None

    def herdr(self, *args):
        if args[:2] == ("api", "snapshot"):
            return json.dumps({"result": {"snapshot": self.snapshot}})
        if args[:2] == ("plugin", "list"):
            return json.dumps({"result": {"plugins": self.plugins}})
        if args[:2] != ("workspace", "report-metadata"):
            raise AssertionError(args)
        self.reports.append(args)
        tokens = next(w["tokens"] for w in self.snapshot["workspaces"] if w["workspace_id"] == args[2])
        if "--token" in args:
            key, value = args[args.index("--token") + 1].split("=", 1)
            tokens[key] = value
        else:
            tokens.pop(args[args.index("--clear-token") + 1], None)
        if self.after_report:
            callback, self.after_report = self.after_report, None
            callback()
        return ""  # Herdr 0.9.5 succeeds without stdout.


class SubscriberTest(unittest.TestCase):
    def setUp(self):
        clock = mock.patch.object(subscriber.time, "time", return_value=NOW / 1000)
        identity = mock.patch.object(subscriber, "socket_identity", return_value=(1, 2))
        self.clock = clock.start()
        self.identity = identity.start()
        self.addCleanup(clock.stop)
        self.addCleanup(identity.stop)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.worker = FakeWorker(Path(directory.name))
        self.worker.preferences.parent.mkdir()

    def test_saved_width_is_local_to_client_socket_and_invalid_values_fall_back(self):
        path = self.worker.preferences
        self.assertEqual(path.name, "local-3a0c7b6028ddd917.json")
        path.with_name("local-5ade37ef5de22a73.json").write_text('{"sidebar_width":36}')
        for data in ('{}', '[]', '{', '{"sidebar_width":true}', '{"sidebar_width":"36"}'):
            path.write_text(data)
            self.assertEqual(self.worker.sidebar_width(), 30)
        if sys.version_info >= (3, 11):
            self.worker.config.write_text("[ui]\nsidebar_width = 27\nsidebar_max_width = 40\n")
            self.assertEqual(self.worker.sidebar_width(), 27)
            path.write_text('{"sidebar_width":44}')
            self.assertEqual(self.worker.sidebar_width(), 40)

    def test_idle_resize_and_reset_without_metadata_events(self):
        worker = self.worker
        worker.snapshot["workspaces"][0]["worktree"] = {"is_linked_worktree": True}
        worker.snapshot["agents"] = [{"workspace_id": "w", "agent": "codex", "agent_status": "working"}]
        connection = mock.MagicMock()
        connection.__enter__.return_value = connection
        stream = connection.makefile.return_value.__enter__.return_value
        stream.readline.return_value = b'{"result":{"type":"subscription_started"}}\n'
        worker.preferences.write_text('{"sidebar_width":36}')

        def resize(readers, writers, errors, timeout):
            self.assertLessEqual(timeout, 0.5)
            self.clock.return_value += 1
            if self.clock.return_value == NOW / 1000 + 1:
                worker.preferences.write_text('{"sidebar_width":18}')
                os.utime(worker.preferences, (1, 1))
                self.assertEqual(display.cells(worker.snapshot["workspaces"][0]["tokens"]["space_status"]), 24)
            elif self.clock.return_value == NOW / 1000 + 2:
                self.assertIn("space_status=♓🌓⏳", worker.reports[-1])
                worker.preferences.write_text('{}')
            else:
                worker.plugins.clear()
                worker.preferences.unlink()
            return [], [], []

        with mock.patch.object(subscriber.socket, "socket", return_value=connection), \
             mock.patch.object(subscriber.select, "select", side_effect=resize):
            worker.listen()
        self.assertIn("space_status=♓🌓       !421 ⏳", worker.reports[-1])
        self.assertEqual([args[-1] for args in worker.reports], ["180000", "179000", "178000"])

    def test_initial_reconciliation_echo_and_unchanged_renewal(self):
        self.worker.reconcile()
        self.assertEqual(len(self.worker.reports), 1)
        self.assertIn("180000", self.worker.reports[-1])
        self.worker.reconcile()
        self.assertEqual(len(self.worker.reports), 1)
        self.clock.return_value += 60
        self.worker.snapshot["workspaces"][0]["tokens"]["gitlab_mr_expires_at_ms"] = str(NOW + 240000)
        self.worker.reconcile()
        self.assertEqual(len(self.worker.reports), 2)
        self.assertIn("180000", self.worker.reports[-1])
        self.worker.reconcile()
        self.assertEqual(len(self.worker.reports), 2)

    def test_events_cannot_renew_old_deadlines_and_expiry_restores_activity(self):
        self.worker.snapshot["agents"] = [{"workspace_id": "w", "agent": "codex", "agent_status": "working"}]
        self.worker.reconcile()
        self.clock.return_value += 179
        self.worker.snapshot["agents"][0]["agent_status"] = "blocked"
        self.worker.reconcile()
        self.assertIn("1000", self.worker.reports[-1])
        self.clock.return_value += 1
        self.worker.reconcile()
        self.assertEqual(self.worker.snapshot["workspaces"][0]["tokens"]["space_status"], "♓✋")
        self.assertNotIn("--ttl-ms", self.worker.reports[-1])

    def test_interleaved_move_mr_change_and_agy_clear_converge(self):
        self.worker.snapshot["workspaces"].append({"workspace_id": "child", "tokens": source("!3 ⚪ Open", "+2")})
        self.worker.snapshot["agents"] = [{"workspace_id": "w", "agent": "codex", "agent_status": "working"}]

        def changed():
            self.worker.snapshot["agents"][0]["workspace_id"] = "child"
            tokens = self.worker.snapshot["workspaces"][1]["tokens"]
            tokens["gitlab_mr"] = "!3 🟢 Ready"
            tokens.pop("agy_subagents")

        self.worker.after_report = changed
        self.worker.reconcile()
        self.worker.reconcile()
        parent, child = self.worker.snapshot["workspaces"]
        self.assertNotIn("♓", parent["tokens"]["space_status"])
        self.assertIn("♓🌓", child["tokens"]["space_status"])
        self.assertTrue(child["tokens"]["space_status"].endswith("!3 ✅"))
        self.assertNotIn("+2", child["tokens"]["space_status"])
        count = len(self.worker.reports)
        self.worker.reconcile()
        self.assertEqual(len(self.worker.reports), count)

    def test_display_expiry_and_agy_clear_are_repaired(self):
        tokens = self.worker.snapshot["workspaces"][0]["tokens"]
        tokens.update(source("", "+2"))
        self.worker.reconcile()
        tokens.pop("space_subagents")
        self.worker.reconcile()
        self.assertEqual(tokens["space_subagents"], "+2")
        tokens.pop("agy_subagents")
        self.worker.reconcile()
        self.assertNotIn("space_subagents", tokens)

    def test_disabled_unlinked_replaced_servers_stop_before_writes(self):
        for plugins in [[], [{"plugin_id": "session-status", "enabled": False}]]:
            self.worker.plugins = plugins
            self.assertIsNone(self.worker.reconcile())
            self.assertEqual(self.worker.reports, [])
        self.worker.plugins = [{"plugin_id": "session-status", "enabled": True}]
        for identity in [None, (1, 3)]:
            self.identity.return_value = identity
            self.assertFalse(self.worker.active())
            with mock.patch.object(self.worker, "listen") as listen:
                self.worker.run()
                listen.assert_not_called()

    def test_stream_loss_resubscribes_before_rebuilding_from_the_latest_snapshot(self):
        first, second = mock.MagicMock(), mock.MagicMock()
        for connection in (first, second):
            connection.__enter__.return_value = connection
            stream = connection.makefile.return_value.__enter__.return_value
            stream.readline.return_value = b'{"result":{"type":"subscription_started"}}\n'
        first.recv.side_effect = [b'{"error":{"code":"events_lost"}}\n', b'']

        def reconnect(*args):
            self.assertEqual(len(self.worker.reports), 1)
            self.worker.snapshot["workspaces"][0]["tokens"]["gitlab_mr"] = "!421 📝 Draft"
            self.worker.after_report = self.worker.plugins.clear

        with mock.patch.object(subscriber.socket, "socket", side_effect=[first, second]), \
             mock.patch.object(subscriber.select, "select", return_value=([True], [], [])), \
             mock.patch.object(subscriber.time, "sleep", side_effect=reconnect):
            self.worker.run()
        for connection in (first, second):
            request = json.loads(connection.sendall.call_args.args[0])
            self.assertEqual(request["method"], "events.subscribe")
            self.assertIn({"type": "workspace.metadata_updated"}, request["params"]["subscriptions"])
        self.assertEqual(len(self.worker.reports), 2)
        self.assertTrue(self.worker.snapshot["workspaces"][0]["tokens"]["space_status"].endswith("!421 📝"))

    def test_failed_write_is_retried(self):
        original = self.worker.herdr

        def failed(*args):
            if args[:2] == ("workspace", "report-metadata"):
                raise OSError("temporarily unavailable")
            return original(*args)

        with mock.patch.object(self.worker, "herdr", side_effect=failed):
            with self.assertRaises(OSError):
                self.worker.reconcile()
        self.worker.reconcile()
        self.assertEqual(len(self.worker.reports), 1)

    def test_per_server_lock_blocks_repeated_start_but_allows_second_socket(self):
        with tempfile.TemporaryDirectory() as directory:
            ran = []

            def running(worker):
                ran.append(worker.socket_path)
                if worker.socket_path == "first":
                    subscriber.run_worker("herdr", "first", (1, 2), directory)
                    subscriber.run_worker("herdr", "second", (1, 3), directory)

            self.identity.side_effect = lambda path: (1, 2) if path == "first" else (1, 3)
            with mock.patch.object(subscriber.Worker, "run", running):
                subscriber.run_worker("herdr", "first", (1, 2), directory)
            self.assertEqual(ran, ["first", "second"])


class AgentViewTest(unittest.TestCase):
    def invoke(self, action, reply):
        with mock.patch.dict(os.environ, HERDR_SOCKET_PATH="/test/herdr.sock"), \
             mock.patch.object(sys, "argv", ["subscriber.py", action]), \
             mock.patch.object(socket, "socket") as client:
            connection = client.return_value.__enter__.return_value
            stream = connection.makefile.return_value.__enter__.return_value
            stream.readline.return_value = json.dumps(reply).encode() + b"\n"
            subscriber.main()
            connection.connect.assert_called_once_with("/test/herdr.sock")
            connection.sendall.assert_called_once()
            return json.loads(connection.sendall.call_args.args[0])

    def test_active_view_excludes_only_idle_and_keeps_native_sort(self):
        request = self.invoke("active-agents", {"result": {"type": "agent_view", "active": True}})
        self.assertEqual(request["method"], "agent.view.set")
        self.assertEqual(request["params"], {
            "source": "plugin:session-status", "label": "active",
            "filter": {"op": "not", "filter": {"op": "eq", "field": "status", "value": "idle"}},
        })

    def test_show_all_clears_only_our_view(self):
        request = self.invoke("all-agents", {"result": {"type": "agent_view", "active": False}})
        self.assertEqual(request["method"], "agent.view.clear")
        self.assertEqual(request["params"], {"source": "plugin:session-status"})
        with self.assertRaises(ValueError):
            self.invoke("all-agents", {"result": {"type": "agent_view", "active": True,
                                                  "source": "plugin:other"}})

    def test_server_error_fails_the_action(self):
        with self.assertRaisesRegex(ValueError, "disabled"):
            self.invoke("active-agents", {"error": {"message": "plugin disabled"}})


class SocketIdentityTest(unittest.TestCase):
    def test_socket_replacement_and_non_socket(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "server.sock"
            with socket.socket(socket.AF_UNIX) as first, socket.socket(socket.AF_UNIX) as second:
                first.bind(str(path))
                identity = subscriber.socket_identity(path)
                self.assertIsNotNone(identity)
                path.unlink()
                second.bind(str(path))
                self.assertNotEqual(subscriber.socket_identity(path), identity)
            path.unlink()
            path.write_text("not a socket")
            self.assertIsNone(subscriber.socket_identity(path))
