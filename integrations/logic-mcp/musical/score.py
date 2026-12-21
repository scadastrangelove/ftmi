"""Non-destructive Standard MIDI File editing. All times are integer PPQ ticks."""

from __future__ import annotations

import collections
import dataclasses
import hashlib
import io
import json
import math
import random
import tempfile
from pathlib import Path

import mido


def destination():
    parent = Path.home() / "Music" / "FTMI" / "Takes"
    parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="Take-", dir=parent))


@dataclasses.dataclass
class Note:
    index: int
    channel: int
    pitch: int
    start: int
    length: int
    velocity: int
    on: int
    off: int

    def info(self):
        return {
            name: getattr(self, name) for name in ("index", "channel", "pitch", "start", "length", "velocity")
        }


def absolute(track):
    tick = 0
    for event in track:
        tick += event.time
        yield tick, event


class Score:
    def __init__(self, path, track):
        source = Path(path).expanduser()
        if not source.is_absolute() or source.suffix.lower() not in (".mid", ".midi") or not source.is_file():
            raise ValueError("Choose an absolute local MIDI file path.")
        if source.stat().st_size > 16 * 1024 * 1024:
            raise ValueError("MIDI exceeds the 16 MB input limit.")
        raw = source.read_bytes()
        self.source = source
        self.signature = hashlib.sha256(raw).hexdigest()
        self.mid = mido.MidiFile(file=io.BytesIO(raw))
        self.ppq = self.mid.ticks_per_beat
        if self.mid.type == 2 or self.ppq <= 0:
            raise ValueError("Choose a synchronous PPQ MIDI file (format 0 or 1).")
        self.tracks = [
            dict(track=i, name=t.name, notes=sum(m.type == "note_on" and m.velocity > 0 for m in t))
            for i, t in enumerate(self.mid.tracks)
        ]
        playable = [x["track"] for x in self.tracks if x["notes"]]
        if track is None and len(playable) == 1:
            track = playable[0]
        self.track = track
        if track is None:
            return
        if track not in playable:
            raise ValueError("Choose a MIDI track containing notes.")
        self.events = list(absolute(self.mid.tracks[track]))
        self.notes = []
        pending = {}
        for i, (tick, m) in enumerate(self.events):
            if m.type not in ("note_on", "note_off"):
                continue
            k = (m.channel, m.note)
            if m.type == "note_on" and m.velocity:
                if k in pending:
                    raise ValueError(
                        f"Overlapping pitch {m.note} on channel {m.channel + 1}. Split voices first."
                    )
                note = Note(len(self.notes) + 1, m.channel + 1, m.note, tick, 0, m.velocity, i, -1)
                self.notes.append(note)
                pending[k] = note
            elif k in pending:
                n = pending.pop(k)
                n.length = tick - n.start
                n.off = i
                if n.length < 1:
                    raise ValueError("Zero-length note in source.")
            else:
                raise ValueError("Unpaired note-off in source.")
        if pending:
            raise ValueError("Unpaired note-on in source.")
        if len(self.notes) > 100000:
            raise ValueError("Too many notes in one track.")

    def summary(self):
        return dict(
            path=str(self.source),
            signature=self.signature,
            ppq=self.ppq,
            tracks=self.tracks,
            track=self.track,
            units="Zero-based file track and start tick. One-based note index and channel.",
        )

    def require(self):
        if self.track is None:
            raise ValueError("Specify a zero-based track index. Inspect with logic_notes first.")

    def select(self, start=0, end=None, indices=None):
        self.require()
        if end is not None and end <= start:
            raise ValueError("End must follow start.")
        chosen = None if indices is None else set(indices)
        rows = [
            n
            for n in self.notes
            if n.start >= start and (end is None or n.start < end) and (chosen is None or n.index in chosen)
        ]
        if chosen is not None and (len(chosen) != len(indices) or len(chosen) != len(rows)):
            raise ValueError("Duplicate or unknown note index in this range.")
        if not rows:
            raise ValueError("No matching MIDI notes.")
        return rows

    def modify(self, kind, *, start=0, end=None, indices=None, apply=False, signature=None, **params):
        self.require()
        if signature and self.signature != signature:
            raise ValueError("The MIDI file has changed. Preview again.")
        if kind == "edit":
            edits = {x["index"]: x for x in params["edits"]}
            if len(edits) != len(params["edits"]):
                raise ValueError("Duplicate edits.")
            indices = list(edits)
        rows = self.select(start, end, indices)
        result = {n.index: dataclasses.replace(n) for n in self.notes}
        chord = collections.defaultdict(list)
        for n in rows:
            chord[n.start].append(n)
        rng = random.Random(params.get("seed", 0))
        ppq = self.ppq

        def clamp(value, lo, hi):
            return max(lo, min(hi, round(value)))

        for tick, group in sorted(chord.items()):
            if kind == "quantize":
                step = ppq * 4 / params["division"]
                swing = params["swing"] * 0.005 if params["division"] in (8, 16, 32) else 0
                i = round(tick / step)
                grid = min(
                    ((j + (swing if j % 2 else 0)) * step for j in range(max(i - 1, 0), i + 2)),
                    key=lambda t: abs(tick - t),
                )
                shift = round((grid - tick) * params["strength"] / 100)
            if kind == "humanize":
                # Keep simultaneous attacks together. Give related subdivisions a shared pulse.
                depth = params["timing"]
                beat = tick / ppq
                sixteenth = round(4 * beat) % 4
                accent = (0.7, -0.48, 0.06, -0.32)[sixteenth]
                lag = (0, 0.42, 0.18, 0.55)[sixteenth]
                feel = params["feel"]
                if feel == "straight":
                    accent = lag = 0
                if feel == "bass" and sixteenth == 0:
                    lag = -0.14
                jitter = rng.triangular(-0.6, 0.6, 0)
                shared = clamp(depth * (lag + jitter + 0.13 * math.sin(beat * 1.6)), -depth, depth)
                if feel == "drums" and any(n.pitch in (35, 36) for n in group):
                    shared = round(shared * 0.2)
            for pos, n in enumerate(sorted(group, key=lambda n: n.pitch)):
                out = result[n.index]
                if kind == "edit":
                    for field, value in edits[n.index].items():
                        if field in ("pitch", "start", "velocity", "length") and value is not None:
                            setattr(out, field, value)
                elif kind == "quantize":
                    out.start += shift
                elif kind == "humanize":
                    spread = (
                        round(params["strum"] * pos / max(1, len(group) - 1))
                        if len(group) > 1 and feel != "drums"
                        else 0
                    )
                    offset = shared + spread
                    if feel == "drums" and n.pitch in (38, 40):
                        offset += round(depth * 0.3)
                    out.start = max(0, n.start + offset)
                    dynamic = params["velocity"]
                    bump = clamp(dynamic * (accent + rng.triangular(-0.65, 0.65, 0)), -dynamic, dynamic)
                    out.velocity = clamp(n.velocity + bump, 1, 127)
                    fraction = params["length_percent"] / 100
                    out.length = max(1, round(n.length * (1 + fraction * rng.triangular(-1, 1, 0))))
                else:
                    raise ValueError("Unknown transformation")
                if not (
                    0 <= out.start <= 0x0FFFFFFF
                    and 1 <= out.length <= 0x0FFFFFFF
                    and 0 <= out.pitch <= 127
                    and 1 <= out.velocity <= 127
                ):
                    raise ValueError("A note is outside the MIDI limits.")
        # Refuse collisions with untouched notes. Only trim edited gates.
        edited = {n.index for n in rows}
        prev = {}
        trimmed = 0
        for n in sorted(result.values(), key=lambda n: n.start):
            key = (n.channel, n.pitch)
            old = prev.get(key)
            if old and old.start + old.length > n.start:
                if old.index not in edited or n.start == old.start or kind == "edit":
                    raise ValueError(
                        f"Edit overlaps notes {old.index} and {n.index}. Reduce the shift or change the selection."
                    )
                old.length = n.start - old.start
                trimmed += 1
            prev[key] = n
        changes = [dict(before=n.info(), after=result[n.index].info()) for n in rows if n != result[n.index]]
        report = dict(
            **self.summary(),
            operation=kind,
            selected=len(rows),
            changed=len(changes),
            trimmed=trimmed,
            preview=changes[:10],
            applied=False,
            backend="midi_file",
            note="Produces a separate MIDI file. Existing events outside note pairs retain their absolute ticks.",
        )
        if not apply:
            return report
        events = list(self.events)
        for note in result.values():
            events[note.on] = (note.start, events[note.on][1].copy(note=note.pitch, velocity=note.velocity))
            events[note.off] = (note.start + note.length, events[note.off][1].copy(note=note.pitch))
        data = [(t, m) for t, m in events if m.type != "end_of_track"]
        data.sort(
            key=lambda x: (
                x[0],
                0 if x[1].type == "note_off" or (x[1].type == "note_on" and not x[1].velocity) else 1,
            )
        )
        rebuilt = mido.MidiTrack()
        last = 0
        for t, m in data:
            rebuilt.append(m.copy(time=t - last))
            last = t
        rebuilt.append(mido.MetaMessage("end_of_track", time=max(0, self.events[-1][0] - last)))
        self.mid.tracks[self.track] = rebuilt
        directory = destination()
        output = directory / (kind + ".mid")
        self.mid.save(output)
        check = Score(output, self.track)

        def identity(notes):
            return sorted((n.start, n.pitch, n.velocity, n.length, n.channel) for n in notes)

        def other(events):
            return [
                (t, m.copy(time=0))
                for t, m in events
                if m.type not in ("note_on", "note_off", "end_of_track")
            ]

        if (
            identity(result.values()) != identity(check.notes)
            or other(self.events) != other(check.events)
            or any(t != check.mid.tracks[i] for i, t in enumerate(self.mid.tracks) if i != self.track)
        ):
            raise RuntimeError("The exported file failed MIDI readback.")
        log = directory / "changes.json"
        log.write_text(
            json.dumps(
                dict(
                    report,
                    applied=True,
                    verified=True,
                    parameters=params,
                    changes=changes,
                    output=output.name,
                ),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        report.update(
            path=str(output),
            source=str(self.source),
            source_signature=self.signature,
            signature=check.signature,
            applied=True,
            verified=True,
            change_log=str(log),
        )
        return report
