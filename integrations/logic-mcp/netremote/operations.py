"""Musical operations made of several key commands, each checked by what Logic tells afterwards.

A key command answers for nothing: Logic takes it and does it to whatever has the focus, or does nothing, or does it and
names it in the Undo menu although no region moved. So a step here says beforehand what the arrangement will look like,
region by region and track by track, and counts as done when Logic shows exactly that. Whatever else happens is taken back.

What was seen on Logic 11.1.2 on 2026-12-23 and made these rules:
  - Copy beeped, Paste after it left "Undo Paste" and pasted nothing: a name in the Undo menu proves nothing by itself;
  - regions copied from two tracks are pasted onto those two tracks, on top of themselves, not onto the selected one:
    the number of regions is right and the result wrong;
  - Quantize was taken and did nothing until the focus had been turned to another area of the window;
  - Quantize made an audio region three bars longer;
  - Transpose sets the region's setting and leaves the notes, Halve Length can cut the region instead of squeezing it.
Only messages Logic was seen to understand are sent: a value of another type can end it."""

from __future__ import annotations

import re
import time
from typing import Any

from studio.mix import digest
from . import mixer, pattern
from .mixer import FADERS, STRIP, UNITY
from .session import RemoteError

Result = dict[str, Any]
SELECT_TRACK = "/selectTrackWithTrackID"
TURN, UNDO, DESELECT, NEXT_REGION, ALL_OF_TRACK, TO_PATTERN = 2315, 761, 347, 83, 1393, 2566
TICK = 1 << 32  # of the arrangement's own unit; 960 to the quarter
PATTERNS, NOT_ALL = "Undo Convert to Pattern", "Not all MIDI Region events"
GRIDS = {"off": 2783, "1/1": 2750, "1/2": 2751, "1/4": 2752, "1/8": 2753, "1/16": 2754, "1/32": 2755, "1/64": 2756,
         "1/4T": 2758, "1/8T": 2759, "1/16T": 2760, "1/32T": 2761}
NUDGE = {("bar", 1): 373, ("bar", -1): 374, ("beat", 1): 371, ("beat", -1): 372, ("tick", 1): 367, ("tick", -1): 368}
LENGTH = {("bar", 1): 1504, ("bar", -1): 1505, ("beat", 1): 1502, ("beat", -1): 1503, ("tick", 1): 385, ("tick", -1): 386}
TRANSPOSE = {1: 391, -1: 392, 12: 1520, -12: 1521}
DESK = {"volume": ("volume/volume", "vL", 127 << 24), "pan": ("volume/pan", None, 1), "mute": ("mute/", "m", 1), "solo": ("solo/", "s", 1)}
NEAR = 0.002  # a 127th is 0.008
DRIFT = 0.01  # audio lasts as long as it lasts: where the tempo changes, a moved region has another length in ticks


class Stopped(Exception):
    """A step did not do what it was meant to; what it did instead is in the text."""


def pick(tracks: list[Result], who) -> Result:
    """One track, by its UUID, or by number and exact name together."""
    found = [t for t in tracks if (t["track_uuid"] == who if isinstance(who, str) else (t["track"], t["name"]) == tuple(who))]
    if len(found) != 1:
        raise ValueError(f"{who!r} names {len(found)} tracks of the arrangement, one is needed. Read logic_remote_state section=regions again.")
    return found[0]


class Hand:
    """What the steps are made of: every method acts and then reads whether it has."""

    turns = 6

    def __init__(self, remote):
        self.remote, self.past, self.log = remote, [], []  # past: what Logic showed before each step that landed
        self.partial = False  # Logic said that not all of the notes read last are in what it told
        self.unseen = None  # the kind of the last step, if no region shows it
        self.desk: list[tuple] = []  # (track, what, before, now) on the mixer: Undo does not know of it, so it is put back by hand
        self.recovery_issue = None

    # ---- reading

    def tracks(self) -> list[Result]:
        lanes = self.remote.arrangement()
        if not lanes or any(t["track_uuid"] is None for t in lanes):
            raise Stopped("Logic does not tell which regions are on which track: this needs Logic 11 with a project open.")
        return lanes

    @staticmethod
    def places(lanes) -> dict[str, list[tuple]]:
        return {t["track_uuid"]: sorted((r["start"], r["length"], r["loop"]) for r in t["regions"]) for t in lanes}

    def label(self) -> str | None:
        return self.remote.need().last.get("/undoLabel")

    def snapshot(self) -> tuple:
        """The undo name and every region with its track. Works as well when Logic keeps a track back from its remote (New Track
        with Same Channel Strip): then the lists cannot be told apart by name, but still compared."""
        lanes = self.remote.arrangement()
        if lanes is None:
            raise Stopped("Logic does not tell its regions: this needs Logic 11 with a project open.")
        return self.label(), {t["track_uuid"] or f"list {i}": sorted((r["start"], r["length"], r["loop"]) for r in t["regions"]) for i, t in enumerate(lanes)}

    # ---- sending

    def _refused(self, mark: int) -> str | None:
        for a, x in self.remote.need().since(mark):
            if a == "/keyCommandAlert":
                return str(x.get("AlertText", "")) if isinstance(x, dict) else "refused"
            if a == "/keyCommandBeep":
                return "Logic beeped and gave no reason."
        return None

    def key(self, number: int, wait: float = 0.25) -> str | None:
        """A command that only selects or moves the focus. Answers the refusal, if there is one."""
        session = self.remote.need()
        mark = session.say("/keyCommand/actionNum", number)
        until = time.monotonic() + wait
        while time.monotonic() < until and self._refused(mark) is None:
            time.sleep(0.03)
        return self._refused(mark)

    def select(self, track: Result) -> None:
        """The track with all its regions, and nothing else."""
        session = self.remote.need()
        listing = session.last.get("/ati") or {}
        ids = dict(zip((str(u).upper() for u in listing.get("BgTrackInfoTrackUUIDKey", [])), listing.get("BgTrackInfoTrackIDKey", [])))
        if type(ids.get(track["track_uuid"])) is not int:
            raise Stopped(f"No number is known for the track {track['name']!r}.")
        session.say(SELECT_TRACK, ids[track["track_uuid"]])
        until, asked = time.monotonic() + 3, False
        while time.monotonic() < until:
            time.sleep(0.1)
            lanes = self.tracks()
            here = pick(lanes, track["track_uuid"])
            on = [t["track_uuid"] for t in lanes if any(r["selected"] for r in t["regions"])]
            if self.remote.state()["selected"]["number"] == here["track"]:
                if not here["regions"] or on == [here["track_uuid"]] and all(r["selected"] for r in here["regions"]):
                    return
                if not asked:  # selecting a track selects its regions only when Logic is set to do so
                    self.key(DESELECT)
                    self.key(ALL_OF_TRACK)
                    asked = True
        raise Stopped(f"The track {track['name']!r} could not be selected with its regions alone.")

    def apart(self, track: Result, kind: str) -> None:
        """Before a step that no region shows (a quantization, a transposition). It is known by the undo name alone, and that
        stays the same when the action before it, the user's or ours, was of the same name: the step would seem not to have
        happened and be sent twice. A tick to the right and back is seen in the regions and puts another name between them."""
        if not self.past or self.unseen == kind:
            for way in (1, -1):
                self.select(track)
                self.land(NUDGE["tick", way], "A tick there and back, to tell the next step from the last",
                          self._with(track, [(p[0] + way * TICK, *p[1:]) for p in self._own(track)], DRIFT))
        self.unseen = kind

    def land(self, number: int, title: str, right, patience: float = 4.0, final: str | None = None, agree: str | None = None) -> None:
        """One command that changes the project. right(lanes) says whether the arrangement is as it should be then; the undo
        name has to change as well, or the arrangement: else the focus was elsewhere, and the next area gets it. A refusal
        that has the words of final in it is not about the focus. A question with the words of agree in it gets its default
        button, any other is declined and ends the step."""
        said, self.unseen = "taken, and nothing changed", None
        for turn in range(self.turns):
            before = self.snapshot()
            result = self.remote.send(number, patience if turn else min(patience, 1.6))
            if "dialog" in result and agree and agree in str(result["dialog"]) and self.remote.agree():
                self.partial, until = True, time.monotonic() + patience
                while self.snapshot() == before and time.monotonic() < until:
                    time.sleep(0.1)
            elif "dialog" in result:  # to be answered here: Logic does nothing else while it is open, taking back included
                pressed = self.remote.decline()
                self.past += [before] if pressed and self.snapshot() != before else []
                raise Stopped(f"{title}: Logic is asking its user: {result['dialog']}" + (f" It was answered with {pressed!r}." if pressed else " It is still open."))
            after = self.snapshot()
            if after != before:
                self.past.append(before)
                until = time.monotonic() + 1.5
                while not right(self.tracks()) and time.monotonic() < until:
                    time.sleep(0.1)
                if not right(self.tracks()):
                    raise Stopped(f"{title}: Logic did something else than was meant (it calls it {self.label()!r}).")
                self.log.append(dict(step=title, command=number, turns=turn, undo_name=self.label()))
                return
            said = result.get("refused") or said
            if final and final in said:
                break
            self.key(TURN)
        raise Stopped(f"{title}: no area of Logic's window did it ({said}).")

    def back(self, to: int = 0) -> bool:
        """Take back what landed, down to that many steps, and look after every Undo. Logic makes one step of its own of two
        nudges in a row, so an Undo may lead further back than the last of ours: but to a state that was there, or it is wrong."""
        while len(self.past) > to:
            before = self.snapshot()
            for _ in range(self.turns):
                self.remote.send(UNDO, 2.5)
                if self.snapshot() != before:
                    break
                self.key(DESELECT)
                self.key(TURN)
            until = time.monotonic() + 2
            while (now := self.snapshot()) not in self.past[to:] and time.monotonic() < until:
                time.sleep(0.1)
            if now not in self.past[to:]:
                return False
            while self.past.pop() != now:
                pass
        return True

    # ---- the mixer

    def strip(self, track: Result) -> str:
        """The place of a track among the strips Logic shows its remote: eleven of them, and they follow the selection."""
        self.select(track)
        session, number = self.remote.need(), str(pick(self.tracks(), track["track_uuid"])["track"])
        until = time.monotonic() + 3
        while True:
            last = session.last.copy()
            on = [a.rsplit("/", 1)[1] for a, x in last.items() if a.startswith(STRIP + "select/") and x]
            if len(on) == 1 and str(last.get(f"{STRIP}track#{on[0]}")) == number:
                return on[0]
            if time.monotonic() > until:
                raise Stopped(f"The channel strip of {track['name']!r} is not among those Logic shows.")
            time.sleep(0.1)

    def level(self, track: Result, what: str) -> tuple[str, float]:
        address = STRIP + DESK[what][0] + self.strip(track)
        value = self.remote.need().last.get(address)
        if type(value) not in (int, float, bool):
            raise Stopped(f"Logic does not tell the {what} of {track['name']!r}.")
        return address, float(value)

    def put(self, track: Result, what: str, value: float, *, restoring_from: float | None = None) -> None:
        """One control to a value of the kind Logic itself reports there, seen twice: on the strip, and in the list of all faders."""
        address, old = self.level(track, what)
        if abs(old - value) < NEAR:
            return
        if restoring_from is None:
            self.desk.append((track, what, old, value))
        elif abs(old - restoring_from) >= NEAR:
            raise Stopped(f"The {what} of {track['name']!r} changed during the operation. Left it where it is.")
        session, (_, key, scale) = self.remote.need(), DESK[what]
        listing = session.last.get("/ati") or {}
        fader = next((str(x.get("gindex")) for u, x in zip(listing.get("BgTrackInfoTrackUUIDKey", []), listing.get("n", [])) if str(u).upper() == track["track_uuid"]), None)
        mark = session.say(address, int(value) if what in ("mute", "solo") else value)
        near = lambda x: type(x) in (int, float, bool) and abs(x - value) < NEAR
        listed = lambda: key is None or any(near(x["g"][fader][key] / scale) for a, x in session.since(mark) if a == FADERS and key in x.get("g", {}).get(fader, {}))
        until = time.monotonic() + 3
        while not (near(session.last.get(address)) and listed()):
            if time.monotonic() > until:
                raise Stopped(f"The {what} of {track['name']!r} was sent, and Logic does not show it.")
            time.sleep(0.05)

    def moved(self) -> str | None:
        """A control that does not stand where an operation left it: somebody else has touched it since."""
        for track, what, value in {(t["track_uuid"], w): (t, w, now) for t, w, _, now in self.desk}.values():
            if abs(self.level(track, what)[1] - value) >= NEAR:
                return f"the {what} of {track['name']!r}"
        return None

    def clear(self) -> bool:
        """The mixer as it was; before the Undos, which take away the tracks made here."""
        try:
            while self.desk:
                track, what, old, sent = self.desk[-1]
                self.put(track, what, old, restoring_from=sent)
                self.desk.pop()
        except (Stopped, ValueError, RemoteError) as exc:
            self.recovery_issue = str(exc)
            return False
        return True

    # ---- notes

    def notes(self, track: Result, lengths: bool = False) -> list[tuple] | None:
        """The notes of a track's MIDI regions: (time in ticks from the start of the project, pitch, velocity), and the length in
        ticks if asked for. Logic 11 tells a remote the contents of patterns only, so the regions are made patterns, read, and
        that is undone. None: no MIDI there."""
        if (self.label() or "").startswith(PATTERNS):  # the user's own last step: ours would not show in the Undo menu
            self.apart(track, "notes")
        kind = self.unseen  # it stays what it was: the conversion is undone
        self.select(track)
        self.partial = False
        depth, whole = len(self.past), sum(r["length"] for r in track["regions"])
        others = {u: p for u, p in self.places(self.tracks()).items() if u != track["track_uuid"]}
        mine = lambda lanes: pick(lanes, track["track_uuid"])["regions"]
        same = lambda lanes: {u: p for u, p in self.places(lanes).items() if u != track["track_uuid"]} == others and sum(r["length"] for r in mine(lanes)) >= whole
        if (refused := self._try_pattern(same, NOT_ALL if lengths else None)) is not None:
            if "no MIDI regions" in refused:
                return None
            raise Stopped(f"The notes cannot be read: {refused}")
        found = []
        try:
            session = self.remote.need()
            for i, _ in enumerate(mine(self.tracks())):
                if i:
                    self.key(NEXT_REGION)
                if not i or self._on() != [(track["track_uuid"], i)]:
                    self._only(track, i)
                chosen = [mine(self.tracks())[i]]
                message, _ = pattern.fetch(session)
                rows = message[pattern.DATA][pattern.P + "RowsKey"]
                steps = {len(row[pattern.P + "StepsKey"]) for row in rows}
                if len(steps) != 1:
                    raise Stopped("The notes cannot be read: the rows of the pattern differ in length.")
                step = chosen[0]["length"] / steps.pop()
                for row in rows:
                    if pattern._pitch(row) is None:
                        continue  # the row plays no note
                    cells = row[pattern.P + "StepsKey"]
                    for at, cell in enumerate(cells):
                        if cell.get(pattern.P + "StepEnabledKey"):
                            node = cell.get("propertyNodeKey", {})
                            late = node.get(pattern.P + "StartOffsetKey") or 0  # in steps: a triplet is a third of one away
                            ties = 0  # a long note is tied from step to step; the part in its last step is told with the first
                            while at + ties < len(cells) and cells[at + ties].get(pattern.P + "TieEnabledKey") and not (ties and cells[at + ties].get(pattern.P + "StepEnabledKey")):
                                ties += 1
                            found.append((round((chosen[0]["start"] + (at + late) * step) / TICK, 1), pattern._pitch(row), node.get(pattern.P + "VelocityKey"),
                                          round((ties + (node.get(pattern.P + "NoteLengthKey") or 0)) * step / TICK)))
        finally:
            self.unseen = kind
            if not self.back(depth):
                raise RemoteError("Reading the notes left the regions as patterns: Undo did not bring them back. Look at Logic before anything else.")
        return sorted(found if lengths else (note[:3] for note in found))

    def _try_pattern(self, same, agree: str | None = None) -> str | None:
        """Notes that are to prove something must all be there: then a question about some that do not fit is a refusal."""
        try:
            self.land(TO_PATTERN, "Convert to Pattern", same, final="no MIDI regions", agree=agree)
        except Stopped as exc:
            return str(exc)
        self.log.pop()  # it is undone at once and is no step of the user's
        return None

    # ---- steps: what is to be done to the track, and what Logic must show when it is

    def choose(self, track: Result, wanted: int) -> None:
        """One region of a track, by its place in it. One at a time: the command that adds the next one to the selection goes
        through the regions of all tracks."""
        self.select(track)
        self._only(track, wanted)

    def _on(self) -> list[tuple]:
        return [(t["track_uuid"], i) for t in self.tracks() for i, r in enumerate(t["regions"]) if r["selected"]]

    def _only(self, track: Result, wanted: int) -> None:
        """An open editor that has the focus takes these commands for its notes: then the next area gets them."""
        for _ in range(self.turns):
            self.key(DESELECT)
            for _ in range(wanted + 1):
                self.key(NEXT_REGION)
            until = time.monotonic() + 0.8
            while time.monotonic() < until:
                if self._on() == [(track["track_uuid"], wanted)]:
                    return
                time.sleep(0.1)
            self.key(TURN)
        raise Stopped(f"Region {wanted + 1} of {track['name']!r} could not be selected alone.")

    def _with(self, track: Result, regions: list[tuple], drift: float = 0):
        """The arrangement as it is, only this track otherwise; its regions may be longer or shorter by that part of them."""
        uuid, wanted, regions = track["track_uuid"], self.places(self.tracks()), sorted(regions)
        wanted.pop(uuid, None)

        def right(lanes):
            now = self.places(lanes)
            mine = now.pop(uuid, [])
            return now == wanted and len(mine) == len(regions) and all(
                p[0] == q[0] and p[2] == q[2] and abs(p[1] - q[1]) <= drift * q[1] for p, q in zip(mine, regions))

        return right

    def _own(self, track: Result) -> list[tuple]:
        return self.places(self.tracks())[track["track_uuid"]]

    def duplicate(self, track: Result, bars: list | None = None) -> tuple[Result, str]:
        self.select(track)
        before = self.places(self.tracks())
        fresh = lambda lanes: [u for u in self.places(lanes) if u not in before]

        def right(lanes):
            now = self.places(lanes)
            return len(fresh(lanes)) == 1 and now.pop(fresh(lanes)[0]) == before[track["track_uuid"]] and now == before

        self.land(2351, f"Copy {track['name']!r} to a new track", right)
        copy = pick(self.tracks(), fresh(self.tracks())[0])
        if bars is not None:
            first, last = bars
            keep = [first <= r["bar"] < last for r in copy["regions"]]
            if True not in keep:
                raise Stopped(f"No region of {track['name']!r} starts in bars {first} to {last}.")
            for i in reversed([i for i, wanted in enumerate(keep) if not wanted]):  # the later ones first: the numbers before them stay
                self.choose(copy, i)
                gone = copy["regions"][i]
                left = self._own(copy)
                left.remove((gone["start"], gone["length"], gone["loop"]))
                self.land(765, f"Leave out the region at bar {gone['bar']}", self._with(copy, left))
            copy = pick(self.tracks(), copy["track_uuid"])
        return copy, "The new track holds the same regions at the same places; every other track is as it was."

    def quantize(self, track: Result, grid: str, audio: bool = False) -> tuple[Result, str]:
        before, places = self.notes(track), self._own(track)
        if before is None and not audio:
            raise Stopped(f"{track['name']!r} holds audio. Quantize stretches audio and can change its length (87 bars became 90): say audio=true if that is meant.")
        self.select(track)
        if before is None:
            others = {u: p for u, p in self.places(self.tracks()).items() if u != track["track_uuid"]}
            self.land(GRIDS[grid], f"Quantize {grid} (audio)", lambda lanes: {u: p for u, p in self.places(lanes).items() if u != track["track_uuid"]} == others)
            now = self._own(track)
            return pick(self.tracks(), track["track_uuid"]), "NOT PROVEN: " + ("the lengths stayed" if now == places else f"lengths in ticks {[p[1] // TICK for p in places]} -> {[p[1] // TICK for p in now]}") + ". Listen to it: where the hits went is not told."
        self.apart(track, "quantize")
        self.select(track)
        self.land(GRIDS[grid], f"Quantize {grid}", self._with(track, places))
        self.unseen = "quantize"
        after, unit = self.notes(track), round(3840 / int(grid.split("/")[1].rstrip("T")) * (2 / 3 if grid.endswith("T") else 1)) if grid != "off" else 0
        kept = lambda ns: sorted((p, v) for _, p, v in ns)
        off = lambda ns: [n for n in ns if unit and min(n[0] % unit, -n[0] % unit) > 1]  # a tick is a two-thousandth of a second or so
        loose = off(after or [])
        if after is None or kept(after) != kept(before) or loose:
            raise Stopped(f"Quantize {grid}: {len(before)} notes before, {len(after or [])} after, {len(loose)} off the grid.")
        return pick(self.tracks(), track["track_uuid"]), f"{len(after)} notes read back: {len(off(before))} were off the grid, none is; pitches and velocities the same."

    def transpose(self, track: Result, semitones: int) -> tuple[Result, str]:
        before, places = self.notes(track), self._own(track)
        if before is None:
            raise Stopped(f"{track['name']!r} holds audio: its pitch cannot be checked from here.")
        sign, size = (1 if semitones > 0 else -1), abs(semitones)
        for step in [12 * sign] * (size // 12) + [sign] * (size % 12):
            self.apart(track, "transpose")
            self.select(track)
            self.land(TRANSPOSE[step], f"Transpose {step:+d}", self._with(track, places))
            self.unseen = "transpose"
        depth = len(self.past)  # a transposition is a setting of the region: the notes show it once the settings are applied to them
        self.select(track)
        self.land(APPLY, "Apply the settings to look at the notes", self._with(track, places))
        self.log.pop()
        after = self.notes(track)
        self.unseen = "transpose"
        if not self.back(depth):
            raise RemoteError("Checking the transposition left the region settings applied: Undo did not bring them back. Look at Logic before anything else.")
        if after != sorted((t, p + semitones, v) for t, p, v in before):
            raise Stopped(f"Transpose {semitones:+d}: the {len(before)} notes did not all move by that. Tracks of drums may be set to No Transpose.")
        return pick(self.tracks(), track["track_uuid"]), f"All {len(after)} notes are {semitones:+d}, their places and velocities the same."

    def _by_units(self, track, table, title, amounts, change, drift=0) -> tuple[Result, str]:
        lengths = [p[1] for p in self._own(track)]
        for unit, count in amounts.items():
            for _ in range(abs(count)):
                size = {"bar": self.remote.need().last["/signatureList"][0]["barLen"], "beat": 960 * TICK, "tick": TICK}[unit] * (1 if count > 0 else -1)
                self.select(track)
                self.land(table[unit, 1 if count > 0 else -1], f"{title} {'+' if count > 0 else '-'}1 {unit}", self._with(track, [change(p, size) for p in self._own(track)], drift))
        other = drift and [p[1] for p in self._own(track)] != lengths
        return pick(self.tracks(), track["track_uuid"]), "Every region of the track moved by exactly that; every other track is as it was." + (
            " Lengths in ticks changed by less than a hundredth: audio keeps its length in seconds where the tempo changes." if other else "")

    def move(self, track, bar=0, beat=0, tick=0):
        return self._by_units(track, NUDGE, "Move", dict(bar=bar, beat=beat, tick=tick), lambda p, by: (p[0] + by, p[1], p[2]), DRIFT)

    def lengthen(self, track, bar=0, beat=0, tick=0):
        return self._by_units(track, LENGTH, "Length", dict(bar=bar, beat=beat, tick=tick), lambda p, by: (p[0], p[1] + by, p[2]))

    def repeat(self, track: Result, times: int = 1) -> tuple[Result, str]:
        if len(self._own(track)) != 1:
            raise Stopped(f"Repeat works on a track with one region; {track['name']!r} has {len(self._own(track))}.")
        for i in range(times):
            own = self._own(track)
            self.choose(track, len(own) - 1)
            start, length, loop = own[-1]
            self.land(2276, "Repeat", self._with(track, own + [(start + length, length, loop)], DRIFT))
        return pick(self.tracks(), track["track_uuid"]), f"{times + 1} regions one after the other, all of one length."

    def loop(self, track: Result) -> tuple[Result, str]:
        own, others = self._own(track), {u: p for u, p in self.places(self.tracks()).items() if u != track["track_uuid"]}
        song = self.remote.need().last["/logicClock/songLength"]
        if any(p[2] or p[1] > 4 * (song["endClock"] - song["startClock"]) for p in own):
            raise Stopped(f"Regions of {track['name']!r} loop already: the command would switch them off.")
        self.select(track)

        def right(lanes):
            now = self.places(lanes)
            mine = now.pop(track["track_uuid"])
            # Logic shows it by the flag for MIDI, for audio by a length a thousand times what it was
            return now == others and [p[0] for p in mine] == [p[0] for p in own] and all(p[2] or p[1] == 1000 * q[1] for p, q in zip(mine, own))

        self.land(111, "Loop on", right)
        return pick(self.tracks(), track["track_uuid"]), "Logic shows every region of the track as looped, starting where it did."

    def delete(self, track: Result) -> tuple[Result, str]:
        self.select(track)
        self.land(765, f"Delete the regions of {track['name']!r}", self._with(track, []))
        return pick(self.tracks(), track["track_uuid"]), "The track is empty; every other track is as it was."

    def markers(self, track: Result) -> tuple[Result, str]:
        session = self.remote.need()
        old, own = list(session.last.get("/markerList") or []), self._own(track)
        first = session.last["/logicClock/songLength"]["startClock"]
        self.apart(track, "markers")
        self.select(track)
        self.land(1191, "Marker for each region", self._with(track, own))
        until = time.monotonic() + 2
        spans = lambda: {(m["start"], m["end"]) for m in session.last.get("/markerList") or []}
        while not (good := {(p[0] + first, p[0] + p[1] + first) for p in own} <= spans()) and time.monotonic() < until:
            time.sleep(0.1)
        if not good:
            raise Stopped("The markers are not where the regions are.")
        return track, f"{len(session.last['/markerList']) - len(old)} new markers, each from the start of its region to its end."

    def _reads(self, track: Result, label: str, right) -> str:
        """The number Logic writes beside the control, once it is the right one."""
        address, until = STRIP + label + self.strip(track), time.monotonic() + 2
        while not right(said := str(self.remote.need().last.get(address))):
            if time.monotonic() > until:
                raise Stopped(f"The strip of {track['name']!r} reads {said!r} now.")
            time.sleep(0.05)
        return said

    def volume(self, track: Result, db: float) -> tuple[Result, str]:
        self.put(track, "volume", UNITY * 10 ** (db / 40))

        def right(said):
            number = re.match(r"[-+]?\d+([.,]\d+)?", said)
            return bool(number) and abs(float(number[0].replace(",", ".")) - db) < 0.2

        return pick(self.tracks(), track["track_uuid"]), f"The strip reads {self._reads(track, 'level', right)}."

    def pan(self, track: Result, to: int) -> tuple[Result, str]:
        self.put(track, "pan", (to + 64) / 127)
        return pick(self.tracks(), track["track_uuid"]), f"The strip reads {self._reads(track, 'panval', lambda said: re.fullmatch(r'[-+]?[0-9]+', said) and int(said) == to)}."

    def mute(self, track: Result, on: bool = True) -> tuple[Result, str]:
        if self.remote.need().last.get(STRIP + "soloactive"):
            raise Stopped("A track is soloed: Logic shows the others as muted then, and a mute cannot be told from that.")
        self.put(track, "mute", int(on))
        return pick(self.tracks(), track["track_uuid"]), f"Logic shows the strip as {'muted' if on else 'not muted'}."

    def solo(self, track: Result, on: bool = True) -> tuple[Result, str]:
        self.put(track, "solo", int(on))
        return pick(self.tracks(), track["track_uuid"]), f"Logic shows the strip as {'soloed' if on else 'not soloed'}."


APPLY = 101
# name of a step: (the arguments it takes, the test they have to pass, what will be compared)
STEPS = {
    "duplicate": ({"bars"}, lambda bars=None: bars is None or len(bars) == 2 and bars[0] < bars[1], "regions"),
    "quantize": ({"grid", "audio"}, lambda grid, audio=False: grid in GRIDS and isinstance(audio, bool), "regions and every note"),
    "transpose": ({"semitones"}, lambda semitones: type(semitones) is int and 0 < abs(semitones) <= 24, "regions and every note"),
    "move": ({"bar", "beat", "tick"}, lambda **k: any(k.values()) and all(type(v) is int and abs(v) <= 16 for v in k.values()), "regions"),
    "lengthen": ({"bar", "beat", "tick"}, lambda **k: any(k.values()) and all(type(v) is int and abs(v) <= 16 for v in k.values()), "regions"),
    "repeat": ({"times"}, lambda times=1: type(times) is int and 1 <= times <= 16, "regions"),
    "loop": (set(), lambda: True, "regions and their loop"),
    "delete": (set(), lambda: True, "regions"),
    "markers": (set(), lambda: True, "regions and the marker list"),
    "volume": ({"db"}, lambda db: type(db) in (int, float) and -40 <= db <= 6, "the fader and what the strip reads"),
    "pan": ({"to"}, lambda to: type(to) is int and -64 <= to <= 63, "the control and what the strip reads"),
    "mute": ({"on"}, lambda on=True: isinstance(on, bool), "the strip and the list of all faders"),
    "solo": ({"on"}, lambda on=True: isinstance(on, bool), "the strip and the list of all faders"),
}


def check(steps: list[Result]) -> list[Result]:
    if not 1 <= len(steps) <= 12:
        raise ValueError("One to twelve steps.")
    for step in steps:
        name, arguments = step.get("do"), {k: v for k, v in step.items() if k != "do"}
        if name not in STEPS:
            raise ValueError(f"No step {name!r}. There are: {', '.join(STEPS)}.")
        takes, passes, _ = STEPS[name]
        try:
            good = set(arguments) <= takes and passes(**arguments)
        except TypeError:
            good = False
        if not good:
            raise ValueError(f"{step}: '{name}' takes {sorted(takes) or 'nothing'}" + (f", grids {', '.join(GRIDS)}" if name == "quantize" else "") + ".")
    return steps


def ready(remote) -> None:
    if remote.state()["recording"] or remote.state()["playing"]:
        raise ValueError("Logic is playing or recording: stop it first. Nothing was sent.")
    if (asked := remote.question()) is not None:
        raise ValueError(f"Logic is asking its user something, nothing was sent: {asked}")


def plan(remote, tracks: list[str], steps: list[Result]) -> tuple[Result, list]:
    """What would be done. Reads only."""
    check(steps)
    ready(remote)
    hand = Hand(remote)
    lanes = hand.tracks()
    chosen = [pick(lanes, who) for who in tracks]
    if not chosen or len({t["track_uuid"] for t in chosen}) != len(chosen):
        raise ValueError("Name one track or several, each once.")
    if any(not t["regions"] for t in chosen) and any(s["do"] not in DESK for s in steps):
        raise ValueError(f"No regions on {[t['name'] for t in chosen if not t['regions']]}.")
    if any("bar" not in r for t in chosen for r in t["regions"]) and any("bars" in s for s in steps):
        raise ValueError("The project has several time signatures: bars cannot be counted from here.")
    preview = dict(tracks=[dict(track=t["track"], name=t["name"], track_uuid=t["track_uuid"], regions=len(t["regions"])) for t in chosen],
                   steps=[dict(s, compared=STEPS[s["do"]][2]) for s in steps],
                   note="After a duplicate the steps that follow act on the copy. Check verified on success and restored after a failure.")
    if remote.state()["redo"] not in (None, "", "Can’t Redo"):
        preview["redo_notice"] = "Redo is lost with the first step."
    ids = [t["track_uuid"] for t in chosen]
    fields = {"volume_db" if s["do"] == "volume" else s["do"] for s in steps if s["do"] in DESK}
    if fields:
        # Use the updates already received. Never select a strip to preview an operation.
        rows = {r["track_uuid"]: r for r in mixer.read(remote.need())["tracks"]}
        preview["mixer_before"] = {uid: {key: rows.get(uid, {}).get(key) for key in sorted(fields)} for uid in ids}
    return preview, ["operation", remote.session.peer, ids, steps, repr(hand.snapshot()), preview.get("mixer_before")]


NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
COLUMNS = ["bar", "beat", "tick", "project_tick", "pitch", "name", "velocity", "length_ticks"]


def look(remote, who: str, bars: list | None = None) -> tuple[Result, list]:
    """What reading the notes of a track would touch. Reads only."""
    ready(remote)
    if bars is not None and bars[0] >= bars[1]:
        raise ValueError("bars: the first, and the one after the last.")
    if bars is not None and len(remote.need().last.get("/signatureList") or []) != 1:
        raise ValueError("The time signature changes in this project: bars cannot be counted from here. Read without bars.")
    hand = Hand(remote)
    track = pick(hand.tracks(), who)
    if not track["regions"]:
        raise ValueError(f"No regions on {track['name']!r}.")
    preview = dict(track=track["track"], name=track["name"], track_uuid=track["track_uuid"], regions=len(track["regions"]),
                   note="Logic shows its remote the notes of patterns only: the regions are made patterns, read, and that is undone. The track gets selected.")
    if remote.state()["redo"] not in (None, "", "Can’t Redo"):
        preview["redo_notice"] = "Redo is lost with it."
    return preview, ["notes", remote.session.peer, track["track_uuid"], repr(hand.snapshot())]


def read_notes(remote, who: str, bars: list | None = None, offset: int = 0, limit: int = 500) -> Result:
    """The notes of one track, and the project as it was."""
    ready(remote)
    hand = Hand(remote)
    start, track, stopped, found = hand.snapshot(), pick(hand.tracks(), who), None, None
    try:
        found = hand.notes(track, lengths=True)
        stopped = "This track holds audio, no notes." if found is None else None
    except (Stopped, ValueError, RemoteError) as exc:
        stopped = str(exc)
    try:
        restored = hand.back() and hand.snapshot() == start
    except (Stopped, ValueError, RemoteError):
        restored = False
    result = dict(read=found is not None, restored=restored)
    if not restored:
        result["warning"] = "The project is NOT as it was. Look at Logic's Undo menu before anything else."
    if found is None:
        return dict(result, stopped=stopped)
    meter, first = (remote.need().last.get("/signatureList") or [{}]), track["regions"][0]
    single = len(meter) == 1 and "bar" in first
    bar = meter[0]["barLen"] / TICK if single else None
    beat = 3840 / meter[0].get("denom", 4) if single else None
    origin = first["bar"] - first["start"] / TICK / bar if single else None
    origin = round(origin) if single else None  # the bar the project starts with: a whole one
    rows = []
    for at, pitch, velocity, length in found:
        place = [origin + int(at // bar), int(at % bar // beat) + 1, round(at % bar % beat, 1)] if single else [None] * 3
        if bars is None or single and bars[0] <= place[0] < bars[1]:
            rows.append([*place, at, pitch, f"{NAMES[pitch % 12]}{pitch // 12 - 2}", velocity, length])
    if hand.partial:
        result["missing"] = "Logic said that not all events of these regions fit into a pattern: notes of one pitch on the same step, or controllers. Do not take a note that is not listed for one that is not there."
    return dict(result, complete=not hand.partial, total=len(rows), offset=offset, columns=COLUMNS, notes=rows[offset:offset + limit])


def run(remote, tracks: list[str], steps: list[Result]) -> Result:
    """All of it, or nothing."""
    ready(remote)
    hand, began, report = Hand(remote), time.monotonic(), []
    start = hand.snapshot()
    try:
        for who in tracks:
            track, done = pick(hand.tracks(), who), []
            entry = dict(source=track["name"], steps=done)
            report.append(entry)
            for step in steps:
                track, proof = getattr(hand, step["do"])(track, **{k: v for k, v in step.items() if k != "do"})
                done.append(dict(step, proof=proof))
            entry["result"] = dict(track=track["track"], name=track["name"], track_uuid=track["track_uuid"], regions=len(track["regions"]))
    except (Stopped, ValueError, RemoteError) as exc:
        try:
            restored = remote.session is not None and remote.session.alive and hand.clear() and hand.back() and hand.snapshot() == start
        except (Stopped, ValueError, RemoteError):
            restored = False
        return dict(applied=False, verified=False, stopped=str(exc), restored=restored, tracks=report, seconds=round(time.monotonic() - began, 1),
                    **({} if restored else {"warning": hand.recovery_issue or "The project is NOT as it was. Look at Logic's Undo menu before anything else."}))
    remote.operation = (hand, start, hand.snapshot())
    proven = not any(s["proof"].startswith("NOT PROVEN") for t in report for s in t["steps"])
    return dict(applied=True, verified=proven, tracks=report, commands=hand.log, undo_steps=len(hand.past), seconds=round(time.monotonic() - began, 1))


def take_back(remote) -> Result:
    """The whole of the last operation, as long as nothing has been done since."""
    hand, start, end = getattr(remote, "operation", None) or (None, None, None)
    if hand is None:
        raise ValueError("No operation of this session is left to take back.")
    ready(remote)
    if hand.snapshot() != end:
        raise ValueError("The project has changed since the operation. Nothing was sent: use Undo in Logic.")
    if (moved := hand.moved()) is not None:
        raise ValueError(f"Since the operation {moved} was changed. Nothing was taken back.")
    steps, remote.operation = len(hand.past), None
    restored = hand.clear() and hand.back() and hand.snapshot() == start
    return dict(applied=True, verified=restored, restored=restored, undo_steps=steps,
                **({"warning": hand.recovery_issue} if hand.recovery_issue else {}))
