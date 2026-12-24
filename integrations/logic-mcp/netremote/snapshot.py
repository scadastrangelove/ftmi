"""The whole mixer of the connected Logic remembered in one call, and what is different in another.

What is remembered stays in the memory of this process, also over a new connection, and is never written to a disk. Reading
asks for a lot and changes nothing: 27 strips with 108 plug-ins and 2900 settings took four seconds on 2026-12-24. Pan,
automation mode and the levels of sends come for eleven strips only, those around the selected track; for the others tracks
have to be selected one after another, which is done only when asked for.
"""

from __future__ import annotations

from collections import Counter
from difflib import SequenceMatcher
import time
from typing import Any

from . import meter, mixer
from .desk import Desk, reading, short
from .session import RemoteError

Result = dict[str, Any]
MOST = 12  # that are kept
STRIP = ("volume_db", "mute", "solo", "input", "output", "pan", "pan_spread", "automation")
SCOPE = ("Compared: which strips there are and their order, volume and levels of sends to 0.01 dB, pan, automation mode, mute, solo, inputs and outputs, plug-ins with bypass and every setting they tell, sends, regions by place and length. "
         "Not seen: notes and audio inside regions, automation curves, record enable, and settings a plug-in does not tell its remote, such as Compressor Output Gain and the side chain input.")


def _still(desk: Desk) -> list:
    """What moves when somebody works in the project meanwhile."""
    return [desk.picture([], ["chain", "routing"]), {k: dict(v) for k, v in desk.session.faders.items()}, desk.session.last.get("/undoLabel")]


def _place(desk: Desk) -> Result:
    tempo = desk.session.last.get("/logicClock/currentTempo")
    return dict(playhead=".".join(str(n) for n in meter.bar_of(desk.session.place) or ()) or None, tempo=round(tempo / 10000, 2) if type(tempo) is int else None)


def _near(desk: Desk, rows: dict[int, Result]) -> None:
    """Pan, automation and levels of sends, for the strips among the eleven that have none yet."""
    last = desk.session.last.copy()
    for row, place in mixer.places(last).items():
        if row in rows and "pan" not in rows[row]:
            value = lambda name: last.get(f"{mixer.STRIP}{name}{place}")
            pan, spread, mode = value("volume/pan"), value("volume/panspread"), value("automation/")
            if type(pan) not in (int, float):
                continue
            rows[row].update(pan=round(pan * 127) - 64, automation=mixer.AUTOMATION.get(mode, mode), **(dict(pan_spread=round(spread, 3)) if type(spread) in (int, float) else {}))
            for send in rows[row]["sends"]:
                level = value(f"sends/send{send['slot']}")
                send.update(level_db=mixer.decibels(level, 2) if type(level) in (int, float) else None, on=not value(f"sends/sendbypass{send['slot']}"))


def take(remote, tracks: list[str], select_tracks: bool) -> Result:
    """Everything Logic tells of these strips, or of all."""
    desk = Desk(remote)
    if (state := remote.state())["playing"] or state["recording"]:
        raise ValueError("Logic is playing: automation moves the mixer then. Stop it first.")
    if (asked := remote.question()) is not None:
        raise ValueError(f"Logic is asking its user something: {asked}")
    wanted = {desk.strip(t)["track_uuid"] for t in tracks}
    strips = [s for s in desk.strips() if s["track_uuid"] and type(s["gindex"]) is int and (not wanted or s["track_uuid"] in wanted)]
    before, missing, rows, told = _still(desk), [], {}, {r["row"]: r for r in mixer.read(desk.session)["tracks"]}
    try:
        for strip in strips:
            row, io = strip["row"], lambda way: (desk.session.last.get(f"/mixer/io/{way}name/{strip['row']}") or {}).get(way + "Name")
            fader = desk.session.faders.get(str(strip["gindex"]), {}).get("vL")
            seen = dict(track_uuid=strip["track_uuid"], name=strip["name"], volume_db=None if fader is None else mixer.decibels(fader / mixer.FULL, 2), fader=None if fader is None else fader / mixer.FULL,
                        **{k: told[row].get(k) for k in ("mute", "solo")}, input=io("input"), output=io("output"), plugins=[], sends=[dict(s, to=short(s["to"])) for s in desk.sends(strip)])
            for plugin in desk.chain(strip):
                plugin = dict(plugin, settings=None)
                seen["plugins"].append(plugin)
                try:
                    plugin["settings"] = {p["id"]: dict(name=p["name"], kind=p["kind"], position=p.get("position"), reads=reading(p)) for p in desk.parameters(strip, plugin["slot"]) if p["kind"] != "button"}
                except (ValueError, RemoteError) as exc:
                    if not desk.session.alive:
                        raise
                    missing.append(f"settings of {plugin['name']} at slot {plugin['slot']} of {strip['name']!r}: {exc}")
            rows[row] = seen
    finally:
        desk.release()
    _near(desk, rows)
    if select_tracks:
        chosen = desk.selected()
        for strip in strips:
            if "pan" not in rows[strip["row"]]:
                try:
                    desk.near(strip)
                except ValueError:
                    pass  # it is named below
                _near(desk, rows)
        if chosen:
            remote.choose(chosen)
    lanes = remote.arrangement()
    regions = {t["track_uuid"]: [dict(start=r["start"], length=r["length"], loop=r["loop"], reads=f"bar {r['bar']:g}, {r['bars']:g} long" if "bar" in r else f"tick {r['project_tick']:g}, {r['duration_ticks']:g} long") for r in t["regions"]] for t in lanes or []}
    if lanes is None or None in regions:
        regions = None
        missing.append("regions: Logic did not tell them")
    if _still(desk) != before:
        raise ValueError("The project changed while it was read. Nothing was remembered: do it again when nobody works in it.")
    if far := [r["name"] for r in rows.values() if "pan" not in r]:
        missing.append(f"pan, automation mode and levels of sends of {len(far)} strips" + ("" if select_tracks else ": select_tracks=true reads them too") + f" ({', '.join(map(str, far[:6]))}{', …' if len(far) > 6 else ''})")
    if muted := sum(r["mute"] is None for r in rows.values()):
        missing.append(f"mute of {muted} strips: something is soloed, and Logic shows the others as muted")
    return dict(peer=desk.session.peer, at=time.strftime("%H:%M:%S"), undo=state["undo"], **_place(desk), of=sorted(wanted), select_tracks=select_tracks, strips=list(rows.values()), regions=regions, missing=missing)


def counted(shot: Result) -> Result:
    plugins = [p for s in shot["strips"] for p in s["plugins"]]
    return dict(strips=len(shot["strips"]), plugins=len(plugins), settings=sum(len(p["settings"] or ()) for p in plugins), sends=sum(len(s["sends"]) for s in shot["strips"]),
                regions=None if shot["regions"] is None else sum(len(r) for r in shot["regions"].values()))


def _chain(then: Result, now: Result):
    """The differences of two chains. Plug-ins are matched in their order, so that one put in above the others is one
    difference and not one for each below it."""
    old, new = then["plugins"], now["plugins"]
    key = lambda chain: [p["id"] if p["id"] is not None else p["name"] for p in chain]
    pairs, gone, came = [], [], []
    for op, a, b, c, d in SequenceMatcher(None, key(old), key(new), autojunk=False).get_opcodes():
        if op == "equal":
            pairs += zip(old[a:b], new[c:d])
        else:
            gone, came = gone + old[a:b], came + new[c:d]
    shifted = bool(gone or came)
    for was in list(gone):
        if twin := next((p for p in came if key([p]) == key([was])), None):
            gone.remove(was)
            came.remove(twin)
            pairs.append((was, twin))
            yield dict(what="plugin moved", plugin=was["name"], before=f"slot {was['slot']}", after=f"slot {twin['slot']}")
    for p in gone:
        yield dict(what="plugin", slot=p["slot"], before=p["name"], after=None)
    for p in came:
        yield dict(what="plugin", slot=p["slot"], before=None, after=p["name"])
    for was, is_ in sorted(pairs, key=lambda x: x[1]["slot"]):
        head = dict(slot=is_["slot"], plugin=is_["name"])
        if not shifted and was["slot"] != is_["slot"]:
            yield dict(what="plugin moved", plugin=is_["name"], before=f"slot {was['slot']}", after=f"slot {is_['slot']}")
        if was["bypassed"] != is_["bypassed"]:
            yield dict(what="bypass", **head, before=was["bypassed"], after=is_["bypassed"])
        if was["settings"] is None or is_["settings"] is None:
            continue
        for number in dict.fromkeys([*was["settings"], *is_["settings"]]):
            a, b = was["settings"].get(number), is_["settings"].get(number)
            mark = lambda x: x and (x["position"], x["reads"] if x["kind"] == "shown" else None)
            if mark(a) != mark(b):
                yield dict(what="setting", **head, id=number, parameter=(b or a)["name"], before=a and a["reads"], after=b and b["reads"],
                           **(dict(read_only=True) if (b or a)["kind"] == "shown" else dict(put_back=dict(id=number, position=a["position"])) if a and a["position"] is not None else {}))


def differences(then: Result, now: Result) -> tuple[list[Result], list[str]]:
    """(what is different, what could not be compared), the strips in the order they have now."""
    old, new, rows = {s["track_uuid"]: s for s in then["strips"]}, {s["track_uuid"]: s for s in now["strips"]}, []
    unknown: Counter = Counter()
    for uuid, strip in old.items():
        if uuid not in new:
            rows.append(dict(track_uuid=uuid, name=strip["name"], what="strip", before="there", after=None))
    both = [u for u in new if u in old]
    if both != [u for u in old if u in new]:
        rows.append(dict(what="order of strips", before=[old[u]["name"] for u in old if u in new], after=[new[u]["name"] for u in both]))
    for uuid, is_ in new.items():
        head = dict(track_uuid=uuid, name=is_["name"])
        if uuid not in old:
            rows.append(dict(head, what="strip", before=None, after="there"))
            continue
        was = old[uuid]
        if was["name"] != is_["name"]:
            rows.append(dict(head, what="name", before=was["name"], after=is_["name"]))
        for what in STRIP:
            a, b = was.get(what), is_.get(what)
            if a is None or b is None:
                if what in ("volume_db", "mute", "solo", "pan"):
                    unknown[{"pan": "pan and automation mode"}.get(what, what) + " of {} strips"] += 1
            elif a != b:
                rows.append(dict(head, what=what, before=a, after=b, **(dict(put_back=dict(track=uuid, position=was["fader"])) if what == "volume_db" and "fader" in was else dict(put_back=dict(track=uuid, pan=a)) if what == "pan" else {})))
        rows += [dict(head, **row) for row in _chain(was, is_)]
        unknown["settings of {} plug-ins"] += sum(p["settings"] is None for p in is_["plugins"])
        sends = [{s["slot"]: s for s in x["sends"]} for x in (was, is_)]
        for slot in sorted(set(sends[0]) | set(sends[1])):
            a, b = (x.get(slot) for x in sends)
            if not a or not b or (a["to"], a["mode"]) != (b["to"], b["mode"]):
                rows.append(dict(head, what="send", slot=slot, before=a and {k: v for k, v in a.items() if k != "slot"}, after=b and {k: v for k, v in b.items() if k != "slot"}))
                continue
            for what in ("level_db", "on"):
                if a.get(what) is None or b.get(what) is None:
                    unknown["level of {} sends"] += what == "level_db"
                elif a[what] != b[what]:
                    rows.append(dict(head, what=f"send {what}", slot=slot, to=b["to"], before=a[what], after=b[what]))
        if then["regions"] is not None and now["regions"] is not None:
            lanes = [Counter((r["start"], r["length"], r["loop"], r["reads"]) for r in x["regions"].get(uuid, [])) for x in (then, now)]
            if lanes[0] != lanes[1]:
                only = lambda a, b: [r[3] + (", looped" if r[2] else "") for r in sorted((a - b).elements())]
                rows.append(dict(head, what="regions", before=sum(lanes[0].values()), after=sum(lanes[1].values()), gone=only(*lanes)[:20], came=only(*lanes[::-1])[:20]))
    if then["regions"] is None or now["regions"] is None:
        unknown["regions"] += 1
    if then["playhead"] == now["playhead"] and then["tempo"] != now["tempo"]:
        rows.append(dict(what="tempo", before=then["tempo"], after=now["tempo"]))
    return rows, [what.format(n) for what, n in unknown.items() if n]


def tool(remote, action: str, name: str | None, to: str | None, tracks: list[str], select_tracks: bool, offset: int, limit: int) -> Result:
    kept = remote.snapshots
    listed = lambda: [dict(name=n, at=s["at"], peer=s["peer"], undo=s["undo"], playhead=s["playhead"], **counted(s)) for n, s in kept.items()]
    if action == "list":
        return dict(snapshots=listed())
    if not name:
        raise ValueError("Name the snapshot.")
    if action != "take" and (tracks or select_tracks):
        raise ValueError("tracks and select_tracks are said when a snapshot is taken; a comparison reads the same again.")
    if action != "compare" and to is not None:
        raise ValueError("to belongs to action=compare.")
    if action == "take":
        if name in kept:
            raise ValueError(f"There is a snapshot {name!r} from {kept[name]['at']}. Take another name, or forget that one first.")
        if len(kept) >= MOST:
            raise ValueError(f"{MOST} snapshots are kept at most. Forget one first: {', '.join(kept)}.")
        shot = take(remote, tracks, select_tracks)
        kept[name] = shot
        return dict(state=remote.state(), name=name, at=shot["at"], playhead=shot["playhead"], tempo=shot["tempo"], **counted(shot), not_told=shot["missing"], snapshots=list(kept), scope=SCOPE)
    for one in (name, *([to] if to is not None else [])):
        if one not in kept:
            raise ValueError(f"There is no snapshot {one!r}. " + (f"There are: {', '.join(kept)}." if kept else "None was taken since this server was started."))
    if action == "forget":
        del kept[name]
        return dict(forgotten=name, snapshots=list(kept))
    then = kept[name]
    if to is None and then["peer"] != remote.need().peer:
        raise ValueError(f"{name!r} was taken from {then['peer']!r}, and connected is {remote.session.peer!r}.")
    if to is None:
        there = {s["track_uuid"] for s in Desk(remote).strips()}
        now = take(remote, [t for t in then["of"] if t in there], then["select_tracks"]) if not then["of"] or there & set(then["of"]) else None
    else:
        now = kept[to]
    if now is None or not {s["track_uuid"] for s in then["strips"]} & {s["track_uuid"] for s in now["strips"]}:
        raise ValueError(f"None of the strips of {name!r} is there: another project is open, or they are all gone.")
    rows, unknown = differences(then, now)
    notes = []
    if (then["playhead"], then["tempo"]) != (now["playhead"], now["tempo"]) and any(r.get("read_only") for r in rows):
        notes.append(f"The playhead stood at {then['playhead']} (tempo {then['tempo']}), now at {now['playhead']} ({now['tempo']}). A read-only setting can follow the tempo there, such as Deviation of Tape Delay: put the playhead back and compare again.")
    if rows and all(r.get("read_only") for r in rows):
        notes.append("Only values differ that a plug-in shows and nobody can set.")
    if any(r["what"] == "strip" and r["after"] is None for r in rows):
        notes.append("A strip that nothing is routed to any more is gone from Logic's list, not from the project: see logic_remote_routing.")
    if then["of"] != now["of"]:
        notes.append("The two were not taken of the same strips, or some are gone.")
    return dict(same=not rows, name=name, at=then["at"], to=to or "now", total=len(rows), offset=offset, counts=dict(Counter(r["what"] for r in rows)), differences=rows[offset:offset + limit],
                not_compared=unknown, notes=notes, compared=counted(now), scope=SCOPE, **(dict(state=remote.state()) if to is None else {}))
