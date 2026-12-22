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
AUTOMATION = {0: "off", 1: "read", 2: "touch", 3: "latch"}
WHAT = ("volume_db", "pan", "mute", "solo", "record", "automation", "sends", "plugins", "output")


def decibels(position: float) -> float | str:
    """40 dB to every power of ten, as the strip itself reads."""
    return round(40 * math.log10(position / UNITY), 1) + 0.0 if position > 0 else "-inf"


def _near(last: Result) -> dict[int, Result]:
    """The eleven strips, by the number of their track."""
    found: dict[int, list[Result]] = {}
    for address, number in last.items():
        if not address.startswith(STRIP + "track#") or not str(number).isdigit():
            continue
        n = address[len(STRIP + "track#"):]
        value = lambda name: last.get(f"{STRIP}{name}{n}")
        sends = []
        for slot in range(1, 9):
            to = value(f"sends/sendname{slot}")
            if to not in (None, "", "--"):
                sends.append(dict(slot=slot, to=to, level=value(f"sends/sendval{slot}"), bypassed=bool(value(f"sends/sendbypass{slot}"))))
        row = dict(sends=sends)
        if type(pan := value("volume/pan")) in (int, float):
            row["pan"] = round(pan * 127) - 64
        if (record := value("record/")) is not None:
            row["record"] = bool(record)
        if (mode := value("automation/")) is not None:
            row["automation"] = AUTOMATION.get(mode, mode)
        found.setdefault(int(number), []).append(row)
    return {number: rows[0] for number, rows in found.items() if len(rows) == 1}


def read(session: Session) -> Result:
    """Every track Logic lists with its strip. While something is soloed Logic shows all the others as muted: whether they are
    muted themselves is not known then, and mute is None."""
    last, faders = session.last.copy(), session.faders
    listing = last.get("/ati") if isinstance(last.get("/ati"), dict) else {}
    numbers, names, ids = (listing.get(key, []) for key in ("tn", "n", "BgTrackInfoTrackUUIDKey"))
    soloed, near = bool(last.get(STRIP + "soloactive")), _near(last)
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
        if numbers.count(number) == 1:
            row.update(near.get(number, {}))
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
