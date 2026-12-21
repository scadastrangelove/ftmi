"""MCP routes. Live writes and offline file edits have distinct targets and readback."""

from typing import Annotated, Any, Literal

from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from . import play
from .score import Score

READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
ACTION = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False)
FILE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)
Result = dict[str, Any]
Text = Annotated[str, Field(min_length=1, max_length=512)]
Tick = Annotated[int, Field(strict=True, ge=0, le=268435455)]
Track = Annotated[int, Field(strict=True, ge=0, le=4095)]
Index = Annotated[int, Field(strict=True, ge=1, le=100000)]
Pitch = Annotated[int, Field(strict=True, ge=0, le=127)]
Velocity = Annotated[int, Field(strict=True, ge=1, le=127)]
Rate = Annotated[int, Field(strict=True, ge=0, le=100)]
Choices = Annotated[list[Index], Field(max_length=128)]
Signature = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Seconds = Annotated[float, Field(ge=0.1, le=90, allow_inf_nan=False)]


class Checked(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Strip(Checked):
    window: Text
    number: Index
    name: Text


class Region(Strip):
    region: Text
    indices: Choices
    token: Signature | None = None


class Source(Checked):
    path: Text
    track: Track | None = None
    signature: Signature | None = None
    start: Tick = 0
    end: Tick | None = None
    indices: Choices | None = None


class Change(Checked):
    index: Index
    start: Tick | None = None
    pitch: Pitch | None = None
    velocity: Velocity | None = None
    length: Annotated[int, Field(strict=True, ge=1, le=268435455)] | None = None


class Phrase(Checked):
    path: Text | None = None
    track: Track | None = None
    signature: Signature | None = None
    start: Tick = 0
    end: Tick | None = None
    chord: Annotated[list[Pitch], Field(min_length=1, max_length=12)] | None = None
    velocity: Velocity = 75
    hold: Annotated[float, Field(ge=0.05, le=8, allow_inf_nan=False)] = 0.5
    expression: StrictBool = False


def register(mcp, request, lock):
    def transform(source, kind, apply, **options):
        with lock:
            opts = source.model_dump()
            score = Score(opts.pop("path"), opts.pop("track"))
            if apply and not source.signature:
                raise ValueError("Confirm the file signature from a preview.")
            return score.modify(kind, apply=apply, **opts, **options)

    @mcp.tool(annotations=READ)
    def logic_piano_roll() -> Result:
        """Read the already-visible Piano Roll, quantization grid, Strength, Swing, Velocity, MIDI Out and selected one-based indices. No window activation."""
        return request("piano")

    @mcp.tool(annotations=READ)
    def logic_notes(
        path: Text | None = None,
        track: Track | None = None,
        offset: Tick = 0,
        limit: Annotated[int, Field(ge=1, le=100)] = 50,
    ) -> Result:
        """Without a path, read pitches, positions, lengths and selection from the open Piano Roll. For precise velocity and ticks pass an absolute MIDI file path and optional zero-based file track. The two index spaces are independent."""
        if path is None:
            if track is not None:
                raise ValueError("Track is only for MIDI files.")
            return request("notes", offset=offset, limit=limit)
        s = Score(path, track)
        if s.track is None:
            return s.summary()
        return dict(
            **s.summary(),
            offset=offset,
            count=len(s.notes),
            notes=[n.info() for n in s.notes[offset : offset + limit]],
        )

    @mcp.tool(annotations=ACTION)
    def logic_select_notes(live: Region, apply: StrictBool = False) -> Result:
        """Replace Piano Roll selection with one-based indices (empty clears selection). Preview before applying, copy token into live. Selection may audition notes. Requires the exact visible MIDI region and selected track."""
        with lock:
            return request("select_notes", **live.model_dump(), apply=apply)

    @mcp.tool(annotations=ACTION)
    def logic_quantize(
        source: Source | None = None,
        live: Region | None = None,
        control: Literal["Strength", "Swing", "quantize"] | None = None,
        division: Literal[4, 8, 12, 16, 24, 32] = 16,
        strength: Rate = 100,
        swing: Rate = 0,
        apply: StrictBool = False,
    ) -> Result:
        """Choose source for a new PPQ MIDI take or live for a selected Piano Roll action. File swing 0..100 delays alternating subdivisions by up to half a grid step. Live control Strength or Swing sets that slider, quantize presses Q on the displayed grid. Include preview token for live apply, signature for file apply. A live slider can retime notes immediately."""
        if (source is None) == (live is None):
            raise ValueError("Choose source or live.")
        if source:
            if control is not None:
                raise ValueError("Control is for live use only.")
            if swing and division not in (8, 16, 32):
                raise ValueError("Swing requires 8, 16 or 32.")
            return transform(source, "quantize", apply, division=division, strength=strength, swing=swing)
        if control is None:
            raise ValueError("Choose one live control.")
        if division != 16:
            raise ValueError("Division is only for file editing. The live Q button uses the displayed grid.")
        value = {"Strength": strength, "Swing": swing, "quantize": None}[control]
        with lock:
            result = request("note_control", **live.model_dump(), control=control, value=value, apply=apply)
            result.update(control=control, value=value)
            return result

    @mcp.tool(annotations=FILE)
    def logic_humanize(
        source: Source,
        feel: Literal["straight", "guitar", "keys", "bass", "drums"] = "guitar",
        timing: Annotated[int, Field(ge=0, le=480)] = 22,
        velocity: Annotated[int, Field(ge=0, le=48)] = 10,
        length_percent: Annotated[int, Field(ge=0, le=45)] = 9,
        strum: Annotated[int, Field(ge=0, le=240)] = 0,
        seed: int = 42,
        apply: StrictBool = False,
    ) -> Result:
        """Preview a reproducible groove or write a separate, verified MIDI take. Timing and low-to-high chord spread are ticks. Start inclusive, end exclusive. Use file indices and copy the preview signature to source before applying. No writes to the open Logic region."""
        return transform(
            source,
            "humanize",
            apply,
            feel=feel,
            timing=timing,
            velocity=velocity,
            length_percent=length_percent,
            strum=strum,
            seed=seed,
        )

    @mcp.tool(annotations=ACTION)
    def logic_edit_notes(
        source: Source | None = None,
        edits: Annotated[list[Change], Field(min_length=1, max_length=128)] | None = None,
        live: Region | None = None,
        velocity: Velocity | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """For MIDI files, set absolute start tick, length, pitch and velocity on individual file indices, writing a new take. Live sets the Velocity slider for exactly selected notes. This display can be stale and cannot confirm the individual velocities. Copy preview token for live or signature for file. No coordinate dragging."""
        if source and not live and edits and velocity is None and source.indices is None:
            changes = [x.model_dump(exclude_none=True) for x in edits]
            if any(len(x) < 2 for x in changes):
                raise ValueError("Each edit needs a value.")
            return transform(source, "edit", apply, edits=changes)
        if live and not source and velocity is not None and edits is None:
            with lock:
                result = request(
                    "note_control", **live.model_dump(), control="Velocity", value=velocity, apply=apply
                )
                result["velocity"] = velocity
                return result
        raise ValueError("Choose source plus edits, or live plus velocity.")

    @mcp.tool(annotations=ACTION)
    def logic_audition(strip: Strip, phrase: Phrase, apply: StrictBool = False) -> Result:
        """Play an explicit chord or a bounded MIDI take through the selected instrument over a local CoreMIDI source. Requires stopped transport. May reach other listeners. Optional expression sends CC11 and bend, ending at 127 and center. No recording, program changes or patch loading."""
        with lock:
            return play.run(request, **strip.model_dump(), **phrase.model_dump(), apply=apply)

    @mcp.tool(annotations=ACTION)
    def logic_capture_audio(
        strip: Strip,
        phrase: Phrase | None = None,
        seconds: Seconds | None = None,
        tail: Annotated[float, Field(ge=0.1, le=6)] = 1.7,
        apply: StrictBool = False,
    ) -> Result:
        """Capture a bounded Logic-only 48 kHz WAV. Pass seconds for current output OR phrase to audition MIDI into this capture. Requires macOS screen recording access, registers audio only. Other local MIDI listeners may hear the phrase. Check peak, timing and discontinuities before using a take."""
        if (phrase is None) == (seconds is None):
            raise ValueError("Choose seconds or phrase.")
        with lock:
            return play.run(
                request,
                **strip.model_dump(),
                **(phrase.model_dump() if phrase else {}),
                seconds=seconds,
                tail=tail,
                capture=True,
                apply=apply,
            )

    @mcp.tool(annotations=ACTION)
    def logic_preset_browser(
        query: str = "",
        strip: Strip | None = None,
        column: Annotated[int, Field(ge=1, le=30)] | None = None,
        item: Text | None = None,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """List or filter visible Logic Library columns. To navigate a category or load an exact item preview with strip, column and item, then pass the returned token. Loading a patch can replace a channel strip, its name, effects and routing. Confirm the new strip before playing."""
        with lock:
            if item is not None or apply or column is not None:
                if not (item and column and strip):
                    raise ValueError("Supply strip, column and exact item.")
                return request(
                    "library", **strip.model_dump(), offset=column, plugin=item, token=token, apply=apply
                )
            result = request("library")
            for c in result["columns"]:
                c["items"] = [x for x in c["items"] if query.casefold() in x.casefold()][:100]
            return result
