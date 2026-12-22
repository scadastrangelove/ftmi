"""The network tools (netremote/) against a stand-in Logic: the real probe on both ends, the real wire format, no Logic.

    .venv/bin/python -I -B Tests/netremote.py        needs remote/build.sh
"""

import asyncio
import base64
import copy
import json
import os
from pathlib import Path
import plistlib
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inproc import key_commands as kc
from netremote import guide, inventory, pattern, session, tools

NAME = "scadasl FTMI (acceptor)"
TABLE = {
    "Global Commands": [[3, "Play"], [5, "Stop"], [760, "Quit"], [536, "Close Project without Saving"]],
    "Tracks": [[1796, "New Software Instrument Track"], [151, "Create Pattern Region/Cell"], [90, "Join Regions/Notes"], [2968, "Toggle Selected Step"], [2315, "Cycle Through Window Views"], [371, "Nudge Region/Event Position Right by Beat"], [1861, "New Bass Player SI Track"]],
    "Various Windows": [[761, "Undo"], [766, "Select All"], [765, "Delete"]],
}


BAR = 16492674416640


def region(bar, bars=4, select=False):
    return dict(start=(bar - 1) * BAR, length=bars * BAR, select=select, loopForever=False, colorIndex=1)


def contents():  # eight rows would only be more of the same
    P = pattern.P
    step = lambda: {P + "StepEnabledKey": False, P + "SkipEnabledKey": False, "propertyNodeKey": {}}
    row = lambda pitch: {P + "RowUUIDKey": str(pitch), P + "NoteIDKey": pitch << 8 | 0x90, P + "StepsKey": [step() for _ in range(16)], "propertyNodeKey": {P + "NoteKey": {P + "NoteKey": 60, P + "NoteTransposeKey": pitch - 60, P + "OctaveTransposeKey": 0}}}
    return {pattern.TYPE: 2, pattern.DATA: {P + "RowsKey": [row(64), row(62)], P + "TimeSignatureKey": b"\x04\x00\x00\x00", P + "LengthKey": 16}, pattern.ACTION: 0}


class FakeLogic:
    """Answers as the newer Logic was seen to on 2026-12-22."""

    def __init__(self):
        self.received, self.undo, self.tracks, self.writing = [], ["Undo Renaming"], 27, threading.Lock()
        self.lanes, self.past = [[region(1), region(9, 8)], []], []  # two tracks with a lane, of the three below
        self.editor, self.pattern = False, None
        self.process = subprocess.Popen([str(session.PROBE), "accept", "50", "-"], env=dict(os.environ, FTMI_PROTOCOL="9"),
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        threading.Thread(target=self.listen, daemon=True).start()
        threading.Thread(target=self.levels, daemon=True).start()

    def levels(self):  # as Logic does, all the time
        while self.process.poll() is None:
            time.sleep(0.3)
            try:
                self.push("/mixerLevels", [])
            except (OSError, ValueError):
                return

    def push(self, address, argument):
        with self.writing:
            try:
                text = json.dumps(argument)
            except TypeError:
                text = "=" + base64.b64encode(plistlib.dumps(argument)).decode()
            self.process.stdin.write(f"{address} {text}\n".encode())
            self.process.stdin.flush()

    def label(self, text):
        """A new name is pushed; the same one again is not."""
        if text != self.undo[-1]:
            self.push("/undoLabel", text)

    def listen(self):
        while len(head := self.process.stdout.read(13)) == 13:
            for address, argument in session.messages(self.process.stdout.read(struct.unpack("<dBI", head)[2])):
                if isinstance(argument, bytes):
                    argument = session._unarchive(argument)
                self.answer(address, argument)

    def answer(self, address, x):
        if address == "/jsonSupport":
            for a, v in (("/undoLabel", self.undo[-1]), ("/trackCount", 27), ("/cs/transport/play", 0), ("/cs/transport/record", 0), ("/sti", {"tn": 21, "n": "Vocal"}),
                         ("/ati", {"tn": [1, 2, 3], "n": [{"name": "Audio 1"}, {"name": "Vocal"}, {"name": "Stereo Out"}], "BgTrackInfoArrangeHiddenKey": [False, True, False], "BgTrackInfoHasArrangeKey": [True, True, False]}),
                         ("/signatureList", [{"barLen": BAR, "barNo": -10, "clock": 0}]), ("/logicClock/songLength", {"startClock": 10 * BAR}),
                         ("/mixer/plugins/audio/2", [{"pluginSlot": 0, "pluginLongName": "Compressor", "bypassed": False, "isInstrument": False}])):
                self.push(a, v)
        elif address == "/keyCommand/groupsQuery":
            self.push("/keyCommand/groupsResponse", [dict(groupName=g, commandCount=len(c)) for g, c in TABLE.items()])
        elif address == "/keyCommand/commandsQuery":
            self.push("/keyCommand/commandsResponse", dict(groupName=x["groupName"], bindingsArray=TABLE[x["groupName"]]))
        elif address == "/arrangeOverview/request":
            self.push("/arrangeOverview/arrangeRepresentation", self.lanes)
        elif address == pattern.OPEN:
            self.editor = x == "yes"
        elif address == pattern.ADDRESS and self.editor:  # Logic 11: not a word until the editor is open
            if x[pattern.TYPE] == 5:  # nothing selected: an empty pattern without a name
                self.push(pattern.ADDRESS, self.pattern or contents())
                self.push(pattern.ADDRESS, {pattern.TYPE: 15, pattern.P + "MessageRegionNameKey": "Beat" if self.pattern else ""})
            elif x[pattern.TYPE] == 2:
                threading.Timer(0.3, self.edit, [x]).start()
        elif address == "/keyCommand/actionNum":
            self.received.append(x)
            self.act(x)

    def edit(self, x):
        if self.editor and self.pattern:  # closed meanwhile: the edit is dropped without a word
            self.pattern = x

    def do(self, text, tracks=0):
        self.past.append(copy.deepcopy(self.lanes))
        self.label(text)
        self.undo.append(text)
        if tracks:
            self.tracks += tracks
            self.push("/trackCount", self.tracks)

    def act(self, number):
        if number in (3, 5):
            self.push("/cs/transport/play", int(number == 3))
        elif number == 1796:  # as the newer Logic does it: old news at once, the count, and the name well after that
            self.push("/cs/transport/play", 0)
            self.push("/undoLabel", self.undo[-1])
            time.sleep(0.5)
            self.tracks += 2
            self.push("/trackCount", self.tracks)
            time.sleep(1.0)
            self.do("Undo Create Track")
        elif number == 1861:  # the trial notice of 2026-12-22: gone at once, the track after it
            self.push("/showAlert", {"AlertTitle": "Logic Pro Trial"})
            self.push("/dismissAlert", 0)
            time.sleep(0.9)
            self.do("Undo Create Track", 2)
        elif number == 765:  # a question that waits for its answer
            self.push("/showAlert", {"AlertTitle": "Delete?", "AlertText": "There are regions.", "Buttons": ["Delete", "Cancel"]})
        elif number == 151:
            self.do("Undo Insert")
            self.lanes[1].append(region(5, select=True))
            self.pattern = contents()
        elif number == 371:
            self.do("Undo Nudge")
            for lane in self.lanes:
                for r in lane:
                    r["start"] += BAR // 4 * r["select"]
        elif number == 766:
            for lane in self.lanes:
                for r in lane:
                    r["select"] = True
        elif number == 2968:
            self.do("Undo Edit mode value changed")
        elif number == 90:
            self.do("Undo Join", -2)
        elif number == 761:
            gone = self.undo.pop()
            self.lanes = self.past.pop()
            if gone != self.undo[-1]:
                self.push("/undoLabel", self.undo[-1])
            back = {"Undo Create Track": -2, "Undo Join": 1}.get(gone, 0)  # one of the two tracks Join took stays away
            if back:
                self.tracks += back
                self.push("/trackCount", self.tracks)
        elif number == 2315:
            self.push("/keyCommandBeep", 0)
            self.push("/keyCommandAlert", {"AlertText": "Command not available because there is no key focus window.", "DefaultButton": "OK"})

    def close(self):
        self.process.kill()
        self.process.wait()
        for pipe in (self.process.stdin, self.process.stdout):
            try:
                pipe.close()
            except OSError:
                pass


class InventoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "status.tsv"

    def test_the_stored_findings_name_real_commands_and_agree_with_the_bridge(self):
        for (version, route, number), entry in inventory.statuses(inventory.SEED).items():
            self.assertEqual(inventory.names(version)[number], entry["name"])
            self.assertIn(entry["status"], inventory.MEANING)
        self.assertEqual(inventory.ready("10.6.2", "bridge", inventory.SEED), kc.VERIFIED)  # one truth for both
        self.assertEqual({n for (v, r, n), e in inventory.statuses(inventory.SEED).items() if r == "bridge" and e["status"] == "caution"}, set(kc.CAUTION))

    def test_what_is_new_renamed_and_gone(self):
        changes = inventory.inventory("protocol-9", limit=1)["changes"]
        self.assertEqual(changes, dict(new=172, renamed=97, gone=7))
        splitter = inventory.inventory("protocol-9", "Stem Splitter")["commands"][0]
        self.assertEqual((splitter["change"], splitter["network"]), ("new", "untested"))
        self.assertEqual(inventory.inventory("protocol-9", "698")["commands"][0]["was"], "Swap Left and Right Locators")
        self.assertIn("Copy as ReCycle Loop", [c["name"] for c in inventory.inventory("protocol-9", change="gone")["commands"]])
        blocked = inventory.inventory("protocol-9", status="blocked")["commands"]
        self.assertEqual({c["number"] for c in blocked}, set(kc.BLOCKED))
        self.assertIn("bridge", inventory.inventory("10.6.2", "Play")["commands"][0])
        self.assertNotIn("bridge", inventory.inventory("protocol-9", "Play")["commands"][0])

    def test_a_finding_is_not_talked_down(self):
        mark = lambda status, name="Play": inventory.mark("protocol-9", "network", 3, name, status, path=self.path)
        self.assertTrue(mark("refused"))
        self.assertTrue(mark("ready"))
        self.assertFalse(mark("refused"))  # a refusal is about the focus of the moment
        self.assertFalse(mark("accepted"))
        self.assertTrue(mark("caution"))
        self.assertFalse(mark("ready"))
        self.assertTrue(mark("refused", "Play Something Else"))  # another version's name under the number: a new command
        self.assertEqual(inventory.ready("protocol-9", "network", self.path), {})

    def test_what_this_mac_adds_goes_beside_what_ships(self):
        with patch.multiple(inventory, SEED=self.path, STATUS=self.path.parent / "own" / "status.tsv"):
            self.path.write_text("protocol-9\tnetwork\t3\tPlay\taccepted\t2026-12-22\t\n", encoding="utf-8")
            shipped = self.path.read_bytes()
            self.assertTrue(inventory.mark("protocol-9", "network", 3, "Play", "ready"))
            self.assertEqual(self.path.read_bytes(), shipped)
            self.assertEqual(inventory.statuses()["protocol-9", "network", 3]["status"], "ready")

    def test_a_warning_holds_in_every_version(self):
        inventory.mark("10.6.2", "bridge", 90, "Join Regions/Notes", "caution", "pitch bends stay", self.path)
        inventory.mark("protocol-9", "network", 90, "Join Regions/Notes", "ready", "label as before", self.path)
        entry = inventory.statuses(self.path)["protocol-9", "network", 90]
        self.assertEqual(entry["status"], "caution")
        self.assertIn("pitch bends stay", entry["note"])


class GuideTests(unittest.TestCase):
    def test_every_recipe_names_commands_that_exist_and_where_it_comes_from(self):
        known = {**inventory.names("10.6.2"), **inventory.names("protocol-9")}
        for recipe in guide.RECIPES:
            self.assertTrue(set(recipe["commands"]) <= set(known), recipe["title"])
            self.assertTrue(recipe.get("tested") or recipe.get("source"), recipe["title"])
        self.assertIn(90, kc.CAUTION)
        self.assertIn("pitch bends", next(r for r in guide.RECIPES if 90 in r["commands"])["watch"])

    def test_a_topic_finds_its_recipe(self):
        for topic, title in (("pattern steps", "Switch steps of a pattern"), ("undo a fader", "Undo a fader or a plug-in"), ("copy", "Copy and paste a region"), ("refused", "A command that should work is refused")):
            self.assertIn(title, [r["title"] for r in guide.guide(topic)["recipes"]], topic)
        self.assertEqual(len(guide.guide()["recipes"]), len(guide.RECIPES))
        self.assertEqual(guide.guide("weather")["recipes"], [])


class InstalledTests(unittest.TestCase):
    def test_the_probe_runs_from_outside_the_project_and_follows_its_builds(self):
        self.assertNotIn("Documents", session.INSTALLED.parts)
        with tempfile.TemporaryDirectory() as folder:
            built, place = Path(folder) / "built", Path(folder) / "new" / "mcprobe"
            with patch.object(session, "PROBE", built), patch.object(session, "INSTALLED", place):
                with self.assertRaises(session.RemoteError):
                    session.installed()
                for content in (b"one", b"two"):
                    built.write_bytes(content)
                    self.assertEqual(session.installed().read_bytes(), content)
                    self.assertTrue(os.access(place, os.X_OK))
                was = place.stat().st_ino
                session.installed()
                self.assertEqual(place.stat().st_ino, was)  # the same build is left alone, with its firewall rule
                self.assertEqual([p.name for p in place.parent.iterdir()], ["mcprobe"])


class WordsTests(unittest.TestCase):
    def test_row_identity_survives_repeated_numbers_and_missing_flags(self):
        rows = tools.track_rows({"tn": [3, -1, -1], "n": ["Bass", {"name": "Room"}, "Room"],
                                 "BgTrackInfoHasArrangeKey": [True, False, False]})
        self.assertEqual([r["row"] for r in rows], [1, 2, 3])
        self.assertIsNone(rows[2]["hidden"])
        self.assertFalse(rows[1]["has_arrange"])
        self.assertIsNone(tools.track_change(rows, rows))
        def tracks(ids):
            return tools.track_rows({"tn": list(range(1, len(ids) + 1)), "n": ["Room"] * len(ids),
                                     "BgTrackInfoTrackUUIDKey": ids})
        diff = tools.track_change(tracks(["A", "B"]), tracks(["A", "C", "B"]))
        self.assertEqual((diff["added"][0]["track_uuid"], diff["renumbered"]), ("C", 1))
        self.assertIsNone(tools.track_change(tracks(["B", "B"]), tracks(["B"])))

    def test_a_question_is_readable_whatever_its_text_is_wrapped_in(self):
        archive = plistlib.dumps({"$archiver": "NSKeyedArchiver", "$version": 100000, "$top": {"root": plistlib.UID(1)}, "$objects": [
            "$null", {"$class": plistlib.UID(3), "NSString": plistlib.UID(2), "NSAttributes": plistlib.UID(0)}, "Your trial ends in 50 days.", {"$classname": "NSAttributedString", "$classes": []}]}, fmt=plistlib.FMT_BINARY)
        self.assertEqual(session.words(archive), "Your trial ends in 50 days.")
        self.assertEqual(session.words(["Buy", "OK"]), ["Buy", "OK"])
        self.assertIsNone(session.words({"NSAttributes": {}}))


class RemoteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not session.PROBE.exists():
            raise unittest.SkipTest("run remote/build.sh first")
        cls.folder = tempfile.TemporaryDirectory()
        cls.stored = patch.multiple(inventory, SEED=Path(cls.folder.name) / "seed.tsv", STATUS=Path(cls.folder.name) / "own" / "status.tsv")
        cls.stored.start()
        cls.logic, cls.remote = FakeLogic(), tools.Remote()
        cls.remote.patience = 1.6
        time.sleep(0.8)
        cls.connected = cls.remote.connect(NAME, 20)

    @classmethod
    def tearDownClass(cls):
        cls.remote.disconnect()
        cls.logic.close()
        cls.stored.stop()
        cls.folder.cleanup()

    def setUp(self):
        self.logic.received.clear()

    def apply(self, call, *args, allow=()):
        rest = (allow,) if call.__name__ != "undo" else ()
        return call(*args, *rest, token=call(*args, *rest)["token"], apply=True)

    def test_1_connected_and_read(self):
        self.assertEqual((self.connected["version"], self.connected["commands"]), ("protocol-9", 14))
        self.assertEqual(self.connected["differs_from_table"], 0)
        state = self.remote.state()
        self.assertEqual((state["undo"], state["tracks"], state["selected"], state["playing"]), ("Undo Renaming", 27, {"number": 21, "name": "Vocal"}, False))
        server = FastMCP("test")
        with patch.object(tools, "remote", self.remote):
            names = tools.register(server, threading.RLock())
            self.assertEqual(sorted(t.name for t in asyncio.run(server.list_tools())), sorted(names))
            tracks = asyncio.run(server.call_tool("logic_remote_state", {"section": "tracks"}))[1]["tracks"]
            lanes = asyncio.run(server.call_tool("logic_remote_state", {"section": "regions"}))[1]
            with patch.dict(self.remote.session.last, {"/allTrackCount": 3, "/mixer/plugins/audio/4": []}):
                strips = asyncio.run(server.call_tool("logic_remote_state", {"section": "strips"}))[1]["strips"]
                self.assertEqual([s["strip"] for s in strips], [2])
        self.assertEqual(tracks[1], {"row": 2, "number": 2, "name": "Vocal", "hidden": True, "has_arrange": True, "track_uuid": None})
        self.assertEqual(lanes["tracks"][0]["row"], tracks[0]["row"])
        self.assertEqual((lanes["regions"], lanes["selected"], lanes["tracks"][0]["name"]), (2, 0, "Audio 1"))
        self.assertEqual([(r["bar"], r["bars"]) for r in lanes["tracks"][0]["regions"]], [(1.0, 4.0), (9.0, 8.0)])
        self.assertEqual(strips[0]["plugins"][0]["name"], "Compressor")
        self.assertEqual(self.logic.received, [])  # reading sends no command

    def test_2_what_does_not_go_out(self):
        self.assertIn("rules", self.connected)
        preview = self.remote.command("Play")
        self.assertEqual((preview["applied"], preview["missing_allow"]), (False, []))
        for query, allow, words in (("Quit", ["destructive"], "never sent"), ("536", ["irreversible", "destructive"], "never sent"), ("Delete", [], "destructive"),
                                    ("Undo", [], "logic_remote_undo"), ("No such command", [], "names 0")):
            with self.assertRaises(ValueError) as refused:
                self.apply(self.remote.command, query, allow=allow)
            self.assertIn(words, str(refused.exception))
        look = self.remote.command("Join Regions/Notes")  # read the preview, then name what it warns of
        self.assertEqual(look["missing_allow"], ["destructive"])
        self.assertTrue(self.remote.command("Join Regions/Notes", look["missing_allow"], look["token"], True)["taken"])
        self.apply(self.remote.undo)
        self.logic.tracks, self.logic.received[:] = 27, []
        self.logic.push("/trackCount", 27)
        time.sleep(0.3)
        with self.assertRaises(ValueError):  # a warning takes a look first
            self.remote.command("Delete", ["destructive"], apply=True)
        with self.assertRaises(ValueError):
            self.remote.command("Play", token="0" * 64, apply=True)
        self.assertEqual(self.logic.received, [])

    def test_3_commands_and_what_they_did(self):
        play = self.remote.command("Play", apply=True)  # nothing to warn of: at once
        self.assertEqual((play["taken"], play["effect"]["source"], play["effect"]["playing"]), (True, "transport", [False, True]))
        self.apply(self.remote.command, "5")
        refused = self.apply(self.remote.command, "2315")
        self.assertEqual((refused["taken"], refused["applied"]), (False, False))
        self.assertIn("no key focus window", refused["refused"])
        self.assertIn("locked", refused["hint"])
        quiet = self.apply(self.remote.command, "Select All")
        self.assertEqual((quiet["taken"], quiet["effect"]), (True, dict(changed=False, source="selection", selected=[0, 2])))
        again = self.apply(self.remote.command, "Select All")
        self.assertEqual((again["effect"]["changed"], again["selection"]), (None, dict(regions=2, tracks=["Audio 1"])))
        self.assertIn("notes, mixer and plug-ins are not seen", again["effect"]["why"])
        self.assertEqual(self.logic.received, [3, 5, 2315, 766, 766])
        look = self.remote.command("Join Regions/Notes")
        self.logic.lanes[0][0]["select"] = False  # the user clicks elsewhere meanwhile
        with self.assertRaises(ValueError):
            self.remote.command("Join Regions/Notes", ["destructive"], look["token"], True)
        nudge = self.apply(self.remote.command, "371")
        self.assertEqual((nudge["effect"]["changed"], nudge["lanes_after"]["regions"]), (True, 2))
        undone = self.apply(self.remote.undo)
        self.assertTrue(undone["verified"], undone.get("restore_checks"))
        row = self.remote.arrangement()[0]
        self.assertEqual(row["row"], 1)
        self.assertEqual(row["regions"][1]["bar"], 9.0)
        self.assertEqual(row["regions"][1]["project_tick"], 8 * 3840)
        self.logic.push("/undoLabel", self.logic.undo[-1])

    def test_3a_a_pattern_is_read_and_its_steps_switched(self):
        with self.assertRaises(ValueError) as none:
            self.remote.pattern()
        self.assertIn("No pattern region is selected", str(none.exception))
        self.apply(self.remote.command, "151")
        read = self.remote.pattern()
        self.assertEqual((read["region"], [(r["pitch"], r["steps"], r["on"]) for r in read["rows"]]), ("Beat", [(64, 16, []), (62, 16, [])]))
        look = self.remote.pattern(1, [1, 5, 9])
        self.assertEqual((look["before"], look["after"], look["applied"]), ([], [1, 5, 9], False))
        done = self.remote.pattern(1, [1, 5, 9], token=look["token"], apply=True)
        self.assertTrue(done["verified"])
        self.assertEqual([r["on"] for r in done["rows"]], [[1, 5, 9], []])
        self.assertEqual(self.logic.pattern[pattern.DATA][pattern.P + "TimeSignatureKey"], b"\x04\x00\x00\x00")  # what is not known here stays
        with self.assertRaises(ValueError):  # the pattern is another one by now
            self.remote.pattern(1, [1, 5, 9], token=look["token"], apply=True)
        look = self.remote.pattern(1, off=[5])
        self.assertEqual(self.remote.pattern(1, off=[5], token=look["token"], apply=True)["rows"][0]["on"], [1, 9])
        for row, on, off in ((3, [1], []), (1, [17], []), (1, [2], [2]), (None, [1], [])):
            with self.assertRaises(ValueError):
                self.remote.pattern(row, on, off)
        time.sleep(0.4)
        self.assertFalse(self.logic.editor)  # left as it was found
        self.apply(self.remote.undo)
        self.logic.pattern = None

    def test_4_undo_takes_back_ours_and_stops_there(self):
        self.assertFalse(self.remote.undo()["possible"])
        for query in ("1796", "151", "2968", "2968"):  # the last one has the name of the one before: nothing is pushed
            last = self.apply(self.remote.command, query)
        self.assertIsNone(last["effect"]["changed"])
        steps = [self.apply(self.remote.undo) for _ in range(4)]
        self.assertEqual([s["back_to_the_start"] for s in steps], [False, False, False, True])
        self.assertEqual((self.logic.undo, self.logic.tracks), (["Undo Renaming"], 27))
        with self.assertRaises(ValueError):
            self.remote.undo(apply=True)
        self.apply(self.remote.command, "151")
        self.logic.do("Undo Something of the user")
        time.sleep(0.4)
        self.logic.received.clear()
        self.assertFalse(self.remote.undo()["possible"])  # theirs is on top of ours
        with self.assertRaises(ValueError) as refused:
            self.remote.undo(apply=True)
        self.assertIn("not one sent from here", str(refused.exception))
        self.assertEqual(self.logic.received, [])
        self.logic.undo, self.logic.past = ["Undo Renaming"], []
        self.logic.push("/undoLabel", "Undo Renaming")
        time.sleep(0.4)

    def test_5_findings_gather_by_use(self):
        inventory.STATUS.unlink(missing_ok=True)
        status = lambda number: inventory.statuses().get(("protocol-9", "network", number), {}).get("status")
        self.assertEqual(self.remote.command("1796", apply=True)["status"], "untested")  # no obstacle
        self.assertEqual(status(1796), "seen")
        self.apply(self.remote.undo)
        self.assertEqual(status(1796), "ready")
        for query, found in (("3", "ready"), ("5", "ready"), ("2315", "refused"), ("766", "ready")):
            self.remote.command(query, apply=True)
            self.assertEqual(status(int(query)), found, query)
        self.apply(self.remote.command, "Join Regions/Notes", allow=["destructive"])
        self.apply(self.remote.undo)
        self.assertEqual(status(90), "caution")  # one track stayed away
        self.assertEqual(inventory.ready("protocol-9", "network"), {1796: "New Software Instrument Track", 3: "Play", 5: "Stop", 766: "Select All"})

    def test_5a_a_notice_that_passes_and_a_question_that_stays(self):
        flash = self.remote.command("1861", apply=True)
        self.assertEqual((flash["effect"]["changed"], "dialog" in flash), (True, False))
        self.apply(self.remote.undo)
        asks = self.apply(self.remote.command, "Delete", allow=["destructive"])
        self.assertEqual((asks["dialog"]["AlertText"], asks["dialog"]["Buttons"]), ("There are regions.", ["Delete", "Cancel"]))
        self.assertNotIn(765, {n for (v, r, n) in inventory.statuses()})
        self.logic.received.clear()
        with self.assertRaises(ValueError) as waiting:
            self.remote.command("Play", apply=True)
        self.assertIn("asking its user", str(waiting.exception))
        self.assertEqual(self.logic.received, [])
        self.logic.push("/dismissAlert", 0)
        time.sleep(0.4)
        self.assertTrue(self.remote.command("Stop", apply=True)["taken"])

    def test_5b_a_remote_that_died_does_not_shut_the_next_one_out(self):
        # Logic goes on counting it as connected for eleven seconds, and to the same device it does not answer meanwhile
        self.remote.session.process.kill()
        began = time.monotonic()
        self.assertEqual(self.remote.connect(NAME, 8)["attempts"], 1)
        self.assertLess(time.monotonic() - began, 6)
        self.assertTrue(self.remote.command("Stop", apply=True)["taken"])

    def test_6_an_ended_session_says_so(self):
        self.logic.close()
        for _ in range(60):
            if self.remote.session.silent or not self.remote.session.alive:
                break
            time.sleep(0.1)
        with self.assertRaises(session.RemoteError) as ended:
            self.apply(self.remote.command, "Play")
        self.assertRegex(str(ended.exception), "gone silent|has ended")
        self.assertFalse(self.remote.status()["connected"] and not self.remote.status()["silent"])


if __name__ == "__main__":
    unittest.main()
