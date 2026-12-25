"""Experimental, read-only decoding of saved Logic 10.6.2 arrangements.

Walk the block directory by length. Only follow references from the main
sequence. Pool entries, automation and deleted takes can look like music.
"""
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import PurePosixPath
from struct import Struct, unpack_from
from uuid import UUID

MAX_BYTES = 64 * 1024 * 1024
PPQ = 960
# In this layout tempo and note events have ten leading 4/4 bars.
CLOCK = 38400
ROOT = 4
HEADER = Struct("<4sHIIII6xQ")  # tag, revision, group, id, child, index, length
END = bytes.fromhex("f1000000 ffffff3f 00000000 00000000")
# Observed between audio placements in 10.6.2. No track, file or take references.
# Match the complete unused row. Other DF records may have different meanings.
UNPLACED_ROW = bytes.fromhex("df940400000003aa00000000003c0000") + bytes.fromhex(
    "00000000000000880000000000000000"
) * 4
TYPES = {(b"gRuA", 11): 1, (b"lFuA", 11): 1, (b"ivnE", 20): 5,
         (b"karT", 23): 4, (b"qeSM", 23): 2, (b"qSvE", 23): 1, (b"qSvE", 3): 1}


def check(condition, message):
    if not condition:
        raise ValueError(f"Unsupported or incomplete ProjectData ({message}). Use the metadata view.")


def number(data, offset, fmt="I"):
    return unpack_from("<" + fmt, data, offset)[0]


def clock(data, offset):
    """Signed whole ticks preceded by a 16-bit binary fraction."""
    whole = number(data, offset, "i")
    fraction = number(data, offset - 2, "H")
    return whole + fraction / 65536 if fraction else whole


def label(data, start):
    check(len(data) >= start + 2, "short name")
    size = number(data, start, "H")
    check(size <= 4096 and len(data) >= start + 2 + size, "invalid name length")
    return bytes(data[start + 2:start + 2 + size]).decode("utf-8", "replace")[:256]


def index_blocks(blob):
    check(60 <= len(blob) <= MAX_BYTES and blob[:8] == bytes.fromhex("2347c0ab d0070300")
          and blob[24:28] == b"gnoS" and number(blob, 16, "Q") == len(blob) - 24, "file header")
    data = memoryview(blob)
    tables = defaultdict(dict)
    pos = 24
    count = 0
    while pos < len(data):
        count += 1
        check(count <= 150_000 and pos + HEADER.size <= len(data), "block directory")
        tag, revision, group, key, child, index, size = HEADER.unpack_from(data, pos)
        pos += HEADER.size
        check(size <= len(data) - pos, "block size")
        body = data[pos:pos + size]
        pos += size
        if tag == b"gnoS":
            check(count == 1 and len(body) >= 436, "song header")
            tables["song"] = body
        expected = TYPES.get((tag, group))
        if expected is None or not size:
            continue
        check(revision == expected, "block revision")
        if tag == b"karT":
            if key != ROOT:
                continue
            key = index + 1
        elif tag == b"gRuA":
            key = (key, child)
        elif tag == b"qSvE" and group == 3:
            tag = b"tempo"
        check(key not in tables[tag], "duplicate block reference")
        tables[tag][key] = body
    return tables


def events(data, stride):
    check(len(data) >= 16 and data[-16:] == END and (len(data) - 16) % stride == 0,
          "event table or terminator")
    return range(0, len(data) - 16, stride)


class Tempo:
    """Integrate discrete tempo events and cross-check internal half-millisecond timestamps."""
    def __init__(self, data):
        self.ticks, self.bpms, self.times = [], [], []
        for pos in events(data, 32):
            tick = clock(data, pos + 4) - CLOCK
            bpm = number(data, pos + 16) / 10000
            stamp = number(data, pos + 24, "q") / 2000
            check(data[pos] == 0x60 and 1 <= bpm <= 999 and len(self.ticks) < 50000, "tempo event")
            elapsed = 0.0
            if self.ticks:
                check(tick > self.ticks[-1], "unordered tempo events")
                elapsed = self.at(tick)
                check(abs(stamp - last_stamp - (elapsed - self.times[-1])) < 0.002, "tempo curve")
            self.ticks.append(tick)
            self.bpms.append(bpm)
            self.times.append(elapsed)
            last_stamp = stamp
        check(self.ticks and self.ticks[0] <= 0, "missing initial tempo")
        origin = self.at(0)
        self.times = [value - origin for value in self.times]

    def at(self, tick):
        i = bisect_right(self.ticks, tick) - 1
        check(i >= 0, "event before tempo map")
        return self.times[i] + (tick - self.ticks[i]) * 60 / (self.bpms[i] * PPQ)


def audio_region(tables, file_id, take_id):
    clip = tables[b"gRuA"].get((file_id, take_id), b"")
    source = tables[b"lFuA"].get(file_id, b"")
    check(len(clip) >= 76 and len(source) >= 10, "missing audio region or file")
    end = 10 + 2 * number(source, 8, "H")
    check(end <= 8202 and len(source) >= end + 480 and source[end:end + 4] == b"LFUA", "audio header")
    basename = PurePosixPath(bytes(source[10:end]).decode("utf-16le", "replace")).name[:256]
    frames, rate = unpack_from("<QI", source, end + 468)
    start, length = number(clip, 6, "q"), number(clip, 22, "q")
    check(0 <= start < start + length <= frames and 8000 <= rate <= 768000, "audio frame range")
    return dict(name=label(clip, 74), file=basename, file_id=file_id, take_id=take_id,
                source_frame=start, source_frames=length, source_rate_hz=rate)


def notes(data):
    events(data, 16)
    pos = 0
    while pos < len(data) - 16:
        status = data[pos]
        kind = status & 0xf0
        if kind == 0x90:
            check(pos + 32 <= len(data) - 16 and data[pos + 23] == 0x89, "note continuation")
            tick = clock(data, pos + 4) - CLOCK
            velocity, pitch = data[pos + 11], data[pos + 12]
            duration = clock(data, pos + 28)
            check(0 < velocity <= 127 and pitch <= 127 and duration > 0, "MIDI note")
            yield tick, duration, pitch, velocity, (status & 15) + 1
            pos += 32
        else:
            check(kind in (0xb0, 0xc0), "unrecognized MIDI event")
            pos += 16


def read(blob, track_count, view, lane=None, offset=0, limit=50):
    """Return bounded pages of placed regions or their original note events."""
    if view not in ("tracks", "regions", "notes", "tempo") or not (0 <= offset and 1 <= limit <= 200):
        raise ValueError("Choose tracks, regions, notes or tempo and a page size from 1 to 200.")
    check(type(track_count) is int and 0 <= track_count <= 8192, "saved track count")
    if lane is not None and (view == "tempo" or not 1 <= lane <= track_count):
        raise ValueError("Choose a saved lane from the tracks view. Tempo is project-wide.")
    tab = index_blocks(blob)
    root = tab[b"qeSM"].get(ROOT, b"")
    check(292 <= len(root) <= 8192, "main sequence")
    start = clock(root, -50)
    base = number(tab["song"], 432, "i")
    tempo = Tempo(tab[b"tempo"].get(0, b""))
    tracks, ancestors = {}, []
    for slot in range(1, track_count + 1):
        track = tab[b"karT"].get(slot, b"")
        check(len(track) == 56, "track entry")
        channel = number(track, 8)
        env = tab[b"ivnE"].get(channel, b"")
        depth = number(track, 14, "H")
        check(depth <= len(ancestors), "track nesting")
        del ancestors[depth:]
        tracks[slot] = dict(lane=slot, channel_id=channel, channel_name=label(env, 158),
                            parent_lane=ancestors[-1] if ancestors else None,
                            audio_regions=0, midi_regions=0, notes=0)
        ancestors.append(slot)
        uuid = UUID(bytes=bytes(track[24:40]))
        if uuid.int:
            tracks[slot]["track_uuid"] = str(uuid).upper()

    page, total = [], 0
    def add(item):
        nonlocal total
        if offset <= total < offset + limit:
            page.append(item)
        total += 1

    arrangement = tab[b"qSvE"].get(ROOT, b"")
    offsets = events(arrangement, 80)
    check(len(offsets) <= 50000, "too many regions")
    shared = defaultdict(set)
    counts = Counter()
    for pos in offsets:
        if arrangement[pos:pos + 80] == UNPLACED_ROW:
            continue
        kind = arrangement[pos]
        slot = number(arrangement, pos + 20, "H")
        check(kind in (0x20, 0x24) and arrangement[pos + 23] == 0x89, "region type")
        check(slot in tracks and number(arrangement, pos + 16) == tracks[slot]["channel_id"],
              "region and channel disagree")
        tick = start + clock(arrangement, pos + 4) - base
        region = dict(region=pos // 80 + 1, lane=slot, start_tick=tick, start_seconds=round(tempo.at(tick), 6))
        selected = lane is None or lane == slot
        if kind == 0x24:
            take_id, file_id = unpack_from("<II", arrangement, pos + 40)
            region.update(kind="audio", **audio_region(tab, file_id, take_id))
            shared[(file_id, region["source_frame"], region["source_frames"], tick)].add(slot)
        else:
            ref = number(arrangement, pos + 32)
            seq = tab[b"qeSM"].get(ref, b"")
            check(292 <= len(seq) <= 8192 and number(seq, -70) == tracks[slot]["channel_id"]
                  and clock(seq, -50) == tick and clock(seq, -214) > 0, "MIDI sequence placement")
            region.update(kind="midi", name=label(seq, 16), duration_ticks=clock(seq, -214), notes=0)
            for relative, duration, pitch, velocity, channel in notes(tab[b"qSvE"].get(ref, b"")):
                counts["notes"] += 1
                check(counts["notes"] <= 1_000_000, "too many notes")
                region["notes"] += 1
                if selected and view == "notes":
                    add(dict(region=region["region"], lane=slot, start_tick=tick + relative,
                             region_tick=relative, duration_ticks=duration, pitch=pitch,
                             velocity=velocity, channel=channel))
            tracks[slot]["notes"] += region["notes"]
        key = region["kind"] + "_regions"
        counts[key] += 1
        tracks[slot][key] += 1
        if selected and view == "regions":
            add(region)

    if view == "tracks":
        for slot, track in tracks.items():
            if lane is None or lane == slot:
                add(track)
    elif view == "tempo":
        for tick, bpm, seconds in zip(tempo.ticks, tempo.bpms, tempo.times):
            add(dict(tick=tick, bpm=bpm, seconds=round(seconds, 6)))
    elif view == "regions":
        for row in page:
            if row["kind"] == "audio":
                lanes = shared[row["file_id"], row["source_frame"], row["source_frames"], row["start_tick"]]
                if len(lanes) > 1:
                    row["same_source_lanes"] = sorted(lanes)[:32]
    return dict(source="ProjectData", experimental=True, view=view, ppq=PPQ, origin="bar 1",
                project_start_tick=start, tracks=track_count, tempo_events=len(tempo.ticks),
                audio_regions=counts["audio_regions"], midi_regions=counts["midi_regions"], notes=counts["notes"],
                total=total, offset=offset, next_offset=offset + limit if offset + limit < total else None,
                items=page)
