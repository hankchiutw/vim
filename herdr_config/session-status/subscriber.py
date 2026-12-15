import fcntl
import json
import os
import select
import socket
import stat
import subprocess
import sys
import time
from pathlib import Path

from display import display
from sessions import session_counts


PLUGIN = "session-status"
RECONCILE_INTERVAL_MS = 15_000
ERRORS = (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError)
SUBSCRIPTIONS = [
    "workspace.metadata_updated", "workspace.updated", "workspace.created",
    "pane.agent_detected", "pane.moved", "pane.closed", "pane.exited",
    "tab.moved", "tab.closed",
]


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
        self.previous = {}

    def herdr(self, *args):
        return subprocess.check_output([self.binary, *args], timeout=4)

    def active(self):
        if socket_identity(self.socket_path) != self.identity:
            return False
        plugins = json.loads(self.herdr("plugin", "list", "--plugin", PLUGIN, "--json"))["result"]["plugins"]
        return any(plugin["plugin_id"] == PLUGIN and plugin["enabled"] is True for plugin in plugins)

    def reconcile(self):
        snapshot = json.loads(self.herdr("api", "snapshot"))["result"]["snapshot"]
        counts = session_counts(snapshot)
        now = int(time.time() * 1000)
        next_refresh = now + RECONCILE_INTERVAL_MS
        live = set()
        for workspace in snapshot["workspaces"]:
            workspace_id = workspace["workspace_id"]
            tokens = workspace.get("tokens", {})
            nested = (workspace.get("worktree") or {}).get("is_linked_worktree", False)
            for key, intended in display(counts[workspace_id], nested, tokens, now).items():
                text, deadline = intended
                cache_key = (workspace_id, key)
                live.add(cache_key)
                if deadline is not None:
                    next_refresh = min(next_refresh, deadline)
                if tokens.get(key, "") == text and (not text or self.previous.get(cache_key) == intended):
                    continue
                if not self.active():
                    return None
                patch = ["--token", f"{key}={text}"] if text else ["--clear-token", key]
                if deadline is not None:
                    remaining = deadline - int(time.time() * 1000)
                    if remaining <= 0:
                        return 0
                    patch += ["--ttl-ms", str(remaining)]
                self.herdr("workspace", "report-metadata", workspace_id,
                           "--source", PLUGIN, *patch)
                self.previous[cache_key] = intended
        self.previous = {key: value for key, value in self.previous.items() if key in live}
        return next_refresh

    def listen(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(4)
            connection.connect(self.socket_path)
            request = {"id": "space-status", "method": "events.subscribe",
                       "params": {"subscriptions": [{"type": event} for event in SUBSCRIPTIONS]}}
            connection.sendall(json.dumps(request).encode() + b"\n")
            with connection.makefile("rb") as stream:
                reply = json.loads(stream.readline(4096))
            if reply.get("result", {}).get("type") != "subscription_started":
                raise ValueError("Subscription was not accepted")

            while self.active():
                deadline = self.reconcile()
                if deadline is None:
                    return
                timeout = max(0, deadline / 1000 - time.time())
                # A batch invalidates the snapshot. Herdr closes the stream on events_lost.
                ready, _, _ = select.select([connection], [], [], timeout)
                if ready and not connection.recv(65536):
                    raise ConnectionError("Subscription disconnected")

    def run(self):
        while socket_identity(self.socket_path) == self.identity:
            try:
                if not self.active():
                    return
                self.listen()
                return
            except ERRORS:
                time.sleep(1)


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
        run_worker(binary, socket_path, (int(sys.argv[2]), int(sys.argv[3])), state_dir)
    elif sys.argv[1:] == ["start"]:
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "worker", *map(str, identity)],
                         start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
