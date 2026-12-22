"""Sampler, independent Event List evidence and MCU decoding. No running DAW required."""

from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch
import wave
import mido

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio import events, sampler
from musical.score import Score
from mackie import Display, Frame, Monitor
from musical.tools import Strip
import mackie_controls as mc


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.source = self.folder / "p.mid"
        f = mido.MidiFile(ticks_per_beat=480)
        tempo = f.add_track()
        tempo.append(mido.MetaMessage("set_tempo", tempo=1000000, time=480))
        notes = f.add_track()
        notes.extend(
            [
                mido.Message("program_change", program=34, channel=2),
                mido.Message("control_change", control=7, value=94, channel=2),
                mido.Message("note_on", note=40, channel=2, velocity=75),
                mido.Message("note_off", note=40, channel=2, time=480),
                mido.Message("note_on", note=40, channel=2, velocity=73),
                mido.Message("note_off", note=40, channel=2, time=480),
            ]
        )
        f.save(self.source)
        self.score = Score(str(self.source), 1)
        self.clip = sampler.Passage(path=str(self.source), track=1)


class Events(Fixture):
    def setUp(self):
        super().setUp()
        row = dict(channel=3, position="2 1 1 1")
        self.rows = [
            dict(row, index=0, status="Control", number=7, value=94),
            dict(row, index=1, status="Program", value=34),
            dict(row, index=2, status="Note", number=40, value=75, info="0 1 0 0"),
            dict(row, index=3, status="Note", number=40, value=73, position="2 2 1 1", info="0 1 0 0"),
        ]
        self.evidence = dict(
            applied=True,
            complete=True,
            stable=True,
            view_restored=True,
            filters={"Notes": True, "Progr. Change": True, "Controller": True},
            region=dict(start="2 bars 1 beat 1 division 1 tick"),
            events=self.rows,
            total=4,
        )

    def verify(self, controls=True, **kw):
        return events.compare(
            dict(self.evidence, **kw),
            events.expected_notes(self.score),
            "4/4",
            16,
            events.expected_controls(self.score) if controls else None,
        )

    def test_exact(self):
        result = self.verify()
        self.assertTrue(result["verified"])
        self.assertEqual((result["matched"], result["controls"]["matched"]), (2, 2))
        self.assertEqual(events.ticks("2 6 2 240", "6/8", 16, True), 5759)

    def test_attributes(self):
        for key, value in dict(number=41, channel=4, value=74, info="0 1 0 1", position="2 1 1 2").items():
            with self.subTest(key=key):
                rows = self.rows.copy()
                rows[2] = dict(rows[2], **{key: value})
                result = self.verify(events=rows)
                self.assertFalse(result["verified"])
                self.assertEqual(
                    (result["matched"], result["missing"]["count"], result["unexpected"]["count"]), (1, 1, 1)
                )

    def test_repeated_exact_row(self):
        self.rows.append(dict(self.rows[2], index=4))
        result = self.verify(total=5)
        self.assertFalse(result["verified"])
        self.assertEqual(result["unexpected"]["count"], 1)

    def test_evidence(self):
        for k in ("applied", "complete", "stable", "view_restored"):
            self.assertFalse(self.verify(**{k: False})["verified"])
        self.assertFalse(self.verify(total=3)["verified"])
        self.assertFalse(self.verify(events=self.rows[::-1])["verified"])
        self.rows[2]["position"] = "00:01.000"
        self.assertEqual(self.verify()["result"], "unsupported_grid_or_row")

    def test_filters(self):
        self.evidence["filters"]["Controller"] = False
        self.assertFalse(self.verify()["verified"])
        self.assertTrue(self.verify(False)["verified"])
        self.evidence["filters"]["Notes"] = False
        self.assertFalse(self.verify(False)["verified"])

    def test_controls(self):
        self.rows[0]["number"] = 8
        self.rows[1]["value"] = 33
        self.assertTrue(self.verify(False)["verified"])
        self.assertEqual(self.verify()["controls"]["missing"]["count"], 2)
        self.rows[0].pop("value")
        self.assertEqual(self.verify()["result"], "unsupported_grid_or_row")

    def test_bad_grid(self):
        for position in ("1 1 0 1", "1 5 1 1", "1 1 5 1", "1 1 1 241"):
            with self.assertRaises(ValueError):
                events.ticks(position, "4/4", 16, True)
        self.score.ppq = 481
        with self.assertRaises(ValueError):
            events.expected_notes(self.score)


class Sampler(Fixture):
    def test_events(self):
        info, notes = sampler.performance(self.clip, 0.5, 24)
        self.assertEqual(info["frames"], 88200)
        self.assertEqual(notes, [[0, 40, 75], [22050, 40, 0], [22050, 40, 73], [66150, 40, 0]])
        section = self.clip.model_copy(update=dict(start=240, end=720, bpm=120))
        self.assertEqual(
            sampler.performance(section, 0, 24)[1],
            [[0, 40, 75], [11025, 40, 0], [11025, 40, 73], [22050, 40, 0]],
        )

    def test_bad_ranges(self):
        for change in (dict(start=600, end=580), dict(end=4), dict(start=960, end=1200), dict(end=96000)):
            with self.assertRaises(ValueError):
                sampler.performance(self.clip.model_copy(update=change), 0, 24)

    def test_catalog(self):
        a, b = self.folder / "Strings", self.folder / "Keys"
        for root in (a, b):
            root.mkdir()
            (root / "Light.exs").write_bytes(b"fixture")
        (a / "Alias.exs").symlink_to(b / "Light.exs")
        with (
            patch.object(sampler, "ROOTS", [self.folder]),
            patch.object(sampler, "BANK", self.folder / "none"),
        ):
            found = sampler.inventory("light", 0, 10)
            self.assertEqual(found["total"], 2)
            self.assertEqual(sampler.inventory("keys light", 0, 1)["total"], 1)
            ids = [p["id"] for p in found["instruments"]]
            self.assertEqual(len(set(ids)), 2)
            with self.assertRaises(ValueError):
                sampler.instruments(ids * 2)
            with self.assertRaises(ValueError):
                sampler.instruments(["gm:5"])
            plan = sampler.render(self.clip, ids[0], 0, 0, 1, False, None)
            (b / "Light.exs").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "stale"):
                sampler.render(self.clip, ids[0], 0, 0, 1, True, plan["token"])

    @unittest.skipUnless(
        sampler.BANK.is_file() and sampler.RENDERER.is_file(), "Requires the local GM bank and helper"
    )
    def test_real_render_and_match(self):
        with patch.object(sampler, "destination", return_value=self.folder):
            args = (self.clip, "gm:33", 0, 0, 0)
            plan = sampler.render(*args, False, None)
            self.assertFalse((self.folder / "render.wav").exists())
            with self.assertRaisesRegex(ValueError, "stale"):
                sampler.render(self.clip, "gm:33", 0, 3, 0, True, plan["token"])
            take = sampler.render(*args, True, plan["token"])["take"]
            self.assertTrue(0 < take["output_peak"] < 1)
            with wave.open(take["path"], "rb") as wav:
                self.assertEqual(wav.getparams()[:4], (2, 2, 44100, 66150))
            args = (self.clip, ["gm:0", "gm:33"], take["path"], 0, 1)
            compare = sampler.match(*args, False, None)
            result = sampler.match(*args, True, compare["token"])
            self.assertTrue(result["verified"])
            self.assertEqual(result["winner"], "gm:33")
            self.assertTrue(Path(result["ranked"][0]["path"]).is_file())
            self.assertNotIn("path", result["ranked"][1])
            Path(take["path"]).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "stale"):
                sampler.match(*args, True, compare["token"])


class Mackie(unittest.TestCase):
    def test_passive(self):
        m = Monitor()
        self.assertFalse(m.run("open", False)["open"])
        self.assertFalse(m.run("status", True)["open"])

    def test_lcd(self):
        d = Display()
        d.feed(Frame(0, 0x30160000, 0x66141200))
        d.feed(Frame(1, 0x30344261, 0x73730000))
        self.assertFalse(d.report(1)["slots"][0]["upper"]["complete"])
        d.sysex(0, b"\x00\x00\x66\x14\x12\x04  1", 10)
        read = d.report(11)["slots"][0]["upper"]
        self.assertTrue(read["complete"])
        self.assertEqual(read["value"], "Bass  1")
        d.sysex(0, b"\x00\x00\x66\x14\x12\x38Volume ", 12)
        self.assertEqual(d.report(12)["slots"][0]["lower"]["value"], "Volume ")

    def test_unknown(self):
        d = Display()
        d.feed(Frame(1, 0x20EF4040, 0))
        d.sysex(3, b"orphan", 0)
        d.sysex(0, b"\x00\x00\x66\x14\x12\x6fAB", 1)
        d.sysex(0, b"\x00\x00\x66\x15\x12\x00Other", 2)
        self.assertEqual(d.report(3)["observations"], 0)

    def test_independent_ages(self):
        d = Display()
        for word in (0x20E10040, 0x20B03142, 0x20901101, 0x20E87F7F):
            d.feed(Frame(0, word, 0))
        now = 6000000000
        d.feed(Frame(now, 0x20905E7F, 0))
        result = d.report(now)
        s = result["slots"][1]
        self.assertEqual(s["mute"]["value"], "blink")
        self.assertEqual(s["fader_raw"]["value"], 8192)
        self.assertEqual(s["ring_raw"]["value"], 66)
        self.assertTrue(s["fader_raw"]["stale"])
        self.assertEqual(result["indicators"]["master_fader_raw"]["value"], 16383)
        self.assertFalse(result["indicators"]["play"]["stale"])
        self.assertEqual(d.report(now * 2)["feedback"], "stale")

    def test_bind_full_name(self):
        from mackie import binding
        from musical.tools import Strip

        strip = Strip(number=19, window="Band - Tracks", name="Kit")
        row = dict(number=19, name="Kit", mute=False)
        d = Display()
        d.sysex(0, b"\x00\x00\x66\x14\x12\x07Kit    ", 1)
        d.feed(Frame(1, 0x20901100, 0))
        data = d.report(1)
        self.assertFalse(binding(data, [row], strip, 2, "mute")[1])
        for bad in ([row, dict(row, number=8)], [dict(row, name="Kit Ten")], [dict(row, mute=True)]):
            with self.assertRaises(ValueError):
                binding(data, bad, strip, 2, "mute")
        for bad in (dict(data, dropped=1), d.report(6000000000)):
            with self.assertRaises(ValueError):
                binding(bad, [row], strip, 2, "mute")

    def test_press_and_overlay(self):
        from mackie import switch
        from musical.tools import Strip
        from types import SimpleNamespace

        strip = Strip(number=19, window="Band - Tracks", name="Kit")
        d = Display()
        d.sysex(0, b"\x00\x00\x66\x14\x12\x07Kit    ", 1)
        d.feed(Frame(1, 0x20901100, 0))
        sends = []

        def state(action, window):
            return dict(identity="demo", tracks=[dict(number=19, name="Kit", mute=bool(sends))])

        def send(slot, solo):
            sends.append((slot, solo))
            d.feed(Frame(2, 0x2090117F, 0))
            d.sysex(0, b"\x00\x00\x66\x14\x12\x07Mute   ", 2)
            return 0

        surface = SimpleNamespace(
            instance="test", api=SimpleNamespace(mcu_switch=send), read=lambda: d.report(2)
        )
        args = state, surface, strip, 2, "mute", True
        plan = switch(*args, None, False)
        with self.assertRaises(ValueError):
            switch(*args, "stale", True)
        self.assertFalse(sends)
        result = switch(*args, plan["token"], True)
        self.assertTrue(result["verified"])
        self.assertFalse(result["lcd_restored"])
        with self.assertRaises(ValueError):
            switch(*args, plan["token"], True)
        self.assertEqual(sends, [(2, 0)])


class MCUControls(unittest.TestCase):
    def setUp(self):
        from types import SimpleNamespace

        self.strip = Strip(window="Band - Tracks", number=19, name="Kit")
        self.row = dict(number=19, name="Kit", pan_raw=64, volume_raw=173)
        self.state = dict(
            identity="A", channel="Kit", selected=[19], inserts=[dict(name="Compressor")], tracks=[self.row]
        )
        self.slots = [dict(slot=i + 1) for i in range(8)]
        self.first = self.slots[0]
        self.first.update(
            upper=dict(value="Kit    ", complete=True, stale=False),
            lower=dict(value="0      ", stale=False),
            select=dict(value="on", stale=False),
            fader_raw=dict(value=12441, stale=False),
        )
        self.leds = {
            key: dict(value="on" if key in ("stop", "pan") else "off")
            for key in (
                "stop",
                "pan",
                "play",
                "record",
                "flip",
                "automation_write",
                "automation_touch",
                "automation_latch",
                "automation_trim",
                "zoom",
            )
        }
        self.data = dict(slots=self.slots, assignment="PN", indicators=self.leds, dropped=0)
        self.surface = SimpleNamespace(api=SimpleNamespace(), instance="pair", read=lambda: self.data)
        self.request = lambda *args, **kwargs: dict(self.state, tracks=[self.row.copy()])
        self.base = self.request, self.surface, self.strip
        self.addCleanup(patch.stopall)
        patch.object(mc.time, "sleep").start()

    def test_assignment_decimal_and_indicator(self):
        d = Display()
        for word in (0x20B04B10, 0x20B04A4C, 0x20902B7F):
            d.feed(Frame(1, word, 0))
        self.assertEqual(d.report(2)["assignment"], "PL.")
        self.assertEqual(mc.led(d.report(2), "plugin"), "on")
        d.feed(Frame(3, 0x20B04A72, 0))
        self.assertEqual(d.report(3)["assignment"], "P2.")
        self.assertTrue(mc.editing("P2."))
        for mode in ("PL.", "IN", "P1", "P9."):
            self.assertFalse(mc.editing(mode))

    def test_calibration(self):
        self.assertEqual(
            [mc.target_step("volume_db", db) for db in (-30, -18, -6, -3, 0, 4.2, 6)],
            [29, 53, 113, 143, 173, 215, 233],
        )
        seeds = [mc.fader_seed(i) for i in range(234)]
        self.assertEqual(seeds, sorted(set(seeds)))
        self.assertLessEqual(seeds[-1], 16383)
        for key, v in (
            ("volume_db", float("nan")),
            ("volume_db", -31),
            ("volume_db", 6.1),
            ("pan", 0.1),
            ("pan", 64),
            ("pan", -65),
            ("volume_raw", 234),
        ):
            with self.assertRaises(ValueError):
                mc.target_step(key, v)

    def test_reject_unsafe_feedback(self):
        for key in self.leds.keys() - {"pan", "zoom"}:
            light = self.leds.pop(key)
            with self.assertRaises(ValueError):
                mc.snapshot(self.surface)
            self.leds[key] = light
        self.data["dropped"] = 1
        with self.assertRaises(ValueError):
            mc.snapshot(self.surface)

    def test_fader_and_relative_pan(self):
        calls = []

        def fader(slot, word):
            calls.append((slot, word))
            self.row["volume_raw"] = 143
            self.first["fader_raw"]["value"] = 11246
            return 0

        def encoder(slot, change):
            calls.append((slot, change))
            self.row["pan_raw"] += change
            self.first["lower"]["value"] = str(self.row["pan_raw"] - 64)
            return 0

        self.surface.api.mcu_fader = fader
        self.surface.api.mcu_turn = encoder
        for key, value, raw in (("volume_db", -3, 143), ("pan", -20, 44), ("pan", -20, 44)):
            args = (*self.base, 1, key, value)
            token = mc.move(*args, None, False)["token"]
            with self.assertRaises(ValueError):
                mc.move(*args, "wrong", True)
            result = mc.move(*args, token, True)
            self.assertTrue(result["verified"])
            self.assertEqual(result["after_raw"], raw)
        self.assertEqual(calls, [(1, 11264), (1, -15), (1, -5)])
        self.assertEqual(result["result"], "already_set")

    def test_no_retry_with_only_header_echo(self):
        calls = []

        def encoder(slot, change):
            calls.append(change)
            self.row["pan_raw"] += change
            return 0

        self.surface.api.mcu_turn = encoder
        args = (*self.base, 1, "pan", -10)
        token = mc.move(*args, None, False)["token"]
        with patch.object(mc.time, "monotonic", side_effect=[0, 3]):
            result = mc.move(*args, token, True)
        self.assertFalse(result["verified"])
        self.assertEqual(calls, [-10])

    def test_stale_bank_selection_and_label(self):
        args = (*self.base, 1, "pan", -10)
        token = mc.move(*args, None, False)["token"]
        self.first["upper"]["value"] = "Kt"
        with self.assertRaises(ValueError):
            mc.move(*args, token, True)
        self.assertEqual(mc.move(*args, None, False)["binding"], "selected")
        self.state["selected"] = [20]
        with self.assertRaises(ValueError):
            mc.move(*args, None, False)
        self.first["upper"]["value"] = "Kit"
        self.first["lower"]["value"] = "+3"
        with self.assertRaises(ValueError):
            mc.move(*args, None, False)

    def test_view_and_editor_permission(self):
        self.data["assignment"] = "PL."
        self.leds["plugin"] = dict(value="on")
        self.first["upper"]["value"] = "Ins1Pl "
        self.first["lower"]["value"] = "--"
        with self.assertRaises(ValueError):
            mc.navigate(*self.base, "open_effect", 1, "--", True, None, False)
        self.first["lower"]["value"] = "Comprs "
        args = (*self.base, "open_effect", 1, "Comprs", False)
        plan = mc.navigate(*args, None, False)
        with self.assertRaises(ValueError):
            mc.navigate(*args, plan["token"], True)
        with self.assertRaises(ValueError):
            mc.navigate(*self.base, "bank_previous", None, None, False, None, False)
        self.data["assignment"] = "P1."
        self.leds["zoom"]["value"] = "on"
        with self.assertRaises(ValueError):
            mc.navigate(*self.base, "next", None, None, False, None, False)

    def test_caption_and_overlay(self):
        def display(text):
            return dict(
                assignment="P2.", slots=[dict(upper=dict(value=text[i : i + 7])) for i in range(0, 56, 7)]
            )

        def caption(name):
            return mc.page_caption(display(name), self.strip, "P2.")

        self.assertEqual(caption('Track 19 "Kit" Ins.2 "Compressor (s/s)"'), "Compressor (s/s)")
        for name in (
            'Track 19 "Kit" Ins.2 "Comp',
            'Track 19 "Kit" Ins.1 "Comp"',
            'Track 9 "Kit" Ins.2 "Comp"',
        ):
            with self.assertRaises(ValueError):
                caption(name)
        old = display("CirTyp ComThr Ratio  Attack Rel    AutRel Gain   AutGai")
        new = display("CirTyp Compressor Threshold Rel    AutRel Gain   AutGai")
        self.assertEqual(mc.overlay(old, new, 2)["upper"], "Compressor Threshold")
        self.assertIsNone(mc.overlay(old, new, 6))

    def test_single_turn_and_bound_signature(self):
        self.data["assignment"] = "P1."
        self.first["upper"]["value"] = "ComThr "
        self.first["lower"]["value"] = "-23.0"
        calls = []

        def encoder(slot, steps):
            calls.append(steps)
            self.first["lower"]["value"] = "-22.0"
            return 0

        self.surface.api.mcu_turn = encoder

        def capture(*args):
            return dict(
                context_key="demo",
                strip=self.strip.model_dump(),
                plugin="Compressor",
                assignment="P1.",
                parameters=[dict(label=k, value=v) for k, v in zip(*mc.lines(self.data))],
            )

        with patch.object(mc, "capture_page", side_effect=capture):
            wrong = dict(capture(), strip=dict(number=1))
            for page in [wrong, capture()]:
                args = (*self.base, 1, mc.page_key(page), 2)
                plan = mc.turn(*args, None, False)
                if page == wrong:
                    with self.assertRaises(ValueError):
                        mc.turn(*args, plan["token"], True)
                    self.assertFalse(calls)
                else:
                    res = mc.turn(*args, plan["token"], True)
                    self.assertTrue(res["verified"])
                    self.assertEqual(res["after"], "-22.0")
                    self.assertEqual(calls, [2])

    def test_never_repeat_editor_close_on_timeout(self):
        from unittest.mock import Mock

        req = Mock(side_effect=RuntimeError("Logic timed out."))
        with self.assertRaises(RuntimeError):
            mc.finish_editor(req, self.strip)
        req.assert_called_once()


if __name__ == "__main__":
    unittest.main()
