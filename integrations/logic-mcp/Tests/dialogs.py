"""The dialog flow of inproc/key_commands.py on the gate's host — a real modal alert, no Logic.

minihost --hostile --dialogs (bridge/minihost.m) carries a stand-in dispatcher whose command 1 asks a question in a
modal alert — three buttons and a radio group "Keep / Shorten / Split", the shape of Logic's question about notes
crossing a split point — and a double of what Logic has for pressing a button in such a loop. Through the real
bridge server and the real probe: a command that raises the dialog comes back at once, answer() presses the button
in a second call while the first is still waiting, the rest of the sequence does not run. Needs what bridge/build.sh
makes:

    .venv/bin/python -I -B Tests/dialogs.py
"""

import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "bridge"
LOGDIR = Path(os.environ.get("TMPDIR", "/tmp")) / "ftmi-bridge-trial"
HOSTLOG = LOGDIR / "dialogs-host.log"	# the host writes here what its dialog answered
sys.path.insert(0, str(ROOT))
from inproc import key_commands as kc

real_client = kc._client()	# bridge/bridge.py as it is: only its socket is chosen for it


class HostClient:
	"""The bridge client, aimed at this test's own host by its socket — never by process name, which other hosts share."""

	def __init__(self, pid):
		self.path = f"/tmp/ftmi-bridge/{pid}.sock"

	def bridges(self):
		return [(self.path, kc.PROCESS, 1)]

	def _exchange(self, path, command, arguments, timeout):
		return real_client._exchange(path, command, arguments, timeout)


def start_host(shape, dispatcher="ftmiHostDialogDispatcher"):
	"""minihost with the dialog doubles, up for 40 s; shape picks what its app manager looks like (ok, missing, int),
	dispatcher the function of the host that stands in for Logic's."""
	minihost, component = BRIDGE / "build" / "minihost", BRIDGE / "build" / "FTMIBridge.component" / "Contents" / "MacOS" / "FTMIBridge"
	if not (minihost.exists() and component.exists()):
		raise unittest.SkipTest("run bridge/build.sh first")
	if b"ftmiHostDialogDispatcher" not in minihost.read_bytes():
		raise unittest.SkipTest("build/minihost predates --dialogs: run bridge/build.sh first")
	kc.payload(kc.RUN_PROBE)
	LOGDIR.mkdir(parents=True, exist_ok=True)
	HOSTLOG.write_text("")
	env = dict(os.environ, FTMI_PROBE_DISPATCHER=dispatcher, FTMI_PROBE_REGISTRY="ftmiHostRegistry", FTMI_PROBE_OWNED="ftmiHostOwned", FTMI_HOST_APPMANAGER=shape)
	with open(HOSTLOG, "w") as log:
		process = subprocess.Popen([str(minihost), "--hostile", "--dialogs", "--bundle", str(component), "40"], env=env, stdout=log, stderr=subprocess.STDOUT)
	client = HostClient(process.pid)
	for _ in range(60):
		try:
			real_client._exchange(client.path, "ping", {}, 1.5)
			return process, client
		except (OSError, ValueError):
			if process.poll() is not None:
				raise RuntimeError(f"the host left at once ({process.returncode}): {HOSTLOG.read_text()[-300:]}")
			time.sleep(0.25)
	process.kill()
	raise RuntimeError("the host did not open its bridge")


def stop_host(process):
	"""Ends the host; answers what its dialogs reported, one line per dialog it showed."""
	process.terminate()
	try:
		process.wait(5)
	except subprocess.TimeoutExpired:
		process.kill()
	time.sleep(0.2)
	return [line.strip() for line in HOSTLOG.read_text().splitlines() if line.startswith("dialog answered")]


class DialogFlow(unittest.TestCase):
	"""One run per shape of the host's app manager: Logic's method, none, one of another signature."""

	def check_flow(self, shape, pressed_by):
		process, client = start_host(shape)
		try:
			with patch.object(kc, "_client", lambda: client):
				started = time.time()
				pending = kc.run([1, 2], gap=0.4)
				self.assertLess(time.time() - started, 3, "a dialog must come back before it is answered")
				self.assertTrue(pending["pending"], pending)
				self.assertEqual(pending["command"], 1)
				self.assertEqual(pending["dialog"]["text"].splitlines()[0], "Split the note?")
				self.assertEqual([(b["index"], b["role"]) for b in pending["dialog"]["buttons"]], [(0, "default"), (1, "other"), (2, "cancel")])	# NSAlert puts Cancel last
				self.assertEqual([(c["index"], c["title"], c["selected"]) for c in pending["dialog"]["choices"]], [(0, "Keep", True), (1, "Shorten", False), (2, "Split", False)])
				self.assertIn("logic_dialog_answer", pending["next"])

				self.assertEqual(kc.dialog()["buttons"][2]["title"], "Cancel")	# a second client while the first one's command waits
				self.assertEqual(real_client._exchange(client.path, "ping", {}, 2)["pong"], True)
				first = pending["dialog"]["token"]
				self.assertEqual(kc.dialog()["token"], first)	# the same dialog reads the same
				answered = kc.answer("cancel", first, wait=8)
				self.assertIn(pressed_by, answered["pressed"], answered)
				self.assertEqual(answered["button"]["index"], 2)
				self.assertFalse(answered["pending"])
				self.assertFalse(answered["dialog_open"])
				self.assertIn("was not sent", answered["outcome"]["stopped"])
				self.assertEqual([c["number"] for c in answered["outcome"]["commands"]], [1])
				cancelled = answered["outcome"]["commands"][0]
				self.assertEqual((cancelled["answered"]["role"], cancelled["executed"]), ("cancel", False))	# ran its course, did nothing

				plain = kc.run([2], gap=0.4)	# no dialog: as before
				self.assertNotIn("pending", plain)
				self.assertTrue(plain["commands"][0]["executed"])

				quick = kc.run([1], gap=0.4, dialogs="cancel")	# cancelled on the spot, without the caller
				self.assertNotIn("pending", quick)
				self.assertIn(pressed_by, quick["commands"][0]["pressed"])
				self.assertNotIn("stopped", quick)

				token = kc.run([1], gap=0.4)["dialog"]["token"]
				self.assertNotEqual(token, first)	# the same words, another dialog
				for button in ("default", "0", "Split"):	# the answer to the earlier one is not for this one
					with self.assertRaises(ValueError) as refused:
						kc.answer(button, first, wait=8)
					self.assertIn("nothing was pressed", str(refused.exception))
				self.assertIn("token", kc._json(kc._load(kc.RUN_PROBE, "answer default", 6))["error"])	# the probe wants one too
				self.assertEqual(kc.dialog()["token"], token)	# still open, untouched
				with self.assertRaises(ValueError):	# not one of the dialog's choices: nothing is touched
					kc.answer("default", token, choice="Bogus", wait=8)
				answered = kc.answer("default", token, choice="Split", wait=8)	# by role, with a choice picked by title first
				self.assertEqual((answered["choice"]["index"], answered["choice"]["title"]), (2, "Split"))
				self.assertEqual([c["selected"] for c in answered["choices"]], [False, False, True])
				self.assertFalse(answered["pending"])
				self.assertNotIn("stopped", answered["outcome"])
				chosen = answered["outcome"]["commands"][0]
				self.assertEqual((chosen["number"], chosen["answered"]["role"], chosen["executed"]), (1, "default", True))

				token = kc.run([1], gap=0.4)["dialog"]["token"]
				answered = kc.answer("0", token, choice="1", wait=8)	# indexes, both of them
				self.assertEqual((answered["button"]["index"], answered["choice"]["index"]), (0, 1))
				token = kc.run([1], gap=0.4)["dialog"]["token"]
				self.assertTrue(kc.outcome()["pending"])
				answered = kc.answer("Keep it whole", token, wait=8)	# by title, no choice
				self.assertEqual(answered["button"]["index"], 1)
				with self.assertRaises(ValueError):	# nothing is open any more
					kc.answer("cancel", token, wait=0)
				self.assertIsNone(process.poll(), "the host must survive all of it")
		finally:
			reported = stop_host(process)
		# what the host's own dialog code read when its loop ended, dialog by dialog: the default choice, the default
		# choice, the picked "Split", the picked "Shorten", the default again (the refused answer opened no dialog)
		self.assertEqual([line.rsplit(" ", 1)[-1] for line in reported], ["0", "0", "2", "1", "0"], reported)

	def test_logic_shaped_manager(self):
		self.check_flow("ok", "performModalSessionButtonCell:")

	def test_no_manager_the_probe_presses_by_itself(self):
		self.check_flow("missing", "performClick:")

	def test_manager_of_another_shape_is_not_called(self):
		self.check_flow("int", "performClick:")


class SameWindow(unittest.TestCase):
	"""Logic asks the same question in the same window again and again: a token is good for one showing (22.12 13:47).
	And it comes to the front to ask; a command from here must not take the user's focus (22.12 13:55)."""

	def test_a_token_is_good_for_one_showing(self):
		process, client = start_host("ok")
		try:
			with patch.object(kc, "_client", lambda: client):
				first = kc.run([4], gap=0.4)["dialog"]	# closed by the "user" a second later, and up again
				time.sleep(1.5)
				self.assertEqual(kc.dialog()["buttons"], first["buttons"])
				with self.assertRaises(ValueError) as refused:
					kc.answer("cancel", first["token"], wait=8)
				self.assertIn("nothing was pressed", str(refused.exception))
				second = kc.dialog()["token"]
				self.assertFalse(kc.answer("cancel", second, wait=8)["dialog_open"])
				third = kc.run([3], gap=0.4)["dialog"]["token"]	# the next command, the same words in the same window
				self.assertEqual(len({first["token"], second, third}), 3)
				with self.assertRaises(ValueError):
					kc.answer("default", second, wait=8)
				self.assertEqual(kc.dialog()["token"], third)
				last = kc.answer("default", third, wait=8)
				self.assertFalse(last["dialog_open"])
				self.assertEqual(last["outcome"]["commands"][0]["kept_back"], 1)	# it wanted to the front to ask, and stayed
				self.assertNotIn("became active", HOSTLOG.read_text())
				self.assertIsNone(process.poll())
		finally:
			stop_host(process)


class ModelReading(unittest.TestCase):
	"""What a command did is read from the event lists; lists that cannot be read are said to be so, and hurt nobody."""

	def test_the_event_lists_tell_what_happened(self):
		process, client = start_host("ok")
		try:
			with patch.object(kc, "_client", lambda: client):
				play, split, undo, select, copy, torn, gone = kc.run([2, 5, 6, 7, 10, 8, 9], gap=0.4)["commands"]
				self.assertEqual(play["effect"], {"changed": False, "source": "model"})
				self.assertEqual(split["effect"], {"changed": True, "source": "model", "regions": [1, 2]})
				self.assertEqual(undo["effect"], {"changed": True, "source": "model", "regions": [2, 1]})
				self.assertEqual(undo["model_after"], split["model_before"])	# as it was, though registered under another number
				self.assertEqual(select["effect"], {"changed": False, "source": "model"})
				self.assertEqual(copy["effect"], {"changed": False, "source": "model"})	# the clipboard is not the project
				for record in (torn, gone):	# unreadable: not known, instead of a part of the model taken for a change
					self.assertIsNone(record["model_after"])
					self.assertEqual(record["effect"], {"changed": None, "source": None})
				self.assertIsNone(process.poll())
		finally:
			stop_host(process)


class HangUp(unittest.TestCase):
	"""A client that leaves before the answer is ready must not take the host with it (SIGPIPE, found 2026-12-22)."""

	def test_the_host_outlives_a_client_that_hung_up(self):
		process, client = start_host("ok", dispatcher="sleep")	# libc's sleep(number): a command that takes its time, no dialog
		try:
			with self.assertRaises(OSError):
				real_client._exchange(client.path, "load", {"path": str(kc.payload(kc.RUN_PROBE)), "arg": "keyseq 2 0.4"}, 0.5)
			time.sleep(3.5)	# two seconds in the command, then the answer goes to a closed socket
			self.assertIsNone(process.poll(), "the answer to a closed socket ended the host")
			with patch.object(kc, "_client", lambda: client):
				self.assertEqual(kc.outcome()["outcome"]["commands"][0]["number"], 2)	# and the answer is still to be had
		finally:
			stop_host(process)


if __name__ == "__main__":
	unittest.main()
