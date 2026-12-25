"""Descriptive narrow-line measurements for authorized recordings. No classifier."""

import argparse
import csv
import json
import tempfile
from pathlib import Path

import numpy as np
from audit import read_source
from scipy import fft, ndimage, signal

SR = 24_000
LOW = 1000
HIGH = 7900


def spectra(x):
    """Average stereo magnitudes in disjoint 10 s blocks. Never pad a short track."""
    count = len(x) // (10 * SR)
    if not count:
        return np.empty((0, HIGH - LOW)), np.empty(0)
    segments = x[: count * 10 * SR].reshape(count, 10, SR, -1)
    win = np.hanning(SR).astype("f")
    magnitude = []
    power = []
    for segment in segments:
        y = fft.rfft(segment * win[:, None], axis=1)
        magnitude.append(np.mean(abs(y), axis=(0, 2)))
        power.append(np.mean(segment**2, dtype=float))
    amp = np.array(magnitude, dtype=float)
    power = np.array(power)
    return residual(amp, power)


def residual(amp, power):
    usable = power > max(1e-10, np.percentile(power, 90) * 1e-4)
    # Symmetric local baseline. Exclude distant notes and reject lines at a cutoff.
    db = 20 * np.log10(np.maximum(amp, 1e-14))
    left = ndimage.uniform_filter1d(db, 20, axis=1, origin=9)
    right = ndimage.uniform_filter1d(db, 20, axis=1, origin=-10)
    around = np.maximum(left[:, LOW - 4 : HIGH - 4], right[:, LOW + 4 : HIGH + 4])
    score = db[:, LOW:HIGH] - around
    score[db[:, LOW:HIGH] < np.max(db[:, 30:HIGH], axis=1)[:, None] - 82] = 0
    return score[usable], np.flatnonzero(usable) * 10


def grid(score, times):
    """Exploratory 200 Hz grid. Chosen after inspection, not a learned signature."""
    bins = np.arange(2000, 7801, 200) - LOW
    v = np.median(score, axis=0)
    # Use every integer displacement from -100 to +99 Hz as an internal control.
    offsets = np.arange(-100, 100)
    shifted = v[bins[None, :] + offsets[:, None]].mean(axis=1)
    values = score[:, bins].mean(axis=1)
    return {
        "step_hz": 200,
        "first_hz": 2000,
        "last_hz": 7800,
        "prominence_db": round(float(shifted[100]), 3),
        "shift_rank": 1 + int(np.sum(shifted > shifted[100])),
        "best_other_db": round(float(np.max(shifted[offsets != 0])), 3),
        "above_1db": int(np.sum(values > 1)),
        "blocks": [
            {"at": int(t), "db": round(float(d), 3)} for t, d in zip(times, values)
        ],
    }


def describe(row):
    if "grid" not in row:
        return "Fewer than three usable blocks"
    g = row["grid"]
    return f"{g['prominence_db']:+.2f} dB · rank {g['shift_rank']}/200 · {g['above_1db']}/{row['active_10s_blocks']} blocks above +1 dB"


def notes(data, safe, clock):
    lines = [
        "## Separate measurement · recurring spectral lines",
        "",
        "An exploratory grid selected on a small music collection. The rank compares frequency offsets within this recording. It is not a probability. Harmonics, sample processing, codecs and synthesis can also leave stable lines. Do not EQ the grid or infer who wrote the music.",
        "",
    ]
    for key in ("print", "mix"):
        if key in data:
            lines.append(f"- {key.title()} · {describe(data[key])}")
    if "grid" in data["print"]:
        blocks = data["print"]["grid"]["blocks"]
        top = sorted(blocks, key=lambda b: -b["db"])[:3]
        lines += [
            "",
            "Highest blocks in the print · "
            + " · ".join(
                f"{clock(r['at'])}–{clock(r['at'] + 10)} ({r['db']:+.2f} dB)"
                for r in top
            ),
        ]
    if data["files"]:
        lines += [
            "",
            "Each file is on its own clock. A high value in an unused or quiet stem does not measure its contribution to the mix.",
            "",
        ]
        for r in data["files"]:
            lines.append(f"- {safe(r['file'])} · {describe(r)}")
    lines += [
        "",
        "The probe compares 30 frequencies spaced 200 Hz apart from 2 to 7.8 kHz to their local background. Check the same recording and other renditions at matched duration and encoding before interpreting it.",
        "",
    ]
    return lines


def summarize(score, times):
    report = {"active_10s_blocks": len(times), "lines": []}
    if len(times) < 3:
        report["status"] = "insufficient-active-audio"
        return report
    report["grid"] = grid(score, times)
    typical = np.median(score, axis=0)
    indices = signal.find_peaks(typical, height=5, distance=8)[0]
    for i in sorted(indices, key=lambda i: -typical[i]):
        present = score[:, i] >= 5
        if present.mean() < 0.6:
            continue
        report["lines"].append(
            {
                "hz": int(LOW + i),
                "median_db": round(float(typical[i]), 2),
                "blocks": int(present.sum()),
                "block_starts_s": [int(t) for t in times[present]],
            }
        )
        if len(report["lines"]) == 8:
            break
    report["status"] = "measured"
    return report


def analyze(x):
    return summarize(*spectra(x))


def run_manifest(path, dest):
    """Process already rendered, user-supplied audio, retaining provenance independently."""
    if dest.exists():
        raise ValueError("Use a new report directory.")
    fields = [
        "id",
        "work",
        "composition",
        "arrangement",
        "performance",
        "renderer",
        "source",
        "chain",
        "file",
    ]
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != fields:
            raise ValueError("Expected columns " + ", ".join(fields))
        rows = list(reader)
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Provide unique recording IDs.")
    result = []
    with tempfile.TemporaryDirectory() as work:
        for i, row in enumerate(rows):
            if None in row or not all(v and v.strip() for v in row.values()):
                raise ValueError("Fill every column. Use unknown where appropriate.")
            file = (path.parent / row.pop("file")).resolve()
            if not file.is_file() or file.suffix.lower() not in {
                ".wav",
                ".flac",
                ".mp3",
                ".aif",
                ".aiff",
                ".ogg",
                ".m4a",
            }:
                raise ValueError("Missing audio render for " + row["id"])
            info, data, _ = read_source(file, Path(work), str(i), SR)
            result.append(
                dict(
                    **row,
                    rate=info["rate"],
                    seconds=round(len(data) / SR, 3),
                    residue=analyze(data),
                )
            )
            del data
            (Path(work) / str(i)).unlink()
    dest.mkdir(parents=True, exist_ok=False)
    (dest / "observations.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    with (dest / "lines.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["row", "active_blocks", "hz", "median_db", "blocks"])
        for idx, r in enumerate(result, 1):
            evidence = r["residue"]
            for line in evidence["lines"] or [{}]:
                w.writerow(
                    [
                        idx,
                        evidence["active_10s_blocks"],
                        line.get("hz", ""),
                        line.get("median_db", ""),
                        line.get("blocks", ""),
                    ]
                )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    run_manifest(args.manifest, args.out)
