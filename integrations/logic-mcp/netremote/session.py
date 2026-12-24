"""One session with one Logic as its remote: remote/build/mcprobe carries the transport, this reads what Logic says.

What Logic says about the project stays in memory; nothing of it is written to a disk. A session that did not come up
has sent nothing, so trying again repeats no command. A command is sent once and never repeated here.
"""

from __future__ import annotations

import base64
import collections
import json
import os
from pathlib import Path
import plistlib
import re
import struct
import subprocess
import tempfile
import threading
import time
from typing import Any
import uuid
import zlib

PROBE = Path(__file__).resolve().parents[1] / "remote" / "build" / "mcprobe"
INSTALLED = Path.home() / "Library" / "Application Support" / "FTMI" / "mcprobe"
PLACE = "/cs/transport/bar"
NOISE = re.compile(r"[lL]evels|gainReduction|/cs/transport/(bar|time)$|^/Workspace/|^/mixer/eq/|/logicClock/locator")  # many a second, or large
Result = dict[str, Any]


class RemoteError(RuntimeError):
    """No session with a Logic, or it ended."""


def _unarchive(data: bytes) -> Any:
    """A property list inside an argument: perhaps packed (MAZP), perhaps a keyed archive."""
    if data[:4] == b"MAZP":
        try:
            data = zlib.decompress(data[10:])
        except zlib.error:
            return data
    try:
        plist = plistlib.loads(data)
    except Exception:
        return data
    if not isinstance(plist, dict) or plist.get("$archiver") != "NSKeyedArchiver":
        return plist
    objects = plist["$objects"]

    def follow(value, depth=0):
        if isinstance(value, plistlib.UID):
            value = objects[value.data]
        if depth > 14:
            return None
        if isinstance(value, dict):
            if "NS.keys" in value:
                return {str(follow(k, depth + 1)): follow(v, depth + 1) for k, v in zip(value["NS.keys"], value["NS.objects"])}
            if "NS.objects" in value:
                return [follow(v, depth + 1) for v in value["NS.objects"]]
            for plain in ("NS.string", "NS.data"):
                if plain in value:
                    return follow(value[plain], depth + 1)
            return {k: follow(v, depth + 1) for k, v in value.items() if k != "$class"}
        if isinstance(value, list):
            return [follow(v, depth + 1) for v in value]
        return None if value == "$null" else value

    top = plist["$top"]
    return follow(top.get("root", next(iter(top.values()), None)))


def words(value: Any) -> Any:
    """What a person would read in a value: attributed strings come as archives with the text somewhere inside."""
    if isinstance(value, bytes):
        value = _unarchive(value)
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [w for w in map(words, value) if w not in (None, "")]
    if isinstance(value, dict):
        return next((w for w in (words(value[k]) for k in sorted(value, key=lambda k: k not in ("NSString", "string"))) if isinstance(w, str) and w), None)
    return None


def messages(packet: bytes) -> list[tuple[str, Any]]:
    """The (address, argument) pairs of one packet: a tag byte, then a property list, a keyed archive or JSON."""
    if len(packet) < 2:
        return []
    tag, body = packet[0], packet[1:]
    try:
        if tag & 0x80:
            body = zlib.decompress(body[10:] if body[:4] == b"MAZP" else body)
        content = json.loads(body) if tag & 15 == 4 else _unarchive(body)
    except (ValueError, zlib.error):
        return []
    found = []
    for item in content if isinstance(content, list) else [content]:
        if isinstance(item, dict):
            found += [(str(address), argument) for address, argument in item.items()]
    return found


def installed() -> Path:
    """The probe where it runs from. The macOS firewall keeps no rule for a program inside Documents: Logic's packets to it are
    dropped, and a session comes up one time in five. From here it does, but for the first try of every new build."""
    if not PROBE.exists():
        raise RemoteError("Missing probe: run remote/build.sh.")
    built = PROBE.read_bytes()
    if not INSTALLED.exists() or INSTALLED.read_bytes() != built:
        INSTALLED.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=INSTALLED.parent, prefix=".mcprobe-")
        with os.fdopen(handle, "wb") as file:
            file.write(built)
        os.chmod(name, 0o755)
        os.replace(name, INSTALLED)  # one that is running keeps its own
    return INSTALLED


def browse(seconds: int = 3) -> list[Result]:
    """The Logics that announce themselves on the local network, this Mac's included. Listens only."""
    text = subprocess.run([str(installed()), "browse", str(seconds)], capture_output=True, text=True, timeout=seconds + 10).stdout
    found = {}
    for name, info in re.findall(r"found  (.*?)  info=\{(.*?)\n\}", text, re.S):
        fields = dict(re.findall(r'"?(/\w+)"? = "?(\w+)"?;', info))
        found[name] = dict(name=name, protocol=int(fields.get("/protocolVersion", 0)))
    return list(found.values())


class Session:
    def __init__(self, peer: str, approval: float = 45, tries: int = 10):
        self.probe = installed()
        self.peer, self.lock = peer, threading.Condition()
        self.last: Result = {}
        self.alert: tuple[int, str, Result] | None = None
        self.place: str | None = None  # of the playhead, as Logic shows it: "9 1   1 "
        self.tap: Any = None  # called with every message, also with those that are too many to keep
        self.faders: dict[str, Result] = {}  # Logic sends the whole list once and then only what moved
        self.events: collections.deque = collections.deque(maxlen=5000)  # (number, address, argument)
        self.count, self.heard = 0, time.monotonic()
        self.log: collections.deque = collections.deque(maxlen=60)
        until, asked = time.monotonic() + approval, False
        for attempt in range(1, tries + 1):
            self._start()
            if self._up(until):
                self.attempts = attempt
                self._settle()
                return
            answered = any("-> connecting" in line for line in list(self.log))
            asked = asked or answered
            self.close()  # with a goodbye
            if not answered or time.monotonic() > until:
                break
        raise RemoteError(
            f"{peer}: the session did not come up, nothing was sent. "
            + ("Logic took the invitation, and then nothing came from it. See whether the firewall of this Mac lets mcprobe in (System Settings, Network, Firewall, Options) and whether the Mac there is awake, then try again." if asked else "Is Logic running there, and was its question about the new remote answered?")
        )

    def _start(self) -> None:
        self.log.clear()
        self.process = subprocess.Popen(
            [str(self.probe), "talk", self.peer, "86400", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        for work in (self._read, self._read_log):
            threading.Thread(target=work, args=(self.process,), daemon=True).start()

    def _up(self, until: float) -> bool:
        began = None  # Logic has agreed; those that come up do it within a second or so, the others hang for ten
        while time.monotonic() < until and self.process.poll() is None and (began is None or time.monotonic() - began < 3):
            lines = list(self.log)
            if any("-> connected" in line for line in lines):
                return True
            if began is None and any("-> connecting" in line for line in lines):
                began = time.monotonic()
            time.sleep(0.05)
        return False

    def _settle(self, quiet: float = 0.6, most: float = 6) -> None:
        """Logic sends the whole state first; wait until it has."""
        until, seen, since = time.monotonic() + most, -1, time.monotonic()
        while time.monotonic() < until and time.monotonic() - since < quiet or self.count == 0 and time.monotonic() < until:
            if self.count != seen:
                seen, since = self.count, time.monotonic()
            time.sleep(0.05)

    def _read(self, process) -> None:
        pipe = process.stdout
        while len(head := pipe.read(13)) == 13:
            packet = pipe.read(struct.unpack("<dBI", head)[2])
            self.heard = time.monotonic()
            for address, argument in messages(packet):
                if (tap := self.tap) is not None:
                    try:
                        tap(address, _unarchive(argument) if isinstance(argument, bytes) else argument)
                    except Exception:  # who listens in must not end the connection
                        self.tap = None
                if address == PLACE:
                    self.place = str(argument)
                if NOISE.search(address):
                    continue
                if isinstance(argument, bytes):
                    argument = _unarchive(argument)
                with self.lock:
                    self.count += 1
                    self.last[address] = argument
                    if address == "/showAlert":
                        # Logic can repeat the very same question for the next region.
                        self.alert = (self.count, uuid.uuid4().hex, argument) if isinstance(argument, dict) else None
                    elif address == "/dismissAlert":
                        self.alert = None
                    if address == "/gtFaderData" and isinstance(argument, dict):
                        for strip, shown in (argument.get("g") or {}).items():
                            self.faders[strip] = {**self.faders.get(strip, {}), **shown}
                    self.events.append((self.count, address, argument))
                    self.lock.notify_all()

    def _read_log(self, process) -> None:
        for line in process.stderr:
            self.log.append(line.decode("utf-8", "replace").rstrip())

    @property
    def alive(self) -> bool:
        return self.process.poll() is None

    @property
    def silent(self) -> bool:
        """A Logic that is there sends its levels many times a second. One that vanished is noticed by the transport only
        after a while, and until then a command would seem to have been taken."""
        return time.monotonic() - self.heard > 4

    def say(self, address: str, argument: Any, unheard: bool = False) -> int:
        """Send one message; answers the number of the last event before it. unheard: also to a Logic that says nothing, as it
        does while a question of its own is open."""
        if not self.alive:
            raise RemoteError(f"The session with {self.peer} has ended. Connect again and read the state before anything else.")
        if self.silent and not unheard:
            raise RemoteError(f"{self.peer} has gone silent. Nothing was sent.")
        with self.lock:
            mark = self.count
        try:
            try:
                text = json.dumps(argument)
            except TypeError:  # it holds data
                text = "=" + base64.b64encode(plistlib.dumps(argument, fmt=plistlib.FMT_BINARY)).decode()
            self.process.stdin.write(f"{address} {text}\n".encode())
            self.process.stdin.flush()
        except OSError as exc:
            raise RemoteError(f"The session with {self.peer} has ended; the message may not have gone out.") from exc
        return mark

    def since(self, mark: int) -> list[tuple[str, Any]]:
        with self.lock:
            return [(address, argument) for number, address, argument in self.events if number > mark]

    def wait(self, mark: int, wanted, timeout: float) -> bool:
        """Until an event after the mark satisfies wanted(address, argument)."""
        until = time.monotonic() + timeout
        with self.lock:
            while not (seen := any(wanted(a, x) for n, a, x in self.events if n > mark)) and (left := until - time.monotonic()) > 0:
                self.lock.wait(left)
        return seen

    def table(self, timeout: float = 16) -> list[Result]:
        """Logic's own key commands, asked for the way a Logic Remote does: number, group, name. Runs none. The answer waits
        while Logic still counts on a remote that died: eleven seconds or so."""
        mark = self.say(":commands", 0)
        if not self.wait(mark, lambda a, x: a == "/keyCommand/groupsResponse", timeout):
            raise RemoteError("Logic did not answer with its command groups.")
        groups = next(x for a, x in self.since(mark) if a == "/keyCommand/groupsResponse")
        until, rows = time.monotonic() + timeout, {}
        while len(rows) < len(groups) and time.monotonic() < until:
            rows = {x["groupName"]: x["bindingsArray"] for a, x in self.since(mark) if a == "/keyCommand/commandsResponse"}
            time.sleep(0.05)
        if len(rows) < len(groups):
            raise RemoteError(f"Only {len(rows)} of {len(groups)} command groups arrived.")
        return [dict(number=int(n), group=g["groupName"], name=str(name).strip()) for g in groups for n, name in rows[g["groupName"]]]

    def _kill(self) -> None:
        self.process.kill()
        self.process.wait()
        self._shut()

    def _shut(self) -> None:
        for pipe in (self.process.stdin, self.process.stdout, self.process.stderr):
            try:
                pipe.close()
            except OSError:
                pass

    def close(self) -> None:
        try:
            self.process.stdin.close()
            self.process.wait(4)
            self._shut()
        except (OSError, subprocess.TimeoutExpired):
            self._kill()
