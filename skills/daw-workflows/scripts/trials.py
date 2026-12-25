"""Find a cue in aligned audio, test every mute and re-measure one reversible edit."""

import re
import subprocess

import numpy as np
from artifacts import BANDS, FRAME, HOP, SR, candidates, features, finding, readout
from audit import clock, level
from scipy import fft, signal
from spectral import spectra

LABELS = {
    "flash": "Bright note",
    "gap": "Short high gap",
    "image": "Stereo movement",
    "grid": "Line pattern",
}
MIN_DROP = {"flash": 6, "image": 0.4, "gap": 6, "grid": 1}
UNITS = {"flash": "dBFS", "image": "Δr", "gap": "dB dip", "grid": "dB grid"}


def read(x, event):
    """Measure at a fixed time/frequency, even if a new peak would win on re-detection."""
    kind = event["probe"]
    if kind == "grid":
        score, _ = spectra(x)
        if not len(score):
            return None
        return {"value": round(float(score[0, 1000::200].mean()), 3)}
    mid = len(x) // 2
    if kind == "flash":
        # RMS of the same three 25 Hz bins as artifacts.flashes, on the same Hann frame.
        hz = event["print"]["hz"]
        win = np.hanning(FRAME)
        z = fft.rfft(x[mid - FRAME // 2 : mid + FRAME // 2].T * win)
        p = np.mean(abs(z[:, hz // 25 - 1 : hz // 25 + 2]) ** 2)
        return {"value": level(p * 2 / (FRAME * (win @ win)))}
    b = BANDS.index(tuple(event["band_hz"]))
    f = features(x)
    w = event["window_ms"] // 10
    j = mid // HOP - 2
    v = readout(f, b, j, w, kind)
    if not v:
        return None
    if kind == "gap":
        return {"value": v["dip_db"], **v}
    # A big L/R change in a quiet tail does not imply a mono problem.
    lo, hi = event["band_hz"]
    sos = signal.butter(4, [lo, hi], btype="bandpass", fs=SR, output="sos")
    band = signal.sosfiltfilt(sos, x, axis=0)
    losses = []
    for side in (-1, 1):
        a = mid + side * w * HOP - w * HOP // 2
        y = band[a : a + w * HOP]
        losses.append(level(np.mean(y.mean(axis=1) ** 2) / max(np.mean(y**2), 1e-16)))
    return {
        "value": round(abs(v["lr"][0] - v["lr"][1]), 2),
        "mono_db": min(losses),
        **v,
    }


def changes(x, parts, event, files):
    kind = event["probe"]
    original = read(x, event)
    if original is None:
        return None, []
    rows = []
    for p, name in zip(parts, files):
        minus = x - p
        solo, muted = read(p, event), read(minus, event)
        relative = level(np.mean(p**2) / max(np.mean(x**2), 1e-16))
        left = level(np.mean(minus**2) / max(np.mean(x**2), 1e-16))
        delta = round(original["value"] - muted["value"], 3) if muted else None
        same = False
        if solo and relative >= -42:
            if kind == "flash":
                same = solo["value"] >= original["value"] - 6
            elif kind == "grid":
                same = solo["value"] >= 1
            else:
                same = finding(kind, event["band_hz"], solo, original) == "also-present"
        # A wide layer against a centered bass can move the combined image even
        # when neither isolated part changes direction. Require mono recovery on mute.
        interaction = bool(
            kind == "image"
            and event["band_hz"][1] <= 150
            and solo
            and muted
            and relative >= -42
            and solo["mono_db"] <= -5
            and muted["mono_db"] - original["mono_db"] >= 3
        )
        rows.append(
            {
                "file": name,
                "interaction": interaction,
                "solo": solo,
                "muted": muted,
                "drop": delta,
                "source_relative_db": relative,
                "remaining_relative_db": left,
                "supported": bool(
                    (same or interaction)
                    and delta is not None
                    and delta >= MIN_DROP[kind]
                    and left > -20
                ),
            }
        )
    return original, sorted(
        rows,
        key=lambda a: (a["supported"], a["drop"] if a["drop"] is not None else -1e6),
        reverse=True,
    )


def edit(p, event):
    """Apply to just this source, with enough surrounding samples for zero-phase filtering."""
    kind = event["probe"]
    if kind == "grid":
        return p * 10 ** (-3 / 20), {
            "method": "trim",
            "db": -3,
            "start_s": event["at"],
            "end_s": event["at"] + 10,
        }
    if kind == "flash":
        hz = event["cue"]["hz"]
        band, cut, hold, edge = [hz - 120, hz + 120], -4, 0.035, 0.055
        layer = p
    else:
        band, cut, hold, edge = event["band_hz"], -6, 0.25, 0.15
        layer = p - p.mean(axis=1, keepdims=True)
    t = np.abs(np.arange(len(p)) - len(p) // 2) / SR
    envelope = 0.5 + 0.5 * np.cos(np.pi * np.clip((t - hold) / edge, 0, 1))
    sos = signal.butter(3, band, btype="bandpass", fs=SR, output="sos")
    filtered = signal.sosfiltfilt(sos, layer, axis=0)
    change = filtered * (10 ** (cut / 20) - 1) * envelope[:, None]
    return (p + change).astype("f"), {
        "method": "band" if kind == "flash" else "side",
        "band_hz": band,
        "db": cut,
        "start_s": round(event["at"] - hold - edge, 3),
        "end_s": round(event["at"] + hold + edge, 3),
        "fade_ms": round(edge * 1000),
    }


def assess(x, parts, event, names):
    kind = event["probe"]
    original, rows = changes(x, parts, event, names)
    if not original:
        return None
    top = rows[0]
    tied = rows[1]["supported"] and top["drop"] - rows[1]["drop"] < MIN_DROP[kind] / 2
    linked = top["supported"] and not tied
    case = {
        "at": event["at"],
        "probe": kind,
        "unit": UNITS[kind],
        "cue": event["print"],
        "band_hz": event.get("band_hz"),
        "original": original,
        "mutes": rows,
        "track": top["file"] if linked else None,
        "decision": "keep",
        "trial": None,
    }
    if not linked:
        case["advice"] = (
            "Two mutes give similar changes. Check for doubles and alternate processing before choosing a take."
            if tied
            else "No single active part both carries the cue and explains it on mute. Check the combined arrangement and returns."
        )
        return case
    if kind == "gap":
        case["advice"] = (
            "Keep the space between hits. If a tail sounds cut off, check this decay against the unsplit take before crossfading. Do not fill the gap automatically."
        )
        return case
    if kind == "image" and (event["band_hz"][1] > 150 or original["mono_db"] > -5):
        case["advice"] = (
            "Keep the movement. Check the note in mono and bypass any widening on this part only if its body falls away."
        )
        return case
    p = parts[names.index(top["file"])]
    edited, recipe = edit(p, case)
    y = x + (edited - p)
    trial = read(y, event)
    if trial is None:
        case["advice"] = "The test lost the measurement. Leave this passage alone."
        return case
    drop = round(original["value"] - trial["value"], 3)
    case.update(
        recipe=recipe,
        trial=trial,
        trial_drop=drop,
        whole_window_level_db=level(np.mean(y**2) / max(np.mean(x**2), 1e-16)),
    )
    if kind == "flash":
        hz = event["print"]["hz"]
        if drop >= 2 and abs(case["whole_window_level_db"]) <= 0.5:
            case["decision"] = "audition"
            case["advice"] = (
                f"If the ping sticks out, dip only {hz - 120}–{hz + 120} Hz by 4 dB for 180 ms including two 55 ms fades. Keep A if the note loses its attack."
            )
        else:
            case["advice"] = (
                "Leave the attack alone. The narrow dip did too little or changed the balance of the phrase."
            )
    elif kind == "image":
        if drop >= 0.2 and trial["mono_db"] - original["mono_db"] >= 1:
            case["decision"] = "audition"
            case["advice"] = (
                "Try 6 dB less side signal at 25–150 Hz for 800 ms including two 150 ms fades. The mono sum stays unchanged. Keep A if the wide bass is intentional."
            )
        else:
            case["advice"] = (
                "Keep the bass width. Narrowing the sides did not clearly reduce both the movement and the relative mono loss."
            )
    else:
        case["advice"] = (
            "B lowers this layer 3 dB across the loop. Keep A unless the texture masks the part you want to hear. A grid alone never warrants EQ."
        )
    return case


def analyze(parts, report):
    n = min(map(len, parts))
    mix = np.zeros((n, 2), "f")
    for p in parts:
        mix += p[:n]
    names = [tr["file"] for tr in report["tracks"]]
    events = candidates(mix, flash_limit=8)
    # One independent grid control. No search for the best-looking processing result.
    grid = [
        c
        for tr in report["tracks"]
        for c in tr["changes"]
        if c["original_db"] >= 1 and c["delta_db"] >= 1 and c["stem_relative_db"] >= -35
    ]
    if grid:
        start = max(grid, key=lambda c: c["delta_db"])["start_s"]
        events.append({"at": start, "probe": "grid", "print": {"step_hz": 200}})
    cases = []
    for event in events:
        t = round(event["at"] * SR)
        a, b = (
            (t, t + 10 * SR) if event["probe"] == "grid" else (t - SR // 2, t + SR // 2)
        )
        if a < 0 or b > n:
            continue
        chunk = mix[a:b]
        sources = [np.broadcast_to(p[a:b], chunk.shape) for p in parts]
        case = assess(chunk, sources, event, names)
        if case:
            if case["probe"] == "flash" and case["track"]:
                hz = case["cue"]["hz"]
                part = parts[names.index(case["track"])]
                comparison = [contrast(z, t, hz) for z in [mix, part]]
                case["context_db"] = {"sum": comparison[0], "source": comparison[1]}
                if any(c is None or c < 3 for c in comparison):
                    case["decision"] = "keep"
                    case["advice"] = (
                        "Keep the note. The peak does not stand out clearly against nearby sounds in both solo and sum, or there is too little context. B tests a short 4 dB dip."
                    )
            cases.append(case)
    return cases


def contrast(x, t, hz):
    """Compare with nearby, similarly loud frames in the same part of the spectrum."""
    lo, hi = max(0, t - 4 * SR), min(len(x), t + 4 * SR)
    start = lo + (t - FRAME // 2 - lo) % HOP
    frames = np.lib.stride_tricks.sliding_window_view(x[start:hi], FRAME, axis=0)[::HOP]
    win = np.hanning(FRAME).astype("f")
    mag = abs(fft.rfft(frames * win, axis=-1)) ** 2
    power = mag.mean(axis=1)
    k = (t - FRAME // 2 - start) // HOP
    total = power[:, 2:433].sum(axis=1)
    others = (
        (abs(np.arange(len(total)) - k) >= 20)
        & (total >= total[k] / 4)
        & (total <= total[k] * 4)
    )
    if others.sum() < 30 or total[k] < 1e-8:
        return None
    j = hz // 25
    peaks = power[:, :-2] + power[:, 1:-1] + power[:, 2:]
    band = peaks[:, round(j * 2 ** (-1 / 6)) - 1 : round(j * 2 ** (1 / 6))]
    reference = np.percentile(
        band[others].max(axis=1) / np.maximum(total[others], 1e-16), 95
    )
    return level((peaks[k, j - 1] / total[k]) / max(reference, 1e-16))


def stamp(seconds):
    return clock(seconds)[:-1]


def label(case):
    kind = case["probe"]
    if kind == "flash":
        return f"{case['cue']['hz']} Hz"
    if kind == "image" and case["band_hz"][1] <= 150:
        return "Bass width"
    return LABELS[kind]


def info(case):
    def val(r):
        return "—" if r is None else f"{r['value']:.2f}"

    v = [f"A {val(case['original'])}", f"Mute {val(case['mutes'][0]['muted'])}"]
    if case["trial"]:
        v.append(f"B {val(case['trial'])}")
    return "  ·  ".join(v) + "  " + case["unit"]


def details(case):
    lines = []
    if case.get("context_db"):
        v = case["context_db"]
        if None in v.values():
            lines.append("Too little comparable material for a phrase check.")
        else:
            lines.append(
                f"Peak vs nearby upper partials at comparable level (95th percentile) · sum {v['sum']:+.1f} dB · solo {v['source']:+.1f} dB."
            )
    if case["mutes"][0]["interaction"] and case["track"]:
        lines.append(
            "The change occurs in combination with the other parts. Muting this wide layer restores relative mono level."
        )
    if "recipe" in case:
        r = case["recipe"]
        band = "–".join(map(str, r["band_hz"])) + " Hz " if r.get("band_hz") else ""
        lines.append(
            f"Trial {stamp(r['start_s'])}–{stamp(r['end_s'])} · {r['method']} {band}{r['db']} dB."
        )
    return " ".join(lines)


def notes(cases):
    lines = [
        "# FTMI Soundcheck · Try one change",
        "",
        "Aligned files at unity gain, on the source clock. No session routing, mix bus or mastering. A is the sum. Mute removes one file. B, where available, changes just that file before summing. The numbers use the original gains. Preview loudness compensation is separate.",
        "",
        "Use the private trials.html loops for the shortlist. Audition means the measurement warrants a listening test. Keep means there is no clear case for changing the music. No result here determines authorship.",
        "",
    ]
    if not any("preview_start_s" in c for c in cases):
        lines[4] = "No localized comparison qualified for an audio preview."
    if not cases:
        lines.append(
            "No cues met the gates. Listen to the exposed phrases before drawing a conclusion."
        )
    for case in sorted(cases, key=lambda c: (c["decision"] == "keep", c["at"])):
        top = case["mutes"][0]
        name = case["track"] or top["file"]
        safe = re.sub(r"([\\`*_{}<>\[\]|])", r"\\\1", " ".join(name.splitlines()))
        where = (
            (" · " + safe)
            if case["track"]
            else (" · unresolved, comparison mute only · " + safe)
        )
        lines.extend(
            [
                f"## {stamp(case['at'])} · {label(case)} · {case['decision'].title()}{where}",
                "",
                info(case),
                "",
            ]
        )
        if details(case):
            lines.extend([details(case), ""])
        lines.extend([case["advice"], ""])
    lines.append(
        "A bright partial uses level in three fixed 25 Hz bins. A gap uses depth between two shoulders. Stereo movement uses the absolute change in L/R correlation. Grid uses average local prominence at 30 frequencies in 10 s. See contribution.json for all mutes, competing parts and settings."
    )
    return "\n".join(lines) + "\n"


def shortlist(cases, focus):
    # Prioritize useful comparisons. Always include a negative control when available.
    chosen = []

    def add(c):
        if c and c not in chosen:
            chosen.append(c)

    for t in focus:
        close = [c for c in cases if abs(c["at"] - t) <= 0.5 and c["track"]]
        if close:
            add(min(close, key=lambda c: abs(c["at"] - t)))
        else:
            raise ValueError(
                f"No localized cue within 0.5 s of {t} s. Omit --focus for automatic selection."
            )
    linked = [c for c in cases if c["track"]]
    peaks = sorted(
        [c for c in linked if c["probe"] == "flash" and c["decision"] == "audition"],
        key=lambda c: min(c["context_db"].values()),
        reverse=True,
    )
    for c in peaks[:2]:
        add(c)
    for kind in ("image", "gap", "grid", "flash"):
        options = [
            c
            for c in linked
            if c["probe"] == kind and (kind != "flash" or c["decision"] == "keep")
        ]
        if options:
            add(
                max(
                    options,
                    key=lambda c: (
                        c["decision"] == "audition",
                        bool(c["trial"]),
                        c["original"]["value"],
                    ),
                )
            )
    return sorted(chosen, key=lambda c: c["decision"] == "keep")


def loudness(samples):
    args = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-nostats",
        "-f",
        "f32le",
        "-ar",
        str(SR),
        "-ac",
        "2",
        "-i",
        "-",
        "-af",
        "ebur128=framelog=verbose",
        "-f",
        "null",
        "-",
    ]
    log = subprocess.run(
        args, input=samples.astype("<f4").tobytes(), stderr=subprocess.PIPE, check=True
    ).stderr
    match = re.findall(rb"I:\s+(-?[0-9.]+) LUFS", log)
    if not match:
        raise ValueError("FFmpeg did not return integrated loudness.")
    return float(match[-1])


def loop(parts, names, case, encode):
    kind = case["probe"]
    total = min(map(len, parts))
    t = round(case["at"] * SR)
    duration = 10 if kind == "grid" else 4
    start = (
        t if kind == "grid" else max(0, min(total - duration * SR, t - round(1.6 * SR)))
    )
    end = start + duration * SR
    a = np.zeros((duration * SR, 2), "f")
    for p in parts:
        a += p[start:end]
    track = np.broadcast_to(parts[names.index(case["track"])][start:end], a.shape)
    versions = [a, a - track, track]
    if case["trial"]:
        edited = track.copy()
        span = (
            slice(None)
            if kind == "grid"
            else slice(t - start - SR // 2, t - start + SR // 2)
        )
        edited[span], _ = edit(track[span], case)
        versions.extend([a + (edited - track), edited])
    fade = np.sin(np.linspace(0, np.pi / 2, 360))[:, None] ** 2
    versions = [v.copy() for v in versions]
    for v in versions:
        v[:360] *= fade
        v[-360:] *= fade[::-1]
    if case["trial"]:
        before, after = loudness(versions[0]), loudness(versions[3])
        trim = round(before - after, 2)
        if min(before, after) <= -69 or abs(trim) > 4:
            raise ValueError("Cannot safely match audition loudness.")
        versions[3] *= 10 ** (trim / 20)
        case["playback_trim_db"] = trim
    gain = 0.8 / max(0.1, max(float(np.max(abs(v))) for v in versions))
    payload = [{"audio": encode(v * gain)} for v in versions]
    if case["trial"]:
        levels = [loudness(versions[i] * gain) for i in [0, 3]]
        if abs(levels[0] - levels[1]) > 0.2 + 1e-6 or min(levels) <= -69:
            raise ValueError(
                "A/B loudness mismatch over 0.2 LU or below measurement gate."
            )
        case["preview_lufs"] = levels
    case["preview_start_s"] = round(start / SR, 4)
    return {
        "start": case["preview_start_s"],
        "duration": duration,
        "at": case["at"],
        "label": label(case),
        "track": case["track"],
        "decision": case["decision"],
        "note": case["advice"],
        "reading": info(case),
        "details": details(case),
        "trim": case.get("playback_trim_db"),
        "channels": payload,
    }
