"""MIDI fixture tests. No DAW, hardware, permission dialogs or audio output."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import mido

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musical.play import pcm_peak, performance, run
from musical.score import Score


class MusicalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "test.mid"

        def new():
            return Path(tempfile.mkdtemp(dir=self.root))

        mock = patch("musical.score.destination", side_effect=new)
        mock.start()
        self.addCleanup(mock.stop)
        f = mido.MidiFile(ticks_per_beat=480)
        t = f.add_track("Test")
        t.extend(
            [
                mido.MetaMessage("set_tempo", tempo=500000),
                mido.MetaMessage("set_tempo", tempo=1000000, time=480),
            ]
        )
        track = f.add_track("Riff")
        for i, k in enumerate([60, 62, 64, 65, 66, 68, 70, 72]):
            track.append(mido.Message("note_on", channel=3, note=k, velocity=75, time=10 if i == 0 else 20))
            track.append(mido.Message("pitchwheel", pitch=100, time=30))
            track.append(mido.Message("control_change", control=11, value=122, time=5))
            track.append(mido.Message("note_off", note=k, channel=3, time=65))
        f.save(self.path)
        self.data = self.path.read_bytes()

    def score(self):
        return Score(self.path, None)

    def test_preview(self):
        s = self.score()
        r = s.modify("quantize", division=16, strength=100, swing=0)
        self.assertEqual(r["changed"], 8)
        self.assertFalse(r["applied"])
        self.assertEqual(len(list(self.root.iterdir())), 1)
        self.assertEqual(self.path.read_bytes(), self.data)
        with self.assertRaises(ValueError):
            s.modify("edit", signature="bad", apply=True, edits=[dict(index=1, pitch=61)])

    def test_strength_and_swing(self):
        for strength, swing, expected in [(100, 0, 120), (50, 0, 125), (100, 50, 150)]:
            p = self.score().modify("quantize", division=16, strength=strength, swing=swing, apply=True)
            self.assertTrue(p["verified"])
            self.assertEqual(Score(p["path"], 1).notes[1].start, expected)

    def test_take(self):
        opts = dict(feel="guitar", timing=20, velocity=12, strum=0, length_percent=7, apply=True, start=120)
        files = [Path(self.score().modify("humanize", seed=seed, **opts)["path"]) for seed in [11, 11, 101]]
        self.assertEqual(files[0].read_bytes(), files[1].read_bytes())
        self.assertNotEqual(files[1].read_bytes(), files[2].read_bytes())
        self.assertEqual(Score(files[0], 1).notes[0].info(), self.score().notes[0].info())
        self.assertEqual(self.path.read_bytes(), self.data)

    def test_edit(self):
        r = self.score().modify(
            "edit", apply=True, edits=[dict(index=2, pitch=75, velocity=99, start=110, length=88)]
        )
        n = Score(r["path"], 1).notes[1]
        self.assertEqual((n.pitch, n.velocity, n.start, n.length), (75, 99, 110, 88))
        with self.assertRaises(ValueError):
            self.score().modify("edit", apply=True, edits=[dict(index=2, pitch=60, start=30)])
        with self.assertRaises(ValueError):
            self.score().modify("edit", apply=True, edits=[dict(index=9, start=30)])

    def test_timing(self):
        events, seconds, _ = performance(self.path, 1, 0, 960, None, 80, 0.5, False)
        self.assertEqual(seconds, 1.5)
        self.assertEqual(len(events), 16)
        self.assertTrue(all(x[1] in (147, 131) for x in events))
        expressed = performance(self.path, 1, 240, 480, None, 80, 0.5, True)[0]
        self.assertTrue(any(x[1] == 176 for x in expressed))
        self.assertTrue(any(x[1] == 224 for x in expressed))
        self.assertLessEqual(max(e[0] for e in expressed), 0.25)
        with self.assertRaises(ValueError):
            performance(self.path, 1, 0, 400000, None, 80, 0.5, False)

    def test_peak(self):
        for v in [-8388608, -99, 0, 1, 8388607]:
            data = v.to_bytes(3, "little", signed=True) + bytes(3)
            self.assertAlmostEqual(pcm_peak(data, 3), abs(v) / 8388608)
        with self.assertRaises(ValueError):
            pcm_peak(bytes(4), 2)

    def test_playback_guards(self):
        def request(action):
            return dict(
                window="Test",
                playing=False,
                recording=False,
                selected_track_numbers=[1],
                inspector_strips=[dict(name="Lead")],
                pid=100,
            )

        with patch("musical.play.midi.port") as port:
            kwargs = dict(
                path=None,
                track=None,
                start=0,
                end=None,
                chord=[60, 64],
                velocity=80,
                hold=0.1,
                expression=False,
            )
            self.assertFalse(run(request, "Test", 1, "Lead", **kwargs)["applied"])
            with self.assertRaises(ValueError):
                run(request, "Test", 2, "Lead", apply=True, **kwargs)
            with self.assertRaises(ValueError):
                run(request, "wrong", 1, "Lead", apply=True, **kwargs)
            port.assert_not_called()


if __name__ == "__main__":
    unittest.main()
