"""Factory sampler discovery, tick-accurate offline playback and reference comparisons."""

from __future__ import annotations

import bisect
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from typing import Annotated
import wave

from pydantic import Field, StrictBool

from musical.score import Score, absolute, destination
from musical.tools import FILE, READ, Checked, Result, Signature, Text, Tick, Track
from . import mix, sound

RATE = 44100
RENDERER = Path(__file__).resolve().parents[1] / ".build" / "logic-sampler"
BANK = Path("/System/Library/Components/CoreAudio.component/Contents/Resources/gs_instruments.dls")
LIB = Path("/Library/Application Support/Logic")
ROOTS = [LIB / "Sampler Instruments", LIB / "Plug-In Settings/Sampler"] + [
    Path("/Applications") / app / "Contents/Resources/Library.bundle/Plug-In Settings/Sampler"
    for app in ("Logic Pro.app", "Logic Pro X.app")
]
FAMILIES = (
    "Piano",
    "Chromatic Percussion",
    "Organ",
    "Guitar",
    "Bass",
    "Strings",
    "Ensemble",
    "Brass",
    "Reed",
    "Pipe",
    "Synth Lead",
    "Synth Pad",
    "Synth Effects",
    "Ethnic",
    "Percussive",
    "Effects",
)
BASS = ("Acoustic", "Fingered", "Picked", "Fretless", "Slap 1", "Slap 2", "Synth 1", "Synth 2")
Preset = Annotated[str, Field(pattern=r"^(gm:(drums|[0-9]{1,3})|exs:[a-f0-9]{20})$")]
Page = Annotated[int, Field(strict=True, ge=0, le=100000)]
Limit = Annotated[int, Field(strict=True, ge=1, le=100)]


class Passage(Checked):
    path: Text
    track: Track | None = None
    start: Tick = 0
    end: Tick | None = None
    bpm: Annotated[float, Field(gt=0, le=600, allow_inf_nan=False)] | None = None


def catalog():
    """Return local handles. Discovery never loads a patch or follows library symlinks."""
    items = {}
    if BANK.is_file():
        for i in range(128):
            name = FAMILIES[i // 8]
            if 32 <= i < 40:
                name += " " + BASS[i - 32]
            items[f"gm:{i}"] = (BANK, f"GM {i} {name}", "General MIDI", i)
        items["gm:drums"] = (BANK, "GM Standard Drums", "General MIDI", 0)
    for index, root in enumerate(ROOTS):
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.exs")):
            if path.is_symlink() or not path.is_file():
                continue
            relative = path.relative_to(root)
            key = hashlib.sha256(f"{index}/{relative}".encode()).hexdigest()[:20]
            items["exs:" + key] = (path, path.stem, str(relative.parent), None)
    return items


def inventory(query, offset, limit):
    terms = query.casefold().split()
    hits = []
    for key, (_, name, folder, program) in catalog().items():
        text = f"{key} {folder} {name}".casefold()
        if all(t in text for t in terms):
            hits.append(dict(id=key, name=name, folder=folder, bank="gm" if program is not None else "exs"))
    return dict(
        total=len(hits),
        offset=offset,
        instruments=hits[offset : offset + limit],
        scope="Installed files and GM programs. Loading and sample coverage are tested only by a render.",
    )


def file_digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def instruments(ids):
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Choose distinct sampler IDs.")
    available = catalog()
    cache = {}
    patches = []
    for key in ids:
        if key not in available:
            raise ValueError(f"Unknown preset {key}. Refresh logic_sampler_inventory.")
        path, name, folder, program = available[key]
        if path.stat().st_size > 64 * 1024 * 1024:
            raise ValueError("Preset file exceeds 64 MB.")
        if path not in cache:
            cache[path] = file_digest(path)
        patches.append(
            dict(id=key, name=name, folder=folder, program=program, path=str(path), sha256=cache[path])
        )
    return patches


def clock(mid, bpm):
    # Integrate integer tick * microsecond products first, then round at each output boundary.
    changes = {0: 500000}
    if bpm is None:
        for track in mid.tracks:
            for t, msg in absolute(track):
                if msg.type == "set_tempo":
                    if not msg.tempo:
                        raise ValueError("Invalid tempo event.")
                    changes[t] = msg.tempo
    else:
        changes = {0: round(60_000_000 / bpm)}
    starts = sorted(changes)
    cumulative = [0]
    for a, b in zip(starts, starts[1:]):
        cumulative.append(cumulative[-1] + (b - a) * changes[a])

    def at(t):
        i = bisect.bisect_right(starts, t) - 1
        return cumulative[i] + (t - starts[i]) * changes[starts[i]]

    return at


def performance(clip, tail, max_seconds):
    score = Score(clip.path, clip.track)
    score.require()
    if not score.notes:
        raise ValueError("Choose a performance with notes.")
    start = clip.start
    end = clip.end if clip.end is not None else max(n.start + n.length for n in score.notes)
    if end <= start:
        raise ValueError("Use a nonempty half-open tick range.")
    at = clock(score.mid, clip.bpm)
    origin = at(start)
    divisor = score.ppq * 1_000_000

    def frame(t):
        return ((at(t) - origin) * RATE + divisor // 2) // divisor

    length = frame(end)
    frames = length + round(tail * RATE)
    if frames > RATE * max_seconds or length < RATE // 10:
        raise ValueError(f"Choose at least 0.1 s of music and at most {max_seconds} s including tail.")
    events = []
    keys = {}
    for n in sorted(score.notes, key=lambda x: x.start):
        a, b = max(start, n.start), min(end, n.start + n.length)
        if b <= a:
            continue
        on, off = frame(a), frame(b)
        if off <= on or keys.get(n.pitch, -1) > on:
            raise ValueError("Split overlapping unisons or sub-frame notes before rendering one patch.")
        keys[n.pitch] = off
        events.extend([[on, n.pitch, n.velocity], [off, n.pitch, 0]])
    if not events:
        raise ValueError("No notes in that interval.")
    events.sort(key=lambda e: (e[0], e[2] != 0, e[1]))
    info = dict(
        track=score.track,
        ppq=score.ppq,
        start=start,
        end=end,
        notes=len(events) // 2,
        source_sha256=score.signature,
        frames=frames,
        music_frames=length,
        seconds=frames / RATE,
        tempo_override=clip.bpm,
        tail=tail,
        scope="One sampler voice per pitch. Note timing and velocities only. Sustained notes at the left edge restart. CC, program changes and bends are omitted.",
    )
    return info, events


def run_job(folder, job, filename, timeout=24):
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        temp = Path(temp)
        if "patch" in job:
            patch = job["patch"]
            local = temp / ("source.dls" if patch["program"] is not None else "source.exs")
            shutil.copyfile(patch["path"], local)
            if file_digest(local) != patch["sha256"]:
                raise ValueError("Sampler preset changed after preview.")
            job = dict(job, patch=str(local), program=patch["program"], drums=patch["id"] == "gm:drums")
        request = temp / "job.json"
        request.write_text(json.dumps(job, allow_nan=False))
        pcm = temp / "output.pcm"
        try:
            proc = subprocess.run(
                [str(RENDERER), str(request), str(temp / "raw"), str(pcm)],
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as e:
            raise ValueError("Sampler timeout. Check that the samples are installed.") from e
        except FileNotFoundError as e:
            raise ValueError("Run build.sh to install the offline sampler helper.") from e
        if proc.returncode:
            raise ValueError("Sampler failed, returned silence, or the reference interval was unavailable.")
        stats = json.loads(proc.stdout)
        size = stats["frames"] * 4
        if (
            pcm.stat().st_size != size
            or not 0 < stats["output_peak"] < 1
            or abs(stats["frames"] - job["frames"] * stats["rate"] / RATE) > 1
        ):
            raise ValueError("Output duration, level or format failed verification.")
        path = folder / filename
        with path.open("xb") as f, wave.open(f, "wb") as w, pcm.open("rb") as src:
            w.setparams((2, 2, stats["rate"], stats["frames"], "NONE", "not compressed"))
            while block := src.read(65536):
                w.writeframesraw(block)
        with wave.open(str(path), "rb") as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) != (
                2,
                2,
                stats["rate"],
                stats["frames"],
            ):
                raise ValueError("WAV readback mismatch.")
        return dict(path=str(path), sha256=file_digest(path), **stats)


def plan(clip, ids, tail, match, settings, apply, token):
    info, events = performance(clip, tail, 24 if match else 600)
    patches = instruments(ids)
    key = mix.confirm([clip.model_dump(), info, patches, settings], token, apply)
    key.update(
        passage=info,
        candidates=[{k: v for k, v in p.items() if k != "path"} for p in patches],
        warning="Offline Apple Sampler. Creates fresh WAV takes under ~/Music/FTMI/Takes. No Logic session access.",
    )
    return key, patches, dict(frames=info["frames"], events=events)


def render(clip, preset, reverb, shelf, tail, apply, token):
    settings = dict(reverb=reverb, shelf=shelf)
    result, patches, job = plan(clip, [preset], tail, False, settings, apply, token)
    result.update(settings=settings)
    if not apply:
        return result
    take = run_job(destination(), dict(job, patch=patches[0], **settings), "render.wav", timeout=96)
    return dict(result, applied=True, verified=True, take=take)


def reference_file(path):
    path = Path(path).expanduser()
    if (
        not path.is_absolute()
        or path.suffix.lower() not in (".wav", ".aif", ".aiff", ".mp3", ".m4a")
        or not path.is_file()
    ):
        raise ValueError("Choose an absolute local WAV, AIFF, MP3 or M4A reference.")
    if path.stat().st_size > 1024**3:
        raise ValueError("Reference exceeds 1 GB.")
    return path


def match(clip, ids, reference, offset, keep, apply, token):
    path = reference_file(reference)
    ref = dict(reference=str(path), offset=offset, sha256=file_digest(path))
    result, patches, job = plan(clip, ids, 0, True, dict(ref=ref, keep=keep), apply, token)
    result.update(
        reference=ref,
        keep=keep,
        method="Aligned, dry note renders. Relative band energy, sustain and crest factor. The closest available patch is an estimate.",
    )
    if not apply:
        return result
    deadline = time.monotonic() + 106
    with tempfile.TemporaryDirectory(prefix="ftmi-match-") as tmp:
        folder = Path(tmp)
        rendered = run_job(
            folder, dict(reference=str(path), frames=job["frames"], offset=offset), "reference.wav"
        )
        if file_digest(path) != ref["sha256"]:
            raise ValueError("Reference changed while reading.")
        reference_features = sound.features(rendered["path"])
        measured = []
        clips = []
        failures = []
        for i, p in enumerate(patches):
            remaining = deadline - time.monotonic()
            if remaining < 8:
                failures.append(dict(id=p["id"], reason="Time budget reached. Try a smaller set."))
                continue
            try:
                stats = run_job(
                    folder, dict(job, patch=p, reverb=0, shelf=0), f"clip-{i}.wav", timeout=min(12, remaining)
                )
                measured.append(sound.features(stats["path"]))
                clips.append(dict(label=p["name"], id=p["id"], **stats))
            except (ValueError, OSError) as exc:
                failures.append(dict(id=p["id"], reason=str(exc)))
        result.update(applied=True, failures=failures, all_rendered=not failures)
        if len(clips) < 2:
            return dict(result, result="insufficient_candidates")
        comparison = sound.rank_measured(clips, measured, "reference", reference_features)
        out = destination()
        ranked = []
        for i, row in enumerate(comparison["ranked"]):
            sample = clips[row["index"]]
            source = Path(sample["path"])
            item = dict(id=sample["id"], name=sample["label"], score=row["score"], features=row["features"])
            if i < keep:
                target = out / f"{i + 1:02d}-{sample['id'].replace(':', '-')}.wav"
                with source.open("rb") as f, target.open("xb") as dest:
                    shutil.copyfileobj(f, dest)
                if file_digest(target) != sample["sha256"]:
                    raise ValueError("Take copy verification failed.")
                item["path"] = str(target)
            ranked.append(item)
        return dict(
            result,
            ranked=ranked,
            winner=ranked[0]["id"],
            margin=comparison["margin"],
            result="ranked" if not failures else "partial_ranking",
            verified=not failures,
            verification="Checks file and render integrity. Audition finalists to judge similarity.",
        )


def register(mcp, request, lock):
    @mcp.tool(annotations=READ)
    def logic_sampler_inventory(query: str = "", offset: Page = 0, limit: Limit = 50) -> Result:
        """List installed EXS and General MIDI sampler IDs. Space-separated search terms match folder or name. GM programs start at zero. No audition, no Logic access."""
        return inventory(query, offset, limit)

    @mcp.tool(annotations=FILE)
    def logic_render_offline(
        clip: Passage,
        preset: Preset,
        tail: Annotated[float, Field(ge=0, le=12, allow_inf_nan=False)] = 1,
        reverb: Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)] = 0,
        shelf_db: Annotated[float, Field(ge=-12, le=12, allow_inf_nan=False)] = 0,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Render a local MIDI part through a factory EXS or GM patch into a new stereo WAV without Logic. Use source ticks, zero-based track, exclusive end. Optional tempo override, medium hall percent and 3.2 kHz shelf. Preview and confirm with token."""
        with lock:
            return render(clip, preset, reverb, shelf_db, tail, apply, token)

    @mcp.tool(annotations=FILE)
    def logic_match_instrument(
        clip: Passage,
        presets: Annotated[list[Preset], Field(min_length=2, max_length=32)],
        reference: Text,
        reference_start: Annotated[float, Field(ge=0, le=86400, allow_inf_nan=False)] = 0,
        keep: Annotated[int, Field(strict=True, ge=1, le=8)] = 3,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Rank 2–32 factory sampler IDs using a matching local WAV, AIFF, MP3 or M4A phrase up to 24 seconds. reference_start is in seconds. Use identical notes, register and alignment. Keep top WAVs, report failed patches. Preview first, then confirm with token. No live patch changes."""
        with lock:
            return match(clip, presets, reference, reference_start, keep, apply, token)
