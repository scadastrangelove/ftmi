"""Rank matched phrases using gain-independent spectral and envelope features."""

import array, math, sys, wave
from pathlib import Path
from statistics import median
from musical.play import run
from .mix import confirm, session, read


def features(filename, start=0, duration=None):
    path = Path(filename).expanduser()
    if not path.is_absolute() or path.suffix.lower() != ".wav" or not path.is_file():
        raise ValueError("Use an absolute PCM WAV path.")
    with wave.open(str(path), "rb") as wav:
        sr, channels, width, count = (
            wav.getframerate(),
            wav.getnchannels(),
            wav.getsampwidth(),
            wav.getnframes(),
        )
        if (
            channels not in (1, 2)
            or width not in (2, 3, 4)
            or not 16000 <= sr <= 192000
            or not 0.1 <= count / sr <= 100
        ):
            raise ValueError("Use 0.1–100 s of mono/stereo 16/24/32-bit PCM WAV, 16–192 kHz.")
        offset = round(start * sr)
        count = min(count - offset, round(duration * sr)) if duration is not None else count - offset
        if offset < 0 or count < sr * 0.1:
            raise ValueError("Invalid comparison window.")
        step = round(sr * 0.02)
        energies = []
        peak = 0
        # A series of one-pole filters provides approximate band energy, independent of file gain.
        coeff = [1 - math.exp(-2 * math.pi * f / sr) for f in (140, 500, 2000, 5500)]
        bands = [0.0] * 5
        frames = min(220, count // step)
        for i in range(frames):
            wav.setpos(offset + round((count - step) * i / max(1, frames - 1)))
            buf = wav.readframes(step)
            if len(buf) != step * channels * width:
                raise ValueError("Truncated WAV.")
            if width == 3:
                samples = [
                    int.from_bytes(buf[j : j + 3], "little", signed=True) for j in range(0, len(buf), 3)
                ]
            else:
                samples = array.array("h" if width == 2 else "i", buf)
                if sys.byteorder != "little":
                    samples.byteswap()
            scale = 1 << (8 * width - 1)
            energy = 0.0
            a, b, c, d = coeff
            for ch in range(channels):
                lo = mid = high = top = 0.0
                for raw in samples[ch::channels]:
                    x = raw / scale
                    peak = max(peak, abs(x))
                    energy += x * x
                    lo += a * (x - lo)
                    mid += b * (x - mid)
                    high += c * (x - high)
                    top += d * (x - top)
                    bands[0] += lo * lo
                    bands[1] += (mid - lo) ** 2
                    bands[2] += (high - mid) ** 2
                    bands[3] += (top - high) ** 2
                    bands[4] += (x - top) ** 2
            energies.append(math.sqrt(energy / (step * channels)))
    if peak < 0.0002:
        raise ValueError("Silent comparison clip.")
    top = max(energies)
    active = [v / top for v in energies if v > top * 0.04]
    total = sum(bands)
    return dict(
        bands=[round(v / total, 6) for v in bands],
        sustain=round(median(active), 5),
        crest_db=round(20 * math.log10(peak / top), 3),
        peak=round(peak, 5),
        seconds=round(count / sr, 3),
    )


def rank(clips, goal, reference):
    if (goal == "reference") != bool(reference):
        raise ValueError("Supply a reference WAV only for reference matching.")
    ref = features(reference) if reference else None
    measured = [features(clip["path"], clip.get("start", 0), clip.get("duration")) for clip in clips]
    return rank_measured(clips, measured, goal, ref)


def rank_measured(clips, measured, goal, ref):
    if len(clips) != len(measured) or len(clips) < 2:
        raise ValueError("Compare at least two measured clips.")
    ranked = []
    for i, (clip, f) in enumerate(zip(clips, measured)):
        v = f["bands"]
        if ref:
            loss = sum((math.sqrt(x) - math.sqrt(y)) ** 2 for x, y in zip(v, ref["bands"]))
            score = 1 / (
                1
                + loss
                + 0.35 * abs(f["sustain"] - ref["sustain"])
                + 0.015 * abs(f["crest_db"] - ref["crest_db"])
            )
        else:
            score = {
                "bright": v[3] + v[4],
                "warm": v[0] + v[1],
                "sustained": f["sustain"],
                "punchy": 1 - f["sustain"],
            }[goal]
        ranked.append(
            dict(index=i, label=clip["label"], path=clip["path"], score=round(score, 6), features=f)
        )
    ranked.sort(key=lambda r: r["score"], reverse=True)
    return dict(
        goal=goal,
        reference=ref,
        ranked=ranked,
        winner=ranked[0]["index"],
        margin=round(ranked[0]["score"] - ranked[1]["score"], 6),
        method="Relative band energy and envelope of matched PCM clips. A heuristic, sensitive to FX, register and background sound.",
    )


def choose(request, window, targets, phrase, goal, reference, keep, apply, token):
    identity = session(request, window)
    ins = request("inspector")
    selected = ins.get("selected_track_numbers")
    if len(selected or []) != 1:
        raise ValueError("Select exactly one starting track.")
    original = selected[0]
    nums = [t["number"] for t in targets]
    if len(nums) != len(set(nums)):
        raise ValueError("Choose distinct instrument tracks.")
    tracks = read(request, window, sorted(set(nums + [original])))
    by_number = {t["number"]: t for t in tracks}
    if any(
        by_number[t["number"]]["name"] != t["name"] or by_number[t["number"]].get("mute") is not False
        for t in targets
    ):
        raise ValueError("Track changed or muted.")
    profile = features(reference) if reference else None
    if (goal == "reference") != bool(reference):
        raise ValueError("Check reference WAV.")
    plan = [identity, original, targets, tracks, phrase, goal, reference, profile, keep]
    result = confirm(plan, token, apply)
    result.update(
        start=original,
        targets=targets,
        keep_winner=keep,
        warning="Changes selection, can auto-arm tracks and plays a chord through each instrument. Screen Recording permission required. All Logic audio is captured.",
    )
    if not apply:
        return result
    current = original

    def select(number):
        nonlocal current
        if session(request, window) != identity or request("inspector").get("selected_track_numbers") != [
            current
        ]:
            raise ValueError("Selection or project changed.")
        if current != number:
            request(
                "inventory_select",
                window=window,
                offset=current,
                number=number,
                name=by_number[number]["name"],
                apply=True,
            )
            current = number
        target = request("inspector")
        if (
            target.get("selected_track_numbers") != [number]
            or target["inspector_strips"][0]["name"] != by_number[number]["name"]
        ):
            raise ValueError("Strip change not confirmed.")
        return target["inspector_strips"][0]

    result.update(applied=True, takes=[])
    final = original
    try:
        clips = []
        for t in targets:
            strip = select(t["number"])
            if not strip.get("inserts") or "monitoring" in strip or strip.get("solo"):
                raise ValueError("Check instrument, solo and input monitoring.")
            take = run(request, window=window, **t, **phrase, capture=True, apply=True, tail=1.5)
            result["takes"].append(take)
            if not take["verified"]:
                raise ValueError("Inconclusive audio. No winner selected.")
            observed = take["observed"]
            clips.append(
                dict(
                    label=str(t["number"]) + " " + t["name"],
                    path=observed["path"],
                    start=observed["midi_start_offset"],
                    duration=phrase["hold"] + 0.25,
                )
            )
        result.update(rank(clips, goal, reference))
        if keep and result["margin"] > 0.001:
            final = nums[result["winner"]]
    except (ValueError, OSError, RuntimeError, KeyError, IndexError, wave.Error) as e:
        result["problem"] = str(e)
    finally:
        try:
            select(final)
            result.update(selected=final, restored=final == original, verified="problem" not in result)
        except (ValueError, OSError, RuntimeError, KeyError, IndexError) as e:
            result["selection_problem"] = str(e)
    return result
