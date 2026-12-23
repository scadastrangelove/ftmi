"""What the meters of the connected Logic show while a passage plays: the only thing about its sound a remote is told.

Seen in Logic 11.1.2 on 2026-12-23, some thirty times a second while it plays:
- /mixerLevels: a list with ti (the row of the strip, from 0), lmL and lmR (how far the meter is up, 0 to 1), pklv (the peak
  hold, as a sample value) and iMT (the master). Only strips whose meter moves are in it.
- /mixer/gainReductionData: one number for each row. 1 is no reduction, 0 a strip that has nothing to show.
Both scales were read off with a steady tone: the meter has 3 steps for each dB down to -24 and 2 below, 136 in all, and the
gain reduction meter follows CURVE. The tone of -12 dB read -12.0, reductions agree within 0.3 dB."""

from __future__ import annotations

import math
import statistics
import threading
import time
from typing import Any

from studio.mix import confirm
from .session import RemoteError

Result = dict[str, Any]
LEVELS, REDUCTION, PLACE, RESET = "/mixerLevels", "/mixer/gainReductionData", "/cs/transport/bar", "/mixer/levelMeterDisplay/resetAll"
SEND, PLAY, STOP, START, BACK = "/keyCommand/actionNum", 3, 5, 1222, 526  # START: Go to Beginning, BACK: Go to Last Locate Position
BAR, BARS = 11, 13  # Forward and Fast Forward, a bar and eight: those named after bars (2672, 2676) need an editor in focus
CURVE = ((1.0, 0.0), (0.9224, 0.76), (0.8853, 1.51), (0.8145, 2.27), (0.7807, 3.02), (0.6857, 4.54), (0.5997, 6.05), (0.5220, 7.56),
         (0.3515, 11.34), (0.2840, 13.61), (0.2015, 16.63), (0.1385, 19.66), (0.0915, 22.68), (0.0576, 25.71), (0.0342, 28.73))
KINK, STEPS = 64 / 136, 136
ACTIVE = 0.5  # dB of reduction from which a compressor counts as working


def level(shown: float) -> float | None:
    """dB of a meter that is so far up. None at its bottom, about -56 dB."""
    if shown <= 1 / STEPS:
        return None
    return (shown - 1) * STEPS / 3 if shown >= KINK else -24 - (KINK - shown) * STEPS / 2


def reduced(shown: float) -> float:
    """dB of gain reduction, by the curve of the tone. Beyond its end: the end."""
    for (high, a), (low, b) in zip(CURVE, CURVE[1:]):
        if shown >= low:
            return a + (b - a) * (high - min(shown, high)) / (high - low)
    return CURVE[-1][1]


class Ear:
    """Gathers what the meters say from the moment the playhead moves."""

    def __init__(self):
        self.lock = threading.Lock()
        self.now: dict[int, float] = {}
        self.power: dict[int, float] = {}
        self.top: dict[int, float] = {}
        self.peak: dict[int, float] = {}
        self.cut: dict[int, list[float]] = {}
        self.first = self.place = None
        self.ticks = 0

    def __call__(self, address: str, argument: Any) -> None:
        with self.lock:
            if address == PLACE:
                self.place = str(argument)
                self.first = self.first or self.place
            elif self.first is None:
                return
            elif address == LEVELS and isinstance(argument, list):
                for row in (r for r in argument if isinstance(r, dict) and type(r.get("ti")) is int and not r.get("iMT")):
                    sides = [level(row.get(side) or 0) for side in ("lmL", "lmR")]
                    self.now[row["ti"]] = sum(10 ** (db / 10) for db in sides if db is not None) / 2
                    if (loud := max((db for db in sides if db is not None), default=None)) is not None:
                        self.top[row["ti"]] = max(loud, self.top.get(row["ti"], loud))
                    if isinstance(row.get("pklv"), (int, float)):
                        self.peak[row["ti"]] = row["pklv"]  # it only grows until it is reset, so the last one counts
                self.ticks += 1
                for strip, power in self.now.items():
                    self.power[strip] = self.power.get(strip, 0) + power
            elif address == REDUCTION and isinstance(argument, list):
                for strip, shown in enumerate(argument):
                    if isinstance(shown, (int, float)) and not isinstance(shown, bool):
                        self.cut.setdefault(strip, []).append(shown)

    def strip(self, row: int) -> Result | None:
        """What was read of one row, None if nothing came through."""
        with self.lock:
            power, peak = self.power.get(row, 0), self.peak.get(row, 0)
            if not self.ticks or not power:
                return None
            told = dict(peak_db=round(20 * math.log10(peak), 1) if peak > 0 else None, level_db=round(10 * math.log10(power / self.ticks), 1), loudest_db=round(self.top[row], 1))
            if peak > 1:
                told["over"] = True
            cuts = self.cut.get(row, [])
            if any(cuts):  # all 0: no compressor there
                dbs = [reduced(c) for c in cuts]
                working = [db for db in dbs if db >= ACTIVE]
                told["gain_reduction"] = dict(typical_db=round(statistics.median(working), 1) if working else 0.0, most_db=round(max(dbs), 1), share_of_time=round(len(working) / len(dbs), 2))
            return told


def bar_of(place: Any) -> tuple[int, int] | None:
    parts = str(place or "").replace("- ", "-").split()
    try:
        return int(parts[0]), int(parts[1])
    except (IndexError, ValueError):
        return None


def go(remote, bar: int) -> None:
    """The playhead to the start of a bar by key commands, each step read back."""
    session = remote.need()
    place = Ear()
    session.tap = place
    try:
        def step(number: int, right) -> None:
            session.say(SEND, number)
            end = time.monotonic() + 1.5
            while not right(bar_of(place.place)):
                if time.monotonic() > end:
                    raise RemoteError(f"The playhead did not go to bar {bar}. Logic shows {str(place.place).strip()!r}. Nothing was played.")
                time.sleep(0.02)

        session.say(SEND, START)
        time.sleep(0.3)
        if bar_of(place.place) is None:  # it was there already and nothing was told
            session.say(SEND, BAR)
            time.sleep(0.3)
            session.say(SEND, START)
            time.sleep(0.3)
        at = bar_of(place.place)
        if at is None or at[0] > bar:
            raise RemoteError(f"The playhead did not go to the beginning. Logic shows {str(place.place).strip()!r}. Nothing was played.")
        while at[0] < bar:
            far = 8 if bar - at[0] >= 8 else 1
            step(BARS if far == 8 else BAR, lambda now, want=at[0] + far: now is not None and now[0] == want)
            at = bar_of(place.place)
    finally:
        session.tap = None


def measure(remote, tracks: list[str], bar: int | None, seconds: float, token: str | None, apply: bool) -> Result:
    session, state = remote.need(), remote.state()
    listing = session.last.get("/ati") if isinstance(session.last.get("/ati"), dict) else {}
    names, ids = listing.get("n") or [], listing.get("BgTrackInfoTrackUUIDKey") or []
    rows = [dict(row=i + 1, name=n.get("name") if isinstance(n, dict) else None, track_uuid=ids[i].upper() if i < len(ids) and isinstance(ids[i], str) else None) for i, n in enumerate(names)]
    asked = [u.strip().upper() for u in tracks]
    if missing := [u for u in asked if u not in [r["track_uuid"] for r in rows]]:
        raise ValueError(f"No strip has the track_uuid {missing[0]!r}.")
    if state["recording"]:
        raise ValueError("Logic is recording. Nothing was sent.")
    running = state["playing"]
    if running and bar is not None:
        raise ValueError("Logic is playing: stop it first, or leave bar out to measure what is playing now.")
    result = dict(state=state, bar=bar, seconds=seconds, plays=not running)
    if not running:
        result.update(confirm(["measure", session.peer, bar, seconds, asked, ids], token, apply), heard="Logic plays this passage aloud on its Mac.")
        if not apply:
            return result
        if (question := remote.question()) is not None:
            raise ValueError(f"Logic is asking its user something, nothing was sent: {question}")
        if bar is not None:
            go(remote, bar)
    ear = Ear()
    session.say(RESET, 0)
    if running:
        time.sleep(0.2)  # what is on its way still holds the peaks from before
    session.tap = ear
    try:
        if not running:
            session.say(SEND, PLAY)
        end = time.monotonic() + 3
        while ear.first is None and time.monotonic() < end:
            time.sleep(0.02)
        if ear.first is None:
            raise RemoteError("Logic did not start to play. Look at its state.")
        time.sleep(seconds)
    finally:
        session.tap = None
        if not running:
            session.say(SEND, STOP)
            end = time.monotonic() + 2
            while remote.state()["playing"] and time.monotonic() < end:
                time.sleep(0.02)
            session.say(SEND, BACK)
            time.sleep(0.15)
    read = [(r, ear.strip(r["row"] - 1)) for r in rows if not asked or r["track_uuid"] in asked]
    if not (stopped := running or not remote.state()["playing"]):
        result["note"] = "Logic still says it is playing. Send Stop (5)."
    same = [r["track_uuid"] for r in rows] == [u.upper() for u in (session.last.get("/ati") or {}).get("BgTrackInfoTrackUUIDKey") or [] if isinstance(u, str)]
    where = lambda place: ".".join(str(n) for n in bar_of(place) or ())
    first = bar_of(ear.first)
    there = bar is None or first is not None and bar - 1 <= first[0] <= bar  # it shows the beat before for a moment
    return dict(result, **(dict(applied=True) if not running else {}), verified=ear.ticks > seconds * 10 and same and there and stopped, passage=dict(start=f"{bar}.1" if bar and there else where(ear.first), end=where(ear.place)), readings=ear.ticks,
                tracks=[dict(r, **told) for r, told in read if told], silent=[r["name"] for r, told in read if not told],
                scope="What the meters in the Mixer show, after the fader unless Pre-Fader Metering is on. level_db is the average over the passage, for comparing the same passage twice. It is not LUFS.",
                **(dict(cycle="Cycle is on: Logic may have played from its start and repeated it.") if state["cycle"] else {}))
