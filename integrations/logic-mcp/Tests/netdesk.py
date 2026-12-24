"""Plug-ins, routing, sends and stacks over the network (netremote/desk.py) against a stand-in Logic that behaves as 11.1.2
was seen to on 2026-12-23: the real probe on both ends, the real wire format, no Logic.

    .venv/bin/python -I -B Tests/netdesk.py        needs remote/build.sh
"""

import copy
import importlib.util
from pathlib import Path
import re
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("stand_in", Path(__file__).with_name("netremote.py"))
stand_in = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stand_in)
from netremote import desk, inventory, meter, mixer, session, snapshot, tools

stand_in.TABLE = {**stand_in.TABLE, "Transport": [[7, "Record"], [11, "Forward"], [1273, "Select Next Track"]]}
P = desk.P
CHANGE = "Undo Change Plug-in in Channel Strip"
EFFECTS = {"Channel EQ": 236, "Compressor": 154, "Limiter": 199, "Unit": 1836213622, "Gone": None}
MENU = {10: "Channel EQ", 20: "Compressor", 21: "Compressor", 30: "Limiter", 40: "Unit", 50: "Gone"}
uuid = lambda n: f"{n:08X}-0000-0000-0000-000000000000"


def settings(name):
    """id: [label, type, position, max or options, reading, unit]"""
    return {
        "Piano": {1: ["Volume", 4, 5, 10, lambda p: f"{p:.1f}", "dB"]},
        "Channel EQ": {1: ["Peak Gain", 4, 240, 480, lambda p: f"{(p - 240) / 10:+.1f}", "dB"], 2: ["Peak Frequency", 4, 50, 1050, lambda p: f"{20 * 1000 ** (p / 1050):.0f}", "Hz"], 3: ["Low Cut", 6, 0, ["Off", "On"], None, ""]},
        "Compressor": {1: ["Threshold", 4, 60, 100, lambda p: f"{(p - 100) / 2:.1f}".replace(".", ","), "dB"], 2: ["Release", 4, 0, 40, lambda p: f"{1200 - p * 25}" if 1200 - p * 25 < 1000 else f"{(1200 - p * 25) / 1000:g}", "ms"],
                       3: ["Circuit", 3, 0, ["Platinum", "VCA", "FET"], None, ""], 4: ["Gain", 4, 5, 10, lambda p: str(p), "dB"], 5: ["Gain", 4, 5, 10, lambda p: str(p), "dB"], 6: ["Reduction", 5, 0, 0, lambda p: "0", "dB"]},
        "Unit": {1: ["Mix", 4, 5, 10, lambda p: str(p * 10), "%"]},
        "Gone": {},
        "Limiter": {1: ["Output  Ceiling", 4, 10, 10, lambda p: str(p - 10), "dB"]},
    }[name]


class DeskLogic(stand_in.FakeLogic):
    def __init__(self):
        self.strips = [self.strip(n, name) for n, name in enumerate(["Kick", "Snare", "Piano", "Voice", "Reverb"])]
        self.strips[2].update(kind=2, chain=[self.plug("Piano", 213, 0)])
        self.strips[4].update(kind=9, arrange=False, input="Bus 3", id=mixer.AUX + 2)  # counted apart: Snare is number 2 as well
        self.wet = 0  # how far up the meter of the return is: told only while it is among the eleven, as Logic does
        self.linked, self.deaf = set(), None  # strips of one Mixer group; one whose fader does not move
        self.wide, self.bank = 11, []  # how many strips Logic tells everything about, and which
        self.selected, self.held, self.redo, self.label_now, self.window, self.up = {0}, None, [], "Undo Renaming", False, set()
        self.steps, self.entries = [], {}
        self.bar, self.located, self.rolling, self.stuck = 3, 3, False, False
        self.pace, self.runs = None, [0.7353]  # seconds a bar takes, and the meter of the first strip in one run after the other
        super().__init__()

    @staticmethod
    def strip(n, name):
        return dict(name=name, uuid=uuid(n), gindex=88 + 4 * n, id=1000 + n, kind=1, arrange=True, chain=[], input="No Input", output=0, sends={}, volume=90 / 127, pan=(64 + n) / 127, regions=[stand_in.region(1 + n)])

    @staticmethod
    def plug(name, number, place):
        return dict(name=name, id=number, place=place, off=False, own={k: v[2] for k, v in settings(name).items()}, untold=0)

    # ---- telling

    def by(self, g):
        return next(s for s in self.strips if s["gindex"] == int(g))

    def tell(self):
        for i, s in enumerate(self.strips, 1):
            base = int(s["kind"] == 2)
            self.push(f"/mixer/plugins/slotbase/{i}", base)
            self.push(f"/mixer/plugins/audio/{i}", [dict(pluginSlot=p["place"] - base, pluginName=p["name"], pluginLongName=p["name"], pluginID=p["id"], bypassed=p["off"], isInstrument=p["name"] == "Piano") if self.ready(s, p) else dict(pluginSlot=p["place"] - base, pluginName=p["name"], bypassed=True, isInstrument=False) for p in sorted(s["chain"], key=lambda p: p["place"])])
            self.push(f"/mixer/io/inputname/{i}", {"inputName": s["input"]})
            self.push(f"/mixer/io/outputname/{i}", {"outputName": f"Bus {s['output']}" if s["output"] else "Stereo Output"})
        self.near()

    def ready(self, s, p):
        """An Audio Unit comes up after the list was sent, and nothing is said of it until its track is selected."""
        return p["name"] not in ("Unit", "Gone") or p["name"] == "Unit" and s["uuid"] in self.up

    def listing(self):
        number = lambda i, s: i + 1 if s["arrange"] else -1
        self.push("/ati", {"tn": [number(i, s) for i, s in enumerate(self.strips)], "n": [dict(name=s["name"], gindex=s["gindex"]) for s in self.strips], "t": [s["kind"] for s in self.strips],
                           "BgTrackInfoTrackUUIDKey": [s["uuid"] for s in self.strips], "BgTrackInfoTrackIDKey": [s["id"] for s in self.strips], "BgTrackInfoHasArrangeKey": [s["arrange"] for s in self.strips], "BgTrackInfoArrangeHiddenKey": [False for _ in self.strips]})
        self.push("/gtFaderData", {"t": 1, "g": {str(s["gindex"]): {"vL": round(s["volume"] * mixer.FULL), "m": 0, "s": 0} for s in self.strips}})
        self.tell()

    def near(self):
        if (first := self.strips[min(self.selected)])["arrange"]:
            self.push("/sti", {"tn": min(self.selected) + 1, "n": first["name"]})
        first = max(0, min(min(self.selected), len(self.strips) - self.wide))
        self.bank = self.strips[first:first + self.wide]
        for i in range(len(self.bank) + 1, 12):
            self.push(f"/cs/mixer/track#{i}", "")
        for i, s in enumerate(self.bank, 1):
            row = first + i - 1
            self.push(f"/cs/mixer/select/{i}", int(row in self.selected))
            self.push(f"/cs/mixer/record/{i}", int(row in self.selected))  # Logic arms the track that is selected
            self.push(f"/cs/mixer/track#{i}", str(row + 1 if s["arrange"] else s["id"] & 0xFFFF))
            self.push(f"/cs/mixer/trackname{i}", s["name"] if s["arrange"] else s["name"][0] + s["name"][-2:])
            self.push(f"/cs/mixer/volume/volume{i}", s["volume"])
            self.push(f"/cs/mixer/volume/pan{i}", s["pan"])
            self.push(f"/cs/mixer/automation/{i}", 1)
            for slot in range(1, 9):
                bus, mode, level, off = s["sends"].get(slot, (None, None, 0, 0))
                for what, value in (("sendname", f"Bus {bus}" if bus else "--"), ("send", level), ("sendval", ""), ("sendbypass", off)):
                    self.push(f"/cs/mixer/sends/{what}{slot}{i}", value)

    def did(self, label):
        self.steps.append((self.label_now, self.before))
        self.redo = []
        if label != self.label_now:
            self.push("/undoLabel", label)
        self.push("/redoLabel", "Can't Redo")
        self.label_now = label

    # ---- hearing

    def answer(self, address, x):
        if address == "/jsonSupport":
            for a, v in (("/protocolVersion", 9), ("/undoLabel", self.label_now), ("/redoLabel", "Can't Redo"), ("/trackCount", 5), ("/cs/transport/play", 0), ("/cs/transport/record", 0), ("/sti", {"tn": 1, "n": "Kick"})):
                self.push(a, v)
            return self.listing()
        if address.startswith("/keyCommand/") and address != "/keyCommand/actionNum":
            return super().answer(address, x)
        if address == "/arrangeOverview/request":
            return self.push("/arrangeOverview/arrangeRepresentation", [s["regions"] for s in self.strips if s["arrange"]])
        if address == "/alert/buttonIndex":
            return
        self.received.append((address, x))
        self.before = copy.deepcopy(self.strips)
        head, _, last = address.rpartition("/")
        if address == "/keyCommand/actionNum":
            return self.act(x)
        if address == "/selectTrackWithTrackID":
            self.up |= {self.strips[i]["uuid"] for i in self.selected}
            self.tell()
            self.selected = {next(i for i, s in enumerate(self.strips) if s["id"] == x)}
            return self.near()
        if address.startswith("/cs/mixer/volume/"):
            what, i = re.fullmatch(r"(volume|pan)(\d+)", last).groups()
            s = self.bank[int(i) - 1]
            if what == "pan":
                s["pan"] = x
                return self.push(address, x)
            if s["name"] == self.deaf:
                return
            for t in self.strips:
                if t is not s and {s["name"], t["name"]} <= self.linked:
                    t["volume"] *= x / s["volume"]
                    self.push("/gtFaderData", {"t": 0, "g": {str(t["gindex"]): {"vL": round(t["volume"] * mixer.FULL)}}})
            s["volume"] = x
            self.push("/gtFaderData", {"t": 0, "g": {str(s["gindex"]): {"vL": round(x * mixer.FULL)}}})
            return self.near()
        if address.startswith("/cs/mixer/sends/"):
            what, slot, i = last[:-2], int(last[-2]), int(last[-1])
            self.bank[i - 1]["sends"][slot][3 if what == "sendbypass" else 2] = x
            return self.push(address, x)
        if head.startswith("/plugins/generic"):
            return self.generic(head.rsplit("/", 1)[1], last, x)
        if address in ("/mixer/plugins/copyplugin", "/mixer/plugins/moveplugin"):
            source, dest = self.by(x["sourceTrackID"]), self.by(x["destTrackID"])
            plug = next(p for p in source["chain"] if p["place"] == x["sourceSlot"])
            if "move" in address:
                source["chain"].remove(plug)
            else:
                plug = copy.deepcopy(plug)
            if x["insert"]:
                at = x["destSlot"]
                for p in sorted(dest["chain"], key=lambda p: p["place"]):  # those there make room, as far as they have to
                    if p["place"] == at:
                        p["place"], at = at + 1, at + 1
            else:
                dest["chain"] = [p for p in dest["chain"] if p["place"] != x["destSlot"]]
            plug["place"] = x["destSlot"]
            dest["chain"].append(plug)
            self.did(CHANGE)
            return self.tell()
        if not last.isdigit():
            return
        s, what = self.by(last), head.removeprefix("/mixer/")
        if what == "plugins/menuForSlot":
            kinds = lambda *i: [dict(pluginMenuItemName=n, pluginMenuIndex=k) for k, n in zip(i, ("Mono", "Mono->Stereo"))]
            plug = lambda name, *i: dict(pluginMenuItemName=name, pluginMenuIndex=i[0], pluginMenuSubMenu=kinds(*i))
            line = dict(pluginMenuItemName="-", pluginMenuIndex=-1)
            tree = [line, plug("Compressor", 20, 21), line, plug("Unit", 40), plug("Gone", 50), dict(pluginMenuItemName="Dynamics", pluginMenuIndex=-1, pluginMenuSubMenu=[plug("Compressor", 20, 21), plug("Limiter", 30)]), dict(pluginMenuItemName="EQ", pluginMenuIndex=-1, pluginMenuSubMenu=[plug("Channel EQ", 10)])]
            self.push(f"/mixer/plugins/menuForSlot/{x}", [line, plug("Piano", 99)] if s["kind"] == 2 and x == 0 else tree)
        elif what == "plugins/changePlugin":
            s["chain"] = [p for p in s["chain"] if p["place"] != x["pluginSlot"]] + [self.plug(MENU[x["pluginMenuIndex"]], EFFECTS[MENU[x["pluginMenuIndex"]]], x["pluginSlot"])]
            if x["pluginMenuIndex"] == 40:
                self.window = True
            self.up.clear()
            self.did(CHANGE)
            self.tell()
        elif what == "plugins/removePlugin":
            s["chain"] = [p for p in s["chain"] if p["place"] != x]
            self.did(CHANGE)
            self.tell()
        elif what == "plugins/toggleBypass":
            next(p for p in s["chain"] if p["place"] == x)["off"] ^= True
            self.tell()
        elif what == "plugins/settingsMenuForSlot":
            self.entries = {n: 105553489579304 + len(self.received) * 64 + n for n in range(3)}  # good until the menu is asked for again
            item = lambda n, name: dict(pluginMenuItemName=name, pluginSettingsMenuEntry=self.entries[n])
            self.push(f"/mixer/plugins/settingsMenuForSlot/{x}", [item(0, "Mine"), dict(pluginMenuItemName="01 Drums", pluginSettingsMenuEntry=7, pluginMenuSubMenu=[item(1, "Tight Kick"), item(2, "Mine")])])
        elif what == "plugins/changeSettingsForPlugin":
            if x["pluginSettingsMenuEntry"] == self.entries.get(1) and self.held:
                self.held["own"].update({k: v for k, v in {1: 3, 3: 1}.items() if k in self.held["own"]})
                self.held["untold"] = 9
                self.push("/plugins/generic/parameterFeedback/1", {})
        elif what == "io/outputmenu":
            item = lambda name, i: dict(pluginMenuItemName=name, pluginMenuIndex=i, **(dict(pMIChecked=True) if s["output"] == i else {}))
            self.push(f"/mixer/io/outputmenu/{last}", [dict(pluginMenuItemName="-", pluginMenuSubMenu=[item("No Output", -1), item("Stereo Output", 0), item("Surround", -2), dict(pluginMenuItemName="Bus", pluginMenuSubMenu=[item("Bus 3 \u2192 Reverb", 3), item("Bus 30", 30)])]), dict(pluginMenuItemName="Pan", pluginMenuIndex=-4, pMIChecked=True)])
        elif what == "io/changeOutput":
            old, s["output"] = s["output"], x
            fed = [t for t in self.strips if t["output"] == 3]
            if old == 3 and not fed:  # a strip nothing goes to is left out of the list
                self.unfed = [t for t in self.strips if t["input"] == "Bus 3"]
                self.strips = [t for t in self.strips if t["input"] != "Bus 3"]
            elif x == 3 and not any(t["input"] == "Bus 3" for t in self.strips):
                self.strips += self.unfed
            if x == 30:
                self.strips.append(dict(self.strip(9, "Aux 1"), id=mixer.AUX + 9, kind=9, arrange=False, input="Bus 30"))
            self.did("Undo Change Output in Channel Strip")
            self.listing()
        elif what == "sends/sendsMenuForSlot":
            bus, mode, *_ = s["sends"].get(x + 1, (None, None))
            item = lambda name, i, on: dict(pluginMenuItemName=name, pluginMenuIndex=i, **(dict(pMIChecked=True) if on else {}))
            self.push(f"/mixer/sends/sendmenu/{last}", [dict(pluginMenuItemName="-", pluginMenuSubMenu=[item("Post Pan", -4, mode == -4), item("Pre Fader", -2, mode == -2), item("No Send", -1, not bus), item("Bus 1", 2, bus == 1), item("Bus 3 \u2192 Reverb", 4, bus == 3), item("Bus 40 \u2192 Aux 2" if any(s["name"] == "Aux 2" for s in self.strips) else "Bus 40", 41, bus == 40)])])
        elif what == "sends/busMenu/changeMenuIndex":
            slot, index = x["sendsSlotKey"] + 1, x["sendsBusMenuIndexKey"]
            if index == -1:
                del s["sends"][slot]
            elif index < -1:
                s["sends"][slot][1] = index
            else:
                s["sends"][slot] = [index - 1, -4, 0, 0]
            self.did("Undo Change Send in Channel Strip")
            self.tell()
            if index == 41 and not any(s["name"] == "Aux 2" for s in self.strips):  # the aux for a new bus comes a little later
                threading.Timer(0.3, lambda: (self.strips.append(dict(self.strip(9, "Aux 2"), id=mixer.AUX + 9, kind=9, arrange=False, input="Bus 40")), self.listing())).start()

    def generic(self, what, last, x):
        if what == "connect":
            chain = self.by(last)["chain"]
            self.held = next((p for p in chain if p["place"] == x["pluginSlot"]), None)
            if self.held:  # whatever was named: the answer repeats it, and the parameters are those of the place
                self.push("/plugins/generic/connect/confirm", dict(pluginID=x["pluginID"], pluginSlot=x["pluginSlot"], parameterInfo=[self.info(k) for k in self.held["own"]] + [{P + "Type": 9}]))
        elif what == "parameterValueChanged" and self.held:
            label, kind, _, top, _, _ = settings(self.held["name"])[int(last)]
            assert kind != 5 and 0 <= x <= (top if kind == 4 else len(top) - 1)
            self.held["own"][int(last)] = x
            info = self.info(int(last))
            said = {P + "CallID": int(last), P + "ValueCur": x, P + "ValueString": info.get(P + "ValueString", ""), P + "UnitString": info.get(P + "UnitString", "")}
            for _ in range(2):
                self.push(f"/plugins/generic/parameterFeedback/{last}", said)

    def info(self, number):
        label, kind, _, top, say, unit = settings(self.held["name"])[number]
        at, head = self.held["own"][number], {P + "CallID": number, P + "Label": label, P + "Type": kind}
        if kind in (3, 6):
            return {**head, P + "MenuIndex": at, P + "MenuItems": top, P + "ValueDefault": 0}
        text = say(at)
        return {**head, P + "ValueCur": at, P + "ValueString": text, P + "UnitString": "s" if label == "Release" and "." in text or text == "1" else unit, **({P + "ValueMax": top, P + "ValueDefault": 0} if kind == 4 else {})}

    def roll(self):
        """Playing: the place, the meters of the strips that sound, the reduction of every row."""
        self.push("/cs/transport/play", 1)
        shown, since, loud = self.bar - 1, time.monotonic(), self.runs[0]  # the beat before for a moment
        self.runs = self.runs[1:] + self.runs[:1]
        while self.rolling:
            self.push(meter.PLACE, f"{shown} 1   1 ")
            aux = self.strips[4]
            wet = [dict(ti=4, lmL=self.wet, lmR=self.wet, pklv=0.1)] if self.wet and aux in self.bank else []
            self.push(meter.LEVELS, wet + [dict(ti=0, lmL=loud, lmR=loud, pklv=0.2512), dict(ti=3, lmL=1.0, lmR=0.4469, pklv=1.2), dict(ti=9, lmL=0.9, lmR=0.9, pklv=0, iMT=True)])
            self.push(meter.REDUCTION, [0.284 if s["chain"] else 0 for s in self.strips])
            shown = self.bar + (int((time.monotonic() - since) / self.pace) if self.pace else 0)
            time.sleep(0.03)
        self.push("/cs/transport/play", 0)

    def transport(self, number):
        if number in (3, 7):
            self.rolling = True
            if number == 7:
                self.push("/cs/transport/record", 1)
            return threading.Thread(target=self.roll, daemon=True).start()
        if number == 5:
            self.rolling = False
            return self.push("/cs/transport/record", 0)
        self.bar = {1222: 0, 526: self.located, 11: self.bar + 1, 13: self.bar + 8}[number] if not self.stuck else self.bar
        self.located = self.bar
        self.push(meter.PLACE, f"{self.bar} 1   1 ")

    def act(self, number):
        if number in (3, 5, 7, 11, 13, 526, 1222):
            return self.transport(number)
        if number == 1273:
            self.selected = {min(self.selected) + 1}
            return self.near()
        if number == 545:
            self.window = False
        if self.window and number != 545:
            return self.push("/keyCommandAlert", {"AlertText": "Command not available because the focused view does not support this command.", "DefaultButton": "OK"})
        if number == 761 and self.steps:
            self.up.clear()
            label, strips = self.steps.pop()
            self.redo.append((self.label_now, copy.deepcopy(self.strips)))
        elif number == 796 and self.redo:
            label, strips = self.redo.pop()
            self.steps.append((self.label_now, copy.deepcopy(self.strips)))
        elif number == 1786:
            self.selected |= {max(self.selected) + 1}
            return self.near()
        elif number == 1793:
            at, inside = min(self.selected), sorted(self.selected)
            for i in inside:
                self.strips[i]["output"] = 7
            self.strips.insert(at, dict(self.strip(8, "Sum 1"), kind=7, input="Bus 7"))
            self.did("Undo Create Track Stack")
            return self.listing()
        else:
            return
        self.strips = strips
        if label != self.label_now:
            self.push("/undoLabel", label)
        self.push("/redoLabel", "Redo it")
        self.label_now = label
        self.listing()


class ParsingTests(unittest.TestCase):
    def test_an_archive_is_what_logic_unpacks(self):
        self.assertEqual(session._unarchive(desk.archive(dict(pluginSlot=3, insert=True))), dict(pluginSlot=3, insert=True))

    def test_the_scales_of_the_meters(self):
        for shown, db in ((1.0, 0), (0.7353, -12), (64 / 136, -24), (0.4469, -25.6), (0.2245, -40.7)):  # as a tone of -12 dB and a compressor gave them
            self.assertAlmostEqual(meter.level(shown), db, delta=0.1)
        self.assertIsNone(meter.level(0))
        for shown, db in ((1.0, 0), (0.5997, 6.05), (0.284, 13.6), (0.001, 28.73)):
            self.assertAlmostEqual(meter.reduced(shown), db, delta=0.1)

    def test_readings(self):
        for text, unit, value in (("-23.0", "dB", -23), ("-16,3 dB", "", -16.3), ("1.2", "s", 1200), ("300", "ms", 300), ("8.1 kHz", "", 8100), ("4:1", ":1", 4), ("-oo", "dB", -1e9), ("Off", "", None), ("1/4", "", None)):
            self.assertEqual(desk.figure(text, unit), value, text)


class SnapshotTests(unittest.TestCase):
    """What is different between two snapshots, without a Logic."""

    def one(self, *strips, regions=None, **more):
        full = lambda s: dict(dict(track_uuid=s["name"], volume_db=0.0, mute=False, solo=False, input="No Input", output="Stereo Output", pan=0, automation="read", plugins=[], sends=[]), **s)
        return dict(dict(peer="M", at="", undo="", playhead="1.1", tempo=120.0, of=[], strips=[full(s) for s in strips], regions=regions or {}, missing=[]), **more)

    def told(self, *shots):
        rows, unknown = snapshot.differences(*shots)
        return [(r.get("name"), r["what"], r["before"], r["after"]) for r in rows], unknown

    @staticmethod
    def plug(slot, name, **settings):
        return dict(slot=slot, name=name, id=name, bypassed=False, settings={k: dict(name=k, kind="number", position=v, reads=str(v)) for k, v in settings.items()})

    def test_plug_ins_that_moved_or_made_room(self):
        eq, comp, limiter = self.plug(0, "EQ", gain=1), self.plug(1, "Comp", ratio=2), self.plug(2, "Limiter")
        was = self.one(dict(name="A", plugins=[eq, comp]))
        self.assertEqual(self.told(was, self.one(dict(name="A", plugins=[dict(limiter, slot=0), dict(eq, slot=1), dict(comp, slot=2)])))[0], [("A", "plugin", None, "Limiter")])
        self.assertEqual(self.told(was, self.one(dict(name="A", plugins=[dict(comp, slot=0), dict(eq, slot=1)])))[0], [("A", "plugin moved", "slot 1", "slot 0")])
        self.assertEqual(self.told(was, self.one(dict(name="A", plugins=[eq, dict(comp, slot=4)])))[0], [("A", "plugin moved", "slot 1", "slot 4")])
        self.assertEqual(self.told(was, self.one(dict(name="A", plugins=[eq, self.plug(1, "Comp", ratio=4)])))[0], [("A", "setting", "2", "4")])

    def test_strips_regions_and_what_is_not_known(self):
        region = lambda start, reads: dict(start=start, length=4, loop=False, reads=reads)
        was = self.one(dict(name="A"), dict(name="B", mute=None), dict(name="C"), regions={"A": [region(0, "bar 1"), region(4, "bar 5")]})
        now = self.one(dict(name="B", pan=None), dict(name="A"), dict(name="D"), regions={"A": [region(0, "bar 1"), region(8, "bar 9")]}, tempo=100.0)
        rows, unknown = self.told(was, now)
        self.assertEqual(rows, [("C", "strip", "there", None), (None, "order of strips", ["A", "B"], ["B", "A"]), ("A", "regions", 2, 2), ("D", "strip", None, "there"), (None, "tempo", 120.0, 100.0)])
        self.assertEqual(unknown, ["mute of 1 strips", "pan and automation mode of 1 strips"])
        moved = next(r for r in snapshot.differences(was, now)[0] if r["what"] == "regions")
        self.assertEqual((moved["gone"], moved["came"]), (["bar 5"], ["bar 9"]))


class DeskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not session.PROBE.exists():
            raise unittest.SkipTest("run remote/build.sh first")
        cls.folder = tempfile.TemporaryDirectory()
        cls.stored = patch.multiple(inventory, SEED=Path(cls.folder.name) / "seed.tsv", STATUS=Path(cls.folder.name) / "own" / "status.tsv")
        cls.stored.start()
        cls.logic, cls.remote = DeskLogic(), tools.Remote()
        cls.remote.patience = 1.6
        time.sleep(0.8)
        cls.remote.connect(stand_in.NAME, 20)

    @classmethod
    def tearDownClass(cls):
        cls.remote.disconnect()
        cls.logic.close()
        cls.stored.stop()
        cls.folder.cleanup()

    def setUp(self):
        self.start = copy.deepcopy(self.logic.strips)
        self.logic.received.clear()

    def tearDown(self):
        """Every test leaves the project as it was, by the tools alone."""
        while self.remote.own:
            self.assertTrue(self.remote.undo(apply=True)["verified"])
        self.assertEqual(self.logic.strips, self.start)

    @property
    def desk(self):
        return desk.Desk(self.remote)

    def insert(self, action, track, slot=None, plugin=None, format=None, to_track=None, to_slot=None, on=None):
        args = (action, uuid(track), slot, plugin, format, None if to_track is None else uuid(to_track), to_slot, on, "")
        return self.desk.insert(*args, self.desk.insert(*args, None, False)["token"], True)

    def chain(self, track):
        return [(p["slot"], p["name"]) for p in self.desk.chain(self.desk.strip(uuid(track)))]

    def sent(self, part):
        return [x for a, x in self.logic.received if part in a]

    def test_reading_changes_nothing(self):
        rows = self.desk.inventory(None, None, "piano", 0, 100)
        self.assertEqual([(r["name"], r["plugins"][0]["slot"], r["plugins"][0]["instrument"]) for r in rows["tracks"]], [("Piano", -1, True)])
        self.assertEqual(self.desk.inventory(uuid(2), None, "", 0, 100)["plugins"][0]["settings"], {"Volume": "5.0 dB"})
        self.assertEqual({a.split("/")[1] for a, _ in self.logic.received}, {"plugins", "mixer"})
        self.assertEqual(self.sent("disconnect"), [0])
        with self.assertRaisesRegex(ValueError, "names no channel strip"):
            self.desk.inventory("nobody", None, "", 0, 100)

    def test_parameters_by_value_and_back(self):
        self.insert("add", 0, plugin="Compressor")
        before = copy.deepcopy(self.logic.strips[0]["chain"])
        changes = [dict(name="threshold", value=-31.5), dict(name="Release", value="300 ms"), dict(name="Circuit", value="fet"), dict(id=5, position=9)]
        done = self.desk.set(uuid(0), 0, changes, "Compressor", None, True)
        self.assertEqual([(c["before"], c["after"]) for c in done["changes"]], [("-20,0 dB", "-31,5 dB"), ("1.2 s", "300 ms"), ("Platinum", "FET"), ("5 dB", "9 dB")])  # one unit turned into another, and its scale falls
        self.assertTrue(done["verified"])
        self.assertLess(len(self.sent("parameterValueChanged")), 30)
        self.assertGreaterEqual(min(x for a, x in self.logic.received if a.endswith("ValueChanged/1")), 20)  # felt for, not swung to the end
        self.assertTrue(self.desk.set(uuid(0), 0, done["put_back"], "Compressor", None, True)["verified"])
        self.assertEqual(self.logic.strips[0]["chain"], before)

    def test_what_cannot_be_set(self):
        self.insert("add", 0, plugin="Compressor")
        before = copy.deepcopy(self.logic.strips[0]["chain"])
        for changes, why in (([dict(name="Gain", value=1)], "names 2 parameters"), ([dict(name="Reduction", value=1)], "only be read"), ([dict(name="Circuit", value="Tube")], "no single option"), ([dict(id=1, position=101)], "0 to 100"),
                             ([dict(id=1, value=1, position=1)], "a value or a position"), ([dict(id=1, value=-9), dict(name="Threshold", value=-8)], "once"), ([dict(id=1, value="loud")], "cannot be compared")):
            with self.assertRaisesRegex(ValueError, why):
                self.desk.set(uuid(0), 0, changes, "Compressor", None, True)
        self.assertEqual(self.sent("ValueChanged"), [])
        with self.assertRaisesRegex(ValueError, "as far as -50 dB. Every parameter is back"):
            self.desk.set(uuid(0), 0, [dict(name="Circuit", value="VCA"), dict(name="Threshold", value=-400)], "Compressor", None, True)
        self.assertEqual(self.logic.strips[0]["chain"], before)
        with self.assertRaisesRegex(ValueError, "holds 'Compressor'"):
            self.desk.set(uuid(0), 0, [dict(id=1, position=1)], "Limiter", None, True)
        with self.assertRaisesRegex(ValueError, "token"):  # not named: only after a preview
            self.desk.set(uuid(0), 0, [dict(id=1, position=1)], None, None, True)

    def test_a_chain_is_changed_and_taken_back(self):
        self.insert("add", 0, plugin="Channel EQ")
        done = self.insert("add", 0, slot=0, plugin="Dynamics/Compressor", format="mono->stereo")
        self.assertTrue(done["verified"])
        self.assertEqual(self.chain(0), [(0, "Compressor"), (1, "Channel EQ")])
        self.desk.set(uuid(0), 1, [dict(name="Peak Gain", value=-3)], "Channel EQ", None, True)
        kept = copy.deepcopy(self.logic.strips)
        for args, chains in ((("copy", 0, 1, None, None, 1), ([(0, "Compressor"), (1, "Channel EQ")], [(0, "Channel EQ")])), (("move", 0, 1, None, None, None, 0), ([(0, "Channel EQ"), (1, "Compressor")], [])),
                             (("replace", 0, 1, "Limiter"), ([(0, "Compressor"), (1, "Limiter")], [])), (("remove", 0, 1), ([(0, "Compressor")], []))):
            done = self.insert(*args)
            self.assertTrue(done["verified"], args)
            self.assertEqual((self.chain(0), self.chain(1)), chains)
            self.assertTrue(self.remote.undo(apply=True)["verified"])
            self.assertEqual(self.logic.strips, kept)
        self.assertTrue(self.insert("bypass", 0, 1, on=False)["verified"])
        self.assertTrue(self.insert("bypass", 0, 1, on=True)["verified"])
        self.assertEqual(self.logic.strips, kept)

    def test_an_audio_unit_that_loads_late_and_takes_the_focus(self):
        done = self.insert("add", 1, plugin="Unit")
        self.assertEqual((done["verified"], done["after"]), (True, [dict(slot=0, name="Unit", bypassed=False)]))
        self.assertEqual(self.sent("selectTrack")[-1], 1000)  # the one that was selected
        self.assertEqual(self.desk.inventory(uuid(1), None, "", 0, 100)["plugins"][0]["settings"], {"Mix": "50 %"})
        self.assertTrue(self.insert("remove", 1, 0)["verified"])
        self.assertTrue(self.remote.undo(apply=True)["verified"])  # it is back, once it has loaded again
        self.assertTrue(self.remote.undo(apply=True)["verified"])
        self.assertIn(545, self.sent("actionNum"))

    def test_a_plug_in_that_never_comes_up(self):
        with patch.object(desk.Desk.loaded, "__defaults__", (1.0,)):
            self.insert("add", 0, plugin="Gone")
            self.assertEqual(self.desk.inventory(uuid(0), None, "", 0, 100)["plugins"], [dict(slot=0, name="Gone", loaded=False)])
            with self.assertRaisesRegex(ValueError, "has not come up"):
                self.desk.inventory(uuid(0), 0, "", 0, 100)
            started = time.monotonic()
            self.desk.inventory(uuid(0), None, "", 0, 100)
            self.assertLess(time.monotonic() - started, 0.5)  # waited for once
            self.assertTrue(self.remote.undo(apply=True)["verified"])

    def test_the_instrument_stays(self):
        self.assertTrue(self.insert("add", 2, plugin="Channel EQ")["verified"])
        self.assertEqual(self.chain(2), [(-1, "Piano"), (0, "Channel EQ")])
        self.assertIn("Peak Gain", self.desk.inventory(uuid(2), None, "", 0, 100)["plugins"][1]["settings"])
        for action in ("replace", "remove", "copy", "move"):
            with self.assertRaisesRegex(ValueError, "instrument of the track"):
                self.insert(action, 2, -1, **(dict(plugin="Limiter") if action == "replace" else {}))
        with patch.dict(self.remote.session.last, {"/mixer/plugins/slotbase/3": 0}), self.assertRaisesRegex(RuntimeError, "where the effects"):
            self.insert("add", 2, plugin="Limiter")

    def test_a_preset_and_all_of_it_back(self):
        self.insert("add", 0, plugin="Compressor")
        for track, slot, moved in ((0, 0, [("Threshold", "-48,5 dB"), ("Circuit", "VCA")]), (2, -1, [("Volume", "3.0 dB")])):  # an instrument without effects too
            kept = copy.deepcopy(self.logic.strips)
            self.assertEqual(self.desk.preset(uuid(track), slot, None, "kick", 0, 10, None, False)["presets"], ["01 Drums/Tight Kick"])
            args = (uuid(track), slot, "01 Drums/Tight Kick", "", 0, 10)
            done = self.desk.preset(*args, self.desk.preset(*args, None, False)["token"], True)
            self.assertEqual((done["verified"], [(c["name"], c["after"]) for c in done["changes"]]), (True, moved))
            self.assertEqual(self.logic.strips[track]["chain"][0]["untold"], 9)
            taken = self.remote.undo(apply=True)
            self.assertEqual((taken["verified"], taken["entries"]), (True, 2))
            self.assertEqual(self.logic.strips, kept)  # with what Logic never told
        with self.assertRaisesRegex(ValueError, "names 2 presets"):
            self.desk.preset(uuid(0), 0, "mine", "", 0, 10, None, False)

    def test_what_somebody_else_did_stays(self):
        self.insert("add", 0, plugin="Compressor")
        self.logic.before = copy.deepcopy(self.logic.strips)
        self.logic.strips[1]["chain"] = [self.logic.plug("Limiter", 199, 0)]
        self.logic.did(CHANGE)  # the same name: Logic pushes no label
        self.logic.tell()
        time.sleep(0.3)
        taken = self.remote.undo(apply=True)
        self.assertEqual((taken["verified"], taken["applied"]), (False, False))
        self.assertIn("Redo was sent", taken["note"])
        time.sleep(0.3)
        self.assertEqual((self.chain(0), self.chain(1)), ([(0, "Compressor")], [(0, "Limiter")]))
        self.logic.act(761)
        time.sleep(0.3)

    def test_a_strip_that_was_changed_since_is_left_alone(self):
        self.insert("add", 0, plugin="Compressor")
        args = ("add", uuid(0), None, "Limiter", None, None, None, None, "")
        token = self.desk.insert(*args, None, False)["token"]
        self.logic.strips[0]["chain"][0]["place"] = 4
        self.logic.tell()
        time.sleep(0.3)
        with self.assertRaisesRegex(ValueError, "stale token"):
            self.desk.insert(*args, token, True)
        self.assertFalse(self.remote.undo()["possible"])
        self.assertRegex(self.remote.undo()["differs"][0], "plug-ins of 'Kick'")
        with self.assertRaisesRegex(ValueError, "Nothing was sent.*plug-ins of 'Kick'.*then.*now"):
            self.remote.undo(apply=True)
        self.logic.strips[0]["chain"][0]["place"] = 0
        self.logic.tell()
        time.sleep(0.3)

    def test_recording_stops_everything(self):
        self.logic.push("/cs/transport/record", 1)
        time.sleep(0.3)
        try:
            with self.assertRaisesRegex(ValueError, "recording"):
                self.insert("add", 0, plugin="Compressor")
            self.assertEqual(self.sent("changePlugin"), [])
        finally:
            self.logic.push("/cs/transport/record", 0)
            time.sleep(0.3)

    def measure(self, *tracks, bar=9, seconds=1, **more):
        args = (self.remote, [uuid(t) for t in tracks], bar, seconds)
        return meter.measure(*args, meter.measure(*args, None, False, **more)["token"], True, **more)

    def test_measuring_to_a_bar_several_times(self):
        self.logic.pace, self.logic.runs = 0.5, [0.7353, 0.7353 - 3 / 136]
        try:
            done = self.measure(0, to_bar=11, times=2)
            self.assertTrue(done["verified"], done)
            self.assertEqual((done["passage"], done["tracks"][0]["spread_db"], done["tracks"][0]["level_db"]), (dict(start="9.1", end="11.1"), 1.0, -12.5))
            self.assertEqual(self.sent("actionNum").count(3), 2)
            with self.assertRaisesRegex(ValueError, "has to come after"):
                self.measure(to_bar=9)
            with patch.object(meter, "LONGEST", 0.6):
                late = self.measure(to_bar=20, times=3)
            self.assertEqual((late["verified"], len(late["notes"])), (False, 2), late["notes"])
        finally:
            self.logic.pace, self.logic.runs = None, [0.7353]

    def test_listening_while_logic_records(self):
        self.logic.pace = 0.4
        self.logic.transport(1222)
        self.logic.transport(7)
        try:
            self.assertTrue(self.desk.until(lambda: self.remote.state()["recording"], 2))
            with self.assertRaisesRegex(ValueError, "recording: leave bar"):
                meter.measure(self.remote, [], 9, 1, None, False)
            done = meter.measure(self.remote, [], None, 8, None, False, 4)
            self.assertEqual((done["verified"], done["passage"]["end"], self.remote.state()["recording"]), (True, "4.1", True), done)
            self.assertNotIn(5, self.sent("actionNum"))
        finally:
            self.logic.transport(5)
            self.logic.pace = None
            self.assertTrue(self.desk.until(lambda: not self.remote.state()["playing"], 2))

    def test_measuring_plays_reads_and_stops(self):
        self.insert("add", 0, plugin="Compressor")
        self.logic.received.clear()
        self.assertFalse(meter.measure(self.remote, [], 9, 1, None, False)["applied"])
        with self.assertRaisesRegex(ValueError, "token"):
            meter.measure(self.remote, [], 9, 1, None, True)
        self.assertEqual(self.logic.received, [])
        done = self.measure()
        self.assertTrue(done["verified"], done)
        self.assertEqual(done["passage"], dict(start="9.1", end="9.1"))
        self.assertEqual([(t["name"], t["peak_db"], t["over"], t.get("gain_reduction", {}).get("typical_db")) for t in done["tracks"]], [("Kick", -12.0, False, 13.6), ("Voice", 1.6, True, None)])
        self.assertAlmostEqual(done["tracks"][0]["level_db"], -12, delta=0.1)
        self.assertEqual([(r["row"], r["name"], r["track_uuid"]) for r in done["silent"]], [(2, "Snare", uuid(1)), (3, "Piano", uuid(2)), (5, "Reverb", uuid(4))])
        self.assertNotIn("not_metered", done)
        self.assertEqual(self.sent("actionNum"), [1222, 13, 11, 3, 5, 526])
        self.assertEqual((self.remote.state()["playing"], self.logic.bar, self.remote.session.tap), (False, 9, None))
        self.assertEqual([t["name"] for t in self.measure(3)["tracks"]], ["Voice"])

    def test_the_meter_of_a_return_is_told_only_near_the_selected_strip(self):
        self.logic.wide, self.logic.wet = 2, 0.8
        self.addCleanup(lambda: (setattr(self.logic, "wide", 11), setattr(self.logic, "wet", 0), self.logic.near()))
        self.remote.choose(self.desk.strip(uuid(1)))
        self.remote.choose(self.desk.strip(uuid(0)))
        self.logic.received.clear()
        self.assertIn("selected again", meter.measure(self.remote, [], 9, 1, None, False)["selects"])
        self.assertEqual(self.logic.received, [])  # a preview selects nothing
        done = self.measure()
        self.assertEqual((done["verified"], [t["name"] for t in done["tracks"]], "not_metered" in done), (True, ["Kick", "Voice", "Reverb"], False))
        self.assertEqual(self.sent("selectTrack"), [mixer.AUX + 2, 1000])
        self.logic.received.clear()
        self.assertEqual([t["name"] for t in self.measure(0)["tracks"]], ["Kick"])
        self.assertEqual(self.sent("selectTrack"), [])  # no return is asked for
        with patch.object(desk.Desk, "near", side_effect=ValueError("not shown")):
            done = self.measure()
        self.assertEqual(([r["name"] for r in done["not_metered"]], [r["name"] for r in done["silent"]]), (["Reverb"], ["Snare", "Piano"]))
        self.assertIn("not silence", done["notes"][0])
        self.logic.received.clear()
        self.logic.transport(3)
        try:
            self.assertTrue(self.desk.until(lambda: self.remote.state()["playing"], 2))
            done = meter.measure(self.remote, [], None, 1, None, False)
        finally:
            self.logic.transport(5)
            self.assertTrue(self.desk.until(lambda: not self.remote.state()["playing"], 2))
        self.assertEqual(([r["name"] for r in done["not_metered"]], self.sent("selectTrack")), (["Reverb"], []))

    def test_a_strip_that_is_selected_while_the_eleven_stand_elsewhere(self):
        self.logic.wide = 2
        self.addCleanup(lambda: (setattr(self.logic, "wide", 11), self.logic.near()))
        self.remote.choose(self.desk.strip(uuid(3)))
        self.remote.choose(self.desk.strip(uuid(0)))
        real, moved = self.logic.near, []

        def near():  # Logic moves the eleven only when the selection changes
            if self.logic.selected != {0} or moved:
                moved.append(set(self.logic.selected))
                real()
        for i in (1, 2):
            self.logic.push(f"/cs/mixer/select/{i}", 0)
        self.assertTrue(self.desk.until(lambda: not self.remote.session.last.get("/cs/mixer/select/1"), 2))
        with patch.object(self.logic, "near", near):
            self.assertEqual(self.desk.near(self.desk.strip(uuid(0))), "1")
        self.assertEqual((moved[-1], self.sent("selectTrack")[-3:]), ({0}, [1000, 1001, 1000]))

    def test_measuring_what_plays_already_only_listens(self):
        self.logic.transport(3)
        try:
            self.assertTrue(self.desk.until(lambda: self.remote.state()["playing"], 2))
            with self.assertRaisesRegex(ValueError, "stop it first"):
                meter.measure(self.remote, [], 9, 1, None, False)
            done = meter.measure(self.remote, [], None, 1, None, False)
            self.assertEqual((done["verified"], done["plays"], len(done["tracks"])), (True, False, 2))
            self.assertEqual(self.sent("actionNum"), [])
        finally:
            self.logic.transport(5)
            self.assertTrue(self.desk.until(lambda: not self.remote.state()["playing"], 2))

    def test_a_place_that_is_not_reached_is_not_played(self):
        self.logic.stuck = True
        try:
            with self.assertRaisesRegex(session.RemoteError, "Nothing was played"):
                self.measure(bar=2)
        finally:
            self.logic.stuck = False
        self.assertNotIn(3, self.sent("actionNum"))
        self.assertIsNone(self.remote.session.tap)

    def test_a_listener_that_fails_does_not_end_the_connection(self):
        self.remote.session.tap = lambda address, argument: 1 / 0
        self.assertTrue(self.desk.until(lambda: self.remote.session.tap is None, 2))
        self.logic.push("/cs/transport/bar", "4 1   1 ")
        self.logic.push("/sti", {"tn": 2, "n": "Snare"})
        self.assertTrue(self.desk.until(lambda: self.remote.state()["selected"]["name"] == "Snare", 2))

    def test_a_command_for_a_track_and_a_recording_that_can_be_stopped(self):
        with self.assertRaisesRegex(ValueError, "only in the Mixer"):
            self.remote.command("Record", ["record"], None, False, uuid(4))
        seen = self.remote.command("7", ["record"], None, False, uuid(3))
        self.assertEqual((seen["track"]["name"], self.sent("actionNum"), self.sent("selectTrack")), ("Voice", [], []))
        self.remote.command("7", ["record"], seen["token"], True, uuid(3))
        self.assertEqual((self.logic.selected, self.remote.state()["recording"]), ({3}, True))
        with self.assertRaisesRegex(ValueError, "only Stop"):
            self.remote.command("11", [], None, True)
        self.assertTrue(self.remote.command("5", [], None, True)["taken"])
        self.assertTrue(self.desk.until(lambda: not self.remote.state()["recording"], 2))

    def route(self, track, to):
        args = (uuid(track), "output", to, "")
        return self.desk.routing(*args, self.desk.routing(*args, None, False)["token"], True)

    def test_routing(self):
        shown = self.desk.routing(uuid(0), "output", None, "", None, False)
        self.assertEqual((shown["now"], shown["choices"]), ("Stereo Output", ["No Output", "Stereo Output", "Bus 3 \u2192 Reverb", "Bus 30"]))
        self.assertEqual(self.route(0, "bus 3")["after"]["output"], "Bus 3")
        self.assertTrue(self.remote.undo(apply=True)["verified"])
        self.assertEqual(self.route(0, "Bus 30")["strips_added"], ["Aux 1"])
        self.assertFalse(self.route(1, "Stereo Output")["applied"])

    def test_a_strip_that_nothing_goes_to_any_more(self):
        self.route(0, "Bus 3")
        done = self.route(0, "Stereo Output")
        self.assertEqual((done["verified"], done["strips_gone"], "strips_added" in done), (True, ["Reverb"], False))
        self.assertIn("come back", done["warning"])
        self.assertEqual(self.route(0, "Bus 3")["strips_added"], ["Reverb"])

    def test_names_with_two_spaces_and_what_is_close(self):
        self.insert("add", 0, plugin="Limiter")
        self.assertTrue(self.desk.set(uuid(0), 0, [dict(name="output ceiling", value=-3)], "Limiter", None, True)["verified"])
        with self.assertRaisesRegex(ValueError, "Close to it: id 1 Output  Ceiling"):
            self.desk.set(uuid(0), 0, [dict(name="Ceiling", value=-3)], "Limiter", None, True)

    def test_selecting_is_no_change_though_it_arms_the_track(self):
        done = self.remote.command("1273", [], None, True)
        self.assertEqual((done["effect"]["changed"], done["effect"]["source"], self.logic.selected), (False, "selection", {1}), done["effect"])
        self.remote.choose(self.desk.strip(uuid(0)))

    def change_send(self, track, slot=None, to=None, mode=None, level_db=None, on=None):
        args = (uuid(track), slot, to, mode, level_db, on, "")
        return self.desk.send(*args, self.desk.send(*args, None, False)["token"], True)

    def test_sends(self):
        done = self.change_send(1, to="Bus 3", mode="pre fader", level_db=-12)
        self.assertEqual((done["verified"], done["sends"], done["level_after"]["level_db"]), (True, [dict(slot=1, to="Bus 3 \u2192 Reverb", mode="pre fader")], -12.0))
        self.assertEqual(self.sent("selectTrack"), [1001, 1000])  # and back to the one that was selected
        done = self.change_send(1, slot=1, level_db=-6, on=False)
        self.assertEqual((done["verified"], done["put_back"]), (True, dict(level_db=-12.0, on=True)))
        self.assertTrue(self.change_send(1, slot=1, **done["put_back"])["verified"])
        self.assertTrue(self.change_send(4, to="Bus 1", level_db=-90)["verified"])  # an aux goes by the letters of its name
        with self.assertRaisesRegex(ValueError, "no send at slot 2"):
            self.change_send(1, slot=2, level_db=-3)

    def test_the_first_send_to_a_new_bus_can_be_taken_back(self):
        done = self.change_send(1, to="Bus 40", mode="post pan", level_db=-14)
        self.assertEqual((done["verified"], done["strips_added"]), (True, ["Aux 2"]))
        self.assertTrue(self.change_send(2, to="Bus 40", mode="post pan", level_db=-14)["verified"])
        self.assertEqual(self.remote.mine(), [f"send 1 of {self.logic.strips[i]['name']}" for i in (1, 2)])
        self.assertEqual(self.remote.undo(apply=True)["own_actions"], [f"send 1 of {self.logic.strips[1]['name']}"])
        self.assertTrue(self.remote.undo(apply=True)["verified"])

    def shot(self, action, name, **more):
        given = dict(to=None, tracks=[], select_tracks=False, offset=0, limit=100, **{k: more.pop(k) for k in list(more) if k not in ("to", "tracks", "select_tracks", "offset", "limit")})
        return snapshot.tool(self.remote, action, name, **{**given, **more})

    def test_a_snapshot_finds_what_changed_and_nothing_else(self):
        self.addCleanup(self.remote.snapshots.clear)
        self.remote.choose(self.desk.strip(uuid(0)))
        self.logic.received.clear()
        self.insert("add", 0, plugin="Compressor")
        self.change_send(1, to="Bus 3", mode="pre fader", level_db=-12)
        taken = self.shot("take", "start")
        self.assertEqual({k: taken[k] for k in ("strips", "plugins", "settings", "sends", "regions", "not_told")}, dict(strips=5, plugins=2, settings=7, sends=1, regions=4, not_told=[]))
        self.assertEqual((self.shot("compare", "start")["same"], self.sent("selectTrack")), (True, [1001, 1000]))  # those of the send: a snapshot selects nothing
        self.insert("add", 0, slot=0, plugin="Limiter")
        done = self.desk.set(uuid(0), 1, [dict(name="Threshold", value=-30)], "Compressor", None, True)
        self.insert("bypass", 0, slot=1, on=False)
        self.change_send(1, slot=1, level_db=-20)
        self.route(3, "Bus 3")
        told = self.shot("compare", "start")
        rows = [(r["name"], r["what"], r["before"], r["after"]) for r in told["differences"]]
        self.assertEqual(rows, [("Kick", "plugin", None, "Limiter"), ("Kick", "bypass", False, True), ("Kick", "setting", "-20,0 dB", "-30,0 dB"), ("Snare", "send level_db", -12.0, -20.0), ("Voice", "output", "Stereo Output", "Bus 3")])
        self.assertEqual((told["same"], told["differences"][2]["put_back"], told["differences"][2]["slot"]), (False, done["put_back"][0], 1))
        self.assertTrue(self.shot("take", "loud")["name"] in self.remote.snapshots)
        self.remote.undo(apply=True)
        self.change_send(1, slot=1, level_db=-12)
        self.insert("bypass", 0, slot=1, on=True)
        self.desk.set(uuid(0), 1, [told["differences"][2]["put_back"]], "Compressor", None, True)
        self.assertTrue(self.remote.undo(apply=True)["verified"])
        self.assertEqual(self.shot("compare", "start")["differences"], [])
        self.assertEqual([r["what"] for r in self.shot("compare", "start", to="loud", offset=3, limit=1)["differences"]], ["send level_db"])

    def test_strips_out_of_sight_are_named_and_read_when_asked(self):
        self.addCleanup(self.remote.snapshots.clear)
        self.logic.wide = 2
        self.addCleanup(lambda: (setattr(self.logic, "wide", 11), self.logic.near()))
        self.remote.choose(self.desk.strip(uuid(1)))
        self.remote.choose(self.desk.strip(uuid(0)))
        self.assertIn("levels of sends of 3 strips", self.shot("take", "near")["not_told"][0])
        self.assertEqual(self.shot("compare", "near")["not_compared"], ["pan and automation mode of 3 strips"])
        self.logic.received.clear()
        self.assertEqual(self.shot("take", "all", select_tracks=True)["not_told"], [])
        self.assertEqual([s["pan"] for s in self.remote.snapshots["all"]["strips"]], [0, 1, 2, 3, 4])
        self.assertEqual((self.sent("selectTrack")[-1], self.logic.selected), (1000, {0}))
        self.logic.strips[3]["pan"] = 40 / 127
        self.addCleanup(self.logic.strips[3].update, pan=67 / 127)
        told = self.shot("compare", "all")["differences"]
        self.logic.strips[3]["pan"] = 67 / 127
        self.assertEqual([(r["name"], r["what"], r["before"], r["after"]) for r in told], [("Voice", "pan", 3, -24)])

    def test_when_no_snapshot_is_taken(self):
        self.addCleanup(self.remote.snapshots.clear)
        with self.assertRaisesRegex(ValueError, "None was taken"):
            self.shot("compare", "start")
        self.shot("take", "start", tracks=[uuid(0)])
        self.assertEqual([len(s["strips"]) for s in self.remote.snapshots.values()], [1])
        with self.assertRaisesRegex(ValueError, "There is a snapshot 'start'"):
            self.shot("take", "start")
        with patch.dict(self.remote.session.last, {"/cs/transport/play": 1}), self.assertRaisesRegex(ValueError, "Stop it first"):
            self.shot("take", "more")
        with patch.object(snapshot, "MOST", 1), self.assertRaisesRegex(ValueError, "Forget one first: start"):
            self.shot("take", "more")
        with patch.object(snapshot, "_still", side_effect=[1, 2]), self.assertRaisesRegex(ValueError, "changed while it was read"):
            self.shot("take", "more")
        with patch.dict(self.remote.snapshots["start"], peer="Another"), self.assertRaisesRegex(ValueError, "taken from 'Another'"):
            self.shot("compare", "start")
        self.assertEqual((self.shot("forget", "start")["snapshots"], self.shot("list", None)["snapshots"]), ([], []))

    def fade(self, *changes):
        changes = list(changes)
        return self.desk.faders(changes, self.desk.faders(changes, None, False)["token"], True)

    def test_faders_of_tracks_and_of_an_aux(self):
        self.addCleanup(self.remote.snapshots.clear)
        self.remote.choose(self.desk.strip(uuid(0)))
        self.logic.wide = 2
        self.addCleanup(lambda: (setattr(self.logic, "wide", 11), self.logic.near()))
        self.remote.choose(self.desk.strip(uuid(1)))
        self.remote.choose(self.desk.strip(uuid(0)))
        self.shot("take", "start", select_tracks=True)
        self.logic.received.clear()
        done = self.fade(dict(track=uuid(0), by=-3), dict(track=uuid(1), by=-3, pan=-20), dict(track=uuid(4), db=-8))
        self.assertEqual((done["verified"], [r["after_db"] for r in done["changes"]], "also_moved" in done), (True, [-3.0, -3.0, -8.0], False))
        self.assertEqual(self.sent("selectTrack"), [1000, mixer.AUX + 2, 1000])  # two strips by one selection, the aux by another, and back
        told = self.shot("compare", "start")["differences"]
        self.assertEqual([(r["name"], r["what"], r["after"]) for r in told], [("Kick", "volume_db", -3.0), ("Snare", "volume_db", -3.0), ("Snare", "pan", -20), ("Reverb", "volume_db", -8.0)])
        self.assertTrue(self.fade(*done["put_back"])["verified"])
        self.assertTrue(self.shot("compare", "start")["same"])
        for row in told:  # as the comparison hands them out, one by one
            self.assertTrue(self.fade(row["put_back"])["verified"])

    def test_a_fader_that_does_not_move_and_a_group_that_does(self):
        self.logic.deaf = "Snare"
        with patch.object(desk.Desk, "until", lambda self, right, timeout=4, real=desk.Desk.until: real(self, right, min(timeout, 0.6))), self.assertRaisesRegex(ValueError, "'Snare' was sent.*Every fader is back"):
            self.fade(dict(track=uuid(0), by=-3), dict(track=uuid(1), by=-3))
        self.logic.deaf, self.logic.linked = None, {"Kick", "Snare"}
        done = self.fade(dict(track=uuid(0), by=-3))
        self.assertEqual((done["verified"], done["also_moved"]), (False, ["Snare"]))
        self.assertEqual(self.fade(*done["put_back"])["also_moved"], ["Snare"])
        done = self.fade(dict(track=uuid(0), by=-3), dict(track=uuid(1), by=-3))  # both asked: not twice
        self.assertEqual((done["verified"], [r["after_db"] for r in done["changes"]]), (True, [-3.0, -3.0]))
        self.fade(*done["put_back"])
        self.logic.linked = set()
        for strip in self.logic.strips:
            strip["volume"] = 90 / 127  # what a factor there and back leaves in the last digit
        self.logic.listing()
        time.sleep(0.3)

    def test_what_a_fader_does_not_take(self):
        for change, why in ((dict(track=uuid(0), by=9), "goes up to 5.98"), (dict(track=uuid(0)), "one of by"), (dict(track=uuid(0), by=1, db=0), "one of by"), (dict(track=uuid(0), pan=70), "from -64 to 63"),
                            (dict(track=uuid(0), db=True), "is a number"), (dict(track="nobody", by=1), "names no channel strip"), (dict(track=uuid(0), to=1), "one of by")):
            with self.assertRaisesRegex(ValueError, why):
                self.desk.faders([change], None, False)
        with self.assertRaisesRegex(ValueError, "every strip once"):
            self.desk.faders([dict(track=uuid(0), by=1), dict(track=uuid(0), pan=1)], None, False)
        self.assertEqual(self.sent("/cs/mixer/volume/"), [])

    def test_an_aux_with_the_number_of_a_track(self):
        rows = {r["name"]: r for r in mixer.read(self.remote.session)["tracks"]}
        self.assertEqual((rows["Snare"]["pan"], rows["Reverb"]["pan"]), (1, 4))
        last = {k: v for k, v in self.remote.session.last.items() if not k.endswith("/cs/mixer/track#2")}  # only the aux is in sight
        self.assertEqual(mixer.places(last), {1: "1", 3: "3", 4: "4", 5: "5"})
        self.assertTrue(mixer.fits("GhstInThHal", "Ghost in the Hallway") and mixer.fits("Вокл", "Вокал") and not mixer.fits("SmPl/1.3sNi", "Stereo Out"))

    def test_what_was_done_can_be_taken_back_after_a_lost_connection(self):
        self.insert("add", 0, plugin="Compressor")
        self.insert("add", 0, plugin="Limiter")
        self.remote.disconnect()
        self.assertEqual(self.remote.status()["own_actions"], [])
        time.sleep(0.5)
        self.assertIn("note", self.remote.connect(stand_in.NAME, 20))
        self.assertEqual(len(self.remote.own), 2)
        self.assertTrue(self.remote.undo(apply=True)["verified"])
        self.assertTrue(self.remote.undo(apply=True)["back_to_the_start"])

    def test_a_stack(self):
        ask = lambda *tracks: self.desk.stack([uuid(t) for t in tracks], "summing", None, False)
        with self.assertRaisesRegex(ValueError, "In between: 'Snare'"):
            ask(0, 2)
        done = self.desk.stack([uuid(1), uuid(0)], "summing", ask(1, 0)["token"], True)
        self.assertTrue(done["verified"])
        self.assertEqual((done["stack"][0]["input"], [t["output"] for t in done["after"]], done["routed_elsewhere"]), ("Bus 7", ["Bus 7", "Bus 7"], []))


if __name__ == "__main__":
    unittest.main()
