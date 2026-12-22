"""No Logic process, Audio Unit instance, Bonjour service or hardware required."""

import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from logicpad import Surface, unit_target
from logicpad.inventory import Inventory, assignments, render
from logicpad.layout import CONTROLS, selected_label
from logicpad.osc import message, string, unpack

W = "Test – Tracks"


class Wire:
    error = None
    registered = True
    peer = 12345

    def __init__(self, pid, receiver, port):
        self.pid, self.receiver, self.port = pid, receiver, port
        self.seq = 0
        self.sent = []
        self.data = {}
        self.silent = False

    def start(self):
        for k, v in {
            "track#": "1",
            "trackname": "Bass",
            "pluginname": "Amp",
            "page#": "1",
            "insertname1": "Amp",
            "mInsertEdit/12/1": 1.0,
            "parname1": "Gain",
            "value1": "5.0",
            "par1": 0.5,
        }.items():
            self.add("/3/" + k, v)

    def add(self, k, v):
        self.seq += 1
        self.data[k] = (v, self.seq, 0.0)

    def snapshot(self):
        return dict(self.data)

    def send(self, k, v=None):
        seq = self.seq
        self.sent.append((k, v))
        if self.silent:
            return seq
        if k in ("/3/page+", "/3/page-"):
            if v:
                self.add("/3/page#", "2" if k.endswith("+") else "1")
                self.add("/3/parname1", "Mix" if k.endswith("+") else "Gain")
        else:
            self.add(k, v)
            self.add("/3/value1", str(v * 10))
        return seq

    def validate(self):
        pass

    def settle(self, *args, **kwargs):
        pass

    def close(self):
        pass


class Project:
    def __init__(self):
        self.active = 1
        self.playing = False
        self.pid = 2
        self.steps = []
        self.running = True
        self.fail = False
        self.title = W

    def __call__(self, action, **kw):
        if action == "installation":
            return dict(
                pid=self.pid,
                logicRunning=self.running,
                units=[dict(name="Tape", id="aufx/TaPe/Tsts", vendor="Lab", type="aufx", version="1")],
            )
        if action == "session":
            return dict(window=self.title, playing=self.playing, recording=False, track_count=2)
        if action == "status":
            return dict(pid=self.pid)
        if action == "tracks":
            return dict(
                window=self.title, total=2, tracks=[dict(number=1, name="Bass"), dict(number=2, name="Kit")]
            )
        if action == "inspector":
            return dict(
                window=self.title,
                selected_track_numbers=[self.active],
                selection_method="AXSelectedChildren",
                inspector_strips=[
                    dict(
                        name="Bass" if self.active == 1 else "Kit", inserts=[dict(name="Amp", bypassed=False)]
                    )
                ],
            )
        if action == "plugin_displays":
            return dict(window=self.title, editors=[])
        if action == "inventory_select":
            assert kw["apply"] and kw["offset"] == self.active
            self.steps.append(kw["number"])
            if self.fail:
                raise RuntimeError("Unknown selection")
            self.active = kw["number"]
            return {}
        raise AssertionError(action)


class Tests(unittest.TestCase):
    def setUp(self):
        for name in ("logicpad.assignments", "logicpad.inventory.assignments"):
            replacement = patch(name, return_value=None)
            stub = replacement.start()
            stub.side_effect = lambda: dict(routes=[])
            self.addCleanup(replacement.stop)
        self.req = Project()
        self.pad = Surface(self.req, Wire)
        self.inv = Inventory(self.req, self.pad)
        self.pad.connect("open", apply=True)
        self.wire = self.pad.wire
        self.addCleanup(self.pad.close)

    def edit(self):
        row = self.pad.view("plugin")["controls"][0]
        return dict(handle=row["handle"], value=0.25, mode="normalized")

    def test_codec(self):
        b = message("/3/par1", 0.5)
        self.assertEqual(list(unpack(b)), [("/3/par1", 0.5)])
        t = string("/5/parname1") + string(",s") + string("Warmth")
        self.assertEqual(
            list(unpack(b"#bundle\0" + bytes(8) + struct.pack(">I", len(t)) + t)), [("/5/parname1", "Warmth")]
        )
        for bad in (b[:3], b"#bundle\0" + bytes(12), b"\xff\0\0\0"):
            with self.assertRaises(ValueError):
                list(unpack(bad))
        for bad in (-1, float("nan"), 1.1, True):
            with self.assertRaises(ValueError):
                message("/3/par1", bad)

    def test_profile(self):
        self.assertEqual(len(CONTROLS), 171)
        self.assertEqual(sum(bool(x.display) for x in CONTROLS.values()), 116)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "profile"
            self.assertEqual(assignments(f)["mapped"], 0)
            chunk = b"\x07\x0b/1/volume1\0\x0a\x0a/1/level1\0" + bytes(9)
            f.write_bytes(b"MROF" + bytes(4) + b"FCSSRDAF" + struct.pack("<I", len(chunk)) + chunk)
            self.assertEqual(assignments(f)["mapped"], 1)
        self.assertTrue(
            selected_label("BritshComboSynthLead", "British Combo Synth Lead", "British Combo Synth Lead")
        )
        self.assertFalse(selected_label("BritshComboSynthLead", "British Combo Synth Lead", "Another"))

    def test_conversions(self):
        self.assertAlmostEqual(unit_target(CONTROLS["/4/gain/1"], 0.5, dict(mode="eq_db", value=6)), 0.625)
        self.assertAlmostEqual(unit_target(CONTROLS["/2/pan1"], 0.5, dict(mode="pan", value=0)), 64 / 127)
        with self.assertRaises(ValueError):
            unit_target(CONTROLS["/3/mute"], 0, dict(mode="normalized", value=0.5))

    def test_steps_and_missing_labels(self):
        self.assertAlmostEqual(
            unit_target(CONTROLS["/5/par1"], 27 / 127, dict(mode="step127", value=2)), 29 / 127
        )
        with self.assertRaises(ValueError):
            unit_target(CONTROLS["/5/par1"], 0.321, dict(mode="step127", value=2))
        self.wire.add("/3/parname1", "-")
        self.assertFalse(self.pad.view("plugin")["controls"])

    def test_preview_write_restore(self):
        e = self.edit()
        self.assertFalse(self.pad.edit(W, [e])["applied"])
        self.assertEqual(self.wire.sent, [])
        x = self.pad.edit(W, [e], True)["items"][0]
        self.assertEqual(x["display"], "2.5")
        with self.assertRaises(ValueError):
            self.pad.edit(W, [e], True)
        self.assertEqual(self.pad.edit(W, [x["restore"]], True)["items"][0]["actual"], 0.5)

    def test_guard(self):
        e = self.edit()
        self.req.playing = True
        with self.assertRaises(ValueError):
            self.pad.edit(W, [e], True)
        self.req.playing = False
        self.req.active = 2
        with self.assertRaises(ValueError):
            self.pad.edit(W, [e], True)
        self.req.active = 1
        for key in ["par1", "parname1", "pluginname", "page#", "mInsertEdit/12/1"]:
            e = self.edit()
            self.wire.add("/3/" + key, self.wire.data["/3/" + key][0])
            with self.assertRaises(ValueError):
                self.pad.edit(W, [e], True)
        e = self.edit()
        self.req.pid += 1
        with self.assertRaises(ValueError):
            self.pad.edit(W, [e], True)
        self.assertFalse(self.wire.sent)

    def test_duplicate_feedback_peers(self):
        from logicpad.osc import endpoints

        with patch("logicpad.osc.subprocess.run") as run:
            run.return_value.stdout = "p100\nn*:7000\nn127.0.0.1:8000->127.0.0.1:17931\n"
            self.assertEqual(endpoints(100, 17931, 7000), {8000})
            run.return_value.stdout += "n127.0.0.1:8001->127.0.0.1:17931\n"
            with self.assertRaises(RuntimeError):
                endpoints(100, 17931, 7000)

    def test_verified_feedback(self):
        e = self.edit()
        self.assertFalse(self.pad.edit(W, [e])["verified"])
        noop = self.pad.edit(W, [dict(e, value=0.5)], True)
        self.assertFalse(noop["verified"])
        self.assertEqual(noop["sent"], 0)
        changed = self.pad.edit(W, [e], True)
        self.assertTrue(changed["verified"])
        self.assertTrue(changed["items"][0]["observed"]["fresh"])

    def test_no_reply(self):
        self.wire.silent = True
        r = self.pad.edit(W, [self.edit()], True)
        self.assertEqual(r["items"][0]["result"], "unconfirmed")
        self.assertEqual(len(self.wire.sent), 1)
        self.assertNotIn("handle", self.pad.view("plugin")["controls"][0])

    def test_scan(self):
        self.inv.snapshot()
        info = self.pad.view()
        with patch("logicpad.time.sleep"):
            r = self.pad.scan(W, 3)
        self.assertTrue(r["restored"])
        self.assertEqual([p["page"] for p in r["pages"]], ["1", "2"])
        self.inv.record(info, r["pages"])
        self.assertEqual(self.inv.query("pages", "Mix")["total"], 1)
        self.assertNotIn('"handle"', json.dumps(self.inv.snapshot()))

    def test_walk(self):
        self.pad.close()
        self.assertFalse(self.inv.walk(W, [2])["applied"])
        self.assertEqual(self.req.steps, [])
        self.assertTrue(self.inv.walk(W, [2], True)["restored"])
        self.assertEqual(self.req.steps, [2, 1])
        self.assertEqual(self.inv.snapshot()["project"]["inspected"], 2)
        self.req.title = "New"
        self.assertEqual(self.inv.snapshot()["project"]["inspected"], 1)
        self.req.fail = True
        self.assertFalse(self.inv.walk("New", [2], True)["restored"])
        self.assertEqual(self.req.steps, [2, 1, 2])

    def test_offline(self):
        self.pad.close()
        self.req.running = False
        with self.assertRaisesRegex(ValueError, "Logic is closed"):  # the cause, not advice about a window that is not there
            self.inv.walk(W, [2])
        self.assertEqual(self.inv.query(query="Tape")["total"], 1)
        self.assertFalse(self.inv.probe("aufx/TaPe/Tsts", "Tape")["applied"])
        self.assertEqual(self.inv.snapshot()["tracks"], [])
        payload = "</script><img src=x>"
        self.assertNotIn(payload, render(dict(name=payload)))


if __name__ == "__main__":
    unittest.main()
