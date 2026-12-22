"""Read a visible English Logic Event List and compare a note multiset with an SMF."""

from collections import Counter
import re
from typing import Annotated, Literal

from pydantic import Field, StrictBool

from musical.score import Score
from musical.tools import ACTION, Result, Signature, Strip, Text, Track
from .mix import digest
from .sampler import file_digest

PPQ = 960
FIELDS = ("start", "length", "pitch", "velocity", "channel")
Meter = Annotated[str, Field(pattern=r"^([1-9]|[12][0-9]|3[0-2])/(1|2|4|8|16|32)$")]
Division = Literal[4, 8, 16, 32, 64]
PageSize = Annotated[int, Field(strict=True, ge=1, le=100)]
PageOffset = Annotated[int, Field(strict=True, ge=0, le=4095)]


def ticks(text, meter, division, position):
    """Logic displays four one-based position segments and zero-based lengths."""
    numerator, denominator = map(int, meter.split("/"))
    beat = 4 * PPQ // denominator
    unit = 4 * PPQ // division
    if beat < unit or beat % unit:
        raise ValueError("Choose a division compatible with the beat.")
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]+(?:\s+[0-9]+){3}", text.strip()):
        raise ValueError("Expected bars, beats, divisions and ticks. Disable time display.")
    bar, b, d, tick = (int(s) - int(position) for s in text.split())
    if not (bar >= 0 and 0 <= b < numerator and 0 <= d < beat // unit and 0 <= tick < unit):
        raise ValueError("Event position disagrees with the specified meter or division.")
    return (bar * numerator + b) * beat + d * unit + tick


def region_start(text, meter, division):
    m = re.fullmatch(r"(\d+) bars? (\d+) beats? (\d+) divisions? (\d+) ticks?", text or "")
    if not m:
        raise ValueError("Cannot establish a musical start for the selected region.")
    return ticks(" ".join(m.groups()), meter, division, True)


def notes(rows, region, meter, division):
    origin = region_start(region.get("start"), meter, division)
    observed = Counter()
    for row in rows:
        if row.get("status") != "Note":
            continue
        start = ticks(row["position"], meter, division, True) - origin
        length = ticks(row["info"], meter, division, False)
        values = (row.get("number"), row.get("value"), row.get("channel"))
        if length <= 0 or not all(
            type(v) is int and lo <= v <= hi for v, lo, hi in zip(values, (0, 1, 1), (127, 127, 16))
        ):
            raise ValueError("Missing or invalid note evidence.")
        observed[(start, length, *values)] += 1
    return observed


def expected_notes(score):
    if score.track is None:
        raise ValueError("Choose the zero-based file track containing the intended performance.")
    expected = Counter()
    for n in score.notes:
        a, rem_a = divmod(n.start * PPQ, score.ppq)
        b, rem_b = divmod((n.start + n.length) * PPQ, score.ppq)
        if rem_a or rem_b:
            raise ValueError("Source contains sub-tick timing at 960 PPQ. Exact comparison unavailable.")
        expected[(a, b - a, n.pitch, n.velocity, n.channel)] += 1
    if not expected or expected.total() > 4096:
        raise ValueError("Choose a track with 1–4096 notes.")
    return expected


def expected_controls(score):
    expected = Counter()
    for tick, msg in score.events:
        if msg.type not in ("control_change", "program_change"):
            continue
        start, remainder = divmod(tick * PPQ, score.ppq)
        if remainder:
            raise ValueError("A controller or program change falls between Logic ticks.")
        if msg.type == "control_change":
            expected[(start, "Control", msg.channel + 1, msg.control, msg.value)] += 1
        else:
            expected[(start, "Program", msg.channel + 1, None, msg.program)] += 1
    return expected


def controls(rows, region, meter, division):
    origin = region_start(region.get("start"), meter, division)
    observed = Counter()
    for row in rows:
        kind = row["status"]
        if kind not in ("Control", "Program"):
            continue
        start = ticks(row["position"], meter, division, True) - origin
        channel, number, value = row.get("channel"), row.get("number"), row.get("value")
        if (
            type(channel) is not int
            or not 1 <= channel <= 16
            or type(value) is not int
            or not 0 <= value <= 127
        ):
            raise ValueError("Missing or invalid MIDI control data.")
        if kind == "Control" and (type(number) is not int or not 0 <= number <= 127):
            raise ValueError("Invalid CC number.")
        observed[(start, kind, channel, number if kind == "Control" else None, value)] += 1
    return observed


def compare(evidence, expected, meter, division, control_events=None):
    result = {k: v for k, v in evidence.items() if k != "events"}
    rows = evidence.get("events", [])
    result.update(
        verified=False,
        expected_notes=expected.total(),
        ppq=PPQ,
        meter=meter,
        division=division,
        scope="Note pitch, velocity, channel, start and length relative to region start. Fixed meter. "
        + (
            "Also CC and program change timing, number, channel and value."
            if control_events is not None
            else "Notes only."
        ),
        status_counts=dict(Counter(r.get("status", "") for r in rows)),
    )
    if not all(evidence.get(k) is True for k in ("applied", "complete", "stable", "view_restored")):
        return result
    if (
        evidence.get("filters", {}).get("Notes") is not True
        or len(rows) != evidence.get("total")
        or [r.get("index") for r in rows] != list(range(len(rows)))
    ):
        return dict(result, result="incomplete_evidence")
    if control_events is not None and not all(
        evidence["filters"].get(k) is True for k in ("Controller", "Progr. Change")
    ):
        return dict(result, result="enable_controller_and_program_filters")
    try:
        if control_events is not None:
            observed = controls(rows, evidence["region"], meter, division)
        actual = notes(rows, evidence["region"], meter, division)
    except (ValueError, KeyError) as err:
        return dict(result, result="unsupported_grid_or_row", detail=str(err))

    def diff(counts, fields=FIELDS):
        return dict(
            count=counts.total(),
            examples=[dict(zip(fields, n), copies=counts[n]) for n in sorted(counts)[:10]],
        )

    result.update(
        observed_notes=actual.total(),
        matched=(expected & actual).total(),
        missing=diff(expected - actual),
        unexpected=diff(actual - expected),
        verified=actual == expected,
        result="notes_match" if actual == expected else "notes_differ",
    )
    if control_events is not None:
        fields = ("start", "status", "channel", "number", "value")
        result["controls"] = dict(
            expected=control_events.total(),
            observed=observed.total(),
            matched=(control_events & observed).total(),
            missing=diff(control_events - observed, fields),
            unexpected=diff(observed - control_events, fields),
        )
        result["verified"] = result["verified"] and observed == control_events
        result["result"] = "notes_and_controls_match" if result["verified"] else "events_differ"
    return result


def register(mcp, request, lock):
    def read(strip, region, apply, token, signature):
        if apply and not token:
            raise ValueError("Preview the visible Event List and confirm its token before scrolling.")
        return request(
            "event_list", **strip.model_dump(), region=region, apply=apply, token=token, signature=signature
        )

    @mcp.tool(annotations=ACTION)
    def logic_event_list(
        strip: Strip,
        region: Text,
        offset: PageOffset = 0,
        limit: PageSize = 50,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Read an open List Editors > Event table for exactly one selected MIDI region. Preview returns visible rows. Apply with token scrolls the table twice and restores the viewport. No note selection writes. Row indices and offsets are zero-based. Each full read scans up to 4096 events."""
        with lock:
            result = read(strip, region, apply, token, "list")
        rows = result.pop("events", [])
        result["status_counts"] = dict(Counter(r["status"] for r in rows))
        result["row_count_read"] = len(rows)
        result["events"] = rows[offset : offset + limit] if apply else rows[:limit]
        result["offset"] = offset if apply else (rows[0]["index"] if rows else None)
        result["scope"] = (
            "Displayed event types. Notes must be visible. Check filters for excluded controllers."
        )
        return result

    @mcp.tool(annotations=ACTION)
    def logic_verify_region(
        strip: Strip,
        region: Text,
        path: Text,
        track: Track | None = None,
        meter: Meter = "4/4",
        division: Division = 16,
        include_controls: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Compare a selected MIDI region to one SMF track by exact note timing, pitch, velocity and channel. Optionally compare CC and program changes. Use the actual fixed meter and Logic division denominator. The MIDI origin maps to region start. Open List Editors > Event. Preview, then apply with token for two scroll passes. No project edits."""
        with lock:
            score = Score(path, track)
            expected = expected_notes(score)
            control_events = expected_controls(score) if include_controls else None
            signature = digest(["verify", score.signature, score.track, meter, division, include_controls])
            evidence = read(strip, region, apply, token, signature)
            result = compare(evidence, expected, meter, division, control_events)
            if apply and file_digest(score.source) != score.signature:
                result.update(verified=False, result="source_changed")
            result.update(file_signature=score.signature, source_track=score.track, source_ppq=score.ppq)
            if not apply:
                result["result"] = "preview"
            return result
