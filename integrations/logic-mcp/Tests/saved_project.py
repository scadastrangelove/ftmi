"""Synthetic Logic package only. No DAW, private project files or audio required."""
import plistlib
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import project
import server


def block(tag, revision, group, key, payload, child=-1, index=-1):
    return struct.pack("<4sHiiiiIHQ", tag[::-1], revision, group, key, child, index,
                       2, 1, len(payload)) + payload


def put(data, pos, value):
    struct.pack_into("<i", data, pos, value)


def name(data, pos, text):
    encoded = text.encode("utf-8")
    struct.pack_into("<H", data, pos, len(encoded))
    data[pos+2:pos+2+len(encoded)] = encoded


def fixture(channel=12, kind=0x90, frame=10, stamp=1000, extra=b""):
    end = struct.pack("<4I", 0xf1, 0x3fffffff, 0, 0)
    song = bytearray(512)
    put(song, 432, 34560)
    # A tag inside a payload must never be treated as a block.
    song[50:58] = b"qSvEgRuA"
    data = block(b"Song", 3, -1, -1, song)
    tempos = bytearray(64)
    for pos, tick, bpm, time in [(0, 38400, 120, 0), (32, 39360, 60, stamp)]:
        put(tempos, pos, 0x60)
        put(tempos, pos + 4, tick)
        put(tempos, pos + 16, bpm * 10000)
        put(tempos, pos + 24, time)
    data += block(b"EvSq", 1, 3, 0, tempos + end)
    for i, label in enumerate(["Bus", "Bus"]):
        track, env = bytearray(56), bytearray(190)
        put(track, 8, 8 + 4*i)
        put(track, 14, i)
        track[24:40] = bytes([i + 1]) * 16
        name(env, 158, label)
        data += block(b"Trak", 4, 23, 4, track, index=i)
        data += block(b"Envi", 5, 20, 8 + 4*i, env)

    path = "Bass.wav".encode("utf-16le")
    audio = bytearray(10 + len(path) + 578)
    struct.pack_into("<H", audio, 8, len(path)//2)
    audio[10:10+len(path)] = path
    tail = 10 + len(path)
    audio[tail:tail+4] = b"LFUA"
    struct.pack_into("<QI", audio, tail + 468, 1000, 44100)
    data += block(b"AuFl", 1, 11, 16, audio)
    clip = bytearray(208)
    put(clip, 6, frame)
    put(clip, 22, 400)
    name(clip, 74, "Bäss")
    data += block(b"AuRg", 1, 11, 16, clip, child=7)

    data += block(b"MSeq", 2, 23, 4, bytes(300))
    placed = bytearray(240)
    for pos, slot in [(0, 1), (80, 2), (160, 2)]:
        placed[pos] = 0x20 if pos == 160 else 0x24
        put(placed, pos + 4, 36480)
        put(placed, pos + 16, 8 if slot == 1 else channel)
        placed[pos + 20] = slot
        placed[pos + 23] = 0x89
        if pos == 160:
            put(placed, pos + 32, 32)
        else:
            placed[pos + 3] = 128
            put(placed, pos + 40, 7)
            put(placed, pos + 44, 16)
    data += block(b"EvSq", 1, 23, 4, placed[:80] + extra + placed[80:] + end)
    seq = bytearray(304)
    name(seq, 16, "Guide")
    put(seq, -70, 12)
    put(seq, -50, 1920)
    put(seq, -214, 960)
    data += block(b"MSeq", 2, 23, 32, seq)
    note = bytearray(32)
    note[0], note[11], note[12], note[23] = kind, 101, 63, 0x89
    put(note, 4, 38520)
    put(note, 28, 240)
    data += block(b"EvSq", 1, 23, 32, note + end)
    data += block(b"EvSq", 1, 23, 88, note + end)  # unplaced
    return bytes.fromhex("2347c0ab d0070300") + bytes(8) + struct.pack("<Q", len(data)) + data


class SavedProject(unittest.TestCase):
    def test_skip_only_exact_unused_rows_and_keep_source_indices(self):
        import project_data
        unused = bytes.fromhex("df940400000003aa00000000003c0000") + (bytes(7) + b"\x88" + bytes(8)) * 4
        page = project_data.read(fixture(extra=unused), 2, "regions")
        self.assertEqual([r["region"] for r in page["items"]], [1, 3, 4])
        with self.assertRaisesRegex(ValueError, "region type"):
            project_data.read(fixture(extra=unused[:-1] + b"\x01"), 2, "regions")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        package = Path(tmp.name) / "Example.logicx"
        (package / "Resources").mkdir(parents=True)
        (package / "Resources/ProjectInformation.plist").write_bytes(plistlib.dumps({"ActiveVariant": 1}))
        for index in ("000", "001"):
            folder = package / "Alternatives" / index
            folder.mkdir(parents=True)
            (folder / "MetaData.plist").write_bytes(plistlib.dumps({"NumberOfTracks": 2}))
        self.path = str(package)
        self.file = package / "Alternatives/001/ProjectData"
        self.file.write_bytes(fixture())

    def test_saved_arrangement_through_tool(self):
        with patch.object(server, "request", side_effect=AssertionError("unexpected live call")):
            def view(name, **options):
                return server.logic_project(self.path, view=name, **options)["arrangement"]
            self.assertNotIn("arrangement", server.logic_project(self.path, alternative=0))
            tracks = view("tracks")
            self.assertEqual(tracks["items"][1]["parent_lane"], 1)
            self.assertEqual(tracks["items"][0]["track_uuid"], "01010101-0101-0101-0101-010101010101")
            self.assertEqual((tracks["audio_regions"], tracks["midi_regions"], tracks["notes"]), (2, 1, 1))
            page = view("regions", lane=2, limit=1)
            row = page["items"][0]
            self.assertEqual((page["total"], page["next_offset"]), (2, 1))
            self.assertEqual((row["file"], row["name"], row["source_rate_hz"]), ("Bass.wav", "Bäss", 44100))
            self.assertEqual((row["same_source_lanes"], row["start_tick"]), ([1, 2], 1920.5))
            last = view("regions", lane=2, offset=1)
            self.assertIsNone(last["next_offset"])
            self.assertEqual(last["items"][0]["start_seconds"], 1.5)
            self.assertEqual(view("tempo")["items"][-1], dict(tick=960, bpm=60, seconds=0.5))
            self.assertEqual(view("notes", lane=1)["total"], 0)
            self.assertEqual(view("notes")["items"], [dict(region=3, lane=2, start_tick=2040, region_tick=120,
                                                            duration_ticks=240, pitch=63, velocity=101, channel=1)])
            self.assertEqual(self.file.read_bytes(), fixture())

    def test_unknown_layouts_fail_without_affecting_metadata(self):
        for data in (b"", fixture()[:-3], fixture(frame=990), fixture(kind=0x70), fixture(channel=42),
                     fixture(stamp=2000), fixture().replace(b"qSvE", b"XXXX")):
            self.file.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "ProjectData"):
                project.metadata(self.path, view="tracks")
            self.assertEqual(project.metadata(self.path)["track_count"], 2)

    def test_rejects_bad_filters_files_and_links(self):
        for options in [dict(lane=3), dict(offset=-1), dict(limit=201)]:
            with self.assertRaises(ValueError):
                project.metadata(self.path, view="regions", **options)
        with patch.object(project.project_data, "MAX_BYTES", 100):
            with self.assertRaises(ValueError):
                project.metadata(self.path, view="tracks")
        outside = Path(self.path).parent / "Outside"
        self.file.rename(outside)
        self.file.symlink_to(outside)
        with self.assertRaises(ValueError):
            project.metadata(self.path, view="notes")


if __name__ == "__main__":
    unittest.main()
