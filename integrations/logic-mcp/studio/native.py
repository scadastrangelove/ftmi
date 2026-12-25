"""Stage a single performance for a native Logic file drop."""

import hashlib
import io
import tempfile
from pathlib import Path
from typing import Annotated, Literal

import mido
from pydantic import Field, StrictBool

from musical.tools import ACTION, Checked, Result, Signature, Strip, Text, Tick, Track


class LanePoint(Checked):
    tick: Tick
    value: Annotated[int, Field(strict=True, ge=0, le=233)] | None = None


def performance(path, track, notes_only=False):
    source = Path(path).expanduser()
    if not source.is_absolute() or source.suffix.lower() not in {".mid", ".midi"} or not source.is_file():
        raise ValueError("Choose an absolute .mid or .midi file path.")
    with source.open("rb") as stream:
        raw = stream.read(16 * 1024 * 1024 + 1)
    if len(raw) > 16 * 1024 * 1024:
        raise ValueError("MIDI exceeds the 16 MB input limit.")
    original = mido.MidiFile(file=io.BytesIO(raw))
    if original.type not in (0, 1) or original.ticks_per_beat <= 0:
        raise ValueError("Choose a PPQ Standard MIDI File, type 0 or 1.")
    if track is not None and not 0 <= track < len(original.tracks):
        raise ValueError("Source track is zero-based and must exist.")
    selected = original.tracks if track is None else [original.tracks[track]]
    if sum(map(len, selected)) > 250000:
        raise ValueError("Choose a shorter part, up to 250,000 events.")
    # Keep one performance track so Logic cannot spread a file over adjacent strips.
    # Preserve elapsed time across skipped meta events, including conductor changes.
    staged = mido.MidiFile(type=1, ticks_per_beat=original.ticks_per_beat)
    staged.add_track("FTMI")
    name = "FTMI " + hashlib.sha256(raw).hexdigest()[:10] + (" mix" if track is None else f" T{track}")
    if notes_only:
        name += " notes"
    out = staged.add_track(name)
    pending = notes = removed = ticks = 0
    first_note = None
    channels = set()
    controllers = set()
    programs = filtered = 0
    for msg in mido.merge_tracks(selected):
        pending += msg.time
        if msg.is_meta or msg.type == "sysex":
            removed += 1
            continue
        if not hasattr(msg, "channel") or not 0 <= pending <= 0x0FFFFFFF:
            raise ValueError("Unsupported MIDI event or delta.")
        if msg.type == "control_change":
            controllers.add(msg.control)
        if msg.type == "program_change":
            programs += 1
        if notes_only and msg.type not in {"note_on", "note_off"}:
            filtered += 1
            continue
        if msg.type == "note_on" and msg.velocity:
            if first_note is None:
                first_note = ticks + pending
            notes += 1
        channels.add(msg.channel + 1)
        ticks += pending
        out.append(msg.copy(time=pending))
        pending = 0
    if not notes:
        raise ValueError("No notes on the selected MIDI track(s).")
    buf = io.BytesIO()
    staged.save(file=buf)
    data = buf.getvalue()
    return data, dict(
        signature=hashlib.sha256(raw).hexdigest(),
        staged_signature=hashlib.sha256(data).hexdigest(),
        track=track,
        source_tracks=len(original.tracks),
        channels=sorted(channels),
        ppq=original.ticks_per_beat,
        first_note_tick=first_note,
        timing_check=(
            "The source starts with a rest. Logic may trim whole bars on import. "
            "Check saved absolute note ticks against the intended project origin."
            if first_note else "Check note timing separately from region placement."
        ),
        last_event_tick=ticks,
        notes=notes,
        notes_only=notes_only,
        source_controllers=sorted(controllers),
        source_program_changes=programs,
        omitted_channel_events=filtered,
        mix_warning="CC7 or CC10 can override Logic faders or pan. Use notes_only for a new mix."
        if not notes_only and controllers & {7, 10}
        else None,
        omitted_meta_and_sysex=removed,
        name=name,
    )


def register(mcp, request, lock):
    @mcp.tool(annotations=ACTION)
    def logic_automation_lane(
        strip: Strip,
        points: Annotated[list[LanePoint], Field(min_length=1, max_length=16)],
        control: Literal["volume_raw", "pan_raw"] = "volume_raw",
        foreground: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Write native Logic track automation in Read mode or sample it by omitting all values. Use ascending ticks from project start at 960 PPQ and raw inspector values. Choose the visible Main parameter. Stops on mismatch. Apply requires a preview token and foreground=true, temporarily moves the playhead and can change existing curves."""
        if (
            any(b.tick <= a.tick for a, b in zip(points, points[1:]))
            or len({p.value is None for p in points}) != 1
        ):
            raise ValueError("Use increasing ticks and supply all values or none.")
        if apply and not (foreground and token):
            raise ValueError("Preview first and allow foreground for Logic position dialogs.")
        with lock:
            return request(
                "automation_lane",
                **strip.model_dump(),
                control=control,
                lane=[p.model_dump(exclude_none=True) for p in points],
                allow_editor=foreground,
                token=token,
                apply=apply,
            )

    @mcp.tool(annotations=ACTION)
    def logic_import_midi(
        strip: Strip,
        path: Text,
        track: Track | None = None,
        notes_only: StrictBool = False,
        foreground: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Import a local SMF 0/1 into an empty selected software instrument lane at the visible playhead. Pick a zero-based track or merge performances into one region. Keeps channel data by default. Choose notes_only to omit controllers and program changes. Always omits source meta and SysEx. Requires stopped Logic, automation hidden. Apply needs foreground=true and preview token. Uses a brief pointer drag. Leave the mouse idle. Inspect the result before any retry."""
        if apply and not (foreground and token):
            raise ValueError("Preview first and allow foreground for the file drop.")
        data, info = performance(path, track, notes_only)
        kwargs = dict(
            **strip.model_dump(),
            signature=info["staged_signature"],
            region=info["name"],
            allow_editor=foreground,
            token=token,
            apply=apply,
        )
        with lock:
            if apply:
                with tempfile.TemporaryDirectory(prefix="ftmi-midi-") as directory:
                    file = Path(directory) / (info["name"] + ".mid")
                    file.write_bytes(data)
                    result = request("import_midi", path=str(file), **kwargs)
            else:
                result = request("import_midi", **kwargs)
        return dict(result, source=info, notes_verified=False)
