"""Plug-ins, routing, sends and track stacks of the connected Logic, by the messages its own remote has for them.

Read from the code of Logic 10.6.2 and 11.1.2 and tried on 2026-12-23. What decides how this is written:
- A strip goes by its gindex. An answer to a wrong one never comes.
- On an instrument strip place 0 is the instrument, and the list Logic sends calls it -1. The answer to a connection repeats
  what was asked for, so a wrong place would hand out the instrument's parameters under the name of the effect.
- Undo knows of plug-ins put in, replaced, moved or removed, of routing, of sends and stacks. It does not know of parameters,
  presets, bypass and the level of a send. One Undo of a plug-in change brings back the whole strip with its settings.
- A plug-in that is still loading is listed without its number, and Logic does not say when it is ready. Selecting the track
  makes it send the list again. The window an Audio Unit opens takes the focus, and Undo is refused until it goes back.
"""

from __future__ import annotations

import math
import plistlib
import re
import time
from typing import Any

from studio.mix import confirm, digest
from . import mixer
from .session import RemoteError, Session, words

Result = dict[str, Any]
P = "PluginController_extPar"
GENERIC = "/plugins/generic/"
SEND, UNDO, REDO, DOWN, WINDOWS, VIEWS = "/keyCommand/actionNum", 761, 796, 1786, 545, 2315  # 762 is Cut
SELECT = "/selectTrackWithTrackID"
STACKS = {"summing": 1793, "folder": 1792}
KINDS = {2: "menu", 3: "menu", 4: "number", 5: "shown", 6: "switch", 7: "button"}
FACTOR = {"khz": 1000.0, "s": 1000.0}  # next to Hz and ms: a reading can change its unit on the way
MODES = {"pre fader": -2, "post fader": -3, "post pan": -4}
SLOTS, SENDS, SILENCE = 15, 8, -90
WRITING = ("touch", "latch", "write")
UNTESTED = "Checked in Logic 11.1.2 only. In this version just reading and moving parameters was tried."


def archive(values: Result) -> bytes:
    """A flat dictionary as NSKeyedArchiver packs it: the form Logic unpacks these arguments from."""
    uid = plistlib.UID
    objects: list = ["$null", None]
    keys, held = [], []
    for key, value in values.items():
        keys.append(uid(len(objects)))
        objects.append(key)
        held.append(uid(len(objects)))
        objects.append(value)
    objects[1] = {"$class": uid(len(objects)), "NS.keys": keys, "NS.objects": held}
    objects.append({"$classname": "NSDictionary", "$classes": ["NSDictionary", "NSObject"]})
    return plistlib.dumps({"$version": 100000, "$archiver": "NSKeyedArchiver", "$top": {"root": uid(1)}, "$objects": objects}, fmt=plistlib.FMT_BINARY)


def figure(text: Any, unit: str = "") -> float | None:
    """The number in a reading, in Hz, ms or what else the unit is. Silence is a very low number, not infinity."""
    text = str(text).strip().replace(",", ".").replace("\u2212", "-")
    if re.fullmatch(r"[-+]?(oo|\u221e|inf)", text):
        return -1e9 if text.startswith("-") else 1e9
    found = re.fullmatch(r"([-+]?\d+(?:\.\d+)?)\s*:?\s*([a-zA-Z%]*)\d*", text)
    return float(found[1]) * FACTOR.get((found[2] or unit).strip().lower(), 1.0) if found else None


def short(name: str) -> str:
    """Bus 3 of what a menu calls Bus 3, an arrow and the tracks that use it."""
    return re.split(r"\s+[\u2190\u2192]\s+", name)[0]


def plain(name: Any) -> str:
    """A name for comparing: Logic writes some with two spaces ("Master  Gain") or with a fixed one."""
    return " ".join(str(name).split()).casefold()


def leaves(menu, path=()):
    """(path, entry) of everything in a menu that can be chosen."""
    for entry in menu or []:
        name = str(entry.get("pluginMenuItemName") or "")
        if entry.get("pluginMenuSubMenu"):
            yield from leaves(entry["pluginMenuSubMenu"], path + ((name,) if name != "-" else ()))
        elif name not in ("", "-"):
            yield path + (name,), entry


def effects(menu, path=()):
    """The plug-ins of a menu: folder, name, and the index of each format. The first is what a click on the name takes."""
    for entry in menu or []:
        name, below, index = str(entry.get("pluginMenuItemName") or ""), entry.get("pluginMenuSubMenu"), entry.get("pluginMenuIndex", -1)
        if below and index == below[0].get("pluginMenuIndex") and index >= 0 and not any(x.get("pluginMenuSubMenu") for x in below):
            yield path, name, {x["pluginMenuItemName"]: x["pluginMenuIndex"] for x in below}
        elif below:
            yield from effects(below, path + (name,))
        elif index >= 0 and name not in ("", "-"):
            yield path, name, {"": index}


def described(info: Result) -> Result:
    """One parameter as a person would read it. position is what Logic keeps: a whole number from 0 to max."""
    kind = KINDS.get(info.get(P + "Type"), "other")
    row = dict(id=info[P + "CallID"], name=words(info.get(P + "Label")), kind=kind)
    if kind in ("menu", "switch"):
        options, at = [str(words(x)) for x in info.get(P + "MenuItems") or []], info.get(P + "MenuIndex")
        row.update(value=options[at] if type(at) is int and 0 <= at < len(options) else None, position=at, options=options, default=info.get(P + "ValueDefault"))
    elif kind in ("number", "shown"):
        row.update(value=str(words(info.get(P + "ValueString"))), unit=str(words(info.get(P + "UnitString")) or ""), position=info.get(P + "ValueCur"))
        if kind == "number":
            row.update(max=info.get(P + "ValueMax"), default=info.get(P + "ValueDefault"))
    return row


def reading(row: Result) -> str:
    return " ".join(x for x in (str(row.get("value")), row.get("unit")) if x)


def among(choices: list[tuple], wanted: str, what: str):
    """The one choice called wanted: (names it goes by, value) pairs. The same value may be listed several times."""
    wanted = plain(wanted)
    found = {str(value): value for names, value in choices if wanted in [plain(n) for n in names]}
    if len(found) == 1:
        return next(iter(found.values()))
    near = sorted({names[-1] for names, _ in choices if (not found or wanted in [plain(n) for n in names]) and wanted in plain(names[-1])})
    raise ValueError(f"{wanted!r} names {len(found)} {what}, one is needed." + (f" Close to it: {', '.join(near[:12])}" if near else ""))


class Desk:
    """One call on the mixer of the connected Logic."""

    def __init__(self, remote):
        self.remote = remote
        self.session: Session = remote.need()
        remote._not_asked()
        self.notes = [UNTESTED] if int(self.session.last.get("/protocolVersion", 0)) < 9 else []

    # ---- reading

    def strips(self) -> list[Result]:
        listing = self.session.last.get("/ati")
        listing = listing if isinstance(listing, dict) else {}
        at = lambda key, i: (listing.get(key) or [])[i] if i < len(listing.get(key) or []) else None
        rows = []
        for i, entry in enumerate(listing.get("n") or []):
            entry, uuid = entry if isinstance(entry, dict) else {}, at("BgTrackInfoTrackUUIDKey", i)
            rows.append(dict(row=i + 1, name=entry.get("name"), track_uuid=uuid.upper() if isinstance(uuid, str) and uuid else None, gindex=entry.get("gindex"),
                             number=at("tn", i), id=at("BgTrackInfoTrackIDKey", i), kind=at("t", i), arrange=bool(at("BgTrackInfoHasArrangeKey", i)), hidden=bool(at("BgTrackInfoArrangeHiddenKey", i))))
        return rows

    def strip(self, track: str) -> Result:
        found = [s for s in self.strips() if s["track_uuid"] and s["track_uuid"] == track.strip().upper()]
        if len(found) != 1 or type(found[0]["gindex"]) is not int:
            raise ValueError(f"{track!r} names no channel strip. Take a track_uuid from logic_remote_plugin_inventory or logic_remote_state section=mixer.")
        return found[0]

    def _here(self, strip: Result) -> Result:
        """The same strip now: its row moves when a track comes or goes."""
        return self.strip(strip["track_uuid"])

    def chain(self, strip: Result) -> list[Result]:
        rows = self.session.last.get(f"/mixer/plugins/audio/{strip['row']}")
        return [dict(slot=p["pluginSlot"], name=p.get("pluginLongName") or p.get("pluginName"), id=p.get("pluginID"), bypassed=bool(p.get("bypassed")), instrument=bool(p.get("isInstrument")))
                for p in (rows if isinstance(rows, list) else []) if isinstance(p, dict) and type(p.get("pluginSlot")) is int]

    def loaded(self, tracks: list[str], timeout: float = 15) -> None:
        """Until every plug-in of these strips has come up. One that never does, such as one missing on that Mac, is waited
        for only once."""
        def missing():
            return {(s["track_uuid"], p["slot"], p["name"]) for s in self.strips() if s["track_uuid"] in tracks for p in self.chain(s) if p["id"] is None} - self.remote.absent

        end, left = time.monotonic() + timeout, missing()
        if not left:
            return
        chosen = self.selected()
        while left and time.monotonic() < end:
            for strip in (s for s in self.strips() if s["track_uuid"] in {u for u, _, _ in left} and type(s["id"]) is int):
                away = next((s for s in self.strips() if s["arrange"] and s["track_uuid"] != strip["track_uuid"] and type(s["id"]) is int), None)
                for one in (away, strip):
                    if one:
                        self.session.say(SELECT, one["id"])
                        time.sleep(0.15)
            self.until(lambda: not missing(), 0.6)
            left = missing()
        if chosen:
            self.session.say(SELECT, chosen["id"])
        self.remote.absent |= left

    def selected(self) -> Result | None:
        shown = self.session.last.get("/sti") if isinstance(self.session.last.get("/sti"), dict) else {}
        found = [s for s in self.strips() if s["arrange"] and type(s["id"]) is int and (s["number"], s["name"]) == (shown.get("tn"), shown.get("n"))]
        return found[0] if len(found) == 1 else None

    def press(self, number: int) -> tuple[int, str | None]:
        """One key command. A refusal for the focus is met by turning it: first from window to window, then inside one.
        Answers the number of the last event before it, and the refusal if one is left."""
        for turn in [WINDOWS] * 3 + [VIEWS] * 5 + [None]:
            mark = self.session.say(SEND, number)
            self.session.wait(mark, lambda a, x: a == "/keyCommandAlert", 0.35)
            refused = next((str(words(x.get("AlertText"))) for a, x in self.session.since(mark) if a == "/keyCommandAlert" and isinstance(x, dict)), None)
            if refused is None or turn is None or "focused view" not in refused:
                return mark, refused
            self.session.say(SEND, turn)
            time.sleep(0.3)

    def base(self, strip: Result) -> int:
        """What the slots of the list are short of in a message: 1 where an instrument sits before the effects."""
        told, instrument = self.session.last.get(f"/mixer/plugins/slotbase/{strip['row']}"), any(p["instrument"] for p in self.chain(strip))
        if told is None and strip["kind"] == 2 and not instrument or told is not None and (type(told) is not int or told not in (0, 1) or instrument and told != 1):
            raise RemoteError(f"Logic does not tell where the effects of {strip['name']!r} begin. Nothing was sent.")
        return int(instrument) if told is None else told

    def plugin(self, strip: Result, slot: int) -> Result:
        found = [p for p in self.chain(strip) if p["slot"] == slot]
        if len(found) != 1:
            raise ValueError(f"{strip['name']!r} has no plug-in at slot {slot}. It has " + (", ".join(f"{p['slot']} {p['name']}" for p in self.chain(strip)) or "none") + ".")
        return found[0]

    def ask(self, address: str, argument: Any, answer: str, timeout: float = 3) -> Any:
        mark = self.session.say(address, argument)
        there = lambda a, x: a == answer or a.startswith(answer + "/")
        if not self.session.wait(mark, there, timeout):
            return None
        return [x for a, x in self.session.since(mark) if there(a, x)][-1]

    def listed(self, address: str, argument: int, answer: str) -> list:
        """A menu. No answer is not an empty menu: Logic can be busy for seconds, with the window of an Audio Unit for one."""
        for timeout in (2, 6):
            if isinstance(shown := self.ask(address, argument, answer, timeout), list):
                return shown
        raise RemoteError("Logic does not answer: it may be busy. Read the strip again before anything else.")

    def parameters(self, strip: Result, slot: int) -> list[Result]:
        """All of one plug-in. Opens no window and is no change; the connection stays until another or release()."""
        self.loaded([strip["track_uuid"]])
        plugin, place = self.plugin(strip, slot), slot + self.base(strip)
        if plugin["id"] is None:
            raise ValueError(f"{plugin['name']!r} has not come up on that Mac: it may be missing or still loading.")
        reply = self.ask(f"{GENERIC}connect/{strip['gindex']}", dict(pluginID=plugin["id"], pluginSlot=place, pluginIsMIDI=False), GENERIC + "connect/confirm")
        if not isinstance(reply, dict) or (reply.get("pluginID"), reply.get("pluginSlot")) != (plugin["id"], place):
            raise RemoteError(f"Logic tells nothing about the parameters of {plugin['name']!r}.")
        return [described(info) for info in reply.get("parameterInfo") or [] if P + "CallID" in info]

    def release(self) -> None:
        if self.session.alive:
            self.session.say("/mixer/plugins/disconnectCurrentPlugin", 0, unheard=True)

    def until(self, right, timeout: float = 4) -> bool:
        end = time.monotonic() + timeout
        while True:
            try:
                if right():
                    return True
            except RemoteError:
                if not self.session.alive:
                    raise
            if time.monotonic() > end:
                return False
            time.sleep(0.03)

    def ready(self) -> None:
        """Before anything goes out that changes the project."""
        if self.remote.state()["recording"]:
            raise ValueError("Logic is recording. Nothing was sent.")
        if (asked := self.remote.question()) is not None:
            raise ValueError(f"Logic is asking its user something, nothing was sent: {asked}")

    def preview(self, **more) -> Result:
        state = self.remote.state()
        result = dict(state=state, **more)
        if self.session.last.get("/redo", bool(state["redo"])):
            result["redo_notice"] = "A new edit can replace the existing Redo history. Undo cannot recover that branch."
        if self.notes:
            result["notes"] = list(self.notes)
        return result

    # ---- what was done here, and back

    def picture(self, tracks: list[str], look: list[str], slot: int | None = None) -> Result:
        """The strips concerned, as far as an action moves them: what an Undo is measured by."""
        rows = [s for s in self.strips() if s["track_uuid"] in tracks] if tracks else self.strips()
        last, seen = self.session.last, dict(tracks=[s["track_uuid"] for s in self.strips()])
        if "chain" in look:
            self.loaded([s["track_uuid"] for s in rows])
            seen["chain"] = [[s["track_uuid"], [[p["slot"], p["id"]] for p in self.chain(s)]] for s in rows]
        if "routing" in look:
            seen["routing"] = [[s["track_uuid"], *((last.get(f"/mixer/io/{way}name/{s['row']}") or {}).get(way + "Name") for way in ("input", "output"))] for s in rows]
        if "sends" in look:
            seen["sends"] = [[s["track_uuid"], [[x["slot"], short(x["to"]), x["mode"]] for x in self.sends(s)]] for s in rows]
        if "settings" in look and rows:
            held = any(p["slot"] == slot for p in self.chain(rows[0]))
            seen["settings"] = [[p["id"], p.get("position")] for p in self.parameters(rows[0], slot)] if held else None
        return seen

    def differing(self, now: Result, left: Result) -> list[str]:
        """In words, what is not as a step left it."""
        names = {s["track_uuid"]: s["name"] for s in self.strips()}
        called = lambda uuid: repr(names.get(uuid, "a strip that is gone"))
        said = [f"{called(u)} was not there" for u in now["tracks"] if u not in left["tracks"]] + [f"{len(gone)} strip(s) gone" for gone in [[u for u in left["tracks"] if u not in now["tracks"]]] if gone]
        for part, what in (("chain", "plug-ins"), ("routing", "input and output"), ("sends", "sends")):
            then = {row[0]: row[1:] for row in left.get(part, [])}
            said += [f"{what} of {called(u)}: {then[u]} then, {rest} now" for u, *rest in now.get(part, []) if u in then and rest != then[u]]
        return said or (["the order of the strips"] if now["tracks"] != left["tracks"] else [])

    def settled(self, looked: Result, still: float = 0.5, timeout: float = 4) -> Result:
        """The picture once Logic has told all of it: the aux it makes for a new bus, and its name, come after the change."""
        seen, since, end = self.picture(**looked), time.monotonic(), time.monotonic() + timeout
        while time.monotonic() - since < still and time.monotonic() < end:
            time.sleep(0.08)
            if (now := self.picture(**looked)) != seen:
                seen, since = now, time.monotonic()
        return seen

    def remember(self, what: str, before: str, looked: Result, states: list[Result]) -> None:
        """One entry of the Undo menu for each state after the first. The name alone does not tell whose an entry is: every
        change of a strip has the same one. So the strips themselves are compared, before the Undo and after it."""
        remote, label = self.remote, self.session.last.get("/undoLabel")
        if remote.base is None or before not in [name for name, _ in remote.own]:
            remote.base, remote.own = before, []
        remote.own.append((label, dict(desk=dict(what=what, look=looked, states=states))))

    def named(self, mark: int) -> None:
        """The name of an action comes after its effect, and not at all when the last one had the same."""
        self.session.wait(mark, lambda a, x: a in ("/undoLabel", "/redoLabel"), 0.7)
        time.sleep(0.05)

    # ---- plug-ins

    def inventory(self, track: str | None, slot: int | None, query: str, offset: int, limit: int) -> Result:
        """Strips with their plug-ins; the settings of one strip; every parameter of one plug-in."""
        state = self.remote.state()
        if track is None:
            if slot is not None:
                raise ValueError("Name the track of the slot.")
            rows = [dict(track_uuid=s["track_uuid"], name=s["name"], row=s["row"], plugins=[{k: p[k] for k in ("slot", "name", "bypassed", "instrument")} for p in self.chain(s)]) for s in self.strips()]
            found = [r for r in rows if any(query.casefold() in str(text).casefold() for text in [r["name"], *(p["name"] for p in r["plugins"])])]
            return dict(state=state, total=len(found), offset=offset, tracks=found[offset:offset + limit])
        strip = self.strip(track)
        result = dict(state=state, track_uuid=strip["track_uuid"], name=strip["name"])
        try:
            if slot is not None:
                rows = [p for p in self.parameters(strip, slot) if query.casefold() in str(p["name"]).casefold()]
                plugin = self.plugin(strip, slot)
                return dict(result, slot=slot, plugin=plugin["name"], bypassed=plugin["bypassed"], total=len(rows), offset=offset, parameters=rows[offset:offset + limit])
            plugins = []
            self.loaded([strip["track_uuid"]])
            for plugin in self.chain(strip):
                if plugin["id"] is None:
                    plugins.append(dict(slot=plugin["slot"], name=plugin["name"], loaded=False))
                    continue
                rows = [p for p in self.parameters(strip, plugin["slot"]) if p["kind"] != "button" and query.casefold() in str(p["name"]).casefold()]
                names = [p["name"] for p in rows]
                plugins.append(dict({k: plugin[k] for k in ("slot", "name", "bypassed", "instrument")}, settings={p["name"] if names.count(p["name"]) == 1 else f"{p['name']} (id {p['id']})": reading(p) for p in rows}))
            return dict(result, plugins=plugins)
        finally:
            self.release()

    def wanted(self, rows: list[Result], change: Result) -> Result:
        """One asked change: which parameter, and the position or the value it is to have."""
        if not isinstance(change, dict) or not set(change) <= {"id", "name", "value", "position"} or ("id" in change) == ("name" in change) or ("value" in change) == ("position" in change):
            raise ValueError(f"A change is an id or a name with a value or a position: {change!r}")
        key = "id" if "id" in change else "name"
        found = [p for p in rows if (p["id"] == change["id"] if key == "id" else plain(p["name"]) == plain(change["name"]))]
        if len(found) != 1:
            near = [] if found or key == "id" else [p for p in rows if p["kind"] != "button" and set(plain(change["name"]).split()) & set(plain(p["name"]).split())]
            raise ValueError(f"{change[key]!r} names {len(found)} parameters, one is needed" + (": " + ", ".join(f"id {p['id']} {p['name']} {reading(p)}" for p in found) if found else ". Close to it: " + ", ".join(f"id {p['id']} {p['name']} {reading(p)}" for p in near[:12]) if near else ". logic_remote_plugin_inventory lists them") + ".")
        row, value = found[0], change.get("value")
        if row["kind"] not in ("menu", "switch", "number"):
            raise ValueError(f"{row['name']!r} can only be read here.")
        top = row["max"] if row["kind"] == "number" else len(row["options"]) - 1
        if "position" in change:
            if type(change["position"]) is not int or not 0 <= change["position"] <= top:
                raise ValueError(f"The position of {row['name']!r} is a whole number from 0 to {top}.")
            return dict(row=row, position=change["position"])
        if row["kind"] == "number":
            number = None if isinstance(value, bool) else figure(value, row["unit"])
            if number is None or figure(row["value"], row["unit"]) is None:
                raise ValueError(f"{row['name']!r} reads {reading(row)!r}: {value!r} cannot be compared with that. Give a position from 0 to {top}.")
            return dict(row=row, value=number, asked=value)
        text = ("On" if value else "Off") if isinstance(value, bool) else str(value).strip()
        at = [i for i, option in enumerate(row["options"]) if option.casefold() == text.casefold()]
        if len(at) != 1:
            raise ValueError(f"{row['name']!r} has no single option {text!r}: {', '.join(row['options'][:40])}")
        return dict(row=row, position=at[0])

    def _place(self, number: int, position: int) -> Result:
        """One parameter to one position. Answers what Logic says it shows now."""
        address = f"{GENERIC}parameterFeedback/{number}"
        mark = self.session.say(f"{GENERIC}parameterValueChanged/{number}", position)
        told = lambda a, x: a == address and isinstance(x, dict) and x.get(P + "ValueCur") == position
        if not self.session.wait(mark, told, 0.8):
            seen = [x for a, x in self.session.since(mark) if a == address and isinstance(x, dict)]
            if not seen or any(a == GENERIC + "dismiss" for a, _ in self.session.since(mark)):
                raise RemoteError("Logic does not answer to the parameter any more.")
            return seen[-1]  # it keeps to positions of its own
        return next(x for a, x in self.session.since(mark) if told(a, x))

    def _seek(self, row: Result, wanted: float) -> int:
        """The position whose reading is nearest to a value. Which position that is Logic does not tell: it is felt for from
        where the control stands, in growing steps and then by halves, so that it never swings to the ends of its scale."""
        top, unit = row["max"], row["unit"]

        def feel(position):
            told = self._place(row["id"], position)
            value = figure(words(told.get(P + "ValueString")), str(words(told.get(P + "UnitString")) or unit))
            if value is None:
                raise RemoteError(f"{row['name']!r} reads {told.get(P + 'ValueString')!r} on the way: give a position instead.")
            return position, value

        near = start = (row["position"], figure(row["value"], unit))
        way, step, turned, gained = 1 if wanted > start[1] else -1, 1, False, False
        while near[1] != wanted:
            position = min(max(near[0] + way * step, 0), top)
            if position != near[0]:
                far = feel(position)
                if (far[1] - wanted) * (near[1] - wanted) <= 0:
                    break
                closer = abs(near[1] - wanted) - abs(far[1] - wanted)
                if closer >= 0:
                    left = math.ceil(abs(far[1] - wanted) * abs(far[0] - near[0]) / closer) if closer else step * 4
                    near, step, gained = far, max(1, min(left, step * 4)), gained or closer > 0
                    continue
            if turned or gained:
                raise ValueError(f"{row['name']!r} does not reach that: it goes as far as {near[1] / FACTOR.get(unit.lower(), 1.0):g} {unit}".rstrip() + ".")
            near, way, step, turned = start, -way, 1, True  # its scale runs the other way
        else:
            return near[0]
        while abs(far[0] - near[0]) > 1:
            middle = feel((far[0] + near[0]) // 2)
            if (middle[1] - wanted) * (near[1] - wanted) > 0:
                near = middle
            else:
                far = middle
        best = min(near, far, key=lambda x: abs(x[1] - wanted))
        self._place(row["id"], best[0])
        return best[0]

    def _turn(self, row: Result, position: int | None, value: float | None = None) -> int:
        self.session.say(f"{GENERIC}parameterTouched/{row['id']}", 1)
        try:
            if position is None:
                return self._seek(row, value)
            self._place(row["id"], position)
            return position
        finally:
            self.session.say(f"{GENERIC}parameterReleased/{row['id']}", 1)

    def set(self, track: str, slot: int, changes: list[Result], plugin: str | None, token: str | None, apply: bool) -> Result:
        strip = self.strip(track)
        held = self.plugin(strip, slot)
        if plugin is not None and plugin.strip().casefold() != str(held["name"]).casefold():
            raise ValueError(f"Slot {slot} of {strip['name']!r} holds {held['name']!r}, not {plugin!r}.")
        try:
            before = self.parameters(strip, slot)
            asked = [self.wanted(before, change) for change in changes]
            if not asked or len({a["row"]["id"] for a in asked}) != len(asked):
                raise ValueError("Name every parameter to change once.")
            mode = next((row.get("automation") for row in mixer.read(self.session)["tracks"] if row["track_uuid"] == strip["track_uuid"]), None)
            proof = ["set", self.session.peer, strip["track_uuid"], slot, held["id"], [[p["id"], p.get("position")] for p in before], changes]
            if apply and token is None and plugin is not None:
                token = digest(proof)  # it can be put back exactly, and the plug-in was named
            rows = [dict(id=a["row"]["id"], name=a["row"]["name"], before=reading(a["row"]), before_position=a["row"]["position"],
                         wanted=a.get("asked", a.get("position")) if a["row"]["kind"] == "number" else a["row"]["options"][a["position"]]) for a in asked]
            result = dict(state=self.remote.state(), track_uuid=strip["track_uuid"], name=strip["name"], slot=slot, plugin=held["name"], changes=rows, automation=mode,
                          **(dict(notes=["Nothing is told of the automation mode of this strip: while Logic plays, Touch, Latch or Write would record these moves."]) if mode is None else {}), **confirm(proof, token, apply))
            if not apply:
                return result
            self.ready()
            if self.remote.state()["playing"] and (mode in WRITING or type(mode) is int):
                raise ValueError(f"Logic is playing and the strip is in {mode} mode: this would be recorded as automation. Nothing was sent.")
            try:
                for a, row in zip(asked, rows):
                    row["position"] = self._turn(a["row"], a.get("position"), a.get("value"))
            except (ValueError, RemoteError) as exc:
                back = self._put_back(strip, slot, before)
                raise ValueError(f"{exc} {'Every parameter is back where it was.' if back else 'Not every parameter could be put back: read the plug-in again.'}") from exc
            after, was = {p["id"]: p for p in self.parameters(strip, slot)}, {p["id"]: p for p in before}
            for row in rows:
                row["after"] = reading(after[row["id"]])
            moved = [i for i in was if i in after and was[i].get("position") != after[i].get("position")]
            mine = {row["id"] for row in rows}
            result.update(applied=True, verified=all(after[row["id"]].get("position") == row["position"] for row in rows),
                          also_moved=[dict(id=i, name=was[i]["name"], before=reading(was[i]), after=reading(after[i])) for i in moved if i not in mine][:40],
                          put_back=[dict(id=i, position=was[i]["position"]) for i in moved if was[i]["kind"] in ("menu", "switch", "number")],
                          undo="To take it back call this tool with changes=put_back. Logic's Undo menu has such changes only when it is set to include plug-in steps.")
            return result
        finally:
            self.release()

    def _put_back(self, strip: Result, slot: int, before: list[Result]) -> bool:
        try:
            now = {p["id"]: p for p in self.parameters(strip, slot)}
            for row in before:
                if row["kind"] in ("menu", "switch", "number") and now[row["id"]].get("position") != row["position"]:
                    self._turn(row, row["position"])
            return [(p["id"], p.get("position")) for p in self.parameters(strip, slot)] == [(p["id"], p.get("position")) for p in before]
        except (ValueError, KeyError, RemoteError):
            return False

    def menu(self, strip: Result, place: int) -> list[tuple]:
        """What can be put into a place: ((folder and name, name), {format: index}) and the first format as Logic takes it."""
        shown = self.listed(f"/mixer/plugins/menuForSlot/{strip['gindex']}", place, "/mixer/plugins/menuForSlot")
        rows: dict[int, tuple] = {}
        for path, name, formats in effects(shown):
            first = next(iter(formats.values()))
            if first not in rows or len(path) > rows[first][0].count("/"):  # those last used are listed again on top
                rows[first] = ("/".join((*path, name)), name, formats)
        return list(rows.values())

    def insert(self, action: str, track: str, slot: int | None, plugin: str | None, format: str | None, to_track: str | None, to_slot: int | None, on: bool | None, query: str, token: str | None, apply: bool) -> Result:
        strip = self.strip(track)
        here, base = self.chain(strip), self.base(strip)
        end = lambda chain: max((p["slot"] for p in chain), default=-1) + 1
        given = dict(plugin=plugin, format=format, to_track=to_track, to_slot=to_slot, on=on)
        fits = {"list": (), "add": ("plugin", "format"), "replace": ("plugin", "format"), "copy": ("to_track", "to_slot"), "move": ("to_track", "to_slot"), "remove": (), "bypass": ("on",)}[action]
        if extra := [k for k, v in given.items() if v is not None and k not in fits]:
            raise ValueError(f"{action} takes no {', '.join(extra)}.")
        if action == "list":
            rows = [dict(plugin=path, formats=[f for f in formats if f]) for path, _, formats in self.menu(strip, (end(here) if slot is None else slot) + base) if query.casefold() in path.casefold()]
            return dict(state=self.remote.state(), track_uuid=strip["track_uuid"], name=strip["name"], total=len(rows), plugins=rows[:100])
        if action != "add" and slot is None:
            raise ValueError("Name the slot of the plug-in.")
        held = None if action == "add" else self.plugin(strip, slot)
        if held and held["instrument"] and action != "bypass":
            raise ValueError("This is the instrument of the track: it can only be read, set and bypassed here.")
        ids = lambda chain: [p["id"] for p in chain]
        target, there = strip, here
        if action in ("copy", "move"):
            target = self.strip(to_track) if to_track else strip
            there = self.chain(target)
        aim = (end(there) if to_slot is None else to_slot) if action in ("copy", "move") else end(here) if slot is None else slot
        if not 0 <= aim < SLOTS:
            raise ValueError(f"The slots of the effects go from 0 to {SLOTS - 1}; {aim} is none.")
        taken = action in ("add", "copy", "move") and any(p["slot"] == aim for p in there)  # those from there on make room
        if taken and end(there) >= SLOTS:
            raise ValueError("The strip has no free slot.")
        index = chosen = None
        if action in ("add", "replace"):
            if not plugin:
                raise ValueError("Name the plug-in as action=list does.")
            rows = self.menu(strip, (end(here) if taken else aim) + base)
            chosen = among([((path, name), (name, formats)) for path, name, formats in rows], plugin, "plug-ins")
            formats = {k.casefold(): v for k, v in chosen[1].items()}
            if format is not None and format.strip().casefold() not in formats:
                raise ValueError(f"{chosen[0]!r} comes here as {', '.join(chosen[1]) or 'one format only'}.")
            index = formats[format.strip().casefold()] if format is not None else next(iter(chosen[1].values()))
        looked = dict(tracks=sorted({strip["track_uuid"], target["track_uuid"]}), look=["chain"])
        show = lambda chain: [dict(slot=p["slot"], name=p["name"], bypassed=p["bypassed"]) for p in chain]
        proof = [action, self.session.peer, self.picture(**looked), slot, aim, index, on, held and held["bypassed"]]
        result = self.preview(action=action, track_uuid=strip["track_uuid"], name=strip["name"], before=show(here), **(dict(to_track=target["track_uuid"], to_name=target["name"], to_before=show(there)) if target is not strip else {}),
                              **(dict(plugin=chosen[0] if chosen else held["name"])), slot=slot if held else aim, **(dict(to_slot=aim) if action in ("copy", "move") else {}), **confirm(proof, token, apply))
        if action == "bypass" and on is None:
            raise ValueError("Say on=true for a plug-in that works or on=false for one that is bypassed.")
        if not apply:
            return result
        self.ready()
        if action == "bypass":
            if held["bypassed"] == on:
                self.session.say(f"/mixer/plugins/toggleBypass/{strip['gindex']}", slot + base)
            right = lambda: self.plugin(strip, slot)["bypassed"] != on
            done = self.until(right)
            return dict(result, applied=True, verified=done, after=show(self.chain(strip)), undo="Not in Logic's Undo menu. To take it back call this with the other value of on.")
        settings = None
        if held:
            settings = [p.get("position") for p in self.parameters(strip, slot)]
        # Undo brings a plug-in back with its settings: those of the one that goes are what it is checked by.
        looked_at = dict(looked, tracks=[strip["track_uuid"]], look=["chain", "settings"], slot=slot) if action in ("replace", "remove") else looked
        states, label, mark = [self.picture(**looked_at)], self.session.last.get("/undoLabel"), self.session.count
        steps: list[tuple] = []  # (address, argument, the ids then on the strip that takes it, on the other)
        carried = lambda source, s, dest, d, wedge: archive(dict(sourceTrackID=source["gindex"], sourceSlot=s + self.base(source), destTrackID=dest["gindex"], destSlot=d + self.base(dest), insert=wedge, pluginIsMIDI=False))
        if action in ("add", "replace"):
            first = end(here) if taken else aim
            steps.append((f"/mixer/plugins/changePlugin/{strip['gindex']}", archive(dict(pluginSlot=first + base, pluginMenuIndex=index)), lambda: any(p["slot"] == first and (action == "add" or p["id"] != held["id"] or chosen[0] == held["name"]) for p in self.chain(strip))))
            if taken:
                steps.append(("/mixer/plugins/moveplugin", carried(strip, first, strip, aim, True), lambda: ids(self.chain(strip))[-1:] == ids(here)[-1:] and len(self.chain(strip)) == len(here) + 1))
        elif action == "remove":
            steps.append((f"/mixer/plugins/removePlugin/{strip['gindex']}", slot + base, lambda: not any(p["slot"] == slot for p in self.chain(strip))))
        else:
            more = len(there) + (target is not strip or action == "copy")
            steps.append((f"/mixer/plugins/{action}plugin", carried(strip, slot, target, aim, taken), lambda: len(self.chain(target)) == more and [p["slot"] for p in self.chain(target)] != [p["slot"] for p in there] or ids(self.chain(target)) != ids(there)))
        alike = action == "move" and target is strip and ids(here).count(held["id"]) > 1  # two of a kind changing places cannot be seen
        for address, argument, right in steps:
            self.session.say(address, argument)
            if not self.until(right, 1 if alike else 6) and not alike:
                reason = self.remote.question()
                if self.picture(**looked) != {k: v for k, v in states[-1].items() if k != "settings"}:
                    self.named(mark)
                    self.remember(f"{action} {result['plugin']}", label, looked_at, states + [self.picture(**looked_at)])
                    raise ValueError("Logic did part of it" + (f" and asks: {reason}" if reason else "") + ". logic_remote_undo takes that back.")
                raise ValueError("Logic does not show it" + (f" and asks: {reason}" if reason else "") + ". It may still come: read the strip again before anything else.")
            time.sleep(0.15)
            states.append(self.picture(**looked_at))
        self.named(mark)
        self.remember(f"{action} {result['plugin']} on {strip['name']}", label, looked_at, states)
        now, other = self.chain(strip), self.chain(target)
        new = next((p for p in other if p["slot"] == aim), None)
        if action == "remove":
            fine = ids(now) == [p["id"] for p in here if p["slot"] != slot]
        elif action == "replace":
            fine = bool(new) and new["id"] is not None and new["name"] == chosen[0] and [p["id"] for p in now if p["slot"] != slot] == [p["id"] for p in here if p["slot"] != slot]
        elif action == "add":
            fine = bool(new) and new["id"] is not None and new["name"] == chosen[0] and [p["id"] for p in now if p["slot"] != aim] == ids(here)
        else:
            spot = next((p for p in other if p["id"] == held["id"] and p["slot"] in (aim, aim - 1)), None)
            fine = spot is not None and [p.get("position") for p in self.parameters(target, spot["slot"])] == settings and (action == "copy" or target is strip or ids(now) == [p["id"] for p in here if p["slot"] != slot])
        self.release()
        return dict(result, applied=True, verified=fine, after=show(now), **(dict(to_after=show(other)) if target is not strip else {}),
                    undo="logic_remote_undo takes it back.", **({} if fine or action not in ("add", "replace") else dict(check=f"The strip shows {new and new['name']!r} there.")))

    def preset(self, track: str, slot: int, preset: str | None, query: str, offset: int, limit: int, token: str | None, apply: bool) -> Result:
        strip = self.strip(track)
        held, base = self.plugin(strip, slot), self.base(strip)

        def entries():
            shown = self.listed(f"/mixer/plugins/settingsMenuForSlot/{strip['gindex']}", slot + base, "/mixer/plugins/settingsMenuForSlot")
            return [("/".join(path), path[-1], entry["pluginSettingsMenuEntry"]) for path, entry in leaves(shown) if entry.get("pluginSettingsMenuEntry")]

        rows = entries()
        head = dict(track_uuid=strip["track_uuid"], name=strip["name"], slot=slot, plugin=held["name"])
        if preset is None:
            if apply:
                raise ValueError("Name the preset.")
            found = sorted({path for path, _, _ in rows if query.casefold() in path.casefold()})
            return dict(state=self.remote.state(), **head, total=len(found), offset=offset, presets=found[offset:offset + limit])
        path = among([((path, name), path) for path, name, _ in rows], preset, "presets")
        if sum(p == path for p, _, _ in rows) != 1:
            raise ValueError(f"Two presets are called {path!r}.")
        try:
            before = self.parameters(strip, slot)
            places = lambda rows: [[p["id"], p.get("position")] for p in rows]
            proof = ["preset", self.session.peer, self.picture([strip["track_uuid"]], ["chain"]), slot, places(before), path]
            if held["instrument"]:
                self.notes.append("Logic may name the track after the preset of its instrument. Undo does not bring the old name back.")
            result = self.preview(**head, preset=path, settings_now=len(before), **confirm(proof, token, apply))
            if not apply:
                return result
            self.ready()
            if self.remote.state()["playing"]:
                raise ValueError("Logic is playing. Stop it first: to make the preset undoable an effect is doubled for a moment, and that would be heard.")
            label, mark = self.session.last.get("/undoLabel"), self.session.count
            looked = dict(tracks=[strip["track_uuid"]], look=["chain", "settings"], slot=slot)
            states = [self.picture(**looked)]
            self._undo_point(strip, looked, states)
            entry = [entry for p, _, entry in entries() if p == path]  # Logic takes only one it has just handed out
            self.parameters(strip, slot)
            sent = self.session.say(f"/mixer/plugins/changeSettingsForPlugin/{strip['gindex']}", archive(dict(pluginSettingsMenuEntry=entry[0])))
            self.session.wait(sent, lambda a, x: a.startswith(GENERIC + "parameterFeedback/") or a == GENERIC + "refresh", 1.5)
            time.sleep(0.4)
            after = {p["id"]: p for p in self.parameters(strip, slot)}
            states.append(self.picture(**looked))
            del states[-2]  # the spare one gone again: as at the start, and no Undo of its own stands between it and the preset
            self.named(mark)
            self.remember(f"preset {path} on {held['name']} of {strip['name']}", label, looked, states)
            moved = [dict(id=p["id"], name=p["name"], before=reading(p), after=reading(after[p["id"]])) for p in before if p["id"] in after and p.get("position") != after[p["id"]].get("position")]
            return dict(result, applied=True, verified=bool(moved), changed=len(moved), changes=moved[:60],
                        **({} if moved else dict(check="No parameter moved: the plug-in may have had these settings already.")), undo="logic_remote_undo brings back all settings, in two entries of the Undo menu. Do not take back only one of them in Logic.")
        finally:
            self.release()

    def _undo_point(self, strip: Result, looked: Result, states: list[Result]) -> None:
        """Loading a preset is not in the Undo menu, and not every setting is told, so it could not be put back by hand. But an
        Undo of a plug-in change brings back the whole strip. So one is made first that leaves nothing behind: an effect is
        copied to the end of the chain and removed again."""
        chain, base = self.chain(strip), self.base(strip)
        end = max((p["slot"] for p in chain), default=-1) + 1
        if end >= SLOTS:
            raise ValueError("The strip has no free slot, and one is needed for a moment to make the preset undoable. Nothing was changed.")
        spare = next((p for p in chain if not p["instrument"]), None)
        if spare:
            self.session.say("/mixer/plugins/copyplugin", archive(dict(sourceTrackID=strip["gindex"], sourceSlot=spare["slot"] + base, destTrackID=strip["gindex"], destSlot=end + base, insert=True, pluginIsMIDI=False)))
        else:
            rows = self.menu(strip, end + base)
            if not rows:
                raise ValueError("Logic lists no effect for this strip. Nothing was changed.")
            self.session.say(f"/mixer/plugins/changePlugin/{strip['gindex']}", archive(dict(pluginSlot=end + base, pluginMenuIndex=next(iter(rows[0][2].values())))))
        there = lambda: any(p["slot"] == end for p in self.chain(strip))
        if not self.until(there):
            raise ValueError("No Undo step could be made for the preset. It was not loaded.")
        time.sleep(0.15)
        states.append(self.picture(**looked))
        self.session.say(f"/mixer/plugins/removePlugin/{strip['gindex']}", end + base)
        self.until(lambda: not there())
        time.sleep(0.15)
        states.append(self.picture(**looked))
        if states[-1] != states[0]:
            raise ValueError("The strip is not as it was after the Undo step for the preset. The preset was not loaded. Read the strip and use Undo in Logic.")

    # ---- routing

    def way(self, strip: Result, way: str) -> list[tuple]:
        """The choices of the input or the output: ((as listed, short), index), the one that is set last of all."""
        shown = self.listed(f"/mixer/io/{way}menu/{strip['gindex']}", 0, f"/mixer/io/{way}menu")
        rows, now = [], None
        for path, entry in leaves(shown):
            index = entry.get("pluginMenuIndex")
            if type(index) is not int or index < -1:  # panners, surround
                continue
            rows.append(((path[-1], short(path[-1])), index))
            if entry.get("pMIChecked"):
                now = (path[-1], index)
        return [*dict.fromkeys(rows), now]

    def routing(self, track: str | None, way: str, to: str | None, query: str, token: str | None, apply: bool) -> Result:
        last = self.session.last
        wide = (last.get("/ati") if isinstance(last.get("/ati"), dict) else {}).get("nc") or []
        table = lambda: [dict(track_uuid=s["track_uuid"], name=s["name"], row=s["row"], **(dict(channels=wide[s["row"] - 1]) if s["row"] <= len(wide) else {}), **{w: (last.get(f"/mixer/io/{w}name/{s['row']}") or {}).get(w + "Name") for w in ("input", "output")}) for s in self.strips()]
        if track is None:
            if to is not None or apply:
                raise ValueError("Name the track to route.")
            return dict(state=self.remote.state(), tracks=[r for r in table() if any(query.casefold() in str(v).casefold() for v in (r["name"], r["input"], r["output"]))])
        strip = self.strip(track)
        *rows, now = self.way(strip, way)
        head = dict(track_uuid=strip["track_uuid"], name=strip["name"], way=way, now=now and now[0])
        if to is None:
            if apply:
                raise ValueError("Say where to.")
            found = [names[0] for names, _ in rows if query.casefold() in names[0].casefold()]
            return dict(state=self.remote.state(), **head, total=len(found), choices=found[:80])
        index = among(rows, to, f"{way}s")
        name = next(names[0] for names, i in rows if i == index)
        looked = dict(tracks=[strip["track_uuid"]], look=["routing"])
        states = [self.picture(**looked)]
        result = self.preview(**head, to=name, **confirm(["routing", self.session.peer, way, now, index, name, states[0]], token, apply))
        if not apply:
            return result
        if now and now[1] == index:
            return dict(result, applied=False, verified=True, why="It is routed there already. Nothing was sent.")
        self.ready()
        old, label, mark = {s["track_uuid"]: s["name"] for s in self.strips()}, last.get("/undoLabel"), self.session.count
        self.session.say(f"/mixer/io/change{way.capitalize()}/{strip['gindex']}", index)
        there = lambda: (self.way(self._here(strip), way)[-1] or (None, None))[1] == index
        if not self.until(there, 3):
            raise ValueError(f"Logic did not take the {way}: it still shows {(self.way(self._here(strip), way)[-1] or ('nothing',))[0]!r}.")
        self.named(mark)
        self.until(lambda: self.picture(**looked) != states[0], 1)
        states.append(self.settled(looked))
        self.remember(f"{way} of {strip['name']} to {name}", label, looked, states)
        shown = next(r for r in table() if r["track_uuid"] == strip["track_uuid"])
        new = {s["track_uuid"]: s["name"] for s in self.strips()}
        came, gone = [n for u, n in new.items() if u not in old], [n for u, n in old.items() if u not in new]
        return dict(result, applied=True, verified=True, after={w: shown[w] for w in ("input", "output")}, undo="logic_remote_undo takes it back.",
                    **(dict(strips_added=came, note="An aux Logic made for a bus that had none, or a strip that has something routed to it again.") if came else {}),
                    **(dict(strips_gone=gone, warning="Nothing is routed to them any more, and Logic leaves such strips out of its list. They come back when something is routed to them.") if gone else {}))

    # ---- sends

    def send_menu(self, strip: Result, slot: int) -> tuple[list[tuple], Result]:
        return self.send_rows(self.listed(f"/mixer/sends/sendsMenuForSlot/{strip['gindex']}", slot - 1, "/mixer/sends/sendmenu"), slot)

    @staticmethod
    def send_rows(shown: list, slot: int) -> tuple[list[tuple], Result]:
        rows, now = [], dict(slot=slot, to=None, mode=None)
        for path, entry in leaves(shown):
            index = entry.get("pluginMenuIndex")
            if type(index) is not int:
                continue
            if index >= -1:
                rows.append(((path[-1], short(path[-1])), index))
                if entry.get("pMIChecked") and index >= 0:
                    now["to"] = path[-1]
            elif entry.get("pMIChecked"):
                now["mode"] = {v: k for k, v in MODES.items()}.get(index, path[-1])
        return list(dict.fromkeys(rows)), now if now["to"] else dict(now, mode=None)

    def sends(self, strip: Result) -> list[Result]:
        """All of a strip. The eight menus are asked for at once and come in that order: three times faster than one by one."""
        address, mark = f"/mixer/sends/sendmenu/{strip['gindex']}", self.session.count
        for place in range(SENDS):
            self.session.say(f"/mixer/sends/sendsMenuForSlot/{strip['gindex']}", place)
        told = lambda: [x for a, x in self.session.since(mark) if a == address and isinstance(x, list)]
        if not self.until(lambda: len(told()) >= SENDS, 8):
            raise RemoteError("Logic does not answer: it may be busy. Read the strip again before anything else.")
        return [now for _, now in (self.send_rows(shown, slot) for slot, shown in enumerate(told()[-SENDS:], 1)) if now["to"]]

    def near(self, strip: Result) -> str:
        """The place of a strip among the eleven Logic tells everything about: they follow the selection, so it is selected.
        Its number, its name and its fader say that it is the one."""
        if type(strip["id"]) is not int:
            raise ValueError(f"No number is known for {strip['name']!r}.")
        self.session.say(SELECT, strip["id"])
        found: list[str] = []

        def there():
            last = self.session.last.copy()
            on = [a.rsplit("/", 1)[1] for a, x in last.items() if a.startswith(mixer.STRIP + "select/") and x]
            if len(on) != 1:
                return False
            level, fader = last.get(f"{mixer.STRIP}volume/volume{on[0]}"), self.session.faders.get(str(strip["gindex"]), {}).get("vL")
            if mixer.places(last).get(strip["row"]) != on[0] or type(level) not in (int, float) or fader is None or abs(level - fader / mixer.FULL) > 0.004:
                return False
            found[:] = on
            return True

        if not self.until(there, 1.2):  # it was selected already, and the eleven stand elsewhere: they move only with a new selection
            if away := next((s for s in self.strips() if s["arrange"] and s["track_uuid"] != strip["track_uuid"] and type(s["id"]) is int), None):
                self.session.say(SELECT, away["id"])
                time.sleep(0.25)
            self.session.say(SELECT, strip["id"])
        if not self.until(there, 2.5):
            raise ValueError(f"Logic does not show the channel strip of {strip['name']!r} to its remote. Its fader, the levels of its sends and the meter of a return can only be reached there.")
        time.sleep(0.15)
        return found[0]

    def level(self, place: str, slot: int) -> Result:
        last = self.session.last
        value = last.get(f"{mixer.STRIP}sends/send{slot}{place}")
        return dict(level_db=mixer.decibels(value, 2) if type(value) in (int, float) else None, reads=last.get(f"{mixer.STRIP}sends/sendval{slot}{place}"), on=not last.get(f"{mixer.STRIP}sends/sendbypass{slot}{place}"))

    def _put(self, address: str, value: float) -> bool:
        self.session.say(address, value)
        return self.until(lambda: type(x := self.session.last.get(address)) in (int, float, bool) and abs(x - value) < 0.0005, 2)

    def send(self, track: str, slot: int | None, to: str | None, mode: str | None, level_db: float | None, on: bool | None, query: str, token: str | None, apply: bool) -> Result:
        strip = self.strip(track)
        now = self.sends(strip)
        head = dict(track_uuid=strip["track_uuid"], name=strip["name"], sends=now)
        change = dict(to=to, mode=mode, level_db=level_db, on=on)
        if all(v is None for v in change.values()):
            if apply:
                raise ValueError("Say what is to change.")
            rows, _ = self.send_menu(strip, slot or min(len(now) + 1, SENDS))
            told = next((r.get("sends") for r in mixer.read(self.session)["tracks"] if r["track_uuid"] == strip["track_uuid"]), None)
            return dict(state=self.remote.state(), **head, levels=told if told is not None else "Not told: select the track in Logic, or set one. They come for eleven strips around the selected one.",
                        buses=[names[0] for names, i in rows if i >= 0 and query.casefold() in names[0].casefold()][:80])
        free = next((n for n in range(1, SENDS + 1) if n not in [s["slot"] for s in now]), None)
        slot = free if slot is None and to is not None else slot
        if slot is None:
            raise ValueError("Name the slot of the send." if to is None else "All sends of this strip are taken.")
        held = next((s for s in now if s["slot"] == slot), None)
        rows, _ = self.send_menu(strip, slot)
        index = among(rows, to, "buses") if to is not None else None
        if held is None and index in (None, -1):
            raise ValueError(f"{strip['name']!r} has no send at slot {slot}.")
        if index == -1 and any(v is not None for k, v in change.items() if k != "to"):
            raise ValueError("A send that goes has no mode and no level.")
        name = next((names[0] for names, i in rows if i == index), None) if index is not None else held["to"]
        result = self.preview(**head, slot=slot, before=held, wanted={k: v for k, v in dict(change, to=name if to is not None else None).items() if v is not None},
                              **confirm(["send", self.session.peer, strip["track_uuid"], slot, now, index, name, mode, level_db, on], token, apply))
        if level_db is not None or on is not None:
            result["selects"] = "The level is set on the strip Logic shows its remote, so the track is selected for that, and the one that was selected again after it."
        if not apply:
            return result
        self.ready()
        looked = dict(tracks=[strip["track_uuid"]], look=["sends"])
        states, label, mark, old = [self.picture(**looked)], self.session.last.get("/undoLabel"), self.session.count, {s["track_uuid"] for s in self.strips()}
        what = f"send {slot} of {strip['name']}"
        for part, code in (("to", index), ("mode", MODES[mode] if mode else None)):
            if code is None or part == "to" and held and held["to"] == name or part == "mode" and (next((s for s in self.sends(self._here(strip)) if s["slot"] == slot), None) or {}).get("mode") == mode:
                continue
            self.session.say(f"/mixer/sends/busMenu/changeMenuIndex/{strip['gindex']}", archive(dict(sendsSlotKey=slot - 1, sendsBusMenuIndexKey=code)))

            def right():
                _, seen = self.send_menu(self._here(strip), slot)
                return seen["mode"] == mode if part == "mode" else (seen["to"] is None) == (code == -1) and (code == -1 or short(seen["to"]) == short(name))

            fine = self.until(right, 3)
            if (seen := self.settled(looked)) != states[-1]:
                states.append(seen)
            if not fine:
                self.named(mark)
                if len(states) > 1:
                    self.remember(what, label, looked, states)
                raise ValueError(f"Logic did not take the {'bus' if part == 'to' else 'mode'} of the send. Read the sends again.")
        if len(states) > 1:
            self.named(mark)
            self.remember(what, label, looked, states)
            result["undo"] = "logic_remote_undo takes back the bus and the mode."
        fine = True
        if level_db is not None or on is not None:
            back = self.selected()
            place = self.near(self._here(strip))
            before = self.level(place, slot)
            if level_db is not None:
                fine &= self._put(f"{mixer.STRIP}sends/send{slot}{place}", 0 if level_db <= SILENCE else mixer.UNITY * 10 ** (level_db / 40))
            if on is not None and before["on"] != on:
                fine &= self._put(f"{mixer.STRIP}sends/sendbypass{slot}{place}", int(not on))
            time.sleep(0.15)
            after = self.level(place, slot)
            if level_db is not None:
                fine &= after["level_db"] == "-inf" if level_db <= SILENCE else type(after["level_db"]) is float and abs(after["level_db"] - level_db) < 0.15
            result.update(level_before=before, level_after=after)
            if held:
                result["put_back"] = {k: SILENCE if before[k] == "-inf" else before[k] for k, v in (("level_db", level_db), ("on", on)) if v is not None}
                result["undo"] = (result["undo"] + " " if "undo" in result else "") + "To take back level and on or off call this again with put_back. Logic's Undo menu has them only when it is set to include mixer steps."
            if back and back["track_uuid"] != strip["track_uuid"]:
                self.session.say(SELECT, back["id"])
        came = [s["name"] for s in self.strips() if s["track_uuid"] not in old]
        return dict(result, applied=True, verified=fine, sends=self.sends(self._here(strip)), **(dict(strips_added=came, note="An aux Logic made for a bus that had none, or a strip that has something routed to it again.") if came else {}))

    # ---- faders and pan

    def faders(self, changes: list[Result], token: str | None, apply: bool) -> Result:
        """Faders and pans of any strips, tracks or not. Logic takes them for the eleven strips around the selected one, so one
        selection serves all of the asked that are among them. The way back is exact: the positions Logic had."""
        shown = lambda strip: self.session.faders.get(str(strip["gindex"]), {}).get("vL")
        same = lambda a, b: a is not None and b is not None and abs(a - b) < 1e-5  # less than a thousandth of a dB
        rows, playing = [], self.remote.state()["playing"]
        for change in changes:
            ways = [k for k in ("by", "db", "position") if isinstance(change, dict) and change.get(k) is not None]
            if not isinstance(change, dict) or not set(change) <= {"track", "by", "db", "position", "pan"} or not isinstance(change.get("track"), str) or len(ways) > 1 or not ways and change.get("pan") is None:
                raise ValueError(f"A change is a track with one of by (dB more or less), db (dB to go to) or position, with pan, or both: {change!r}")
            strip, value, pan = self.strip(change["track"]), change.get(ways[0]) if ways else None, change.get("pan")
            if (level := shown(strip)) is None:
                raise ValueError(f"Logic does not tell the fader of {strip['name']!r}.")
            now, to = level / mixer.FULL, None
            if ways and (type(value) not in (int, float) or not math.isfinite(value)):
                raise ValueError(f"{ways[0]} of {strip['name']!r} is a number, not {value!r}.")
            if pan is not None and (type(pan) is not int or not -64 <= pan <= 63):
                raise ValueError(f"pan of {strip['name']!r} is a whole number from -64 to 63, not {pan!r}.")
            if ways == ["by"]:
                if not now:
                    raise ValueError(f"The fader of {strip['name']!r} is all the way down: give db instead of by.")
                to = now * 10 ** (value / 40)
            elif ways:
                to = value if ways == ["position"] else 0.0 if value <= SILENCE else mixer.UNITY * 10 ** (value / 40)
            if to is not None and not 0 <= to <= 1.0001:
                raise ValueError(f"The fader of {strip['name']!r} stands at {mixer.decibels(now, 2)} dB and goes up to {mixer.decibels(1.0, 2)} dB. Nothing was sent.")
            rows.append(dict(strip=strip, now=now, to=None if to is None else min(to, 1.0), pan=pan))
        if len({r["strip"]["track_uuid"] for r in rows}) != len(rows):
            raise ValueError("Name every strip once.")
        proof = ["faders", self.session.peer, [[r["strip"]["track_uuid"], r["now"]] for r in rows], changes]
        told = [dict(track_uuid=r["strip"]["track_uuid"], name=r["strip"]["name"], before_db=mixer.decibels(r["now"], 2), **(dict(to_db=mixer.decibels(r["to"], 2)) if r["to"] is not None else {}), **(dict(pan=r["pan"]) if r["pan"] is not None else {})) for r in rows]
        result = self.preview(changes=told, selects="Tracks are selected one after another for this, and the one that was selected again after it.", **confirm(proof, token, apply))
        result.pop("redo_notice", None)  # a fader is no edit: Redo was still there after it
        if not apply:
            return result
        self.ready()
        others = {s["track_uuid"]: (s["name"], shown(s)) for s in self.strips() if s["track_uuid"] not in {r["strip"]["track_uuid"] for r in rows}}
        chosen, left, done = self.selected(), list(rows), []
        try:
            while left:
                first = left[0]
                self.near(self._here(first["strip"]))
                at, last = mixer.places(self.session.last.copy()), self.session.last.copy()
                for row in list(left):
                    place = at.get(self._here(row["strip"])["row"])
                    value = lambda name: last.get(f"{mixer.STRIP}{name}{place}")
                    if place is None or type(value("volume/volume")) not in (int, float) or not playing and not same(value("volume/volume"), shown(row["strip"]) / mixer.FULL):
                        if row is first:
                            raise RemoteError(f"Logic shows two levels for {row['strip']['name']!r}.")
                        continue  # not among the eleven, or not told anew yet: it gets a turn of its own
                    mode = value("automation/")
                    if playing and (mixer.AUTOMATION.get(mode, mode) in WRITING or type(mixer.AUTOMATION.get(mode, mode)) is int):
                        raise ValueError(f"Logic is playing and {row['strip']['name']!r} writes automation: this would be recorded.")
                    row.update(was=value("volume/volume"), was_pan=value("volume/pan"))
                    left.remove(row)
                    done.append(row)
                    if row["to"] is not None and not same(shown(row["strip"]) / mixer.FULL, row["to"]):  # one that is linked to another may be there already
                        if not self._put(f"{mixer.STRIP}volume/volume{place}", row["to"]) or not playing and not self.until(lambda: same(shown(row["strip"]) / mixer.FULL, row["to"]), 2):
                            raise RemoteError(f"The fader of {row['strip']['name']!r} was sent, and Logic does not show it.")
                    if row["pan"] is not None and not self._put(f"{mixer.STRIP}volume/pan{place}", (row["pan"] + 64) / 127):
                        raise RemoteError(f"The pan of {row['strip']['name']!r} was sent, and Logic does not show it.")
        except (ValueError, RemoteError) as exc:
            back = not done or self._faders_back(done, shown, same)
            raise ValueError(f"{exc} {'Every fader is back where it was.' if back else 'Not every fader could be put back: ' + ', '.join(str(r['strip']['name']) for r in done) + '. Read the mixer.'}") from exc
        finally:
            if chosen and self.session.alive:
                self.remote.choose(chosen)
        time.sleep(0.15)
        for row, line in zip(rows, told):
            line["after_db"] = mixer.decibels(shown(row["strip"]) / mixer.FULL, 2)
        moved = [] if playing else [name for uuid, (name, level) in others.items() if level is not None and any(s["track_uuid"] == uuid and not same(shown(s) / mixer.FULL, level / mixer.FULL) for s in self.strips())]
        right = playing or all(r["to"] is None or same(shown(r["strip"]) / mixer.FULL, r["to"]) for r in rows)
        return dict(result, applied=True, verified=right and not moved, **(dict(also_moved=moved, warning="These strips moved along: a group in the Mixer links them. Take it back with put_back and tell the user.") if moved else {}),
                    **(dict(note="Logic is playing: where the volume is automated the fader goes back to its curve.") if playing else {}),
                    put_back=[dict(track=r["strip"]["track_uuid"], **(dict(position=r["was"]) if r["to"] is not None else {}), **(dict(pan=round(r["was_pan"] * 127) - 64) if r["pan"] is not None else {})) for r in rows],
                    undo="To take it back call this with changes=put_back. Logic's Undo menu has faders only when it is set to include mixer steps.")

    def _faders_back(self, rows: list[Result], shown, same) -> bool:
        try:
            for row in reversed(rows):
                place = self.near(self._here(row["strip"]))
                for name, value, asked in (("volume/volume", row["was"], row["to"]), ("volume/pan", row["was_pan"], row["pan"])):
                    if asked is not None and not self._put(f"{mixer.STRIP}{name}{place}", value):
                        return False
            return self.until(lambda: all(r["to"] is None or same(shown(r["strip"]) / mixer.FULL, r["was"]) for r in rows), 1)
        except (ValueError, RemoteError):
            return False

    # ---- stacks

    def stack(self, tracks: list[str], kind: str, token: str | None, apply: bool) -> Result:
        """Tracks that lie one below the other, put into a new stack. The selection is grown from the first to the last."""
        strips = self.strips()
        wanted = sorted((self.strip(t) for t in tracks), key=lambda s: s["row"])
        lanes = [s for s in strips if s["arrange"]]
        uuids = [s["track_uuid"] for s in wanted]
        if len(set(uuids)) != len(uuids) or not all(s["arrange"] and not s["hidden"] for s in wanted):
            raise ValueError("Name tracks of the arrangement that can be seen, each once.")
        first = next(i for i, s in enumerate(lanes) if s["track_uuid"] == uuids[0])
        if [s["track_uuid"] for s in lanes[first:first + len(wanted)]] != uuids:
            raise ValueError("The tracks have to lie one below the other: Logic lets its remote grow a selection, not pick single tracks. In between: "
                             + ", ".join(repr(s["name"]) for s in lanes[first:next(i for i, s in enumerate(lanes) if s["track_uuid"] == uuids[-1])] if s["track_uuid"] not in uuids))
        if any(s["kind"] == 7 for s in wanted):
            raise ValueError("One of these is a stack itself.")
        looked = dict(tracks=[], look=["routing"])
        states = [self.picture(**looked)]
        routes = lambda: {r[0]: r[1:] for r in self.picture(**looked)["routing"]}
        old = routes()
        result = self.preview(kind=kind, tracks=[dict(track_uuid=s["track_uuid"], name=s["name"], output=old[s["track_uuid"]][1]) for s in wanted], **confirm(["stack", self.session.peer, kind, uuids, states[0]], token, apply))
        if not apply:
            return result
        self.ready()
        self.session.say(SELECT, wanted[0]["id"])
        chosen = lambda: {str(self.session.last.get(f"{mixer.STRIP}track#{a.rsplit('/', 1)[1]}")) for a, x in self.session.last.copy().items() if a.startswith(mixer.STRIP + "select/") and x}
        for n, s in enumerate(wanted, 1):
            refused = self.press(DOWN)[1] if n > 1 else None
            in_sight = lambda: chosen() <= {str(w["number"]) for w in wanted[:n]} and (n > 6 or len(chosen()) == n)
            if not self.until(in_sight, 2.5):
                raise ValueError(f"The tracks could not be selected, no stack was made. {refused or ''} The tracks area has to be in focus: Cycle Through Window Views (2315).")
            time.sleep(0.05)
        label = self.session.last.get("/undoLabel")
        for turn in [WINDOWS] * 3 + [VIEWS] * 5 + [None]:
            sent = self.remote.send(STACKS[kind])
            if turn is None or "focused view" not in str(sent.get("refused")):
                break
            self.session.say(SEND, turn)
            time.sleep(0.3)
        if not sent.get("taken") or "dialog" in sent:
            raise ValueError(f"Logic did not make the stack: {sent.get('refused') or sent.get('dialog') or 'it says nothing'}")
        grown = lambda: [s for s in self.strips() if s["track_uuid"] not in old]
        self.until(lambda: len(grown()) == 1 and all(routes().get(u, [0, None])[1] != old[u][1] for u in uuids) if kind == "summing" else len(grown()) == 1, 3)
        time.sleep(0.2)
        now, new = routes(), grown()
        states.append(self.picture(**looked))
        if states[1] == states[0]:
            raise ValueError("Logic took the command and no stack came of it.")
        self.remember(f"{kind} stack of {len(uuids)} tracks", label, looked, states)
        bus = now[new[0]["track_uuid"]][0] if len(new) == 1 else None
        inside = [u for u in uuids if u in now and now[u][1] == bus]
        others = [u for u in old if u not in uuids and now.get(u) != old[u]]
        place = [s["track_uuid"] for s in self.strips() if s["arrange"]]
        below = len(new) == 1 and new[0]["track_uuid"] in place and place[place.index(new[0]["track_uuid"]) + 1:][:len(uuids)] == uuids
        folded = not any(u in now for u in uuids)  # Logic closes a new folder stack, and what is in a closed one is not listed
        fine = not others and (kind == "folder" and len(new) == 1 and new[0]["kind"] == 8 and (folded or below) or kind == "summing" and below and bool(bus) and inside == uuids)
        return dict(result, applied=True, verified=fine, stack=[dict(track_uuid=s["track_uuid"], name=s["name"], input=now[s["track_uuid"]][0], output=now[s["track_uuid"]][1]) for s in new],
                    after=[dict(track_uuid=u, name=next(s["name"] for s in wanted if s["track_uuid"] == u), output=now.get(u, [None, None])[1]) for u in uuids], routed_elsewhere=others, **(dict(folded="The stack is closed: Logic lists its tracks again when it is opened.") if folded else {}),
                    undo="logic_remote_undo takes it back." + ("" if fine else " It is not what was asked for: take it back or read logic_remote_routing."))


def undo(remote, token: str | None, apply: bool) -> Result:
    """Take back the last thing done here. Every entry Undo takes is followed by a look at the strips."""
    label, command = remote.own[-1]
    entry, desk, state = command["desk"], Desk(remote), remote.state()
    try:
        plain = lambda seen: {k: v for k, v in seen.items() if k != "settings"}  # parameters set since then go with it
        result = dict(state=state, own_actions=remote.mine(), until=remote.base, takes_back=entry["what"], entries=len(entry["states"]) - 1)
        look = dict(entry["look"], look=[x for x in entry["look"]["look"] if x != "settings"])
        left = plain(entry["states"][-1])
        desk.until(lambda: remote.state()["undo"] == label and desk.picture(**look) == left, 1.5)  # Logic may still be telling
        now, state = desk.picture(**look), remote.state()
        result["state"] = state
        if state["undo"] != label or now != left:
            differs = desk.differing(now, left) + ([f"the last action in Logic is {state['undo']!r}, not {label!r}"] if state["undo"] != label else [])
            if apply:
                raise ValueError("Nothing was sent: the strips are not as this step left them. " + "; ".join(differs)[:900] + ". See logic_command_guide topic='undo refused'.")
            return dict(result, possible=False, differs=differs)
        proof = ["undo", remote.session.peer, label, now, entry["what"]]
        result.update(possible=True, **confirm(proof, token or (digest(proof) if apply else None), apply))
        if not apply:
            return result
        desk.ready()
        for done, wanted in enumerate(reversed(entry["states"][:-1])):
            mark, refused = desk.press(UNDO)
            if not refused and desk.until(lambda: desk.picture(**entry["look"]) in (wanted, entry["states"][0]), 4):
                desk.named(mark)
                if desk.picture(**entry["look"]) == entry["states"][0]:
                    break  # with plug-in steps in the project's Undo history (a setting of Logic) a preset has an entry of its own
                continue
            seen = desk.picture(**entry["look"])
            result.update(applied=done > 0, verified=False, refused=refused, now=seen)
            if not refused and plain(seen) == plain(entry["states"][-1 - done]) and any(a in ("/undoLabel", "/redoLabel") for a, _ in desk.session.since(mark)):
                desk.session.say(SEND, REDO)  # it was another action of the same name
                desk.named(desk.session.count)
                result["note"] = "Undo took back something else of the same name, so Redo was sent at once. Read the project before the next step."
            else:
                result["note"] = "Undo was refused, nothing happened." if refused else "After Undo the strips are not as they were before. Read them before the next step."
            return result
        remote.own.pop()
        if not remote.own:
            remote.base = None
        return dict(result, applied=True, verified=True, own_actions=remote.mine(), after=remote.state(), back_to_the_start=remote.base is None,
                    verification_scope="Plug-ins, routing, sends and settings that Logic tells its remote, on the strips concerned. Not sound, side chains or track names.")
    finally:
        desk.release()
