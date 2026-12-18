"""Open a focused Herdr tab immediately after the invoking tab."""
import json
import os
import socket


def request(method, **params):
    message = {"id": method, "method": method, "params": params}
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(5)
        sock.connect(os.environ["HERDR_SOCKET_PATH"])
        sock.sendall(json.dumps(message).encode() + b"\n")
        with sock.makefile("rb") as stream:
            reply = json.loads(stream.readline())
    if "error" in reply:
        raise RuntimeError(reply["error"])
    return reply["result"]


def new_tab(workspace, source):
    created = request("tab.create", workspace_id=workspace, focus=True)["tab"]["tab_id"]
    tabs = request("tab.list", workspace_id=workspace)["tabs"]
    ids = [tab["tab_id"] for tab in tabs]
    if source in ids and created in ids:
        index = ids.index(source) + 1
        if ids.index(created) != index:
            request("tab.move", tab_id=created, insert_index=index)


if __name__ == "__main__":
    new_tab(os.environ["HERDR_ACTIVE_WORKSPACE_ID"], os.environ["HERDR_ACTIVE_TAB_ID"])
