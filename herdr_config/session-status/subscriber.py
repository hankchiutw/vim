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

if sys.version_info >= (3, 11):
    import tomllib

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


def request(connection, path, method, **params):
    connection.settimeout(4)
    connection.connect(path)
    message = {"id": method, "method": method, "params": params}
    connection.sendall(json.dumps(message).encode() + b"\n")
    with connection.makefile("rb") as stream:
        reply = json.loads(stream.readline(4096))
    if "error" in reply:
        raise ValueError(reply["error"])
    return reply["result"]


def set_agent_view(path, *, active_only):
    source = f"plugin:{PLUGIN}"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        if active_only:
            idle = {"op": "eq", "field": "status", "value": "idle"}
            result = request(connection, path, "agent.view.set", source=source,
                             label="active", filter={"op": "not", "filter": idle})
        else:
            result = request(connection, path, "agent.view.clear", source=source)
    if result.get("type") != "agent_view" or result.get("active") is not active_only:
        raise ValueError(f"Agent view did not switch: {result}")


def socket_identity(path):
    try:
        info = os.stat(path)
        return (info.st_dev, info.st_ino) if stat.S_ISSOCK(info.st_mode) else None
    except OSError:
        return None


def client_preferences(socket_path, state_dir):
    # Herdr 0.9.5 keys local preferences by the FNV-1a hash of the client socket.
    api = Path(socket_path)
    client = api.with_name(api.stem + "-client.sock")
    key = 0xcbf29ce484222325
    for byte in os.fsencode(client):
        key = (key ^ byte) * 0x100000001b3 & 0xffffffffffffffff
    return Path(state_dir).parents[1] / "client-shell" / f"local-{key:016x}.json"


def modified(path):
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return None


class Worker:
    def __init__(self, binary, socket_path, identity, state_dir):
        self.binary = binary
        self.socket_path = socket_path
        self.identity = identity
        self.previous = {}
        self.preferences = client_preferences(socket_path, state_dir)
        config_home = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        self.config = Path(os.environ.get("HERDR_CONFIG_PATH", config_home / "herdr/config.toml"))

    def sidebar_width(self):
        width, low, high = 30, 18, 36
        # shortcut: use shipped defaults on Python 3.9–3.10 until tomllib is required.
        if sys.version_info >= (3, 11):
            try:
                with self.config.open("rb") as file:
                    ui = tomllib.load(file)["ui"]
                values = (ui.get("sidebar_width", width), ui.get("sidebar_min_width", low),
                          ui.get("sidebar_max_width", high))
                if all(type(n) is int and 0 < n <= 65535 for n in values) and values[1] <= values[2]:
                    width, low, high = values
            except (OSError, ValueError, KeyError, AttributeError):
                pass
        try:
            saved = json.loads(self.preferences.read_bytes())["sidebar_width"]
            if type(saved) is int and 0 < saved <= 65535:
                width = saved
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return max(low, min(width, high))

    def herdr(self, *args):
        return subprocess.check_output([self.binary, *args], timeout=4)

    def active(self):
        if socket_identity(self.socket_path) != self.identity:
            return False
        plugins = json.loads(self.herdr("plugin", "list", "--plugin", PLUGIN, "--json"))["result"]["plugins"]
        return any(plugin["plugin_id"] == PLUGIN and plugin["enabled"] is True for plugin in plugins)

    def reconcile(self):
        width = self.sidebar_width()
        snapshot = json.loads(self.herdr("api", "snapshot"))["result"]["snapshot"]
        counts = session_counts(snapshot)
        now = int(time.time() * 1000)
        next_refresh = now + RECONCILE_INTERVAL_MS
        live = set()
        for workspace in snapshot["workspaces"]:
            workspace_id = workspace["workspace_id"]
            tokens = workspace.get("tokens", {})
            nested = (workspace.get("worktree") or {}).get("is_linked_worktree", False)
            for key, intended in display(counts[workspace_id], nested, tokens, now, width).items():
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
            result = request(connection, self.socket_path, "events.subscribe",
                             subscriptions=[{"type": event} for event in SUBSCRIPTIONS])
            if result.get("type") != "subscription_started":
                raise ValueError("Subscription was not accepted")

            while self.active():
                layout = modified(self.preferences), modified(self.config)
                deadline = self.reconcile()
                if deadline is None:
                    return
                # Divider drags update client preferences without a server event.
                while (timeout := deadline / 1000 - time.time()) > 0:
                    ready, _, _ = select.select([connection], [], [], min(timeout, 0.5))
                    if ready:
                        if not connection.recv(65536):
                            raise ConnectionError("Subscription disconnected")
                        break
                    if layout != (modified(self.preferences), modified(self.config)):
                        break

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
        Worker(binary, socket_path, identity, state_dir).run()


def main():
    if sys.argv[1:] in (["active-agents"], ["all-agents"]):
        set_agent_view(os.environ["HERDR_SOCKET_PATH"], active_only=sys.argv[1] == "active-agents")
        return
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
