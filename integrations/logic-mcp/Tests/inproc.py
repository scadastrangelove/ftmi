"""Offline checks of the in-process key command tools (inproc/key_commands.py). No Logic: the bridge client is replaced."""

import asyncio
import io
import json
import mmap
import re
import struct
from contextlib import redirect_stdout
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inproc import key_commands as kc


# What the route probe answered on 2026-12-22 02:25 for "keyseq 3,2259": Play ran, the Piano Roll command was
# refused (rc is a leftover register there — anything but 1 means refused).
ANSWER = {
    "commands": [
        {"number": 3, "rc": 1, "undo_before": "Can’t Undo", "undo_after": "Can’t Undo",
         "menu_undo_before": "(disabled) Can’t Undo", "menu_undo_after": "(disabled) Can’t Undo",
         "menu_redo_before": "(disabled) Can’t Redo", "menu_redo_after": "(disabled) Can’t Redo"},
        {"number": 2259, "rc": 1327293568, "undo_before": "Can’t Undo", "undo_after": "Can’t Undo",
         "menu_undo_before": "(disabled) Can’t Undo", "menu_undo_after": "(disabled) Can’t Undo",
         "menu_redo_before": "(disabled) Can’t Redo", "menu_redo_after": "(disabled) Can’t Redo"},
    ],
    "transport": "11=0 12=0 13=1 14=0",
}

# A command waiting in a dialog, as the probe answered it in the gate's host on 2026-12-22 (route.m, minihost --dialogs).
TOKEN = "0123456789abcdef"
DIALOG = {"token": TOKEN, "title": "", "class": "NSKVONotifying__NSAlertPanel", "text": "Split the note?\nOne note crosses the playhead position.",
          "buttons": [{"index": 0, "title": "Split", "role": "default"}, {"index": 1, "title": "Keep it whole", "role": "other"},
                      {"index": 2, "title": "Cancel", "role": "cancel"}],
          "choices": [{"index": 0, "title": "Keep", "selected": True}, {"index": 1, "title": "Shorten", "selected": False}, {"index": 2, "title": "Split", "selected": False}]}
CHOSEN = {"pressed": "-[CLgAppManager performModalSessionButtonCell:]", "button": DIALOG["buttons"][0], "dialog_open": False, "pending": False,
          "choice": {"index": 2, "title": "Split"},
          "outcome": {"commands": [{"number": 574, "rc": 1, "undo_before": "Can’t Undo", "undo_after": "Split Regions", "menu_undo_before": "", "menu_undo_after": "", "menu_redo_before": "", "menu_redo_after": "",
                                   "dialog": DIALOG, "answered": {"index": 0, "title": "Split", "role": "default", "pressed": "-[CLgAppManager performModalSessionButtonCell:]", "choice": {"index": 2, "title": "Split"}}}]}}
PENDING = {"pending": True, "commands": [], "command": 574, "dialog": DIALOG}
OUTCOME = {"stopped": "command 574 raised a dialog; the command that followed (761) was not sent, they were planned without its answer",
           "commands": [{"number": 574, "rc": 1, "undo_before": "Can’t Undo", "undo_after": "Can’t Undo",
                         "menu_undo_before": "(disabled) Can’t Undo", "menu_undo_after": "(disabled) Can’t Undo",
                         "menu_redo_before": "(disabled) Can’t Redo", "menu_redo_after": "(disabled) Can’t Redo", "dialog": DIALOG,
                         "answered": {"index": 2, "title": "Cancel", "role": "cancel", "pressed": "-[CLgAppManager performModalSessionButtonCell:]"}}]}
ANSWERED = {"pressed": "-[CLgAppManager performModalSessionButtonCell:]", "button": DIALOG["buttons"][2],
            "dialog_open": False, "pending": False, "outcome": OUTCOME}


def served(answers):
    """No socket is pinged and nothing is sent: the bridge answers through a fake client, by the probe's argument.
    "answers" maps the start of an argument to what the probe would answer; everything else gets ANSWER."""
    class FakeClient:
        sent = []

        def bridges(self):
            return [("/tmp/ftmi-bridge/1.sock", kc.PROCESS, 1)]

        def _exchange(self, path, command, arguments, timeout):
            FakeClient.sent.append(dict(arguments, timeout=timeout))
            for prefix, text in answers.items():
                if arguments["arg"].startswith(prefix):
                    return {"result": json.dumps(text)}
            return {"result": json.dumps(ANSWER)}

    def decorate(test):
        def run(test_case):
            FakeClient.sent = []
            return patch.object(kc, "_client", lambda: FakeClient())(test)(test_case)
        return run
    return decorate


offline = served({})


class TableTests(unittest.TestCase):
    def test_table_is_logics_own(self):
        rows = kc.load_table()
        self.assertEqual(len(rows), 1894)
        self.assertEqual(len({row["number"] for row in rows}), 1893)
        self.assertEqual(len({row["group"] for row in rows}), 25)
        by_number = {row["number"]: row for row in rows}
        self.assertEqual(by_number[3]["name"], "Play")
        self.assertEqual(by_number[765]["name"], "Delete")
        self.assertEqual(by_number[941]["name"], "Delete - Step Input")  # what the old Logic Remote called "Delete"
        self.assertTrue(all(row["name"] == row["name"].strip() for row in rows))

    def test_find(self):
        self.assertEqual([row["number"] for row in kc.find("574")], [574])
        self.assertEqual([row["number"] for row in kc.find("split regions/events at playhead position")], [574])
        self.assertEqual(len(kc.find("Nudge Region/Event Position")), 24)
        self.assertEqual(kc.find("no such command anywhere"), [])
        self.assertEqual(kc.find("  "), [])

    def test_classify(self):
        self.assertEqual(kc.classify("Play"), {"irreversible": False, "destructive": False, "dialog": False, "record": False})
        self.assertTrue(kc.classify("Bounce…")["dialog"])
        self.assertTrue(kc.classify("Split Regions/Events at Playhead Position")["dialog"])  # asked about a note crossing the playhead
        self.assertFalse(kc.classify("Join Regions/Notes")["dialog"])
        self.assertTrue(kc.classify("Record")["record"])
        self.assertTrue(kc.classify("Capture as Recording and Play")["record"])
        self.assertTrue(kc.classify("Delete")["destructive"])
        self.assertTrue(kc.classify("Repeat Section Between Locators (Global)")["destructive"])
        self.assertFalse(kc.classify("Record off for all")["record"])
        for name in ("Cut", "Spot Erase", "Cut Section Between Locators (Global)", "Trim to Active Comp Sections"):
            self.assertTrue(kc.classify(name)["destructive"], name)	# passed the first patterns, which looked at the first word only
        self.assertTrue(kc.classify("Set Rounded Locators and Record")["record"])


class PlanTests(unittest.TestCase):
    @offline
    def test_plan_by_number_and_by_name(self):
        by_number = kc.plan("574", ["dialog"])
        by_name = kc.plan("Split Regions/Events at Playhead Position", ["dialog"])
        self.assertEqual(by_number["command"], by_name["command"])
        self.assertEqual(by_number["command"]["number"], 574)
        self.assertTrue(by_number["ready"], by_number)
        self.assertTrue(by_number["verified_live"])

    @offline
    def test_same_number_in_two_groups_is_one_command(self):
        plan = kc.plan("Set Region Anchor to Playhead")
        self.assertEqual(plan["command"]["number"], 1846)
        self.assertEqual(plan["command"]["group"], "Audio File Editor / Main Window Tracks")

    @offline
    def test_warnings_need_allow(self):
        delete = kc.plan("765")
        self.assertEqual(delete["missing_allow"], ["destructive"])
        self.assertFalse(delete["ready"])
        self.assertTrue(kc.plan("765", ["destructive"])["ready"])
        bounce = kc.plan("1151")
        self.assertEqual(sorted(bounce["warnings"].items()), [("destructive", True), ("dialog", True), ("irreversible", True), ("record", False)])

    @offline
    def test_the_risk_decides_not_whether_it_was_tried(self):
        names = {row["number"]: row["name"] for row in kc.load_table()}
        for number, name in {**kc.VERIFIED, **kc.BLOCKED}.items():
            self.assertEqual(names[number], name)
        with patch.object(kc, "status", lambda: dict(loaded=True)):
            transpose = kc.plan("391")
            at_once = {number for number in names if kc.plan(str(number))["ready"]}
        self.assertEqual((transpose["verified_live"], transpose["ready"]), (False, True))
        self.assertGreater(len(at_once), 1500)
        for name in ("Save", "Bounce…", "Delete File(s)", "Delete Undo History", "Export Selection as Audio File…", "Store as Default Pattern Template"):
            self.assertTrue(kc.classify(name)["irreversible"], name)
        self.assertFalse(kc.classify("Save as Zoom 1")["irreversible"])

    @offline
    def test_join_says_what_its_undo_leaves(self):
        plan = kc.plan("Join Regions/Notes")
        self.assertIn("pitch bends", plan["caution"])
        self.assertEqual(plan["missing_allow"], ["destructive"])
        self.assertIsNone(kc.plan("3")["caution"])

    @offline
    def test_closing_and_quitting_are_never_sent(self):
        everything = ["irreversible", "destructive", "dialog", "record"]
        for number in kc.BLOCKED:
            plan = kc.plan(str(number), everything)
            self.assertEqual((plan["blocked"], plan["ready"]), (True, False))
            with self.assertRaises(ValueError):
                kc.execute(str(number), everything)
            with self.assertRaises(ValueError):	# the lowest level refuses too, in the middle of a sequence as well
                kc.run([3, number])
        with patch("sys.stderr", io.StringIO()) as err:
            self.assertEqual(kc.main(["key_commands.py", "run", "760", "--apply", "--allow", ",".join(everything)]), 1)
        self.assertIn("never sent", err.getvalue())
        self.assertEqual(kc._client().sent, [])

    def test_ambiguous_and_unknown(self):
        with self.assertRaises(ValueError) as refused:
            kc.plan("Zoom")
        self.assertIn("names 38 commands", str(refused.exception))
        with self.assertRaises(ValueError) as refused:
            kc.plan("9999")
        self.assertIn("names 0 commands", str(refused.exception))


class RunTests(unittest.TestCase):
    @offline
    def test_answer_is_read_per_command(self):
        outcome = kc.run([3, 2259])
        first, second = outcome["commands"]
        self.assertEqual((first["name"], first["executed"]), ("Play", True))
        self.assertEqual((second["name"], second["executed"]), ("Include Non-Note MIDI Events", False))
        self.assertEqual(outcome["transport"], ANSWER["transport"])

    @offline
    def test_dialog_handling_is_passed_to_the_probe(self):
        kc.run([3], dialogs="cancel")
        self.assertTrue(kc._client().sent[-1]["arg"].endswith(" cancel"))
        kc.run([3])
        self.assertFalse(kc._client().sent[-1]["arg"].endswith(" cancel"))	# by default the dialog is the caller's to answer
        with self.assertRaises(ValueError):
            kc.run([3], dialogs="press")

    @offline
    def test_the_client_outlasts_the_probe(self):
        source = kc.RUN_PROBE.read_text(encoding="utf-8")
        per_command = float(re.search(r"budget = numbers\.count \* \(gap \+ ([\d.]+)\) \+ kMainTimeout;", source).group(1))
        main = float(re.search(r"kMainTimeout = (\d+);", source).group(1))
        for numbers, gap in (([3], 1.2), ([3] * 8, 0.4), ([3] * 8, 5.0)):
            kc.run(numbers, gap)
            self.assertGreater(kc._client().sent[-1]["timeout"], len(numbers) * (gap + per_command) + main + 1)

    def test_a_probe_goes_only_into_the_process_that_was_named(self):
        for command, sent in (("load", False), ("ping", True)):
            client = kc._client()	# a fresh copy of bridge/bridge.py: only Logic is up, the test host is not
            client.PREFERRED = "minihost"
            client.bridges = lambda: [("/tmp/ftmi-bridge/1.sock", kc.PROCESS, 1)]
            reached = []
            client._exchange = lambda path, *rest: reached.append(path) or {}
            with patch("sys.stderr", io.StringIO()):
                try:
                    client.call(command)
                except SystemExit:
                    pass
            self.assertEqual(bool(reached), sent, command)

    def test_the_dispatcher_signature_names_one_function(self):
        binary = Path("/Applications/Logic Pro X.app/Contents/MacOS/Logic Pro X")
        source = kc.RUN_PROBE.read_text(encoding="utf-8")
        address = int(re.search(r"kDispatcherAddress = (0x[0-9a-f]+);", source).group(1), 16)
        words = [int(word, 16) for word in re.findall(r"0x[0-9a-f]{8}", re.search(r"kDispatcherSignature\[\] = \{(.*?)\};", source, re.S).group(1))]
        self.assertEqual(len(words), 12)
        if not binary.exists():
            self.skipTest("no Logic on this Mac")
        with binary.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
            slices = [struct.unpack(">5I", data[8 + 20 * i:28 + 20 * i]) for i in range(struct.unpack(">I", data[4:8])[0])]
            start, size = next((row[2], row[3]) for row in slices if row[0] == 0x0100000C)	# arm64
            pattern = struct.pack("<12I", *words)
            first = data.find(pattern, start, start + size)
            if first < 0:
                self.skipTest("another build of Logic than 10.6.2 (5439)")
            self.assertEqual(first - start, address - 0x100000000)
            self.assertEqual(data.find(pattern, first + 4, start + size), -1)

    @served({"dialog": DIALOG, "answer": ANSWERED})
    def test_answer_is_for_the_dialog_that_was_read(self):
        for token in ("", "short", "0123456789abcdeg", TOKEN + " choice=1"):
            with self.assertRaises(ValueError):
                kc.answer("cancel", token)
        self.assertEqual(kc._client().sent, [])
        with self.assertRaises(ValueError) as refused:	# a title is looked up in the open dialog: it has to be the same one
            kc.answer("Keep it whole", "f" * 16)
        self.assertIn("Another dialog", str(refused.exception))
        self.assertFalse([sent for sent in kc._client().sent if sent["arg"].startswith("answer")])

    def test_the_model_decides_and_the_labels_stand_in(self):
        model = {"regions": 11, "notes": 2950, "events": 40, "tracks": 46, "digest": "a" * 16}
        silent = {"undo_before": "Can’t Undo", "undo_after": "Can’t Undo", "menu_undo_before": "(disabled) Can’t Undo", "menu_undo_after": "(disabled) Can’t Undo"}
        named = dict(silent, menu_undo_after="Undo Split Regions")
        cut = dict(model, regions=12, notes=2951, digest="b" * 16)
        cases = [
            # the model was read: it decides, whatever the labels say
            (dict(silent, model_before=model, model_after=cut), {"changed": True, "source": "model", "regions": [11, 12], "notes": [2950, 2951]}),
            (dict(silent, model_before=model, model_after=dict(model, digest="c" * 16)), {"changed": True, "source": "model"}),	# a nudge
            (dict(named, model_before=model, model_after=dict(model)), {"changed": False, "source": "model"}),	# a label that came late
            (dict(silent, model_before=dict(model, tracks=46), model_after={k: v for k, v in model.items() if k != "tracks"}), {"changed": False, "source": "model"}),
            # it was not: the labels, and their silence proves nothing
            (dict(named, model_before=model, model_after=None), {"changed": True, "source": "undo_labels"}),
            (dict(named, model_before=None, model_after=cut), {"changed": True, "source": "undo_labels"}),
            (dict(silent, model_before=None, model_after=None), {"changed": None, "source": None}),
            (silent, {"changed": None, "source": None}),	# a probe that does not read the model
            (dict(named, menu_undo_before="Undo Split Regions"), {"changed": None, "source": None}),	# the same name as before says nothing new
        ]
        for record, effect in cases:
            self.assertEqual(kc._effect(record), effect, record)

    @served({"keyseq 574,761": PENDING})
    def test_a_dialog_comes_back_at_once(self):
        outcome = kc.run([574, 761])
        self.assertTrue(outcome["pending"])
        self.assertEqual(outcome["command"], 574)
        self.assertEqual([button["title"] for button in outcome["dialog"]["buttons"]], ["Split", "Keep it whole", "Cancel"])
        self.assertIn("logic_dialog_answer", outcome["next"])
        self.assertNotIn("stopped", outcome)

    @served({"keyseq 574": PENDING, "dialog": DIALOG, "answer default": CHOSEN, "answer": ANSWERED})
    def test_answer_by_role_index_and_title(self):
        self.assertEqual(kc.answer("cancel", TOKEN)["pressed"], "-[CLgAppManager performModalSessionButtonCell:]")
        self.assertEqual(kc._client().sent[-1]["arg"], f"answer cancel token={TOKEN} 6")
        kc.answer("Keep it whole", TOKEN)
        self.assertEqual(kc._client().sent[-1]["arg"], f"answer 1 token={TOKEN} 6")	# a title becomes the button's index
        kc.answer("2", TOKEN)
        self.assertEqual(kc._client().sent[-1]["arg"], f"answer 2 token={TOKEN} 6")
        result = kc.answer("default", TOKEN, wait=2.5)	# the default button, no choice: the canned answer is the split that went through
        self.assertEqual(kc._client().sent[-1]["arg"], f"answer default token={TOKEN} 2.5")
        self.assertEqual(result["outcome"]["commands"][0]["name"], "Split Regions/Events at Playhead Position")
        self.assertTrue(result["outcome"]["commands"][0]["executed"])
        self.assertNotIn("stopped", result["outcome"])
        cancelled = kc.answer("cancel", TOKEN)["outcome"]	# the same command cancelled: stopped, and nothing was done
        self.assertIn("was not sent", cancelled["stopped"])
        self.assertFalse(cancelled["commands"][0]["executed"])
        with self.assertRaises(ValueError):
            kc.answer("Delete everything", TOKEN)

    @served({"dialog": DIALOG, f"answer default token={TOKEN} choice=2": CHOSEN, "answer": ANSWERED})
    def test_a_choice_is_picked_before_the_button(self):
        chosen = kc.answer("default", TOKEN, choice="Split")
        self.assertEqual(kc._client().sent[-1]["arg"], f"answer default token={TOKEN} choice=2 6")	# the title became the cell's index
        self.assertEqual(chosen["choice"], {"index": 2, "title": "Split"})
        record = chosen["outcome"]["commands"][0]
        self.assertEqual((record["answered"]["role"], record["executed"], record["action"]), ("default", True, "Split Regions"))
        # seen live 22.12 08:08: right after a dialog Logic's undo label still says "Can't Undo" while the menu already names the action
        lagging = kc._decorate({"commands": [dict(record, undo_after="Can’t Undo", menu_undo_after="Undo Split Regions")]})
        self.assertEqual(lagging["commands"][0]["action"], "Split Regions")
        self.assertIsNone(kc._decorate({"commands": [dict(record, undo_after="Can’t Undo", menu_undo_after="(disabled) Can’t Undo")]})["commands"][0]["action"])
        kc.answer("default", TOKEN, choice="1")	# an index goes as it is
        self.assertEqual(kc._client().sent[-1]["arg"], f"answer default token={TOKEN} choice=1 6")
        with self.assertRaises(ValueError) as refused:
            kc.answer("default", TOKEN, choice="No such option")
        self.assertIn("not a choice", str(refused.exception))
        cancelled = kc.answer("cancel", TOKEN)["outcome"]["commands"][0]	# a cancelled dialog: Logic answers 1, nothing was done
        self.assertEqual((cancelled["rc"], cancelled["executed"]), (1, False))

    @served({"dialog": {"none": True}, "answer": {"error": "no modal dialog is open"}})
    def test_answer_needs_an_open_dialog(self):
        self.assertEqual(kc.dialog(), {"none": True})
        with self.assertRaises(ValueError) as refused:
            kc.answer("Cancel", TOKEN)
        self.assertIn("No modal dialog is open", str(refused.exception))

    @served({"outcome 3": {"pending": False, "dialog_open": False, "outcome": OUTCOME},
             "outcome": {"pending": True, "dialog_open": True, "command": 574, "dialog": DIALOG, "outcome": None}})
    def test_outcome_waits_when_asked_to(self):
        self.assertTrue(kc.outcome()["pending"])
        self.assertEqual(kc._client().sent[-1]["arg"], "outcome 0")
        over = kc.outcome(3)
        self.assertFalse(over["pending"])
        self.assertEqual(over["outcome"]["commands"][0]["number"], 574)
        self.assertFalse(over["outcome"]["commands"][0]["executed"])	# the canned outcome is the cancelled one

    @offline
    def test_fallback_is_named(self):
        self.assertEqual(kc.plan("5")["fallback"], 'logic_transport(control="play", enabled=False)')
        self.assertEqual(kc.plan("574")["fallback"], "the interface tools of this server")

    def test_bounds(self):
        for numbers in ([], [0], [4001], list(range(1, 10)), [3.5]):
            with self.assertRaises(ValueError):
                kc.run(numbers)

    @offline
    def test_execute_refuses_without_allow_and_runs_with(self):
        with self.assertRaises(ValueError):
            kc.execute("765")
        self.assertEqual(kc.execute("3")["outcome"]["commands"][0]["executed"], True)

    @served({"keyseq 574": PENDING})
    def test_execute_reports_a_dialog_upstairs(self):
        result = kc.execute("574", ["dialog"])
        self.assertTrue(result["pending"])
        self.assertEqual(result["dialog"]["text"].splitlines()[0], "Split the note?")
        self.assertIn("logic_dialog_answer", result["next"])

    @offline
    def test_execute_needs_the_bridge(self):
        with patch.object(kc, "status", lambda: dict(loaded=False, pid=None)):
            with self.assertRaises(kc.BridgeError):
                kc.execute("3")

    def test_payload_name_follows_the_source(self):
        with patch.object(kc.subprocess, "run") as run:
            source = Path(kc.RUN_PROBE)
            expected = "route-" + __import__("hashlib").sha1(source.read_bytes()).hexdigest()[:8] + ".dylib"
            existing = Path(kc.tempfile.gettempdir()) / "ftmibridge-probes" / expected
            existing.parent.mkdir(parents=True, exist_ok=True)
            existing.touch()
            self.assertEqual(kc.payload(source).name, expected)
            run.assert_not_called()


class ToolTests(unittest.TestCase):
    def test_five_tools_register(self):
        server = FastMCP("test")
        names = kc.register(server, threading.RLock())
        listed = sorted(tool.name for tool in asyncio.run(server.list_tools()))
        self.assertEqual(listed, sorted(names))
        self.assertEqual(listed, ["logic_bridge", "logic_dialog", "logic_dialog_answer", "logic_key_command", "logic_key_commands"])
        by_name = {tool.name: tool for tool in asyncio.run(server.list_tools())}
        self.assertTrue(by_name["logic_dialog"].annotations.readOnlyHint)
        self.assertFalse(by_name["logic_dialog_answer"].annotations.readOnlyHint)

    @served({"keyseq 574": PENDING, "dialog": DIALOG, "answer": ANSWERED})
    def test_the_dialog_tools_go_through_the_module(self):
        server = FastMCP("test")
        kc.register(server, threading.RLock())
        read, press = called(server, "logic_dialog", {}), called(server, "logic_dialog_answer", {"button": "cancel", "token": TOKEN})
        self.assertEqual(read["buttons"][0]["role"], "default")
        self.assertFalse(press["pending"])
        self.assertIn("was not sent", press["outcome"]["stopped"])

    @offline
    def test_preview_sends_nothing(self):
        server = FastMCP("test")
        kc.register(server, threading.RLock())
        tool = next(tool for tool in asyncio.run(server.list_tools()) if tool.name == "logic_key_command")
        self.assertIn("command", tool.inputSchema["properties"])
        self.assertIn("apply", tool.inputSchema["properties"])
        out = io.StringIO()
        with redirect_stdout(out):
            code = kc.main(["key_commands.py", "run", "3,5"])
        self.assertEqual(code, 0)
        previews = json.loads(out.getvalue())
        self.assertEqual([preview["command"]["number"] for preview in previews], [3, 5])
        self.assertTrue(all(preview["ready"] for preview in previews))

    @offline
    def test_cli_apply_checks_allow_before_sending(self):
        with patch.object(kc, "run", side_effect=AssertionError("must not be called")) as run, patch("sys.stderr", io.StringIO()) as err:
            self.assertEqual(kc.main(["key_commands.py", "run", "3,765", "--apply"]), 1)
            run.assert_not_called()
        self.assertIn("--allow: destructive", err.getvalue())

    @served({"keyseq 574": PENDING, "dialog": DIALOG, "answer": ANSWERED})
    def test_cli_dialog_flow(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(kc.main(["key_commands.py", "run", "574", "--apply", "--allow", "dialog"]), 0)
            self.assertEqual(kc.main(["key_commands.py", "answer", "Cancel", "--token", TOKEN, "--wait", "3"]), 0)
        stream = out.getvalue()
        decoder = json.JSONDecoder()
        pending, used = decoder.raw_decode(stream)
        answered, _ = decoder.raw_decode(stream[used:].lstrip())
        self.assertTrue(pending["pending"])
        self.assertEqual(kc._client().sent[-1]["arg"], f"answer cancel token={TOKEN} 3")
        self.assertEqual(answered["outcome"]["commands"][0]["number"], 574)


def called(server, name, arguments):
    """What a tool of the server answers, as the data it is — whatever shape this FastMCP hands tool calls back in."""
    result = asyncio.run(server.call_tool(name, arguments))
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], dict):
        return result[1]
    if isinstance(result, dict):
        return result
    return json.loads(result[0].text)


if __name__ == "__main__":
    unittest.main()
