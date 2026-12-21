"""Bounded MIDI audition and audio-only capture of Logic on macOS."""

import array
import bisect
import json
import selectors
import subprocess
import sys
import time
import wave
from pathlib import Path

import midi

from .score import Score, absolute, destination

CAPTURE = Path(__file__).resolve().parents[1] / ".build" / "logic-capture"


def seconds_at(score):
    times = [0]
    ticks = [0]
    tempos = [500000]
    for t, m in absolute(score.mid.tracks[0]):
        if m.type == "set_tempo":
            times.append(times[-1] + (t - ticks[-1]) * tempos[-1] / (1e6 * score.ppq))
            ticks.append(t)
            tempos.append(m.tempo)

    def clock(tick):
        i = bisect.bisect_right(ticks, tick) - 1
        return times[i] + (tick - ticks[i]) * tempos[i] / (1e6 * score.ppq)

    return clock


def performance(path, track, start, end, chord, velocity, hold, expression, signature=None):
    if (path is None) == (chord is None):
        raise ValueError("Choose a MIDI file or one chord.")
    if chord is not None:
        if len(set(chord)) != len(chord):
            raise ValueError("Use distinct pitches.")
        return [(0, 144, p, velocity) for p in chord] + [(hold, 128, p, 0) for p in chord], hold, None
    s = Score(path, track)
    if signature and s.signature != signature:
        raise ValueError("MIDI changed. Preview the new take.")
    selected = s.select(start, end)
    if len(selected) > 1600:
        raise ValueError("Limit a take to 1600 notes.")
    stamp = seconds_at(s)
    finish = end or max(n.start + n.length for n in selected)
    duration = stamp(finish) - stamp(start)
    if not 0 < duration <= 90:
        raise ValueError("Choose up to 90 seconds using start and end ticks.")
    events = []
    for n in selected:
        channel = n.channel - 1
        events.append((stamp(n.start) - stamp(start), 144 + channel, n.pitch, n.velocity))
        events.append((stamp(min(n.start + n.length, finish)) - stamp(start), 128 + channel, n.pitch, 0))
    if expression:
        initial = {}
        for tick, m in s.events:
            if tick >= finish:
                break
            if m.type == "pitchwheel" or (m.type == "control_change" and m.control == 11):
                status, a, b = m.bytes()
                if tick < start:
                    initial[status] = (0, status, a, b)
                else:
                    events.append((stamp(tick) - stamp(start), status, a, b))
        events = list(initial.values()) + events
    events.sort(key=lambda item: (item[0], item[1] >> 4 == 9))
    if len(events) > 30000:
        raise ValueError("Too many MIDI events for audition.")
    return events, duration, s.signature


def pcm_peak(chunk, width):
    # The helper writes 24-bit little-endian PCM. Extend to signed 32-bit.
    if width != 3:
        raise ValueError("Expected 24-bit PCM.")
    buf = bytearray(len(chunk) // 3 * 4)
    for i in range(3):
        buf[i + 1 :: 4] = chunk[i::3]
    samples = array.array("i", buf)
    if sys.byteorder != "little":
        samples.byteswap()
    return max(abs(min(samples)), max(samples)) / 2147483648


def listen(pid, seconds, events):
    path = destination() / "logic.wav"
    with subprocess.Popen(
        [str(CAPTURE), str(pid), str(seconds), str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    ) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                if not selector.select(10):
                    raise RuntimeError("Logic audio capture did not start.")
                ready = json.loads(proc.stdout.readline() or "{}")
            if not ready.get("ready"):
                raise RuntimeError(ready.get("error", "Capture failed to initialize."))
            stats = {}
            if events:
                time.sleep(0.5)
                started, late = midi.play(events)
                stats["max_late_ms"] = late
            record = json.loads(proc.communicate(timeout=seconds + 10)[0] or "{}")
            if proc.returncode or not record.get("frames"):
                raise RuntimeError(record.get("error", "No audio."))
            if events:
                gaps = record.get("gaps", [])
                stats["midi_start_offset"] = (
                    started - record["start"] - sum(size for _, size, t in gaps if t <= started)
                )
                stats["gaps_in_phrase"] = [
                    (round(t - started, 4), round(size, 4))
                    for _, size, t in gaps
                    if started < t <= started + events[-1][0] + 0.25
                ]
        finally:
            if proc.poll() is None:
                proc.kill()
    with wave.open(str(path), "rb") as wav:
        width = wav.getsampwidth()
        peak = 0
        while chunk := wav.readframes(65536):
            peak = max(peak, pcm_peak(chunk, width))
        stats.update(
            path=str(path),
            sample_rate=wav.getframerate(),
            channels=wav.getnchannels(),
            seconds=wav.getnframes() / wav.getframerate(),
            peak=peak,
            discontinuities=record["discontinuities"],
        )
    return stats


def target(request, window, number, name, playing=False):
    live = request("session")
    if (
        live.get("window") != window
        or live.get("recording") is not False
        or (not playing and live.get("playing") is not False)
    ):
        raise ValueError("Check window, stop transport and recording.")
    inspector = request("inspector")
    if (
        inspector["window"] != window
        or inspector.get("selected_track_numbers") != [number]
        or (inspector.get("inspector_strips") or [{}])[0].get("name") != name
    ):
        raise ValueError("Expected one selected Inspector strip with this exact number and name.")
    return dict(
        pid=request("status")["pid"],
        window=window,
        number=number,
        name=name,
        project=live.get("project_path"),
        inserts=inspector["inspector_strips"][0].get("inserts", []),
    )


def run(request, window, number, name, apply=False, capture=False, seconds=None, tail=1.6, **settings):
    if seconds is None:
        events, duration, sig = performance(**settings)
    else:
        events, duration, sig = [], seconds, None
    who = target(request, window, number, name, playing=not events)
    report = dict(
        requested=dict(number=number, name=name, events=len(events), duration=duration, capture=capture),
        applied=False,
        backend="coremidi" if events else "logic_output",
        signature=sig,
        verified=False,
        warning="Other listeners may hear the MIDI source. Capture includes all Logic output.",
    )
    if not apply:
        return report
    if sig and not settings.get("signature"):
        raise ValueError("Confirm the MIDI signature from the preview.")
    opened = False
    try:
        if events and not midi.port("status")["open"]:
            midi.port("open")
            opened = True
            time.sleep(0.75)
        if target(request, window, number, name, playing=not events) != who:
            raise RuntimeError("Instrument changed before audition.")
        if capture:
            observed = listen(who["pid"], duration + tail + 0.9 if events else duration, events)
            complete = (
                not observed.get("gaps_in_phrase")
                and observed["seconds"] >= duration + observed.get("midi_start_offset", 0) - 0.05
            )
            if not events and observed["discontinuities"]:
                complete = False
            if observed.get("midi_start_offset", 0) < 0 or observed.get("max_late_ms", 0) > 10:
                complete = False
            report.update(
                observed=observed,
                verified=complete and observed["peak"] > 0.0001,
                readback_backend="logic_audio",
                note="Verification checks non-silent Logic audio, timing coverage and capture gaps. Individual notes are not verified.",
            )
        else:
            _, late = midi.play(events)
            report.update(
                observed=dict(max_late_ms=late), note="Sent to CoreMIDI. No audio readback requested."
            )
        report.update(applied=True)
        try:
            report["same_target"] = target(request, window, number, name, playing=not events) == who
        except (RuntimeError, ValueError):
            report["same_target"] = False
        if not report["same_target"]:
            report["verified"] = False
        return report
    finally:
        if opened:
            midi.port("close")
