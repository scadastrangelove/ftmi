"""Offline regression tests for the studio MCP workflow. No real UI or MIDI sends."""

import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from threading import RLock
import wave

import mido

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio import mix, controls, region, sound, mastering
from studio.tools import register, sweep
from musical.tools import Strip
from Tests.pad import Wire, Project, W
from logicpad import Surface


class Fake:
    def __init__(self):
        self.rows = [
            dict(number=n, name=f"Track {n}", volume_raw=140, pan_raw=64, mute=False, solo=False)
            for n in (1, 2)
        ]
        self.selected = 1
        self.fail = False

    def __call__(self, op, **kw):
        if op == "session":
            return dict(window=W, project_path="Fixture.logicx", recording=False, playing=False)
        if op == "status":
            return dict(pid=97)
        if op == "tracks":
            return dict(window=W, total=len(self.rows), tracks=self.rows)
        if op == "inspector":
            return dict(
                window=W,
                selected_track_numbers=[self.selected],
                inspector_strips=[
                    dict(name=self.rows[self.selected - 1]["name"], inserts=[dict(name="Test")])
                ],
            )
        row = self.rows[kw["number"] - 1]
        assert kw["apply"] and kw["name"] == row["name"]
        if op == "inventory_select":
            self.selected = kw["number"]
            return {}
        if op == "ride":
            row[kw["control"]] = kw["points"][0]["value"]
            return dict(verified=not self.fail)
        if op == "set_switch":
            row[kw["control"]] = kw["enabled"]
            return dict(result="verified")
        raise AssertionError(op)


class Tests(unittest.TestCase):
    def master_tools(self, request):
        api = Mock()
        handlers = {}
        api.tool.return_value = lambda fn: handlers.setdefault(fn.__name__, fn)
        mastering.register(api, request, RLock())
        return handlers

    def test_native_plugin_curve(self):
        request = Mock(return_value={})
        tools = self.master_tools(request)
        strip = Strip(window=W, number=13, name="Keys")
        curve = tools["logic_plugin_automation"]
        args = dict(strip=strip, plugin="Channel EQ", slot=3, parameter="Peak 3 Gain", insert_index=3)
        data = [mastering.Point(tick=i, value=v) for i, v in [(300,0), (600,-2.7), (900,0)]]
        curve(**args, points=data)
        self.assertEqual(request.call_args.args, ("plugin_automation",))
        payload = request.call_args.kwargs
        self.assertEqual(payload["curve"][1], {"tick":600,"value":-2.7})
        self.assertEqual(payload["menu"], ["3 Channel EQ","Peak 3 Gain"])
        self.assertFalse(payload["apply"])
        for pts in (data[::-1], data + [mastering.Point(tick=1200)], data + [data[-1]]):
            with self.assertRaises(ValueError):
                curve(**args, points=pts)
        with self.assertRaises(ValueError):
            curve(**args, points=data, apply=True, token="a"*64)
        with self.assertRaises(ValueError):
            curve(**dict(args, slot=1), points=data)
        with self.assertRaises(ValueError):
            tools["logic_strip_edit"](strip,"remove",target="output",plugin="EQ")
        with self.assertRaises(ValueError):
            tools["logic_alternative"](W,"new","B")
        self.assertEqual(request.call_count, 1)
        tools["logic_plugin_controls"](strip, "Compressor", target="output", inspector_name="Stereo Out",
                                       settings={"Mix":80, "Auto Release":True, "Auto Gain":"Off"})
        self.assertEqual(request.call_args.kwargs["target"], "output")
        self.assertEqual(request.call_args.kwargs["name"], "Keys")

    def test_seek_and_locator_readback(self):
        request = Mock(return_value={})
        tools = self.master_tools(request)
        strip = Strip(window=W, number=8, name="Bass")
        edit = tools["logic_track_edit"]
        for op, tick in [("seek", None), ("select", 0), ("hide_automation", 960)]:
            with self.assertRaises(ValueError):
                edit(strip, op, tick=tick)
        request.assert_not_called()
        edit(strip, "seek", tick=0)
        self.assertEqual(request.call_args.kwargs["value"], 0)
        self.assertEqual(request.call_args.kwargs["kind"], "seek")
        self.assertFalse(request.call_args.kwargs["apply"])
        tools["logic_alternative"](W, "right_locator")
        self.assertEqual(request.call_args.kwargs["kind"], "right_locator")
        self.assertFalse(request.call_args.kwargs["save_current"])

    def test_import_audio_muted_readback(self):
        path = self.root / "Print.wav"
        with wave.open(str(path), "wb") as w:
            w.setparams((2, 3, 48000, 0, "NONE", ""))
            w.writeframes(bytes(48))
        strip = Strip(window=W, number=5, name="Audio 5")
        for label, expected in [("Print, muted", "region_marked_muted"), ("Other, muted", "readback")]:
            request = Mock(return_value=dict(
                applied=True, verified=False, result="readback", observed={"description": label},
            ))
            result = self.master_tools(request)["logic_import_audio"](
                strip, str(path), 0, foreground=True, apply=True, token="b"*64,
            )
            request.assert_called_once()
            self.assertEqual(result["result"], expected)
            self.assertFalse(result["verified"])
            if expected == "region_marked_muted":
                self.assertIn("Do not import again", result["guidance"])

    def test_bounce_pcm(self):
        path = self.root / "result.wav"
        def capture(_, **kw):
            with wave.open(str(path), "wb") as w:
                w.setparams((2,3,48000,0,"NONE",""))
                w.writeframes(bytes(48))
            return {"applied":True}
        tools = self.master_tools(capture)
        strip = Strip(window=W, number=1, name="Drums")
        opts = dict(foreground=True,apply=True,token="b"*64)
        for count in (8,7):
            result = tools["logic_bounce"](strip, str(path), count, **opts)
            self.assertEqual(result["verified"], count==8)
            self.assertEqual(result["audio"]["frames"],8)
            with self.assertRaises(ValueError):
                tools["logic_bounce"](strip, str(path), count, **opts)
            path.unlink()
        path.write_bytes(b"RIFF"+struct.pack("<I",200)+b"WAVE")
        with self.assertRaises(ValueError):
            mastering.wave_info(path)

    def test_insert_keeps_header_and_inspector_separate(self):
        handlers = {}
        api = Mock()
        def capture(fn):
            handlers[fn.__name__] = fn
            return fn
        api.tool.return_value = capture
        request = Mock(return_value={})
        register(api, request, RLock(), Mock())
        insert = handlers["logic_insert_plugin"]
        track = Strip(window=W, number=2, name="Kick In")
        insert(track, "effect")
        self.assertIsNone(request.call_args.kwargs["inspector_name"])
        insert(track, "effect", inspector_name="Audio 1")
        args = request.call_args.kwargs
        self.assertEqual((args["number"], args["name"], args["inspector_name"]), (2, "Kick In", "Audio 1"))
        self.assertFalse(args["apply"] or args["allow_editor"])
        with self.assertRaises(ValueError):
            insert(track, "instrument", inspector_name="Audio 1")
        self.assertEqual(request.call_count, 2)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.fake = Fake()
        self.enterContext(patch("studio.mix.folder", return_value=self.root))
        self.enterContext(patch("studio.region.destination", return_value=self.root))

    def snap(self):
        plan = mix.mix(self.fake, "save", W, label="A")
        self.assertEqual(list(self.root.iterdir()), [])
        result = mix.mix(self.fake, "save", W, label="A", apply=True, token=plan["token"])
        self.assertTrue(result["verified"])
        return result["id"]

    def recall(self, key):
        plan = mix.mix(self.fake, "restore", W, snapshot=key)
        return mix.mix(self.fake, "restore", W, snapshot=key, token=plan["token"], apply=True)

    def test_roundtrip(self):
        key = self.snap()
        self.fake.rows[0].update(volume_raw=132, pan_raw=92, mute=True)
        self.fake.rows[1].update(solo=True)
        self.assertEqual(len(mix.mix(self.fake, "diff", W, snapshot=key)["changes"]), 4)
        after = self.recall(key)
        self.assertTrue(after["verified"])
        self.assertEqual(self.fake.rows[0]["pan_raw"], 64)
        self.assertTrue(self.recall(after["undo_id"])["verified"])
        self.assertEqual(self.fake.rows[0]["pan_raw"], 92)

    def test_stale(self):
        key = self.snap()
        plan = mix.mix(self.fake, "restore", W, snapshot=key)
        self.fake.rows[0]["mute"] = True
        with self.assertRaises(ValueError):
            mix.mix(self.fake, "restore", W, snapshot=key, token=plan["token"], apply=True)
        self.fake.rows[1]["name"] = "Renamed"
        with self.assertRaises(ValueError):
            self.recall(key)

    def test_scoped_kick_bass_with_two_guitar_takes(self):
        names = ["Kick", "Bass", "Guitar", "Guitar"]
        self.fake.rows = [dict(self.fake.rows[0], number=n, name=name) for n, name in enumerate(names, 1)]
        with self.assertRaisesRegex(ValueError, "Duplicate visible"):
            mix.mix(self.fake, "save", W, numbers=[3], label="Double")
        opts = dict(numbers=[1, 2], label="Before chorus")
        plan = mix.mix(self.fake, "save", W, **opts)
        snapshot = mix.mix(self.fake, "save", W, **opts, apply=True, token=plan["token"])
        self.fake.rows[0]["volume_raw"] = 150
        self.fake.rows[1]["volume_raw"] = 130
        self.fake.rows[3]["volume_raw"] = 90
        self.assertTrue(self.recall(snapshot["id"])["verified"])
        self.assertEqual([r["volume_raw"] for r in self.fake.rows], [140, 140, 140, 90])

    def test_name_duplicated_outside_scope_after_preview(self):
        plan = mix.mix(self.fake, "save", W, numbers=[1], label="Kick")
        key = mix.mix(self.fake, "save", W, numbers=[1], label="Kick", apply=True, token=plan["token"])["id"]
        self.fake.rows[0]["volume_raw"] = 100
        preview = mix.mix(self.fake, "restore", W, snapshot=key)
        self.fake.rows[1]["name"] = self.fake.rows[0]["name"]
        with self.assertRaisesRegex(ValueError, "Duplicate visible"):
            mix.mix(self.fake, "restore", W, snapshot=key, apply=True, token=preview["token"])
        self.assertEqual(self.fake.rows[0]["volume_raw"], 100)
        self.assertEqual(len(list(self.root.iterdir())), 1)

    def test_partial(self):
        key = self.snap()
        self.fake.rows[0].update(volume_raw=130, pan_raw=55)
        self.fake.fail = True
        result = self.recall(key)
        self.assertFalse(result["verified"])
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(self.fake.rows[0]["pan_raw"], 55)

    def test_region(self):
        notes = [dict(start=0, length=240, pitch=49, channel=1, velocity=87)]
        curves = [
            dict(
                controller=80, channel=16, step=60, points=[dict(tick=0, value=10), dict(tick=240, value=90)]
            )
        ]
        args = (notes, curves, 480, 100, 480, "Notes")
        plan = region.render(*args, False, None)
        self.assertEqual(list(self.root.iterdir()), [])
        out = region.render(*args, True, plan["token"])
        self.assertTrue(out["verified"])
        track = mido.MidiFile(out["path"]).tracks[0]
        self.assertEqual(sum(m.time for m in track), 480)
        self.assertEqual([m.value for m in track if m.type == "control_change"], [10, 30, 50, 70, 90])

    def test_invalid_notes(self):
        n = dict(start=0, length=480, pitch=55, channel=2, velocity=85)
        with self.assertRaises(ValueError):
            region.render([n, n], [], 480, 120, 480, "test", False, None)
        with self.assertRaises(ValueError):
            region.render([n], [], 480, 120, 479, "test", False, None)
        with self.assertRaises(ValueError):
            region.render([n], [], 480, 120, 480, "test", True, "invalid")

    def clip(self, label, hz, level=4000):
        p = self.root / (label + ".wav")
        with wave.open(str(p), "wb") as w:
            w.setparams((1, 2, 24000, 0, "NONE", ""))
            w.writeframes(
                b"".join(
                    struct.pack("<h", int(level * math.sin(2 * math.pi * hz * i / 24000)))
                    for i in range(12000)
                )
            )
        return dict(label=label, path=str(p))

    def test_rank(self):
        clips = [self.clip("low", 120), self.clip("high", 5600)]
        self.assertEqual(sound.rank(clips, "warm", None)["winner"], 0)
        self.assertEqual(sound.rank(clips, "bright", None)["winner"], 1)
        self.assertEqual(sound.rank(clips, "reference", self.clip("quiet", 5600, 400)["path"])["winner"], 1)
        with self.assertRaises(ValueError):
            sound.features(self.clip("silence", 1, 0)["path"])

    def test_choose(self):
        targets = [dict(number=i, name=f"Track {i}") for i in (2, 1)]
        args = (self.fake, W, targets, dict(hold=0.2), "bright", None, False)
        preview = sound.choose(*args, False, None)

        def play(**kw):
            return dict(
                verified=True,
                observed=dict(
                    path=self.clip("voice", 100 if self.fake.selected == 1 else 6000)["path"],
                    midi_start_offset=0,
                ),
            )

        with patch("studio.sound.run", side_effect=lambda request, **kw: play(**kw)):
            result = sound.choose(*args, True, preview["token"])
        self.assertTrue(result["verified"])
        self.assertEqual(result["winner"], 0)
        self.assertEqual(self.fake.selected, 1)

    def test_failed_sound(self):
        args = (
            self.fake,
            W,
            [dict(number=i, name=f"Track {i}") for i in (2, 1)],
            dict(hold=0.2),
            "bright",
            None,
            True,
        )
        preview = sound.choose(*args, False, None)
        with patch("studio.sound.run", return_value=dict(verified=False)):
            result = sound.choose(*args, True, preview["token"])
        self.assertFalse(result["verified"])
        self.assertNotIn("winner", result)
        self.assertEqual(self.fake.selected, 1)

    def test_surface(self):
        self.enterContext(patch("logicpad.assignments", return_value=dict(routes=[])))
        pad = Surface(Project(), Wire)
        pad.connect("open", apply=True)
        self.addCleanup(pad.close)
        pages = controls.Pages(pad)
        h = pad.view("plugin")["controls"][0]["handle"]
        plan = pages.snapshot(W, "save", label="A", handles=[h])
        saved = pages.snapshot(W, "save", label="A", handles=[h], apply=True, token=plan["token"])
        points = [dict(seconds=0, value=0.25), dict(seconds=0.31, value=0.35)]
        plan = sweep(pad, W, h, points, False, None)
        self.assertTrue(sweep(pad, W, h, points, True, plan["token"])["verified"])
        plan = pages.snapshot(W, "restore", snapshot=saved["id"])
        self.assertEqual(len(plan["changes"]), 1)
        self.assertTrue(
            pages.snapshot(W, "restore", snapshot=saved["id"], apply=True, token=plan["token"])["verified"]
        )
        pad.close()
        self.assertFalse(pages.snapshot(W, "list")["snapshots"])

    def test_macro(self):
        args = (self.fake, dict(window=W, number=1, name="Track 1"), 2, [dict(seconds=0, value=80)], False)
        plan = controls.macros(*args, False, None)
        with (
            patch("studio.controls.midi.port", return_value={"open": True}),
            patch("studio.controls.midi.macro") as send,
        ):
            result = controls.macros(*args, True, plan["token"])
            send.assert_called_once_with(2, 80, True)
            self.assertFalse(result["verified"])
            self.assertEqual(result["sent"], 1)


class NativeTests(unittest.TestCase):
    def test_import_midi_preserves_timing_and_source(self):
        import io
        from studio.native import performance

        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "две партии.midi"
            song = mido.MidiFile(type=1, ticks_per_beat=480)
            song.add_track().append(mido.MetaMessage("set_tempo", tempo=615384))
            for ch, pitch in enumerate((48, 64)):
                part = song.add_track()
                part.append(mido.MetaMessage("text", text="test", time=120))
                part.append(mido.Message("sysex", data=[1, 2], time=10))
                part.append(mido.Message("note_on", channel=ch, note=pitch, time=30))
                part.append(mido.Message("control_change", channel=ch, control=11, value=45, time=60))
                part.append(mido.Message("note_off", channel=ch, note=pitch, time=180))
            song.save(file)
            original = file.read_bytes()
            merged, info = performance(str(file), None)
            self.assertEqual(info["first_note_tick"], 160)
            self.assertIn("whole bars", info["timing_check"])
            self.assertEqual((info["notes"], info["channels"], info["ppq"]), (2, [1, 2], 480))
            data, single = performance(str(file), 2)
            self.assertNotEqual(info["staged_signature"], single["staged_signature"])
            self.assertNotEqual(data, merged)
            mid = mido.MidiFile(file=io.BytesIO(data))
            self.assertEqual(len(mid.tracks), 2)
            self.assertFalse(any(m.type in {"set_tempo", "text", "sysex"} for t in mid.tracks for m in t))
            playing = [m for m in mid.tracks[1] if not m.is_meta]
            self.assertEqual([m.time for m in playing], [160, 60, 180])
            self.assertEqual((playing[0].note, playing[0].channel, playing[1].value), (64, 1, 45))
            stripped, stats = performance(str(file), 2, notes_only=True)
            plain = mido.MidiFile(file=io.BytesIO(stripped))
            self.assertEqual([m.time for m in plain.tracks[1] if not m.is_meta], [160, 240])
            self.assertEqual(stats["omitted_channel_events"], 1)
            self.assertEqual(stats["source_controllers"], [11])
            self.assertNotEqual(stats["staged_signature"], single["staged_signature"])
            for bad in (0, 3, -1):
                with self.assertRaises(ValueError):
                    performance(str(file), bad)
            self.assertEqual(original, file.read_bytes())
            self.assertEqual(list(file.parent.iterdir()), [file])

    def test_format_zero_and_asynchronous_input(self):
        from studio.native import performance

        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "test.mid"
            song = mido.MidiFile(type=0)
            track = song.add_track()
            track.append(mido.Message("note_on", note=55))
            track.append(mido.Message("note_off", note=55, time=480))
            song.save(file)
            self.assertEqual(performance(str(file), None)[1]["notes"], 1)
            song.type = 2
            song.save(file)
            with self.assertRaises(ValueError):
                performance(str(file), None)


if __name__ == "__main__":
    unittest.main()
