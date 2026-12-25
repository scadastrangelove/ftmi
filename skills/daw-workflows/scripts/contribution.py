"""Measure one coherent set of synchronized parts and the effect of muting each in turn."""

import argparse
import base64
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from audit import read_source
from scipy import fft
from spectral import SR, grid, residual

H = SR * 10
FORMATS = {".wav", ".flac", ".aiff", ".aif", ".mp3", ".m4a", ".ogg"}


def db(ratio):
    return round(float(10 * np.log10(max(ratio, 1e-16))), 3)


def evidence(samples, window):
    f = fft.rfft(samples.reshape(10, SR, 2) * window[:, None], axis=1)
    mag = abs(f)
    power = np.mean(samples * samples, dtype=float)
    selected = np.sum(mag[:, 2000:7801:200, :] ** 2, dtype=float)
    total = np.sum(mag**2, dtype=float)
    return mag.mean(axis=(0, 2)), power, selected, total


def summarize(rows, include=None):
    amp, power, bins, total = map(np.asarray, zip(*rows))
    score, times = residual(amp, power)
    blocks = {int(t): float(s[1000::200].mean()) for s, t in zip(score, times)}
    use = (
        np.ones(len(times), dtype=bool) if include is None else np.isin(times, include)
    )
    g = grid(score[use], times[use]) if use.sum() >= 3 else None
    return (
        {
            "grid_db": g["prominence_db"] if g else None,
            "active_blocks": len(times),
            "shift_rank": g["shift_rank"] if g else None,
            "bin_power_pct": round(float(100 * bins.sum() / total.sum()), 6)
            if total.sum() > 0
            else None,
        },
        blocks,
        power,
    )


def scan(parts):
    count = min(len(x) for x in parts) // H
    if count < 3:
        raise ValueError("Provide at least 30 common seconds.")
    # Never align, splice, limit or normalize the individual parts. Mono is dual mono.
    win = np.hanning(SR).astype("f")
    rows = [[] for _ in range(1 + 2 * len(parts))]
    for j in range(count):
        stack = [a[j * H : (j + 1) * H] for a in parts]
        full = np.zeros((H, 2), dtype="f")
        for x in stack:
            full += x
        rows[0].append(evidence(full, win))
        for i, x in enumerate(stack):
            rows[1 + 2 * i].append(evidence(np.broadcast_to(x, full.shape), win))
            rows[2 + 2 * i].append(evidence(full - x, win))
    overall, mix, power = summarize(rows[0])
    records = []
    for i in range(len(parts)):
        solo, part, source = summarize(rows[1 + 2 * i])
        muted, minus, remaining = summarize(rows[2 + 2 * i], list(mix))
        common = sorted(set(mix).intersection(minus))
        full = summarize(rows[0], common)[0]
        delta = (
            round(full["grid_db"] - muted["grid_db"], 3) if len(common) >= 3 else None
        )
        changes = [
            {
                "start_s": t,
                "original_db": round(mix[t], 3),
                "muted_db": round(minus[t], 3),
                "delta_db": round(mix[t] - minus[t], 3),
                "stem_db": round(part[t], 3) if t in part else None,
                "stem_relative_db": db(source[t // 10] / power[t // 10]),
                "level_change_db": db(remaining[t // 10] / power[t // 10]),
            }
            for t in common
        ]
        records.append(
            {
                "solo": solo,
                "muted": muted,
                "common_blocks": len(common),
                "matched_full_db": full["grid_db"],
                "delta_db": delta,
                "stem_relative_db": db(source.sum() / max(power.sum(), 1e-15)),
                "changes": changes,
            }
        )
    return {"seconds": count * 10, "sum": overall, "tracks": records}


def fmt(v):
    return "—" if v is None else f"{v:+.2f}"


def md(r):
    lines = [
        "# What changes when a track is muted?",
        "",
        "Unity-gain stereo sum, dual mono for mono files. Track clocks start at the common file origin. This test assumes one coherent set with aligned starts. It does not read or reproduce DAW faders, buses or effects.",
        "",
        f"Analyzed {r['seconds']} common seconds. Grid prominence in the sum is {fmt(r['sum']['grid_db'])} dB.",
        "",
        "The 30 sampled bins include ordinary music. Grid prominence describes the local spectral background. Neither metric establishes audibility, origin or musical quality. A negative change means the grid became stronger on mute. Each comparison uses blocks active in both versions, so its matched sum can differ from the overall reading.",
        "",
        "| Track | Solo grid dB | Source vs sum RMS dB | Matched sum dB | Grid with track muted dB | Full minus muted dB | Strongest positive difference |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for tr in r["tracks"]:
        name = " ".join(tr["file"].splitlines())
        name = "".join(("\\" + c if c in "\\*`_[]<>|" else c) for c in name)
        peak = max(
            (
                e
                for e in tr["changes"]
                if e["delta_db"] > 0 and e["stem_relative_db"] > -35
            ),
            key=lambda e: e["delta_db"],
            default=None,
        )
        where = "—"
        if peak:
            t = peak["start_s"]
            where = f"{t // 60}:{t % 60:02}–{(t + 10) // 60}:{(t + 10) % 60:02} ({fmt(peak['delta_db'])} dB)"
        lines.append(
            f"| {name} | {fmt(tr['solo']['grid_db'])} | {fmt(tr['stem_relative_db'])} | {fmt(tr['matched_full_db'])} | {fmt(tr['muted']['grid_db'])} | {fmt(tr['delta_db'])} | {where} |"
        )
    lines += [
        "",
        "Compare one part at a time in the actual mix. Confirm the audible problem disappears before treating a channel. Muting a part also removes its notes and masking. Differences are not additive. Read contribution.json for the common-block counts and full time series.",
        "",
    ]
    return "\n".join(lines)


def encode(s):
    pcm = np.rint(s * 32767).astype("<i2").tobytes()
    enc = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "s16le",
            "-ac",
            "2",
            "-ar",
            str(SR),
            "-i",
            "-",
            "-map_metadata",
            "-1",
            "-c:a",
            "flac",
            "-f",
            "flac",
            "-",
        ],
        input=pcm,
    )
    return base64.b64encode(enc).decode("ascii")


def preview(sources, r, times, title, tips=None):
    """Embed a few synchronized, individually controllable loops, with one common trim."""
    payload = {
        "title": title,
        "names": [Path(t["file"]).stem for t in r["tracks"]],
        "clips": [],
    }
    for sec in dict.fromkeys(times):
        if sec < 0 or sec % 10 or sec + 10 > r["seconds"]:
            raise ValueError(
                "Choose a complete 10 s block starting on a multiple of 10 seconds."
            )
        audio = [
            np.broadcast_to(x[sec * SR : (sec + 10) * SR], (H, 2)) for x in sources
        ]
        # Bound the maximum possible sample for any subset of channels and any trim <= 0 dB.
        scale = 0.82 / max(1e-8, max(float(np.max(sum(abs(x) for x in audio))), 0.1))
        fade = np.sin(np.linspace(0, np.pi / 2, 360))[:, None] ** 2
        clip = {
            "start": sec,
            "grid": None,
            "channels": [],
            "note": (tips or {}).get(
                sec,
                "Try one mute at a time. If the texture still bothers you, compare the other stems and the unseparated source.",
            ),
        }
        for x, tr in zip(audio, r["tracks"]):
            s = x * scale
            s[:360] *= fade
            s[-360:] *= fade[::-1]
            entry = next((e for e in tr["changes"] if e["start_s"] == sec), {})
            if entry:
                clip["grid"] = entry["original_db"]
            clip["channels"].append(
                {
                    "audio": encode(s),
                    "solo": entry.get("stem_db"),
                    "drop": entry.get("delta_db"),
                }
            )
        payload["clips"].append(clip)
    return page(payload)


def page(payload):
    template = Path(__file__).with_name("contribution.html").read_text(encoding="utf-8")
    return template.replace(
        "__STEMS__", json.dumps(payload, allow_nan=False).replace("<", "\\u003c")
    )


def run(files, dest, times=(), *, trials=False, focus=()):
    if focus and not trials:
        raise ValueError("--focus requires --trials.")
    if dest.exists():
        raise ValueError("Choose an unused directory.")
    if len(files) < 2:
        raise ValueError("Choose at least two aligned sources.")
    if len({p.stem.casefold() for p in files}) != len(files):
        raise ValueError("Duplicate stems or exports. Choose one render per part.")
    with tempfile.TemporaryDirectory() as work:
        sources = [
            read_source(p.resolve(), Path(work), str(i), SR)[1]
            for i, p in enumerate(files)
        ]
        if (max(map(len, sources)) - min(map(len, sources))) > 0.5 * SR:
            raise ValueError(
                "Duration mismatch over 0.5 s. Verify the common starts and supply aligned parts."
            )
        r = scan(sources)
        for row, p in zip(r["tracks"], files):
            row["file"] = p.name
        html = preview(sources, r, times, files[0].parent.name) if times else None
        trials_html = None
        if trials:
            from trials import analyze, loop, notes, shortlist

            cases = analyze(sources, r)
            picks = shortlist(cases, focus)
            names = [p.name for p in files]
            clips = [loop(sources, names, c, encode) for c in picks]
            r["trials"] = cases
            r["cue_seconds"] = min(map(len, sources)) / SR
            if clips:
                trials_html = page(
                    {
                        "title": files[0].parent.name,
                        "names": [],
                        "trials": True,
                        "clips": clips,
                    }
                )
        del sources
    raw = json.dumps(r, allow_nan=False, ensure_ascii=False, indent=2)
    dest.mkdir(parents=True, exist_ok=False)
    (dest / "contribution.json").write_text(raw + "\n", encoding="utf-8")
    (dest / "contribution.md").write_text(md(r), encoding="utf-8")
    if trials:
        (dest / "trials.md").write_text(notes(cases), encoding="utf-8")
    if trials_html:
        (dest / "trials.html").write_text(trials_html, encoding="utf-8")
    if html:
        (dest / "listen.html").write_text(html, encoding="utf-8")
    return r


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="One complete, aligned set. No duplicates, reference mix or returns.",
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Exact filename to leave out. Repeat as needed.",
    )
    parser.add_argument(
        "--listen",
        type=int,
        nargs="+",
        default=[],
        help="Ten-second loop starts in seconds for a private multitrack HTML",
    )
    parser.add_argument(
        "--trials",
        action="store_true",
        help="Find cues in the sum, check individual mutes and preview local changes.",
    )
    parser.add_argument(
        "--focus",
        type=float,
        nargs="+",
        default=[],
        help="Include localized cues within 0.5 s of these source times, in seconds.",
    )
    args = parser.parse_args()
    try:
        paths = sorted(
            p
            for p in args.input.iterdir()
            if p.is_file()
            and not p.is_symlink()
            and p.suffix.lower() in FORMATS
            and not p.name.startswith(".")
        )
        if set(args.exclude) - {p.name for p in paths}:
            parser.error("Unknown exclusion. Use the full audio filename.")
        run(
            [p for p in paths if p.name not in args.exclude],
            args.out,
            args.listen,
            trials=args.trials,
            focus=args.focus,
        )
        print(args.out / "contribution.md")
        if args.trials:
            print(args.out / "trials.md")
            if (args.out / "trials.html").exists():
                print(args.out / "trials.html")
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        parser.error(str(e))
