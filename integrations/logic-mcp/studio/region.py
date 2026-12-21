"""Generate self-contained MIDI phrases and editable CC curves without opening Logic."""

import io
import hashlib
import mido
from musical.score import Score, destination
from .mix import confirm


def render(notes, curves, ppq, bpm, length, name, apply, token):
    events = []
    ends = {}
    for n in sorted(notes, key=lambda x: x["start"]):
        start = n["start"]
        end = start + n["length"]
        key = (n["channel"], n["pitch"])
        if start < ends.get(key, 0) or end > length:
            raise ValueError("Overlapping note pairs or notes beyond the region length.")
        ends[key] = end
        for offset, typ, value in [(start, "note_on", n["velocity"]), (end, "note_off", 0)]:
            events.append(
                (offset, mido.Message(typ, note=n["pitch"], channel=n["channel"] - 1, velocity=value))
            )
    used = set()
    for c in curves:
        channel, cc = c["channel"] - 1, c["controller"]
        if (channel, cc) in used:
            raise ValueError("Duplicate CC lane.")
        used.add((channel, cc))
        last = -1
        for p in c["points"]:
            if not last < p["tick"] < length:
                raise ValueError("Use increasing ticks within the region.")
            last = p["tick"]
        for a, b in zip(c["points"], c["points"][1:]):
            if c["step"] and (b["tick"] - a["tick"]) // c["step"] > 4096:
                raise ValueError("Use a coarser controller resolution.")

        def emit(t, v):
            if len(events) >= 16000:
                raise ValueError("Too many MIDI events.")
            events.append((t, mido.Message("control_change", channel=channel, control=cc, value=v)))

        prev = None
        for p in c["points"]:
            if prev is not None and c["step"]:
                for t in range(prev["tick"] + c["step"], p["tick"], c["step"]):
                    k = (t - prev["tick"]) / (p["tick"] - prev["tick"])
                    emit(t, round(prev["value"] + k * (p["value"] - prev["value"])))
            emit(p["tick"], p["value"])
            prev = p
    if not events:
        raise ValueError("Supply notes or CC lanes.")
    mid = mido.MidiFile(type=0, ticks_per_beat=ppq)
    track = mid.add_track(name)
    track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm)))
    last = 0
    for tick, msg in sorted(
        events, key=lambda e: (e[0], {"note_off": 0, "control_change": 1, "note_on": 2}[e[1].type])
    ):
        track.append(msg.copy(time=tick - last))
        last = tick
    track.append(mido.MetaMessage("end_of_track", time=length - last))
    data = io.BytesIO()
    mid.save(file=data)
    raw = data.getvalue()
    sig = hashlib.sha256(raw).hexdigest()
    result = confirm(["region", sig], token, apply)
    result.update(
        notes=len(notes),
        controllers=len(curves),
        events=len(events),
        ppq=ppq,
        length=length,
        bpm=bpm,
        signature=sig,
        backend="midi_file",
        note="Creates a separate MIDI file with editable events. No Logic project or tempo changes.",
    )
    if not apply:
        return result
    path = destination() / "region.mid"
    with path.open("xb") as fp:
        fp.write(raw)
    disk = mido.MidiFile(filename=path)
    if disk.ticks_per_beat != ppq or disk.tracks != mid.tracks:
        raise RuntimeError("MIDI event readback failed.")
    if notes and len(Score(str(path), 0).notes) != len(notes):
        raise RuntimeError("MIDI note count changed.")
    result.update(path=str(path), applied=True, verified=True)
    return result
