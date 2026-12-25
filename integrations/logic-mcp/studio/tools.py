"""Composition, mixing, audition and A/B tools for the FTMI stdio server."""

import time
from typing import Annotated, Literal
from pydantic import Field, StrictBool
from musical.tools import (
    ACTION,
    FILE,
    READ,
    Checked,
    Strip,
    Text,
    Tick,
    Index,
    Pitch,
    Velocity,
    Signature,
    Result,
)
from logicpad.layout import CONTROLS
from . import mastering, mix, region, sound, controls, native, events, sampler

Channel = Annotated[int, Field(strict=True, ge=1, le=16)]
Goal = Literal["reference", "warm", "bright", "punchy", "sustained"]
Seconds = Annotated[float, Field(ge=0, le=45, allow_inf_nan=False)]


class Track(Checked):
    number: Index
    name: Text


class Note(Checked):
    pitch: Pitch
    start: Tick
    length: Annotated[int, Field(strict=True, ge=1, le=268435455)]
    velocity: Velocity = 80
    channel: Channel = 1


class Event(Checked):
    tick: Tick
    value: Pitch


class Curve(Checked):
    controller: Annotated[int, Field(strict=True, ge=1, le=119)]
    channel: Channel = 1
    step: Tick = 0
    points: Annotated[list[Event], Field(min_length=1, max_length=512)]


class Point(Checked):
    seconds: Seconds
    value: Annotated[int, Field(strict=True, ge=0, le=233)]


class MacroPoint(Checked):
    seconds: Seconds
    value: Pitch


class Knob(Checked):
    seconds: Seconds
    value: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class Clip(Checked):
    label: Text
    path: Text


def sweep(pad, window, handle, plan, apply, token):
    def edit(x, v):
        return dict(handle=x, mode="normalized", value=v)

    row, _, _ = pad.resolve(window, edit(handle, plan[0]["value"]))
    if CONTROLS[row["address"]].kind in {"switch", "insert"}:
        raise ValueError("Choose a continuous control.")
    if any(b["seconds"] - a["seconds"] < 0.29999 for a, b in zip(plan, plan[1:])):
        raise ValueError("Space points at least 300 ms apart for readback.")
    result = mix.confirm([window, handle, plan], token, apply)
    result.update(
        before=row,
        points=plan,
        steps=[],
        warning="Stopped LogicPad rehearsal. Changes current settings. No automation lane is written.",
    )
    if not apply:
        return result
    start = time.monotonic()
    for p in plan:
        time.sleep(max(0, start + p["seconds"] - time.monotonic()))
        elapsed = time.monotonic() - start
        if elapsed - p["seconds"] > 0.3:
            result["problem"] = "Timing fell behind. Stopped before the next point."
            break
        try:
            response = pad.edit(window, [edit(handle, p["value"])], apply=True)
            result["applied"] |= bool(response["sent"])
            result["steps"].append(dict(seconds=elapsed, reply=response))
            if not response["items"]:
                raise ValueError("Surface changed.")
            item = response["items"][0]
            if item["result"] == "already_set":
                continue
            if not response["verified"] or not item.get("restore"):
                raise ValueError("No verified readback or fresh handle.")
            handle = item["restore"]["handle"]
            result["restore"] = edit(handle, row["value"])
        except (ValueError, RuntimeError, OSError) as exc:
            result["problem"] = str(exc)
            break
    result["verified"] = result["applied"] and "problem" not in result
    return result


def register(mcp, request, lock, surface):
    mastering.register(mcp, request, lock)
    native.register(mcp, request, lock)
    events.register(mcp, request, lock)
    sampler.register(mcp, request, lock)
    pages = controls.Pages(surface)

    @mcp.tool(annotations=ACTION)
    def logic_control_snapshot(
        window: Text,
        action: Literal["list", "save", "diff", "restore"],
        label: Text | None = None,
        handles: Annotated[list[Text], Field(min_length=1, max_length=32)] | None = None,
        snapshot: Text | None = None,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Save named FX, EQ or instrument parameters in this LogicPad session. Supply label and current handles on one page. Diff or restore by ID on the same target and page. Save and restore require preview token. No complete plug-in state or routing."""
        with lock:
            return pages.snapshot(window, action, label, handles, snapshot, token, apply)

    @mcp.tool(annotations=ACTION)
    def logic_macro_ride(
        strip: Strip,
        slot: Annotated[int, Field(strict=True, ge=1, le=4)],
        points: Annotated[list[MacroPoint], Field(min_length=1, max_length=512)],
        during_playback: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Perform timed CC80–83 steps on a pre-mapped channel 16 Scripter or Learn target. Seconds from execution, 20 ms minimum step. Open MIDI port first. Can run during playback. Delivery is unverified. Requires preview token."""
        with lock:
            return controls.macros(
                request,
                strip.model_dump(),
                slot,
                [p.model_dump() for p in points],
                during_playback,
                apply,
                token,
            )

    @mcp.tool(annotations=ACTION)
    def logic_repeat_region(
        strip: Strip,
        index: Index,
        description: Text,
        allow_editor: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Create a region directly in Tracks by repeating the single selected final MIDI or audio region once. May extend the song. Supply the one-based index and exact description from logic_regions. Requires a preview token and permission to show Logic menus."""
        with lock:
            return request(
                "repeat_region",
                **strip.model_dump(),
                offset=index,
                plugin=description,
                allow_editor=allow_editor,
                token=token,
                apply=apply,
            )

    @mcp.tool(annotations=ACTION)
    def logic_create_track(
        strip: Strip,
        kind: Literal["instrument", "audio", "duplicate"],
        foreground: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Create one track after the confirmed selected strip. Background uses the New Track sheet. Foreground explicitly permits a brief app switch and is required for duplicate settings. Can auto-arm and load a patch. Reuse preview token."""
        with lock:
            return request(
                "create_track",
                **strip.model_dump(),
                kind=kind,
                allow_editor=foreground,
                token=token,
                apply=apply,
            )

    @mcp.tool(annotations=ACTION)
    def logic_insert_plugin(
        strip: Strip,
        kind: Literal["instrument", "effect"],
        menu: Annotated[list[Text], Field(min_length=2, max_length=6)] | None = None,
        replace: Text | None = None,
        query: str = "",
        offset: Tick = 0,
        allow_editor: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
        inspector_name: Text | None = None,
        target: Literal["selected", "output"] = "selected",
    ) -> Result:
        """Use target=output with inspector_name=Stereo Out for the second strip. Preview then apply without menu to list paths or with menu to insert. For effects on renamed tracks, keep strip.name as the header and supply the exact inspector_name from logic_inspector. Use replace for an existing instrument. FX uses an empty slot. Apply requires allow_editor and token. May show Logic and run vendor code."""
        if target == "output" and inspector_name != "Stereo Out":
            raise ValueError("Confirm the visible Stereo Out.")
        if inspector_name is not None and kind != "effect":
            raise ValueError("A separate Inspector name is supported only for effects.")
        with lock:
            return request(
                "insert_plugin",
                target=target,
                **strip.model_dump(),
                inspector_name=inspector_name,
                kind=kind,
                menu=menu,
                plugin=replace,
                control=query,
                offset=offset,
                allow_editor=allow_editor,
                token=token,
                apply=apply,
            )

    @mcp.tool(annotations=FILE)
    def logic_create_region(
        name: Annotated[str, Field(pattern=r"^[ -~]{1,80}$")],
        length: Tick,
        notes: Annotated[list[Note], Field(max_length=4096)] | None = None,
        curves: Annotated[list[Curve], Field(max_length=16)] | None = None,
        ppq: Annotated[int, Field(ge=24, le=9600, strict=True)] = 960,
        bpm: Annotated[float, Field(ge=10, le=600)] = 120,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Make a separate type-0 MIDI region file from notes and/or CC lanes. Times and length in PPQ ticks. CC step 0 keeps exact points, positive interpolates every step ticks. Preview token required. Does not import or alter Logic."""
        with lock:
            return region.render(
                [n.model_dump() for n in notes or []],
                [c.model_dump() for c in curves or []],
                ppq,
                bpm,
                length,
                name,
                apply,
                token,
            )

    @mcp.tool(annotations=ACTION)
    def logic_mix_snapshot(
        action: Literal["list", "save", "diff", "restore"],
        window: Text,
        numbers: Annotated[list[Index], Field(min_length=1, max_length=64)] | None = None,
        label: Text | None = None,
        snapshot: Annotated[str, Field(pattern="^[0-9a-f]{32}$")] | None = None,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Save, list, diff or recall visible track volume, pan, mute and solo. No plug-ins or routing. Save requires a label. Each target name must be unique among visible tracks. Diff and restore use snapshot ID. Preview save/restore first. Recall saves an undo snapshot and can partially apply. Stop playback and disable automation writing."""
        with lock:
            return mix.mix(request, action, window, numbers, label, snapshot, token, apply)

    @mcp.tool(annotations=ACTION)
    def logic_fader_ride(
        strip: Strip,
        control: Literal["pan_raw", "volume_raw"],
        points: Annotated[list[Point], Field(min_length=1, max_length=128)],
        during_playback: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Perform timed fader or pan steps with live readback. Seconds from execution, minimum spacing 50 ms. Use raw track units from logic_tracks. Leaves the final value. Does not start transport or write automation lanes. Turn off write/latch/touch. Preview token required."""
        with lock:
            where = strip.model_dump()
            context = mix.session(request, strip.window, during_playback)
            row = mix.read(request, strip.window, [strip.number])[0]
            if row["name"] != strip.name or control not in row:
                raise ValueError("Refresh track name and fader.")
            args = dict(
                **where,
                control=control,
                value=row[control],
                points=[p.model_dump() for p in points],
                enabled=during_playback,
            )
            check = mix.confirm([context, args], token, apply)
            result = request("ride", **args, apply=apply)
            result.update(
                token=check["token"], requested=args["points"], backend="track_header", persistent_lane=False
            )
            return result

    @mcp.tool(annotations=ACTION)
    def logic_parameter_ride(
        window: Text,
        handle: Text,
        points: Annotated[list[Knob], Field(min_length=1, max_length=32)],
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Rehearse normalized LogicPad control points on one current parameter with transport stopped. At least 300 ms apart. Leaves last setting and offers restore. No automation lane. Requires a recent handle and preview token."""
        with lock:
            return sweep(surface, window, handle, [p.model_dump() for p in points], apply, token)

    @mcp.tool(annotations=READ)
    def logic_rank_sounds(
        clips: Annotated[list[Clip], Field(min_length=2, max_length=8)],
        goal: Goal,
        reference: Text | None = None,
    ) -> Result:
        """Compare matched local PCM WAV performances using relative band energy, attack and sustain. Use a reference WAV with goal reference or select a timbre. Returns scores, confidence gap and winner. No project change."""
        return sound.rank([c.model_dump() for c in clips], goal, reference)

    @mcp.tool(annotations=ACTION)
    def logic_choose_sound(
        window: Text,
        targets: Annotated[list[Track], Field(min_length=2, max_length=5)],
        chord: Annotated[list[Pitch], Field(min_length=1, max_length=8)],
        goal: Goal,
        reference: Text | None = None,
        velocity: Annotated[int, Field(strict=True, ge=1, le=100)] = 60,
        hold: Annotated[float, Field(ge=0.2, le=3)] = 0.8,
        keep_winner: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Audition one chord across 2–5 existing instrument tracks, record Logic WAVs and rank timbre or match a reference. Restores original selection unless keep_winner requested and scores distinguishable. May auto-arm tracks and sound other MIDI listeners. Stop transport and close LogicPad. Requires preview token."""
        if len(set(chord)) != len(chord):
            raise ValueError("Use distinct pitches.")
        with lock:
            if surface.connect().get("open"):
                raise ValueError("Close LogicPad before changing tracks.")
            phrase = dict(
                path=None,
                track=None,
                start=0,
                end=None,
                chord=chord,
                velocity=velocity,
                hold=hold,
                expression=False,
            )
            return sound.choose(
                request,
                window,
                [t.model_dump() for t in targets],
                phrase,
                goal,
                reference,
                keep_winner,
                apply,
                token,
            )
