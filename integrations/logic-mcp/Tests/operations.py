"""Musical operations against a stand-in for Logic 11 that has the habits seen on 2026-12-23. No network, no Logic."""
import copy
import math
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from netremote import operations as op, pattern

BAR, STEP = 3840, 240
P = pattern.P


class Session:
    peer, alive = "Logic", True

    def __init__(self, logic):
        self.logic, self.events = logic, []

    @property
    def faders(self):
        return {str(100 + i): dict(vL=t["volume"] * (127 << 24), m=t["mute"], s=t["solo"])
                for i, t in enumerate(self.logic.tracks)}

    @property
    def last(self):
        l = self.logic
        return {"/undoLabel": l.label, "/signatureList": [{"barLen": BAR * op.TICK}], "/logicClock/songLength": {"startClock": 9 * BAR * op.TICK, "endClock": 200 * BAR * op.TICK},
                "/markerList": l.markers, "/ati": {"BgTrackInfoTrackUUIDKey": [t["id"].lower() for t in l.tracks], "BgTrackInfoTrackIDKey": list(range(1, len(l.tracks) + 1)),
                                                   "tn": list(range(1, len(l.tracks) + 1)),
                                                   "n": [{"name": t["name"], "gindex": 100 + i} for i, t in enumerate(l.tracks)]}, **l.bank()}

    def say(self, address, x):
        mark = len(self.events)
        if address == op.SELECT_TRACK:
            self.logic.pick(x - 1)
        elif address == "/keyCommand/actionNum":
            self.logic.act(x)
        elif address.startswith(op.STRIP):
            self.logic.touch(address, x)
        else:
            raise AssertionError(f"{address} is not a message Logic was seen to understand")
        return mark

    def since(self, mark):
        return self.events[mark:]


class Logic:
    """Tracks with regions (start, length in ticks), notes (time, pitch, velocity) in them, an area with the focus and an Undo stack."""

    def __init__(self):
        self.tracks = [self.track("A", "Drums", [(0, 2 * BAR)], [(2, 36, 100), (485, 38, 90), (965, 36, 80)]), self.track("B", "Bass", [(BAR, BAR)], [(BAR + 5, 40, 70)]),
                       self.track("C", "Vocal", [(0, BAR), (4 * BAR, BAR), (9 * BAR, BAR)], None)]
        self.label, self.past, self.markers, self.on, self.at = "Undo Mine", [], [], set(), 0
        self.focus, self.lie, self.asks, self.sent, self.shift, self.lost = 0, None, None, [], 0, False
        self.stuck, self.deaf, self.roll, self.answered, self.long = False, False, False, [], {}
        self.partly = False  # not all notes fit into a pattern: Logic asks
        self.tempo = 0  # how much longer audio gets in ticks where it is moved to
        self.session = Session(self)

    @staticmethod
    def track(uid, name, regions, notes):
        return dict(id=uid, name=name, regions=regions, notes=notes, loop=False, grid=0, up=0, pattern=False, volume=70 / 127, pan=64 / 127, mute=0, solo=0)

    # ---- what Remote offers

    def need(self):
        return self.session

    def state(self):
        return dict(selected=dict(number=self.at + 1, name=self.tracks[self.at]["name"]), playing=False, recording=False, redo="Can’t Redo", undo=self.label, tracks=len(self.tracks))

    def question(self, mark=0):
        return None

    def decline(self):
        self.answered.append("Cancel")
        return "Cancel"

    def agree(self):
        self.answered.append("OK")
        return "OK"

    def bank(self):
        """Two strips here instead of eleven; they follow the selected track."""
        first, shown = self.at // 2 * 2, {op.STRIP + "soloactive": int(any(t["solo"] for t in self.tracks))}
        for n, t in enumerate(self.tracks[first:first + 2], 1):
            shown.update({op.STRIP + k: v for k, v in {f"select/{n}": int(first + n - 1 == self.at), f"track#{n}": str(first + n), f"mute/{n}": t["mute"], f"solo/{n}": t["solo"], f"volume/volume{n}": t["volume"],
                          f"volume/pan{n}": t["pan"], f"level{n}": f"{40 * math.log10(t['volume'] * 127 / 90):+.1f} dB".replace(".", ","), f"panval{n}": str(round(t["pan"] * 127) - 64)}.items()})
        return shown

    def touch(self, address, x):
        what, n = re.fullmatch(re.escape(op.STRIP) + r"(?:volume/)?(volume|pan|mute/|solo/)(\d+)", address).groups()
        i, what = self.at // 2 * 2 + int(n) - 1, what.strip("/")
        if not self.deaf:
            self.tracks[i][what] = x
            key, scale = {"volume": ("vL", 127 << 24), "mute": ("m", 1), "solo": ("s", 1)}.get(what, ("", 0))
            self.session.events += [(op.FADERS, {"t": 0, "g": {str(100 + i): {key: x * scale}}})] if key else []

    def arrangement(self):
        return [dict(track=i + 1, name=t["name"], track_uuid=t["id"], row=i + 1, regions=[
            dict(start=a * op.TICK, length=b * op.TICK, loop=t["loop"], selected=(t["id"], j) in self.on, bar=a / BAR + 1, bars=b / BAR) for j, (a, b) in enumerate(t["regions"])]) for i, t in enumerate(self.tracks)]

    def send(self, number, wait=None):
        mark = len(self.session.events)
        self.session.say("/keyCommand/actionNum", number)
        refused = next((x["AlertText"] for a, x in self.session.since(mark) if a == "/keyCommandAlert"), None)
        return dict(taken=not refused, **(dict(refused=refused) if refused else {}), **(dict(dialog=self.asks) if self.asks and number == 2351 else {}),
                    **(dict(dialog=dict(AlertText="Not all MIDI Region events could be converted to Pattern Region steps.")) if self.partly and number == op.TO_PATTERN else {}))

    # ---- what it does

    def pick(self, i):
        self.at, self.on = i, {(self.tracks[i]["id"], j) for j in range(len(self.tracks[i]["regions"]))}

    def edit(self, label):
        if label == self.label == "Undo Nudge":
            return  # nudges in a row are one step to Undo
        self.past.append((self.label, copy.deepcopy(self.tracks), list(self.markers)))
        self.label = label

    def act(self, n):
        self.sent.append(n)
        me = self.tracks[self.at]
        mine = sorted(j for u, j in self.on if u == me["id"])
        if n == op.TURN:
            self.focus = (self.focus + 1) % 3 if not self.stuck else 1
        elif self.roll and self.focus == 2 and n in (op.DESELECT, op.ALL_OF_TRACK, op.NEXT_REGION):  # these are about its notes there
            pass
        elif n == op.DESELECT:
            self.on = set()
        elif n == op.ALL_OF_TRACK:
            self.pick(self.at)
        elif n == op.NEXT_REGION:
            self.on = {(me["id"], mine[-1] + 1 if mine else 0)}
        elif n == op.UNDO:
            if not self.lost:
                self.label, self.tracks, self.markers = self.past.pop()
                self.at = min(self.at, len(self.tracks) - 1)
        elif self.focus and not (self.roll and self.focus == 2 and n == op.TO_PATTERN):  # another area has the focus: taken, and nothing happens
            pass
        elif n == self.lie:  # a name in the Undo menu, and nothing else
            self.edit("Undo Lie")
        elif n == 2351:
            self.edit("Undo Create Track")
            self.tracks.insert(self.at + 1, dict(copy.deepcopy(me), id=f"N{len(self.past)}"))
            self.pick(self.at + 1)
        elif n == 765:
            self.edit("Undo Delete")
            me["regions"] = [r for j, r in enumerate(me["regions"]) if j not in mine]
            self.on = set()
        elif n in op.GRIDS.values():
            self.edit("Undo Quantize Parameter Change")
            me["grid"] = {2754: 240, 2759: 320, 2783: 0}[n]
            if me["notes"] is None:
                me["regions"] = [(a, b + 100) for a, b in me["regions"]]
        elif n in op.TRANSPOSE.values():
            self.edit("Undo Transpose")
            me["up"] += next(k for k, v in op.TRANSPOSE.items() if v == n)
        elif n == op.APPLY:
            self.edit("Undo Normalize")
            me["notes"], me["up"] = [(t, p + (0 if me["name"] == "Drums" else me["up"]), v) for t, p, v in me["notes"]], 0
        elif n == op.TO_PATTERN:
            if me["notes"] is None:
                self.session.events += [("/keyCommandBeep", 0), ("/keyCommandAlert", {"AlertText": "Command not available because there are no MIDI regions selected."})]
                return
            self.edit("Undo Convert to Pattern Region")
            me["pattern"] = True
        elif n in (367, 368):
            self.edit("Undo Nudge")
            me["regions"] = [(a + (1 if n == 367 else -1), b + self.tempo * (1 if n == 367 else -1) * (me["notes"] is None)) for a, b in me["regions"]]
        elif n in (373, 374, 371, 372):
            self.edit("Undo Nudge")
            by = {373: BAR, 374: -BAR, 371: 960, 372: -960}[n] + self.shift
            me["regions"] = [(a + by, b + self.tempo * (me["notes"] is None)) for a, b in me["regions"]]
        elif n == 2276:
            self.edit("Undo Repeat")
            a, b = me["regions"][mine[-1]]
            me["regions"].append((a + b, b))
        elif n == 111:
            self.edit("Undo Loop Parameter Change")
            if me["notes"] is None:
                me["regions"] = [(a, 1000 * b) for a, b in me["regions"]]
            else:
                me["loop"] = True
        elif n == 1191:
            self.edit("Undo Markers from Regions")
            self.markers = self.markers + [dict(start=(a + 9 * BAR) * op.TICK, end=(a + b + 9 * BAR) * op.TICK) for a, b in me["regions"]]

    def fetch(self, session):
        """The one selected piece as a pattern: sixteenths, and how late each note is in steps."""
        me = self.tracks[self.at]
        assert me["pattern"] and len(self.on) == 1
        a, b = me["regions"][next(iter(self.on))[1]]
        rows = {}
        for t, p, v in me["notes"]:
            t = round(t / me["grid"]) * me["grid"] if me["grid"] else t
            if a <= t < a + b:
                i = round((t - a) / STEP)
                row = rows.setdefault(p, [{} for _ in range(b // STEP)])
                ties, rest = divmod(self.long.get(p, 120), STEP)
                row[i] = {P + "StepEnabledKey": True, "propertyNodeKey": {P + "VelocityKey": v, P + "StartOffsetKey": (t - a) / STEP - i, P + "NoteLengthKey": rest / STEP}}
                for tied in row[i:i + ties]:
                    tied[P + "TieEnabledKey"] = True
        return {pattern.DATA: {P + "RowsKey": [{P + "NoteIDKey": p << 8 | 0x90, P + "StepsKey": s} for p, s in rows.items()] + [{P + "StepsKey": [{} for _ in range(b // STEP)]}]}}, "x"


class Operations(unittest.TestCase):
    def setUp(self):
        self.logic = Logic()
        self.start = copy.deepcopy(self.logic.tracks)
        clock = iter(range(10 ** 9))
        for target, new in ((op.time, dict(sleep=lambda s: None, monotonic=lambda: next(clock) / 20)), (pattern, dict(fetch=self.logic.fetch))):
            patcher = patch.multiple(target, **new)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_(self, who, *steps):
        op.plan(self.logic, [who], list(steps))
        return op.run(self.logic, [who], list(steps))

    def as_before(self):
        self.assertEqual((self.logic.tracks, self.logic.label), (self.start, "Undo Mine"))

    def test_drums_to_a_new_track_and_the_copy_quantized(self):
        self.logic.focus = 1  # the command works two areas further on
        done = self.run_("A", dict(do="duplicate"), dict(do="quantize", grid="1/16"))
        self.assertTrue(done["applied"] and done["verified"], done)
        self.assertIn("3 notes read back: 3 were off the grid", done["tracks"][0]["steps"][1]["proof"])
        self.assertEqual([(t["name"], t["grid"], t["pattern"]) for t in self.logic.tracks[:2]], [("Drums", 0, False), ("Drums", 240, False)])
        self.assertTrue(op.take_back(self.logic)["restored"])
        self.as_before()

    def test_triplets_are_a_third_of_a_step_away(self):
        self.assertTrue(self.run_("A", dict(do="quantize", grid="1/8T"))["verified"])

    def test_a_chain_on_the_copy(self):
        done = self.run_("B", dict(do="duplicate"), dict(do="transpose", semitones=-13), dict(do="move", bar=1, beat=-1), dict(do="repeat", times=2), dict(do="loop"), dict(do="markers"))
        self.assertTrue(done["verified"], done)
        copy_ = self.logic.tracks[2]
        self.assertEqual((copy_["regions"], copy_["up"], copy_["notes"]), ([(2 * BAR - 960 + i * BAR, BAR) for i in range(3)], -13, self.start[1]["notes"]))
        self.assertEqual((len(self.logic.markers), self.logic.tracks[1]), (3, self.start[1]))

    def test_steps_of_one_name_are_told_apart(self):
        """Two transpositions, or one after the user's own: the undo name does not change, and no region moves."""
        self.logic.label = "Undo Transpose"
        done = self.run_("B", dict(do="transpose", semitones=3))
        self.assertTrue(done["verified"], done)
        self.assertEqual(self.logic.tracks[1]["up"], 3)
        self.assertEqual(self.logic.sent.count(op.TRANSPOSE[1]), 3)
        self.assertTrue(op.take_back(self.logic)["restored"])
        self.assertEqual((self.logic.tracks, self.logic.label), (self.start, "Undo Transpose"))

    def test_an_open_piano_roll_with_the_focus(self):
        self.logic.roll, self.logic.focus = True, 2
        done = self.run_("A", dict(do="duplicate"), dict(do="quantize", grid="1/16"))
        self.assertTrue(done["verified"], done)
        self.logic.focus = 2
        self.assertTrue(op.take_back(self.logic)["restored"])
        self.logic.focus = 2
        self.assertTrue(self.run_("C", dict(do="duplicate", bars=[4, 8]))["verified"])

    def test_the_notes_of_a_track_with_their_lengths(self):
        self.logic.long = {38: 960 + 60}
        preview, _ = op.look(self.logic, "A")
        self.assertEqual((preview["regions"], "redo_notice" in preview, self.logic.sent), (1, False, []))
        got = op.read_notes(self.logic, "A")
        self.assertTrue(got["read"] and got["restored"], got)
        self.assertEqual([dict(zip(got["columns"], n)) for n in got["notes"]][1], dict(bar=1, beat=1, tick=485.0, project_tick=485.0, pitch=38, name="D1", velocity=90, length_ticks=1020))
        self.assertEqual([(n[0], n[1], n[2], n[7]) for n in got["notes"]], [(1, 1, 2.0, 120), (1, 1, 485.0, 1020), (1, 2, 5.0, 120)])
        self.as_before()
        self.assertEqual([op.read_notes(self.logic, "B", bars)["total"] for bars in ([1, 2], [2, 3])], [0, 1])
        page = op.read_notes(self.logic, "A", None, 2, 1)
        self.assertEqual((page["total"], len(page["notes"]), page["notes"][0][4]), (3, 1, 36))
        self.as_before()

    def test_audio_follows_the_tempo_where_it_is_moved(self):
        self.logic.tempo = 3
        moved = self.run_("C", dict(do="move", bar=1))
        self.assertTrue(moved["verified"], moved)
        self.assertIn("keeps its length in seconds", moved["tracks"][0]["steps"][0]["proof"])
        self.assertTrue(op.take_back(self.logic)["restored"])
        self.as_before()
        self.logic.tempo = 0.1 * BAR
        self.assertIn("something else", self.run_("C", dict(do="move", bar=1))["stopped"])
        self.as_before()

    def test_reading_notes_moves_no_region_unless_the_undo_name_is_taken(self):
        op.read_notes(self.logic, "A")
        self.assertFalse({367, 368} & set(self.logic.sent))
        self.logic.label = "Undo Convert to Pattern Region"
        got = op.read_notes(self.logic, "A")
        self.assertTrue(got["read"] and got["restored"], got)
        self.assertEqual((got["total"], self.logic.tracks, self.logic.label), (3, self.start, "Undo Convert to Pattern Region"))

    def test_notes_of_which_some_do_not_fit(self):
        self.assertTrue(op.read_notes(self.logic, "A")["complete"])
        self.logic.partly = True
        got = op.read_notes(self.logic, "A")
        self.assertEqual((got["read"], got["restored"], got["complete"], got["total"], self.logic.answered), (True, True, False, 3, ["OK"]))
        self.assertIn("not all events", got["missing"])
        self.as_before()
        done = self.run_("A", dict(do="quantize", grid="1/16"))  # as a proof that is not enough
        self.assertEqual((done["applied"], done["restored"], self.logic.answered[-1]), (False, True, "Cancel"))
        self.as_before()

    def test_notes_that_cannot_be_read(self):
        audio = op.read_notes(self.logic, "C")
        self.assertEqual((audio["read"], audio["restored"]), (False, True))
        self.assertIn("audio", audio["stopped"])
        self.as_before()
        self.logic.sent.clear()
        with patch.object(Session, "last", property(lambda s: {"/signatureList": [{"barLen": 1}, {"barLen": 2}]})), self.assertRaises(ValueError):
            op.look(self.logic, "A", [1, 2])
        self.assertEqual(self.logic.sent, [])
        self.logic.lost = True
        broken = op.read_notes(self.logic, "A")
        self.assertFalse(broken["restored"])
        self.assertIn("NOT as it was", broken["warning"])

    def test_only_the_regions_of_some_bars(self):
        done = self.run_("C", dict(do="duplicate", bars=[4, 8]), dict(do="loop"))
        self.assertTrue(done["verified"], done)
        self.assertEqual((self.logic.tracks[3]["regions"], self.logic.tracks[2]), ([(4 * BAR, 1000 * BAR)], self.start[2]))

    def test_a_name_in_the_undo_menu_is_not_enough(self):
        self.logic.lie = 2351
        done = self.run_("A", dict(do="duplicate"))
        self.assertEqual((done["applied"], done["restored"]), (False, True))
        self.assertIn("something else", done["stopped"])
        self.as_before()

    def test_one_wrong_step_takes_back_all_of_it(self):
        self.logic.shift = 7
        done = self.run_("B", dict(do="duplicate"), dict(do="quantize", grid="1/16"), dict(do="move", bar=1))
        self.assertEqual((done["applied"], done["verified"], done["restored"]), (False, False, True))
        self.as_before()

    def test_notes_that_did_not_move_are_noticed(self):
        done = self.run_("A", dict(do="duplicate"), dict(do="transpose", semitones=12))
        self.assertIn("No Transpose", done["stopped"])
        self.as_before()

    def test_audio_is_not_stretched_unasked(self):
        self.assertIn("holds audio", self.run_("C", dict(do="quantize", grid="1/16"))["stopped"])
        self.as_before()
        done = self.run_("C", dict(do="quantize", grid="1/16", audio=True))
        self.assertEqual((done["applied"], done["verified"]), (True, False))
        self.assertIn("NOT PROVEN", done["tracks"][0]["steps"][0]["proof"])

    def test_nothing_is_done_when_no_area_takes_it(self):
        self.logic.focus, self.logic.stuck = 1, True
        done = self.run_("A", dict(do="duplicate"))
        self.assertIn("nothing changed", done["stopped"])
        self.assertEqual(self.logic.sent.count(761), 0)  # nothing of ours is there to undo
        self.as_before()

    def test_an_undo_that_fails_is_said_aloud(self):
        self.logic.shift = 7
        real = self.logic.act

        def act(n):
            self.logic.lost = n == op.UNDO
            real(n)

        with patch.object(self.logic, "act", act):
            done = self.run_("B", dict(do="move", bar=1))
        self.assertFalse(done["restored"])
        self.assertIn("NOT as it was", done["warning"])

    def test_a_dialog_stops_it(self):
        self.logic.asks = {"AlertText": "Really?"}
        done = self.run_("A", dict(do="duplicate"))
        self.assertIn("asking its user", done["stopped"])
        self.assertIn("answered with 'Cancel'", done["stopped"])  # an open question would keep the rest from being taken back
        self.assertEqual((done["restored"], self.logic.answered), (True, ["Cancel"]))
        self.as_before()

    def test_the_strip_of_the_copy_is_set_and_put_back(self):
        done = self.run_("C", dict(do="duplicate"), dict(do="volume", db=-6), dict(do="pan", to=-20), dict(do="mute"), dict(do="mute", on=False), dict(do="solo"))
        self.assertTrue(done["verified"], done)
        self.assertEqual([s["proof"] for s in done["tracks"][0]["steps"][1:3]], ["The strip reads -6,0 dB.", "The strip reads -20."])
        self.assertEqual((self.logic.tracks[:3], self.logic.tracks[3]["solo"], self.logic.tracks[3]["mute"]), (self.start, 1, 0))
        self.assertTrue(op.take_back(self.logic)["restored"])
        self.as_before()

    def test_a_fader_of_the_users_own_track_goes_back_without_undo(self):
        self.logic.tracks[0]["regions"] = []  # a strip needs no regions
        self.start = copy.deepcopy(self.logic.tracks)
        self.assertTrue(self.run_("A", dict(do="volume", db=0), dict(do="volume", db=3.5))["verified"])
        self.assertAlmostEqual(self.logic.tracks[0]["volume"], 110.1 / 127, 3)
        self.assertTrue(op.take_back(self.logic)["restored"])
        self.assertNotIn(op.UNDO, self.logic.sent)
        self.as_before()

    def test_a_fader_moved_since_is_left_alone(self):
        self.run_("B", dict(do="volume", db=-3))
        self.logic.tracks[1]["volume"] = 0.3
        with self.assertRaisesRegex(ValueError, "volume of 'Bass' was changed"):
            op.take_back(self.logic)
        self.assertEqual(self.logic.tracks[1]["volume"], 0.3)

    def test_a_strip_that_does_not_move_is_noticed(self):
        self.logic.deaf = True
        done = self.run_("B", dict(do="move", bar=1), dict(do="mute"))
        self.assertIn("does not show it", done["stopped"])
        self.assertTrue(done["restored"])
        self.as_before()

    def test_preview_follows_only_the_requested_controls_without_selecting(self):
        def proof():
            return op.plan(self.logic, ["B"], [dict(do="volume", db=-6)])[1]
        start = proof()
        self.logic.tracks[0]["volume"] = 0.3
        self.logic.tracks[1]["pan"] = 0.3
        self.assertEqual(proof(), start)
        self.logic.tracks[1]["volume"] = 0.2
        self.assertNotEqual(proof(), start)
        self.assertEqual((self.logic.sent, self.logic.at), ([], 0))

    def test_failed_mute_preserves_a_manual_fader_change(self):
        original = self.logic.touch
        def touch(address, value):
            if "/mute/" in address:
                self.logic.tracks[0]["volume"] = 0.21
                return
            original(address, value)
        with patch.object(self.logic, "touch", touch):
            done = self.run_("A", dict(do="volume", db=-6), dict(do="mute"))
        self.assertFalse(done["restored"])
        self.assertIn("volume", done["warning"])
        self.assertEqual(self.logic.tracks[0]["volume"], 0.21)

    def test_a_mute_is_not_judged_while_something_is_soloed(self):
        self.logic.tracks[2]["solo"] = 1
        self.assertIn("soloed", self.run_("A", dict(do="mute"))["stopped"])

    def test_take_back_leaves_the_users_work_alone(self):
        self.run_("A", dict(do="duplicate"))
        self.logic.edit("Undo Something of the user")
        with self.assertRaisesRegex(ValueError, "has changed since"):
            op.take_back(self.logic)

    def test_what_is_not_understood_is_refused_before_anything_is_sent(self):
        for bad in ([], [dict(do="quit")], [dict(do="quantize", grid="1/5")], [dict(do="move")], [dict(do="move", bar=99)], [dict(do="transpose", semitones=0)], [dict(do="loop", x=1)], [dict(do="duplicate", bars=[8, 4])],
                    [dict(do="volume", db=12)], [dict(do="volume", db=True)], [dict(do="pan", to=64)], [dict(do="mute", on=1)]):
            with self.assertRaises(ValueError, msg=bad):
                op.plan(self.logic, ["A"], bad)
        for who in (["Z"], [], ["A", "A"]):
            with self.assertRaises(ValueError, msg=who):
                op.plan(self.logic, who, [dict(do="loop")])
        self.assertEqual(self.logic.sent, [])


if __name__ == "__main__":
    unittest.main()
