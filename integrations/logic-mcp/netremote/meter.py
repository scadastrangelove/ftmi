"""What the meters of the connected Logic show while a passage plays: the only thing about its sound a remote is told.

Seen in Logic 11.1.2 on 2026-12-23, some thirty times a second while it plays:
- /mixerLevels: a list with ti (the row of the strip, from 0), lmL and lmR (how far the meter is up, 0 to 1), pklv (the peak
  hold, as a sample value) and iMT (the master). Only strips whose meter moves are in it. Tracks are always told, a strip
  that is only in the Mixer, such as a return, while it is among the eleven around the selected one (2026-12-24).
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
from . import mixer
from .desk import Desk
from .session import PLACE, RemoteError

Result = dict[str, Any]
LEVELS, REDUCTION, RESET = "/mixerLevels", "/mixer/gainReductionData", "/mixer/levelMeterDisplay/resetAll"
SEND, PLAY, STOP, START, BACK = "/keyCommand/actionNum", 3, 5, 1222, 526  # START: Go to Beginning, BACK: Go to Last Locate Position
BAR, BARS = 11, 13  # Forward and Fast Forward, a bar and eight: those named after bars (2672, 2676) need an editor in focus
CURVE = ((1.0, 0.0), (0.9224, 0.76), (0.8853, 1.51), (0.8145, 2.27), (0.7807, 3.02), (0.6857, 4.54), (0.5997, 6.05), (0.5220, 7.56),
         (0.3515, 11.34), (0.2840, 13.61), (0.2015, 16.63), (0.1385, 19.66), (0.0915, 22.68), (0.0576, 25.71), (0.0342, 28.73))
KINK, STEPS = 64 / 136, 136
LONGEST = 100  # seconds one call may play or listen
MASTER = 6  # the kind of the Master strip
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
    """Gathers what the meters say from the moment the playhead moves until it gets to the bar called end."""

    def __init__(self, end: int | None = None):
        self.end, self.over = end, False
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
            if self.over:
                return
            if address == PLACE:
                self.place = str(argument)
                self.first = self.first or self.place
                self.over = self.end is not None and (at := bar_of(self.place)) is not None and at[0] >= self.end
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
            told["over"] = peak > 1  # above 0 dB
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


def listen(remote, seconds: float, end: int | None, play: bool) -> Ear:
    """What the meters say for so long, or until the playhead gets to the bar called end. With play it starts and stops Logic."""
    session, ear = remote.need(), Ear(end)
    session.say(RESET, 0)
    if not play:
        time.sleep(0.2)  # what is on its way still holds the peaks from before
    session.tap = ear
    try:
        if play:
            session.say(SEND, PLAY)
        limit = time.monotonic() + 3
        while ear.first is None and time.monotonic() < limit:
            time.sleep(0.02)
        if ear.first is None:
            raise RemoteError("Logic did not start to play. Look at its state.")
        limit = time.monotonic() + (LONGEST if end else seconds)
        while not ear.over and time.monotonic() < limit:
            time.sleep(0.02)
    finally:
        session.tap = None
        if play:
            session.say(SEND, STOP)
            limit = time.monotonic() + 2
            while remote.state()["playing"] and time.monotonic() < limit:
                time.sleep(0.02)
            session.say(SEND, BACK)
            time.sleep(0.15)
    return ear


def together(told: list[Result]) -> Result:
    """One strip in several runs: the mean, and how far the runs lie apart."""
    if len(told) == 1:
        return told[0]
    mean = lambda values: round(statistics.fmean(values), 1)
    levels, peaks, cuts = [t["level_db"] for t in told], [t["peak_db"] for t in told if t["peak_db"] is not None], [t["gain_reduction"] for t in told if "gain_reduction" in t]
    return dict(peak_db=max(peaks, default=None), level_db=mean(levels), loudest_db=max(t["loudest_db"] for t in told), spread_db=round(max(levels) - min(levels), 1),
                over=any(t["over"] for t in told),
                **(dict(gain_reduction=dict(typical_db=mean(c["typical_db"] for c in cuts), most_db=max(c["most_db"] for c in cuts), share_of_time=round(statistics.fmean(c["share_of_time"] for c in cuts), 2))) if cuts else {}))


def measure(remote, tracks: list[str], bar: int | None, seconds: float, token: str | None, apply: bool, to_bar: int | None = None, times: int = 1) -> Result:
    session, state = remote.need(), remote.state()
    desk = Desk(remote)
    strips = {s["row"]: s for s in desk.strips()}
    rows = [{k: s[k] for k in ("row", "name", "track_uuid")} for s in strips.values()]
    ids = [r["track_uuid"] for r in rows]
    asked = [u.strip().upper() for u in tracks]
    if missing := [u for u in asked if u not in [r["track_uuid"] for r in rows]]:
        raise ValueError(f"No strip has the track_uuid {missing[0]!r}.")
    running = state["playing"] or state["recording"]
    if running and (bar is not None or times > 1):
        raise ValueError(f"Logic is {'recording' if state['recording'] else 'playing'}: leave bar and times out to listen to what is running now, or stop it first.")
    at = bar if bar is not None else (bar_of(session.place) or (None,))[0]
    if to_bar is not None and at is not None and to_bar <= at:
        raise ValueError(f"to_bar {to_bar} has to come after bar {at}: it is where the passage ends, the first bar that is not in it.")
    rows = [r for r in rows if (r["track_uuid"] in asked if asked else strips[r["row"]]["kind"] != MASTER)]
    returns = [strips[r["row"]] for r in rows if not strips[r["row"]]["arrange"] and strips[r["row"]]["kind"] != MASTER]
    unseen = lambda: [s for s in returns if s["row"] not in mixer.places(session.last.copy())]
    result = dict(state=state, bar=bar, **(dict(to_bar=to_bar) if to_bar else dict(seconds=seconds)), times=times, plays=not running)
    if not running:
        result.update(confirm(["measure", session.peer, bar, to_bar, seconds, times, asked, ids], token, apply), heard="Logic plays this passage aloud on its Mac.",
                      **(dict(selects="Logic tells the meter of a return only while it is near the selected strip: one is selected for that, and the track that was selected again after it.") if unseen() else {}))
        if not apply:
            return result
        if (question := remote.question()) is not None:
            raise ValueError(f"Logic is asking its user something, nothing was sent: {question}")
    chosen, ears = None, []
    try:
        if not running and unseen():
            chosen = desk.selected()
            for one in (returns[-1], returns[0]):  # the eleven end or begin with the selected one, by the side they come from
                try:
                    desk.near(one)
                except ValueError:
                    pass  # it is named below
                if not unseen():
                    break
        dark = [s["row"] for s in unseen()] + [r["row"] for r in rows if strips[r["row"]]["kind"] == MASTER]
        begun = time.monotonic()
        for _ in range(times):
            if ears and time.monotonic() - begun + (time.monotonic() - begun) / len(ears) > LONGEST:
                break  # another one would take too long for one call
            if bar is not None:
                go(remote, bar)
            ears.append(listen(remote, seconds, to_bar, not running))
    finally:
        if chosen and session.alive:
            remote.choose(chosen)
    notes = []
    if dark:
        notes.append("not_metered is not silence: Logic tells the meter of a return only while it is among the eleven strips around the selected one" + (", and nothing is selected while it runs." if running else ". Ask for the rest with tracks in another call.") + " Master shows what Stereo Out shows.")
    if not (stopped := running or not remote.state()["playing"]):
        notes.append("Logic still says it is playing. Send Stop (5).")
    if not (whole := to_bar is None or all(ear.over for ear in ears)):
        notes.append(f"Bar {to_bar} was not reached in {LONGEST} seconds." + (" Call again to go on listening." if running else " Take a shorter passage."))
    if len(ears) < times:
        notes.append(f"Only {len(ears)} of {times} runs fit into one call.")
    if state["cycle"]:
        notes.append("Cycle is on: Logic may have played from its start and repeated it.")
    read = [(r, [t for t in (ear.strip(r["row"] - 1) for ear in ears) if t]) for r in rows if r["row"] not in dark]
    same = ids == [u.upper() for u in (session.last.get("/ati") or {}).get("BgTrackInfoTrackUUIDKey") or [] if isinstance(u, str)]
    where = lambda place: ".".join(str(n) for n in bar_of(place) or ())
    first, last = bar_of(ears[0].first), ears[-1]
    there = bar is None or first is not None and bar - 1 <= first[0] <= bar  # it shows the beat before for a moment
    enough = all(ear.ticks > 10 * (1 if to_bar else seconds) for ear in ears)
    return dict(result, **(dict(applied=True) if not running else {}), verified=enough and same and there and stopped and whole and len(ears) == times,
                passage=dict(start=f"{bar}.1" if bar and there else where(ears[0].first), end=where(last.place)), readings=sum(ear.ticks for ear in ears),
                tracks=[dict(r, **together(told)) for r, told in read if told], silent=[r for r, told in read if not told],
                **(dict(not_metered=[r for r in rows if r["row"] in dark]) if dark else {}),
                scope="What the meters in the Mixer show, after the fader unless Pre-Fader Metering is on. level_db is the average over the passage, for comparing the same passage twice. It is not LUFS.",
                **(dict(notes=notes) if notes else {}))
