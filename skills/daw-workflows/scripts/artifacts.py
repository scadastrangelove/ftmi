"""Model-free listening cues. A source match is a place to listen, not a routing claim."""

import numpy as np
from scipy import fft, ndimage, signal

SR = 24000
HOP = 240
FRAME = 960
BANDS = ((25, 150), (150, 900), (900, 4250), (4250, 10825))


def features(samples):
    """10 ms steps. Per band, retain stereo level and instantaneous L/R correlation."""
    view = np.lib.stride_tricks.sliding_window_view(samples, FRAME, axis=0)[::HOP]
    win = np.hanning(FRAME).astype("f")
    weight = np.sqrt(2 / (FRAME * float(win @ win)))
    result = []
    for pos in range(0, len(view), 256):
        z = fft.rfft(view[pos : pos + 256] * win, axis=-1) * weight
        parts = []
        for lo, hi in BANDS:
            band = z[:, :, lo // 25 : hi // 25]
            levels = np.sum(abs(band) ** 2, axis=-1)
            db = 10 * np.log10(np.maximum(levels.mean(axis=1), 1e-16))
            if samples.shape[1] == 2:
                cross = (band[:, 0] * np.conj(band[:, 1])).real.sum(axis=-1)
                rho = np.clip(
                    cross / np.sqrt(np.maximum(levels[:, 0] * levels[:, 1], 1e-28)),
                    -1,
                    1,
                )
            else:
                rho = np.full(len(db), np.nan)
            parts.append(np.stack((db, rho), axis=-1))
        result.append(np.stack(parts, axis=1))
    return np.concatenate(result).astype(float)


def readout(f, band, frame, width, issue):
    """Use exactly the same probe on the print, earlier mix and aligned sources."""
    start = frame - width - width // 2
    if start < 0 or start + 3 * width > len(f):
        return None
    clip = f[start : start + 3 * width, band].reshape(3, width, 2)
    power = clip[:, :, 0].mean(axis=1)
    if min(power[0], power[-1]) < -82:
        return None
    if issue == "gap":
        return {"dip_db": round(float(min(power[0], power[2]) - power[1]), 1)}
    r = clip[:, :, 1].mean(axis=1)
    if not np.isfinite(r).all():
        return None
    return {"lr": [round(float(v), 2) for v in (r[0], r[-1])]}


def finding(kind, band, values, print_values):
    if not values:
        return "unresolved"
    if kind == "flash":
        return "also-present"
    if kind == "gap":
        a, b = values["dip_db"], print_values["dip_db"]
        return "also-present" if a >= 10 and a >= 0.55 * b else "weaker-or-different"
    a, b = values["lr"], print_values["lr"]
    delta, ref = a[1] - a[0], b[1] - b[0]
    return (
        "also-present"
        if delta * ref > 0 and abs(delta) >= max(0.4, 0.45 * abs(ref))
        else "weaker-or-different"
    )


def flashes(samples):
    """Short, isolated upper partials. Deliberate bright notes can also trigger this."""
    if len(samples) < SR // 2:
        return []
    frames = np.lib.stride_tricks.sliding_window_view(samples, FRAME, axis=0)[::HOP]
    win = np.hanning(FRAME).astype("f")
    weight = np.sqrt(2 / (FRAME * float(win @ win)))
    hits = []
    # Process with overlap so candidates can straddle analysis batches.
    for i in range(0, len(frames), 320):
        start = max(i - 14, 0)
        z = fft.rfft(frames[start : i + 334] * win, axis=-1) * weight
        p = (abs(z[:, :, 90:450]) ** 2).mean(axis=1).astype(float)

        def db(v):
            return 10 * np.log10(np.maximum(v, 1e-16))

        left = ndimage.uniform_filter1d(p, 10, axis=1, origin=4)
        right = ndimage.uniform_filter1d(p, 10, axis=1, origin=-5)
        center = db(ndimage.uniform_filter1d(p, 3, axis=1)[:, 18:-18])
        nearby = db(np.maximum(left[:, 14:-22], right[:, 22:-14]))
        floor = db(p.sum(axis=1))[:, None]
        strong = (center - nearby > 12) & (center > floor - 20) & (center > -58)
        steady = ndimage.uniform_filter1d(strong.astype(float), 5, axis=0) > 0.79
        flank = ndimage.maximum_filter1d(center, 5, axis=1)
        gap = center[9:-9] - np.maximum(flank[:-18], flank[18:])
        ti, k = np.nonzero(steady[9:-9] & (gap > 12))
        for t, b in zip(ti, k):
            frame = int(t) + 9
            if i <= start + frame < i + 320:
                hits.append(
                    (
                        float(center[frame, b]),
                        int(start + frame + 2),
                        int((b + 108) * 25),
                        float(gap[t, b]),
                    )
                )
    return sorted(hits, reverse=True)


def flash_at(x, index, hz):
    if x is None or index < SR // 4 or index + SR // 4 > len(x):
        return None
    local = flashes(x[index - SR // 4 : index + SR // 4])
    for level, t, freq, change in local:
        if abs(t - 25) <= 4 and abs(freq - hz) <= 50:
            return {"hz": freq, "rise_db": round(change, 1)}
    return None


def candidates(x, earlier=None, lag=0, *, flash_limit=2):
    """Rank distinct short changes within a single print. No reference is required."""
    f = features(x)
    prior = features(earlier) if earlier is not None else None
    levels = f[:, :, 0]
    floor = np.percentile(levels, 90, axis=0)
    active = max(-70, float(max(floor)) - 36)
    picks = []

    def choose(score, kind, band, width, limit, threshold):
        selected = []
        for i in np.argsort(-score, kind="stable"):
            if not np.isfinite(score[i]) or score[i] < threshold:
                break
            j = int(i) + width
            if any(abs(j - k) < 850 for k in selected):
                continue
            value = readout(f, band, j, width, kind)
            if value is None:
                continue
            stamp = (j + 2) * 0.01
            old = (
                readout(prior, band, j - round(lag / HOP), width, kind)
                if prior is not None
                else None
            )
            event = {
                "probe": kind,
                "at": round(stamp, 3),
                "band_hz": list(BANDS[band]),
                "window_ms": width * 10,
                "print": value,
                "mix": old,
                "in_mix": finding(kind, band, old, value),
                "start": round(max(0, stamp - 1.6), 3),
                "end": round(min(len(x) / SR, stamp + 2.4), 3),
                "sources": [],
            }
            picks.append(event)
            selected.append(j)
            if len(selected) == limit:
                break

    if x.shape[1] == 2:
        for band in (0, 2, 3):
            width = 18
            side = ndimage.uniform_filter1d(f[:, band, 1], width)
            left, right = side[: -2 * width], side[2 * width :]
            loud = ndimage.minimum_filter1d(levels[:, band], 3 * width)[width:-width]
            good = (loud > max(floor[band] - 18, active)) & (
                np.minimum(left, right) < 0.12
            )
            score = np.where(good, np.abs(right - left), 0)
            choose(score, "image", band, width, 2, 0.8)
    # A local gap needs energy on both sides, with the adjacent mid band still sounding.
    for width in (5, 10):
        top = ndimage.uniform_filter1d(levels[:, 3], width)
        mid = ndimage.uniform_filter1d(levels[:, 2], width)
        neighbors = np.minimum(top[: -2 * width], top[2 * width :])
        anchor = np.minimum(mid[: -2 * width], mid[2 * width :])
        valid = (neighbors > max(floor[3] - 12, active)) & (
            anchor > max(floor[2] - 16, active)
        )
        valid &= (abs(mid[: -2 * width] - mid[2 * width :]) < 6) & (
            abs(mid[width:-width] - anchor) < 3
        )
        score = np.where(valid, neighbors - top[width:-width], 0)
        choose(score, "gap", 3, width, 1, 15)
    out = []
    for event in sorted(picks, key=lambda e: e["window_ms"], reverse=True):
        if not any(
            other["probe"] == event["probe"]
            and other["band_hz"] == event["band_hz"]
            and abs(other["at"] - event["at"]) < 3
            for other in out
        ):
            out.append(event)
    times = []
    for _, tick, hz, change in flashes(x):
        if any(abs(tick - t) < 850 for t in times):
            continue
        center = tick * HOP
        at = tick / 100
        value = {"hz": hz, "rise_db": round(change, 1)}
        old = flash_at(earlier, center - lag, hz)
        band = list(BANDS[2 if hz < 4250 else 3])
        out.append(
            {
                "probe": "flash",
                "at": at,
                "band_hz": band,
                "window_ms": 50,
                "print": value,
                "mix": old,
                "in_mix": finding("flash", band, old, value),
                "start": round(max(0, at - 1.6), 3),
                "end": round(min(len(x) / SR, at + 2.4), 3),
                "sources": [],
            }
        )
        times.append(tick)
        if len(times) >= flash_limit:
            break
    return sorted(out, key=lambda e: e["at"])


def anchor(part, reference):
    """Check for several independent timing anchors across a long take, within ±4 s."""
    n = min(len(part), len(reference))
    if n < SR * 4:
        return None
    w = min(n // 5, 4 * SR)
    offsets = []
    for i in np.linspace(0, n - w, 13, dtype=int):
        a = part[i : i + w].mean(axis=1)
        if float(a @ a) < 1e-8 * w:
            continue
        start = max(0, i - 4 * SR)
        b = reference[start : i + w + 4 * SR].mean(axis=1)
        if len(b) <= w:
            continue
        size = fft.next_fast_len(len(b) + w)
        cs = fft.rfft(b, size) * np.conj(fft.rfft(a, size))
        corr = fft.irfft(cs / (abs(cs) + np.max(abs(cs)) * 0.0001 + 1e-12), size)[
            : len(b) - w + 1
        ]
        pos = int(np.argmax(abs(corr)))
        if abs(corr[pos]) >= max(1e-8, 9 * np.std(corr)):
            offsets.append((int(i), int(pos + start - i)))
    if len(offsets) < 3:
        return None
    clusters = [
        [pair for pair in offsets if abs(pair[1] - d) <= 12] for _, d in offsets
    ]
    group = max(clusters, key=len)
    if len(group) < max(3, len(offsets) * 0.6) or group[-1][0] - group[0][0] < 2 * w:
        return None
    return round(np.median([d for _, d in group])), len(group)


def filtered(x, band):
    sos = signal.butter(4, band, btype="bandpass", fs=SR, output="sos")
    return signal.sosfiltfilt(sos, x, axis=0)


def similarity(a, b):
    # Compare stereo waveforms jointly. Allow a small local delay for filtering.
    if a.shape[1] != b.shape[1]:
        a, b = (z.mean(axis=1, keepdims=True) for z in (a, b))
    a = a[12:-12]
    if min(np.mean(a * a), np.mean(b * b)) < 1e-10:
        return 0.0
    z = sum(
        signal.correlate(b[:, i], a[:, i], mode="valid", method="fft")
        for i in range(a.shape[1])
    )
    p = np.r_[0, np.cumsum(np.sum(b * b, axis=1))]
    total = np.sum(a * a) * (p[len(a) :] - p[: -len(a)])
    scores = z / np.sqrt(np.maximum(total, 1e-18))
    return round(float(np.clip(scores[np.argmax(abs(scores))], -1, 1)), 3)


def trace_source(events, part, filename, reference):
    if not events:
        return False
    timing = anchor(part, reference)
    if not timing:
        return False
    lag, n = timing
    for event in events:
        center = round(event["at"] * SR)
        radius = round(0.7 * SR)
        j, k = center - radius, center + radius
        if min(j, j - lag) < 0 or k > len(reference) or k - lag > len(part):
            continue
        band = event["band_hz"]
        raw = part[j - lag : k - lag]
        a, b = (filtered(t, band) for t in (reference[j:k], raw))
        score = similarity(a[SR // 5 : -SR // 5], b[SR // 5 : -SR // 5])
        if abs(score) < 0.22:
            continue
        values = (
            flash_at(raw, radius, event["print"]["hz"])
            if event["probe"] == "flash"
            else readout(
                features(raw),
                BANDS.index(tuple(band)),
                radius // HOP - 2,
                event["window_ms"] // 10,
                event["probe"],
            )
        )
        event["sources"].append(
            {
                "file": filename,
                "source_s": round((center - lag) / SR, 4),
                "anchors": n,
                "band_r": score,
                "probe": values,
                "relation": finding(event["probe"], band, values, event["print"]),
            }
        )
    return True


def advice(event):
    linked = any(s["relation"] == "also-present" for s in event["sources"])
    if event["in_mix"] == "weaker-or-different":
        where = "Compare a bypass of the last width or dynamics stage before editing a part."
    elif linked:
        where = "Solo the matching passage, then mute just that layer in the mix. Confirm the change follows it."
    else:
        where = "The source is unresolved. Check the bus and any alternate prints before naming a track."
    if event["probe"] == "flash":
        task = "Listen for a short metallic chirp above the line. Check whether it follows a played note. If it distracts, compare a narrow, time-limited reduction on one take. Leave the pitched attack intact."
    elif event["probe"] == "gap":
        task = "Listen for a chopped tail against the steady mids. If a gap sounds accidental, compare the same decay from another split with a short crossfade. Keep intentional hat gaps and gates."
    elif event["band_hz"][1] <= 150:
        task = "Check whether the low end moves sideways when a note releases. Compare the bass alone with the synth return. Narrow only the offending low side signal if the center loses weight."
    elif event["band_hz"][0] >= 4250:
        task = "Check for a swishing tail on hats or a bright lead. Compare one upper layer at a time. Try one clean decay from the same performance if the texture tears."
    else:
        task = "Check whether the lead or voice turns hollow within a note. Compare a single take and a drier return. Keep deliberate stereo motion when the note still reads."
    return where + " " + task


def describe(probe):
    if not probe:
        return "unresolved"
    if "rise_db" in probe:
        return f"{probe['hz']} Hz · +{probe['rise_db']} dB vs nearby moments"
    if "dip_db" in probe:
        return f"dip {probe['dip_db']} dB"
    left, right = probe["lr"]
    return f"L/R {left:+.2f} → {right:+.2f}"


def notes(report, safe, clock):
    rows = [
        "## First listen · texture and space",
        "",
        "These are listening prompts. A production technique, a performance or a separation can give the same reading. Check the full mix first. Source matches do not establish which takes are enabled.",
        "",
    ]
    if not report["artifacts"]:
        rows += [
            "No changes met these gates. Listen to quiet tails and the exposed transitions anyway.",
            "",
        ]
    for event in report["artifacts"]:
        lo, hi = event["band_hz"]
        name = (
            "Short gap in the highs" if event["probe"] == "gap" else "Stereo movement"
        )
        if event["probe"] == "flash":
            name = "Short bright partial"
        rows += [
            f"### {clock(event['at'])} · {name} · {lo}–{hi} Hz",
            "",
            f"Loop {clock(event['start'])}–{clock(event['end'])} · print {describe(event['print'])} · earlier mix {describe(event['mix'])}",
            "",
        ]
        for s in event["sources"]:
            rows.append(
                f"- {safe(s['file'])} at {clock(s['source_s'])} · band r {s['band_r']:+.3f} · {describe(s['probe'])} · {s['relation'].replace('-', ' ')}"
            )
        rows += ["", event["audition"], ""]
    return rows
