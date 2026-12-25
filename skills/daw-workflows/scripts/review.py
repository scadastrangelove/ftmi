"""Model-free listening notes for a print and, optionally, its earlier mix."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from audit import EXT, blocks, clock, db, read_source, runs
from scipy import fft, ndimage, signal

SR = 24000
FLOOR = 1.0e-16


def rms2(x, axis=None):
    return np.mean(np.square(x), axis=axis, dtype=np.float64)


def mono(x):
    return x.mean(axis=1)


def activity(x):
    return float(db(rms2(x)))


def ceiling(x, rate):
    """Look for repeated samples on the same rail before any sample-rate conversion."""
    best = None
    for channel in range(x.shape[1]):
        for side in (-1, 1):
            for lo, hi in runs(x[:, channel] * side >= 1 - 1 / 32768):
                length = int(hi - lo)
                if length >= 4 and (best is None or length > best[0]):
                    best = (length, int(lo), channel)
    if best:
        n, i, ch = best
        return {
            "kind": "ceiling",
            "start": round(i / rate, 6),
            "end": round((i + n) / rate, 6),
            "evidence": {"samples": n, "rate": rate, "channel": ch + 1},
            "audition": "Check this peak in the earlier print and compare a less driven export. "
            "A floating-point overshoot can survive intact. Confirm distortion by ear.",
        }


def normalized_match(query, source):
    """Fixed-length, valid-overlap normalized correlation. Never match quiet tails."""
    n = len(query)
    energy = float(query @ query)
    if n > len(source) or energy < n * 1.0e-9:
        return 0.0, 0
    sums = np.r_[0.0, np.cumsum(source * source, dtype="d")]
    power = sums[n:] - sums[:-n]
    valid = power > max(n * 1.0e-10, power.max() * 1.0e-5)
    score = signal.correlate(source, query, mode="valid", method="fft")
    score /= np.sqrt(np.maximum(power, FLOOR) * energy)
    score[~valid] = 0.0
    i = int(np.argmax(abs(score)))
    return float(np.clip(score[i], -1, 1)), i


def align(a, b):
    """A is the earlier mix. Positive lag means B starts later in sample coordinates."""
    n = min(len(a), len(b))
    if abs(len(a) - len(b)) > 2 * SR:
        return None
    sec = min(8, n // SR // 4)
    if sec < 1:
        return None
    size = SR * sec
    checks = []
    for pos in np.linspace(0, n - size, 9, dtype=int):
        start = max(0, pos - 2 * SR)
        score, i = normalized_match(
            mono(a[pos : pos + size]), mono(b[start : pos + size + 2 * SR])
        )
        if abs(score) >= 0.45:
            checks.append((int(i + start - pos), score))
    if len(checks) < 3:
        return None
    lag = round(np.median([d for d, _ in checks]))
    support = sum(abs(d - lag) <= 0.002 * SR for d, _ in checks)
    if support < max(3, len(checks) * 0.75) or n - abs(lag) < 3 * SR:
        return None
    return lag, support


def fold(x):
    return float(db(max(rms2(mono(x)), FLOOR) / max(rms2(x), FLOOR)))


def mono_check(a, b, emit):
    if b.shape[1] < 2:
        return
    peak = activity(b)
    for band in ["full", "25–120 Hz"]:

        def measure(x, band=band):
            if band != "full":
                sos = signal.butter(4, [25, 120], "bandpass", fs=SR, output="sos")
                x = signal.sosfilt(sos, x, axis=0).astype("f")
            frames = blocks(x, SR // 2)

            def window(y):
                return np.convolve(y, np.ones(6) / 6, mode="valid")

            power = window(rms2(frames, (1, 2)))
            mid = window(rms2(frames.mean(axis=2), 1))
            return db(power), db(np.maximum(mid, FLOOR) / np.maximum(power, FLOOR))

        level, delta = measure(b)
        eligible = (level > max(-65.0, peak - 22)) & (delta < -6.0)
        if not eligible.any():
            continue
        i = int(np.argmin(np.where(eligible, delta, np.inf)))
        was = None if a is None else float(measure(a)[1][i])
        data = {"band": band, "mono_db": round(float(delta[i]), 2)}
        if was is not None:
            data["before_db"] = round(was, 2)
        action = "Compare stereo and mono on the entrance and tail. Try less width on this passage."
        if was is not None and was > delta[i] + 2:
            action = "Bypass the last width change first. Compare the same passage in mono at matched loudness."
        emit("mono", i / 2, i / 2 + 3, data, action)


def harmonic_check(a, b, emit):
    """Find a strong isolated tonal line shared by both prints and a rising third partial."""
    if a is None:
        return
    n = SR // 2
    win = np.hanning(n).astype("f")

    def lines(x):
        z = np.lib.stride_tricks.sliding_window_view(mono(x), n)[:: n // 2]
        return abs(fft.rfft(z * win, axis=1)) ** 2

    p, q = lines(a), lines(b)

    def ratio(z, i, f):
        peak = z[i, f - 1 : f + 2].sum()
        if peak < 0.28 * z[i].sum() or peak < 1.0e-8 * win.sum() ** 2:
            return None
        return float(db(z[i, 3 * f - 4 : 3 * f + 5].sum() / peak))

    hits = []
    for i, f in enumerate(p[:, 60:1251].argmax(axis=1) + 60):
        x, y = ratio(p, i, f), ratio(q, i, f)
        if x is None or y is None or y < -30 or y - x < 10:
            continue
        hits.append((i, int(f * 2), x, y))
    groups = []
    for hit in hits:
        if (
            not groups
            or groups[-1][-1][0] + 1 != hit[0]
            or abs(groups[-1][-1][1] - hit[1]) > 4
        ):
            groups.append([])
        groups[-1].append(hit)
    for group in sorted(groups, key=len, reverse=True):
        if len(group) < 3:
            continue
        mid = np.median(group, axis=0)
        emit(
            "third-partial",
            group[0][0] / 4,
            group[-1][0] / 4 + 0.5,
            {
                "tone_hz": int(mid[1]),
                "before_dbc": round(mid[2], 1),
                "after_dbc": round(mid[3], 1),
            },
            "Compare the ringing note at equal loudness. Bypass saturation and limiting one at a time. "
            "Keep intentional grit. Other layers can also produce this partial.",
        )
        break


def pulse(x):
    frames = blocks(x, SR // 20)
    levels = db(rms2(frames, (1, 2)))
    peaks = np.max(abs(frames), axis=(1, 2))
    crest = float(db(float(peaks.max()) ** 2 / max(rms2(frames), FLOOR)))
    spread = float(np.percentile(levels, 90) - np.percentile(levels, 10))
    return np.array([crest, spread])


def dynamics(a, b, emit):
    if a is None:
        return
    candidates = []
    for i in range(0, len(b) - 12 * SR + 1, SR):
        x, y = a[i : i + 12 * SR], b[i : i + 12 * SR]
        if min(activity(x), activity(y)) < -50:
            continue
        pre, post = pulse(x), pulse(y)
        diff = pre - post
        if diff[0] >= 3 and diff[1] >= 1.5 and pre[1] < 24:
            candidates.append((float(diff.sum()), i, pre, post))
    if candidates:
        _, i, x, y = max(candidates, key=lambda r: r[0])
        emit(
            "contrast",
            i / SR,
            i / SR + 12,
            {
                "crest_db": [round(x[0], 1), round(y[0], 1)],
                "level_spread_db": [round(x[1], 1), round(y[1], 1)],
            },
            "Match playback loudness and compare attacks and gaps. Try less drive into the final dynamics stage "
            "before editing the performance.",
        )


def features(x):
    """100 ms windows at a 50 ms hop, summing channel power to preserve wide signals."""
    n = SR // 10
    win = np.hanning(n).astype("f")
    bands = np.array([30, 110, 220, 500, 1300, 3600, 6500, 11000]) // 10
    windows = np.lib.stride_tricks.sliding_window_view(x, n, axis=0)[:: n // 2]
    result = []
    for start in range(0, len(windows), 256):
        z = fft.rfft(windows[start : start + 256] * win, axis=-1)
        p = (abs(z) ** 2).mean(axis=1) * (2 / (n * (win @ win)))
        result.append(np.add.reduceat(p, bands, axis=1)[:, :-1])
    return np.vstack(result).astype("d")


def form(x, emit):
    p = features(x)
    if p.max() < 1.0e-8:
        return []
    # Constrain the noise floor relative to this print. Section contrast uses both level and colour.
    energy = db(p.sum(axis=1))
    v = np.maximum(db(p), np.percentile(energy, 90) - 48.0)
    width = 80
    cs = np.vstack([np.zeros(v.shape[1]), v.cumsum(axis=0)])
    changes = []
    if len(v) >= 2 * width:
        delta = (cs[2 * width :] - 2 * cs[width:-width] + cs[: -2 * width]) / width
        flux = np.sqrt(np.mean(delta**2, axis=1))
        for i in np.argsort(-flux):
            at = round((int(i) + width) / 20, 2)
            if flux[i] < 4 or len(changes) >= 5:
                break
            if all(abs(at - r["at"]) >= 8 for r in changes):
                changes.append({"at": at, "band_change_db": round(float(flux[i]), 1)})
    # Diagonal paths in a self-similarity matrix of changing band envelopes.
    # Work in batches of lags to avoid retaining a square matrix.
    n = 160
    d = v - ndimage.uniform_filter1d(v, 21, axis=0, mode="nearest")

    def sums(u):
        s = np.r_[0.0, np.cumsum(u)]
        return s[n:] - s[:-n]

    if len(d) < 2 * n:
        return sorted(changes, key=lambda r: r["at"])
    power = sums(np.sum(d * d, axis=1))
    good = (power > n * d.shape[1] * 1.5**2) & (
        sums(energy > max(-65, np.percentile(energy, 90) - 26)) > 0.90 * n
    )
    best = None
    for lag in range(n, len(d) - n + 1):
        dot = sums(np.einsum("ij,ij->i", d[:-lag], d[lag:]))
        norm = np.sqrt(np.maximum(power[:-lag] * power[lag:], FLOOR))
        sim = np.where(good[:-lag] & good[lag:], dot / norm, -1.0)
        k = int(sim.argmax())
        if sim[k] >= 0.78 and (best is None or sim[k] > best[0]):
            best = (float(sim[k]), k, lag)
    if best:
        score, i, lag = best
        start = (i + lag) / 20

        def balances(pos):
            power = p[pos : pos + n].sum(axis=0)
            return db(power / max(FLOOR, power.sum()))

        first, second = balances(i), balances(i + lag)
        change = np.where(np.maximum(first, second) > -25, second - first, 0)
        idx = int(np.argmax(abs(change)))
        edges = [30, 110, 220, 500, 1300, 3600, 6500, 11000]
        data = {
            "first_s": i / 20,
            "envelope_r": round(min(score, 1.0), 3),
            "band_hz": edges[idx : idx + 2],
            "delta_db": round(float(change[idx]), 1),
        }
        advice = (
            "The balance already changes. Listen for a new layer before adding variation."
            if abs(change[idx]) >= 3
            else "If the return needs a lift, try varying the last fill or dropping one layer. Keep a deliberate loop."
        )
        emit(
            "return",
            start,
            start + 8,
            data,
            "Compare both phrases at matched loudness. " + advice,
        )
    return sorted(changes, key=lambda r: r["at"])


def source_check(paths, folder, x, events, probes=None, spectra=None):
    # Search all plausible positions independently. The same source can occur several times.
    xs = signal.resample_poly(mono(x), 1, 6)
    for i, path in enumerate(paths):
        _, data, _ = read_source(path, folder, f"part-{i}", SR)
        if spectra is not None:
            import spectral

            spectra.append({"file": path.name, **spectral.analyze(data)})
        if probes:
            import artifacts

            artifacts.trace_source(probes, data, path.name, x)
        y = signal.resample_poly(mono(data), 1, 6)
        del data
        (folder / f"part-{i}").unlink()
        for e in events:
            duration = min(max(e["end"] - e["start"], 4.0), 12.0, len(xs) / 4000)
            start = min(e["start"], len(xs) / 4000 - duration)
            j = round(start * 4000)
            score, where = normalized_match(xs[j : j + round(duration * 4000)], y)
            if abs(score) < 0.35:
                continue
            hits = e.setdefault("matches", [])
            hits.append(
                {
                    "file": path.name,
                    "r": round(score, 3),
                    "source_s": round(where / 4000, 3),
                    "query_s": round(start, 3),
                    "seconds": round(duration, 3),
                }
            )
            hits.sort(key=lambda hit: -abs(hit["r"]))
            del hits[3:]


def analyze(master, earlier=None, inspect=()):
    events = []
    report = {"cues": events, "warnings": []}
    if len(master) < 3 * SR:
        raise ValueError("Provide at least three seconds of audio.")
    a, b = None, master
    start = 0
    if earlier is not None:
        match = align(earlier, master)
        if match is None:
            report["warnings"].append(
                "Alignment was inconclusive. Only the final print was reviewed."
            )
        else:
            lag, support = match
            start = max(lag, 0)
            count = min(len(master) - start, len(earlier) + min(lag, 0))
            b = master[start : start + count]
            a = earlier[max(-lag, 0) : max(-lag, 0) + count]
            report["alignment"] = {
                "lag_ms": round(lag * 1000 / SR, 3),
                "agreeing_windows": support,
                "compared_s": round(count / SR, 3),
            }

    def emit(kind, t, u, measures, action):
        events.append(
            {
                "kind": kind,
                "start": round(t + start / SR, 3),
                "end": round(u + start / SR, 3),
                "evidence": measures,
                "audition": action,
            }
        )

    mono_check(a, b, emit)
    harmonic_check(a, b, emit)
    dynamics(a, b, emit)
    for t, u in inspect:
        if not (0 <= t < u <= len(master) / SR and u - t >= 0.1):
            raise ValueError(
                "Inspection needs a valid start and end at least 0.1 s apart in the print."
            )
        j, k = round(t * SR) - start, round(u * SR) - start
        parts = [master[round(t * SR) : round(u * SR)]]
        if a is not None and j >= 0 and k <= len(a):
            parts.insert(0, a[j:k])

        def stats(y):
            if activity(y) < -75:
                return {"quiet": True}
            crest, spread = pulse(y)
            return {
                "crest_db": round(crest, 2),
                "level_spread_db": round(spread, 2),
                "mono_db": round(fold(y), 2),
            }

        data = {"print": stats(parts[-1])}
        note = (
            "Requested range. Source similarity alone is no reason to replace a part."
        )
        if len(parts) == 2:
            data["mix"] = stats(parts[0])
            if (
                not any(r.get("quiet") for r in data.values())
                and data["mix"]["crest_db"] - data["print"]["crest_db"] >= 3
            ):
                note = (
                    "Peaks sit closer to the average level here. Compare a less limited print "
                    "at matched playback loudness before changing any parts."
                )
        events.append(
            {
                "kind": "requested",
                "start": t,
                "end": u,
                "evidence": data,
                "audition": note,
            }
        )
    start = 0
    report["changes"] = form(master, emit)
    events.sort(key=lambda e: e["start"])
    return report


def markdown(report):
    def safe(s):
        return "".join(
            ("\\" + c if c in "\\*`_[]<>|" else c) for c in " ".join(s.splitlines())
        )

    lines = [
        "# Listening notes · " + safe(report["print"]),
        "",
        "Times refer to the final print. Measurements suggest listening tests. They cannot establish authorship.",
        "",
    ]
    if "alignment" in report:
        al = report["alignment"]
        lines.extend(
            [
                (
                    f"Earlier print **{safe(report['before'])}** · final print lag {al['lag_ms']} ms · "
                    f"{al['agreeing_windows']}/9 matching windows · {al['compared_s']} s compared."
                ),
                "",
            ]
        )
    for warning in report["warnings"]:
        lines.extend([warning, ""])
    if "artifacts" in report:
        import artifacts
        import spectral

        lines.extend(artifacts.notes(report, safe, clock))
        lines.extend(spectral.notes(report["spectra"], safe, clock))
    if report["changes"]:
        lines.extend(
            [
                "## Contrast landmarks",
                "",
                " · ".join(clock(t["at"]) for t in report["changes"]),
                "",
                "Compare both sides of each change. These are possible transitions, including breaks and fades.",
                "",
            ]
        )
    titles = {
        "ceiling": "Inspect the waveform",
        "mono": "Check in mono",
        "third-partial": "Check the ringing note",
        "contrast": "Compare attack and decay",
        "return": "Compare returning phrases",
        "requested": "Requested excerpt",
    }
    for e in report["cues"]:
        lines += [
            f"## {clock(e['start'])} – {clock(e['end'])} · {titles[e['kind']]}",
            "",
        ]
        m = e["evidence"]
        if e["kind"] == "ceiling":
            text = f"{m['samples']} consecutive samples near or above full scale · channel {m['channel']} · {m['rate']} Hz"
        elif e["kind"] == "mono":
            text = f"{m['band']} · mono level change {m['mono_db']} dB"
            if "before_db" in m:
                text += f" · earlier mix {m['before_db']} dB"
        elif e["kind"] == "third-partial":
            text = f"{m['tone_hz']} Hz · median third partial {m['before_dbc']} → {m['after_dbc']} dB relative to the main tone"
        elif e["kind"] == "return":
            text = f"Earlier phrase at {clock(m['first_s'])} · band envelope correlation {m['envelope_r']}"
            if abs(m["delta_db"]) >= 1:
                text += f" · {m['band_hz'][0]}–{m['band_hz'][1]} Hz share {m['delta_db']:+.1f} dB on the return"
        elif e["kind"] == "contrast":
            text = " · ".join(
                f"{label} {m[field][0]} → {m[field][1]} dB"
                for label, field in [
                    ("Crest factor", "crest_db"),
                    ("Level spread", "level_spread_db"),
                ]
            )
        else:
            text = "\n\n".join(
                f"{label.title()} · "
                + (
                    "quiet"
                    if d.get("quiet")
                    else f"crest {d['crest_db']} dB · level spread {d['level_spread_db']} dB · mono change {d['mono_db']} dB"
                )
                for label, d in reversed(list(m.items()))
            )
        lines.extend([text, "", e["audition"], ""])
        for hit in e.get("matches", []):
            lines.append(
                f"- {safe(hit['file'])} · {clock(hit['source_s'])} in source · r = {hit['r']}"
            )
        lines.append("")
    if not report["cues"] and not report.get("artifacts"):
        lines += [
            "No candidate crossed the current thresholds. This cannot certify the mix.",
            "",
        ]
    if any("matches" in e for e in report["cues"]):
        lines += [
            (
                "Source matches use the earlier mix when aligned. Similar stems and sustained notes can match multiple files. "
                "Check the session before attributing a problem to one channel."
            ),
            "",
        ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("print_file", type=Path)
    parser.add_argument("--before", type=Path, help="Earlier mix of this recording")
    parser.add_argument(
        "--artifacts",
        action="store_true",
        help="Trace short gaps, narrow tones, stereo changes and recurring spectral lines in a print, mix and sources",
    )
    parser.add_argument(
        "--sources", type=Path, help="Folder of possible source renders"
    )
    parser.add_argument(
        "--inspect",
        nargs=2,
        type=float,
        action="append",
        default=[],
        metavar=("START", "END"),
    )
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Fresh directory for review.md and review.json",
    )
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose an unused output directory.")
    for f in (args.print_file, args.before):
        if f and (not f.is_file() or f.suffix.lower() not in EXT | {".ogg", ".m4a"}):
            parser.error("Supply a local WAV, AIFF, FLAC, MP3, Ogg or M4A file.")
    with tempfile.TemporaryDirectory() as work:
        scratch = Path(work)
        _, native, rate = read_source(args.print_file.resolve(), scratch, "final")
        rail = ceiling(native, rate)
        b = signal.resample_poly(native, SR, rate, axis=0) if rate != SR else native
        del native
        a = None
        if args.before:
            _, a, before_rate = read_source(args.before.resolve(), scratch, "earlier")
            if before_rate != SR:
                a = signal.resample_poly(a, SR, before_rate, axis=0)
        report = analyze(b, a, args.inspect)
        if rail:
            report["cues"].append(rail)
            report["cues"].sort(key=lambda e: e["start"])
        report.update(
            print=args.print_file.name, before=args.before.name if args.before else None
        )
        if args.artifacts:
            import artifacts
            import spectral

            report["spectra"] = {"print": spectral.analyze(b), "files": []}
            if "alignment" in report:
                report["spectra"]["mix"] = spectral.analyze(a)
            lag = round(report.get("alignment", {}).get("lag_ms", 0) * SR / 1000)
            report["artifacts"] = artifacts.candidates(
                b, a if "alignment" in report else None, lag
            )
        query = None
        if args.sources:
            exclude = {x.resolve() for x in (args.print_file, args.before) if x}
            paths = sorted(
                p.resolve()
                for p in args.sources.iterdir()
                if p.is_file()
                and not p.is_symlink()
                and p.suffix.lower() in EXT
                and p.resolve() not in exclude
            )
            report["source_count"] = len(paths)
            if not paths:
                report["warnings"].append("No candidate sources found.")
            elif report["cues"] or args.artifacts:
                query = b
                if "alignment" in report:
                    lag = round(report["alignment"]["lag_ms"] * SR / 1000)
                    query = np.pad(a[max(0, -lag) :], ((max(0, lag), 0), (0, 0)))[
                        : len(b)
                    ]
                source_check(
                    paths,
                    scratch,
                    query,
                    report["cues"],
                    report.get("artifacts"),
                    report.get("spectra", {}).get("files"),
                )
        for item in report.get("artifacts", []):
            item["sources"].sort(key=lambda s: -abs(s["band_r"]))
            item["audition"] = artifacts.advice(item)
        md = markdown(report)
        data = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
        del a, b, query
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "review.md").write_text(md, encoding="utf-8")
    (args.out / "review.json").write_text(data + "\n", encoding="utf-8")
    print(args.out / "review.md")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error))
