"""Local Logic mix, automation and project operations."""

import hashlib
import itertools
import json
import struct
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StrictBool, StrictFloat

from musical.tools import ACTION, Checked, Index, Result, Signature, Strip, Text, Tick

Target = Literal["selected", "output"]
Value = Annotated[StrictFloat, Field(allow_inf_nan=False, ge=-100000, le=100000)]
Label = Annotated[str, Field(min_length=1, max_length=150, pattern=r"^[^/\x00-\x1f]+$")]


class Point(Checked):
    tick: Tick
    value: Value | None = None


def channel(strip, target, inspector_name):
    if target == "output" and inspector_name != "Stereo Out":
        raise ValueError(
            "Check that the second Inspector strip is Stereo Out and supply its exact name."
        )
    return dict(
        **strip.model_dump(), target=target, inspector_name=inspector_name or strip.name
    )


def panel_location(folder: str | None):
    if folder is None:
        return None
    p = Path(folder)
    if not p.is_absolute() or not p.is_dir():
        raise ValueError("Use the absolute directory shown by the Logic file panel.")
    return str(p.resolve())


def checked_path(path: str, existing: bool):
    p = Path(path)
    if (
        not p.is_absolute()
        or p.suffix.lower() != ".wav"
        or p.is_symlink()
        or not p.parent.is_dir()
    ):
        raise ValueError("Supply an absolute .wav path in an existing folder.")
    if existing != p.exists() or (existing and not p.is_file()):
        raise ValueError("Input must exist and output must be new.")
    return p.resolve()


def wave_info(p: Path):
    # Logic's 24-bit PCM can use WAVE_FORMAT_EXTENSIBLE.
    with p.open("rb") as f:
        header = f.read(12)
        if len(header) != 12:
            raise ValueError("Missing WAV header.")
        riff, length, kind = struct.unpack("<4sI4s", header)
        if (riff, kind) != (b"RIFF", b"WAVE") or length + 8 > p.stat().st_size:
            raise ValueError("Expected a complete RIFF/WAVE file.")
        fmt = data = None
        while f.tell() + 8 <= length + 8:
            name, size = struct.unpack("<4sI", f.read(8))
            pos = f.tell()
            if pos + size > length + 8:
                raise ValueError("Incomplete WAV chunk.")
            if name == b"fmt ":
                fmt = f.read(min(40, size))
            if name == b"data":
                data = size
            f.seek(pos + size + (size % 2))
        if not fmt or len(fmt) < 16 or not data:
            raise ValueError("No readable PCM.")
        code, channels, rate, _, block, depth = struct.unpack("<HHIIHH", fmt[:16])
        if code == 65534 and fmt[24:40] == bytes.fromhex(
            "0100000000001000800000aa00389b71"
        ):
            code = 1
        if (
            code != 1
            or channels not in (1, 2)
            or depth not in (16, 24, 32)
            or block != channels * depth // 8
            or not rate
            or data % block
        ):
            raise ValueError("Use mono or stereo integer PCM.")
        return {
            "frames": data // block,
            "rate": rate,
            "depth": depth,
            "channels": channels,
        }


def register(mcp, request, lock):
    def execute(action, apply, token, foreground, **args):
        if apply and (not token or not foreground):
            raise ValueError(
                "Preview first. Apply requires its token and foreground=true."
            )
        with lock:
            return request(
                action, apply=apply, token=token, allow_editor=foreground, **args
            )

    @mcp.tool(annotations=ACTION)
    def logic_plugin_controls(
        strip: Strip,
        plugin: Text,
        settings: Annotated[dict[Text, Value | StrictBool | Text], Field(max_length=16)]
        | None = None,
        target: Target = "selected",
        inspector_name: Text | None = None,
        insert_index: Index | None = None,
        foreground: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Preview then apply to open an active insert by Inspector name (duplicates need 1-based insert_index from processing_order), read Controls and close it. Omit settings for discovery. Write exact keys using display units, booleans or menu titles. Use target=output with inspector_name=Stereo Out. Unsupported rows fail. Multiple writes can be partial."""
        control = json.dumps(
            settings or {}, sort_keys=True, allow_nan=False, ensure_ascii=False
        )
        return execute(
            "plugin_controls",
            apply,
            token,
            foreground,
            **channel(strip, target, inspector_name),
            plugin=plugin,
            insert_index=insert_index,
            control=control,
        )

    @mcp.tool(annotations=ACTION)
    def logic_plugin_automation(
        strip: Strip,
        plugin: Text,
        slot: Index,
        parameter: Text,
        points: Annotated[list[Point], Field(min_length=1, max_length=12)],
        inspector_name: Text | None = None,
        insert_index: Index | None = None,
        foreground: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Sample or write native Track automation for one active numeric insert. Use a copy, Read mode, exact menu slot (1-based), plug-in and Controls key. Ticks start at project zero at 960 PPQ. Omit all values to sample. Writes use display units. Preview then apply, inspect sent_ticks, observed and restored. May alter existing curves."""
        if insert_index is not None and insert_index != slot:
            raise ValueError(
                "Check processing order. Repeated insert and automation slot must match."
            )
        if (
            any(b.tick <= a.tick for a, b in itertools.pairwise(points))
            or len({p.value is None for p in points}) != 1
        ):
            raise ValueError("Use increasing ticks and give every value or none.")
        return execute(
            "plugin_automation",
            apply,
            token,
            foreground,
            **channel(strip, "selected", inspector_name),
            plugin=plugin,
            insert_index=insert_index,
            menu=[f"{slot} {plugin}", parameter],
            curve=[p.model_dump() for p in points],
        )

    @mcp.tool(annotations=ACTION)
    def logic_strip_edit(
        strip: Strip,
        operation: Literal["volume_raw", "remove", "bypass"],
        target: Target = "selected",
        inspector_name: Text | None = None,
        plugin: Text | None = None,
        bypassed: StrictBool | None = None,
        volume_raw: Annotated[int, Field(strict=True, ge=0, le=233)] | None = None,
        foreground: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Preview then apply a raw fader position, bypass or remove one unique insert. Use a copy for removal. Use target=output with inspector_name=Stereo Out. Verify bypass again after switching projects."""
        if (
            (operation == "volume_raw") != (volume_raw is not None)
            or (operation == "bypass") != (bypassed is not None)
            or (operation != "volume_raw") != (plugin is not None)
        ):
            raise ValueError(
                "Supply volume_raw alone, plugin for removal, or plugin and bypassed for bypass."
            )
        return execute(
            "strip_edit",
            apply,
            token,
            foreground,
            **channel(strip, target, inspector_name),
            kind=operation,
            plugin=plugin,
            enabled=bypassed,
            value=volume_raw,
        )

    @mcp.tool(annotations=ACTION)
    def logic_alternative(
        window: Text,
        operation: Literal["save", "left_locator", "right_locator", "new", "switch", "rename"],
        name: Label | None = None,
        save_current: StrictBool = False,
        foreground: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Save, go to either locator, create or switch a native Project Alternative. Locator operations move the stopped playhead and return observed_tick. They leave the cycle bounds in place. Read logic_session.saved.alternatives first. New, rename and switch require the destination name and save_current=true. Refresh session and track numbers afterwards."""
        change = operation in ("new", "switch", "rename")
        if change != (name is not None) or change != save_current:
            raise ValueError(
                "Supply name and save_current=true only for new, rename or switch."
            )
        return execute(
            "alternative",
            apply,
            token,
            foreground,
            window=window,
            kind=operation,
            destination=name,
            save_current=save_current,
        )

    @mcp.tool(annotations=ACTION)
    def logic_track_edit(
        strip: Strip,
        operation: Literal["select", "rename", "hide_automation", "show_automation", "seek"],
        new_name: Label | None = None,
        foreground: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
        tick: Tick | None = None,
    ) -> Result:
        """Select a track by header number and exact name, rename the selection, show or hide automation, or seek the stopped playhead to a project tick (zero-based, 960 PPQ) on the selected strip. Preview then apply. Verify observed_tick after seek. Recheck the Inspector before editing inserts."""
        if (operation == "rename") != (new_name is not None):
            raise ValueError("Supply new_name for rename only.")
        if (operation == "seek") != (tick is not None):
            raise ValueError("Supply tick for seek only.")
        return execute(
            "track_edit",
            apply,
            token,
            foreground,
            **strip.model_dump(),
            kind=operation,
            destination=new_name,
            value=tick,
        )

    @mcp.tool(annotations=ACTION)
    def logic_import_audio(
        strip: Strip,
        path: Text,
        tick: Tick,
        panel_directory: Text | None = None,
        foreground: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Import one existing PCM WAV into an empty selected audio track at the current playhead. Supply the expected tick. panel_directory is the current Open folder in List view. A temporary folder link can appear there. Preview then apply. Check region, format and placement before saving."""
        p = checked_path(path, True)
        info = wave_info(p)
        with p.open("rb") as f:
            stamp = hashlib.file_digest(f, "sha256").hexdigest()
        result = execute(
            "import_audio",
            apply,
            token,
            foreground,
            **strip.model_dump(),
            value=tick,
            channels=info["channels"],
            destination=panel_location(panel_directory),
            path=str(p),
            stamp=stamp,
            frames=info["frames"],
            rate=info["rate"],
            depth=info["depth"],
        )
        observed = result.get("observed") or {}
        if (
            result.get("applied")
            and not result.get("verified")
            and observed.get("description") == p.stem + ", muted"
        ):
            result = dict(
                result,
                result="region_marked_muted",
                guidance=(
                    "Logic shows the imported region as muted. Another track in Solo can cause this. "
                    "Do not import again. Check track and region mutes, solo states, "
                    "placement and format, then reread logic_regions."
                ),
            )
        return dict(result, source=info)

    @mcp.tool(annotations=ACTION)
    def logic_bounce(
        strip: Strip,
        path: Text,
        frames: Annotated[int, Field(strict=True, ge=1, le=700000000)],
        panel_directory: Text | None = None,
        rate: Literal[44100, 48000, 88200, 96000, 176400, 192000] = 48000,
        depth: Literal[16, 24] = 24,
        foreground: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Bounce the enabled cycle from visible Stereo Out to a new WAV. Confirm expected PCM frames, rate and bit depth. Offline, interleaved, normalization, dither, tail and library additions off. Preview then apply. Checks the rendered file."""
        p = checked_path(path, False)
        result = execute(
            "bounce",
            apply,
            token,
            foreground,
            **channel(strip, "output", "Stereo Out"),
            destination=panel_location(panel_directory),
            path=str(p),
            frames=frames,
            rate=rate,
            depth=depth,
        )
        if apply and result.get("applied"):
            actual = wave_info(p)
            result.update(
                file=str(p),
                audio=actual,
                verified=actual
                == {"frames": frames, "rate": rate, "depth": depth, "channels": 2},
            )
        return result
