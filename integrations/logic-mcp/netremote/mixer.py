"""The mixer as Logic 11 tells it to its remote. Reads only what has already arrived: nothing is asked and nothing is sent.

There are two sources, seen on Logic 11.1.2 on 2026-12-23. The list of all faders has volume, mute and solo of every track, and
the plug-ins and outputs come for every track too, under the row the track has in the track list. Pan, record enable, automation
mode and sends come for eleven strips only, those around the selected track. So a value that is missing is not a value of zero."""

from __future__ import annotations

import math
from typing import Any

from .session import Session

Result = dict[str, Any]
STRIP, FADERS = "/cs/mixer/", "/gtFaderData"
UNITY, FULL = 90 / 127, 127 << 24  # the fader at 0 dB, and a fader all the way up in the list of all faders
AUX = 1 << 19  # the ids of strips that are only in the Mixer begin here, those of tracks at 1 << 18
AUTOMATION = {0: "off", 1: "read", 2: "touch", 3: "latch"}
WHAT = ("volume_db", "pan", "mute", "solo", "record", "automation", "sends", "plugins", "output")


def decibels(position: float, digits: int = 1) -> float | str:
    """40 dB to every power of ten, as the strip itself reads."""
    return round(40 * math.log10(position / UNITY), digits) + 0.0 if position > 0 else "-inf"


def fits(short: Any, name: Any) -> bool:
    """Whether a strip that shows a name as GhstInThHal can be the one called Ghost in the Hallway. How Logic shortens other
    letters than the Latin ones was not seen: those are not held against it."""
    short, name = str(short).casefold(), str(name).casefold()
    return not (short + name).isascii() or all(c in rest for rest in [iter(name)] for c in short)


def places(last: Result) -> dict[int, str]:
    """Which of the eleven places a row of the listing has now. Tracks and what is only in the Mixer are counted apart: Stereo
    Out was number 25, and so was an aux, which the listing has as -1. Then the name they show has to tell."""
    listing = last.get("/ati") if isinstance(last.get("/ati"), dict) else {}
    ids, rows = listing.get("BgTrackInfoTrackIDKey", []), {}
    for i, number in enumerate(listing.get("tn", [])):
        entry, own = (listing.get("n") or [])[i:i + 1], ids[i] if i < len(ids) else None
        if number == -1 and type(own) is int and own >= AUX:
            number = own & 0xFFFF
        rows.setdefault(str(number), []).append((i + 1, entry[0].get("name") if entry and isinstance(entry[0], dict) else None))
    found: dict[int, list[str]] = {}
    for address, number in last.items():
        if address.startswith(STRIP + "track#") and str(number).isdigit():
            place = address[len(STRIP + "track#"):]
            short = last.get(f"{STRIP}trackname{place}")
            here = [r for r in rows.get(str(number), []) if not short or fits(short, r[1])]
            if len(here) == 1:
                found.setdefault(here[0][0], []).append(place)
    return {row: at[0] for row, at in found.items() if len(at) == 1}


def _near(last: Result, place: str) -> Result:
    """What only those strips tell that are among the eleven."""
    value = lambda name: last.get(f"{STRIP}{name}{place}")
    sends = []
    for slot in range(1, 9):
        to = value(f"sends/sendname{slot}")
        if to not in (None, "", "--"):
            level = value(f"sends/send{slot}")
            sends.append(dict(slot=slot, to=to, level=value(f"sends/sendval{slot}"), **(dict(level_db=decibels(level, 2)) if type(level) in (int, float) else {}), bypassed=bool(value(f"sends/sendbypass{slot}"))))
    row = dict(sends=sends)
    if type(pan := value("volume/pan")) in (int, float):
        row["pan"] = round(pan * 127) - 64
    if (record := value("record/")) is not None:
        row["record"] = bool(record)
    if (mode := value("automation/")) is not None:
        row["automation"] = AUTOMATION.get(mode, mode)
    return row


def read(session: Session) -> Result:
    """Every track Logic lists with its strip. While something is soloed Logic shows all the others as muted: whether they are
    muted themselves is not known then, and mute is None."""
    last, faders = session.last.copy(), session.faders
    listing = last.get("/ati") if isinstance(last.get("/ati"), dict) else {}
    numbers, names, ids = (listing.get(key, []) for key in ("tn", "n", "BgTrackInfoTrackUUIDKey"))
    soloed, near = bool(last.get(STRIP + "soloactive")), places(last)
    tracks = []
    for i, number in enumerate(numbers):
        entry, uuid = names[i] if i < len(names) else None, ids[i] if i < len(ids) else None
        entry = entry if isinstance(entry, dict) else {}
        row = dict(row=i + 1, track=number, name=entry.get("name"), track_uuid=uuid.upper() if isinstance(uuid, str) and uuid else None)
        shown = dict(faders.get(str(entry.get("gindex")), {}))
        if "vL" in shown:
            row["volume_db"] = decibels(shown["vL"] / FULL)
        if "s" in shown:
            row["solo"] = bool(shown["s"])
        if "m" in shown:
            row["mute"] = None if soloed and shown["m"] and not shown.get("s") else bool(shown["m"])
        plugins = last.get(f"/mixer/plugins/audio/{i + 1}")
        if isinstance(plugins, list):
            row["plugins"] = [dict(slot=p.get("pluginSlot"), name=p.get("pluginLongName"), bypassed=bool(p.get("bypassed"))) for p in plugins if isinstance(p, dict)]
        if isinstance(output := last.get(f"/mixer/io/outputname/{i + 1}"), dict):
            row["output"] = output.get("outputName")
        if i + 1 in near:
            row.update(_near(last, near[i + 1]))
        tracks.append(row)
    return dict(solo_active=soloed, tracks=tracks)


def changes(before: Result, after: Result) -> list[Result]:
    """What moved on tracks that are in both. What was not told before or is not told now is no change."""
    old = {row["track_uuid"]: row for row in before["tracks"] if row["track_uuid"]}
    found = []
    for row in after["tracks"]:
        was = old.get(row["track_uuid"])
        for what in WHAT if was else ():
            if what in ("plugins", "output") and was["row"] != row["row"]:
                continue  # the list of plug-ins goes by rows, and it follows a moved track a little later
            if was.get(what) is not None and row.get(what) is not None and was[what] != row[what]:
                found.append(dict(track=row["track"], name=row["name"], track_uuid=row["track_uuid"], what=what, before=was[what], after=row[what]))
    return found
