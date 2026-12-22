#!/usr/bin/env python3
"""Client for the FTMIBridge servers living inside host processes.

Every process that carries a bridge listens on its own socket, /tmp/ftmi-bridge/<pid>.sock:
Logic itself when started through launch_logic.sh, and — separately — Apple's Audio Unit host
whenever the FTMIBridge component is on a track. By default this client talks to the one inside
Logic; FTMI_BRIDGE_PROCESS=<name> picks another host, FTMI_BRIDGE_PROCESS=any takes the first alive.

  bridge.py ping                      who is hosting the bridge
  bridge.py list                      every live bridge on this Mac
  bridge.py info                      windows, menu titles, responder chain, document
  bridge.py classes '^Lg' [limit]     class names matching a regex
  bridge.py class LgPluginController  ivars, methods, properties
  bridge.py load /path/payload.dylib [arg]
"""

import glob
import json
import os
import socket
import sys

DIRECTORY = "/tmp/ftmi-bridge"
LEGACY_SOCKET = "/tmp/ftmi-bridge.sock"
PREFERRED = os.environ.get("FTMI_BRIDGE_PROCESS", "Logic Pro X")
_chosen = None
# A probe answers within its own budget (route.m: up to 8 commands × (gap + 6) s + 6). Hanging up earlier loses the answer,
# and ends a host whose bridge was built before 2026-12-22 13:30 (SIGPIPE, see Serve in bridge_server.m).
TIMEOUTS = {"load": 100.0}


def _exchange(path, command, arguments, timeout):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        sock.connect(path)
        sock.sendall(json.dumps({"cmd": command, **arguments}).encode() + b"\n")
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = sock.recv(1 << 16)
            if not chunk:
                break
            buf += chunk
    return json.loads(buf)


def bridges():
    """Live bridges, newest socket first: (path, process name, pid)."""
    found = []
    paths = sorted(glob.glob(os.path.join(DIRECTORY, "*.sock")), key=os.path.getmtime, reverse=True)
    if os.path.exists(LEGACY_SOCKET):
        paths.append(LEGACY_SOCKET)
    for path in paths:
        try:
            answer = _exchange(path, "ping", {}, 1.5)
        except (OSError, ValueError):
            continue
        if answer.get("pong"):
            found.append((path, answer.get("process", ""), answer.get("pid")))
    return found


def socket_path(fallback=True):
    global _chosen
    if _chosen is None:
        live = bridges()
        if PREFERRED.lower() != "any":
            _chosen = next((path for path, process, _ in live if process == PREFERRED), None)
        if _chosen is None and not fallback and PREFERRED.lower() != "any":
            sys.exit(f"no bridge inside {PREFERRED!r}: nothing was loaded")
        if _chosen is None and live:
            _chosen = live[0][0]
            if PREFERRED.lower() != "any":
                print(f"note: no bridge inside {PREFERRED!r}; talking to {live[0][1]} (pid {live[0][2]})", file=sys.stderr)
        if _chosen is None:
            sys.exit(f"no live bridge under {DIRECTORY}")
    return _chosen


def call(command, timeout=None, **arguments):
    # Code goes only into the process that was named: a host that is
    # not up yet must not turn that into loading the unproven probe into Logic.
    path = socket_path(fallback=command != "load")
    try:
        return _exchange(path, command, arguments, timeout or TIMEOUTS.get(command, 8.0))
    except (OSError, ValueError) as e:
        sys.exit(f"bridge unreachable at {path}: {e}")


def main(argv):
    command = argv[1] if len(argv) > 1 else "ping"
    arguments = {}
    if command == "list":
        live = bridges()
        if not live:
            sys.exit(f"no live bridge under {DIRECTORY}")
        for path, process, pid in live:
            print(f"pid {pid:<7} {process:<32} {path}")
        return 0
    if command == "classes":
        arguments = {"pattern": argv[2], "limit": int(argv[3]) if len(argv) > 3 else 200}
    elif command == "class":
        arguments = {"name": argv[2]}
    elif command == "load":
        arguments = {"path": argv[2], "arg": argv[3] if len(argv) > 3 else ""}
    response = call(command, **arguments)
    json.dump(response, sys.stdout, ensure_ascii=False, indent=1)
    print()
    return 1 if "error" in response else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
