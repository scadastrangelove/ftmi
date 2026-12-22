"""Logic's own key commands, sent from inside Logic's process.

The numbers and names are Logic's own: they were read from the running application
(-[LgLogicRemoteController keyCommands:]) and are kept in remote/data/logic-10.6.2-key-commands.tsv.
A command goes through Logic's key command dispatcher, the way Logic Remote sends it. The dispatcher answers
exactly 1 when the command was executed; anything else means Logic refused it — and then Logic beeps and shows
"Command not available because the focused view does not support this command". A refusal changes nothing in
the project. Whether a command can run depends on which part of Logic has the focus inside Logic, not on Logic
being the frontmost application (checked 2026-12-22: Play and Stop ran with another app in front; Split ran
only after the user had clicked a region).

Nothing here touches the interface: no synthetic keys, no Accessibility. It needs the bridge inside Logic
(bridge/launch_logic.sh) and does nothing without it. server.py registers it only with FTMI_LOGIC_BRIDGE=1.

A modal dialog a command raises does not block the way it blocks a keystroke: the command returns at once with
what the dialog says — title, text, buttons — and waits inside Logic; answer() presses the button of the caller's
choice the way Logic presses it for a Logic Remote. What was planned after that command does not run.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Annotated, Any, Literal, Sequence

from mcp.types import ToolAnnotations
from pydantic import Field, StrictBool

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "remote" / "data" / "logic-10.6.2-key-commands.tsv"
RUN_PROBE = ROOT / "bridge" / "probes" / "route.m"
LIST_PROBE = ROOT / "bridge" / "probes" / "keycmds.m"
PROCESS = "Logic Pro X"
# The commands that ran live (2026-12-22) and left what they should. A preview says so; any other goes out as well, and
# what it did is read from the result ("effect") — nobody tries nearly two thousand commands beforehand.
VERIFIED = {
    3: "Play",
    5: "Stop",
    151: "Create Pattern Region/Cell",
    347: "Deselect All",
    367: "Nudge Region/Event Position Right by Tick",
    371: "Nudge Region/Event Position Right by Beat",
    574: "Split Regions/Events at Playhead Position",
    761: "Undo",
    766: "Select All",
    796: "Redo",
    1795: "New Audio Track",
}
# Tried live and kept off that list: what a preview has to say about them.
CAUTION = {
    90: "Undo does not bring everything back: joining smooths pitch bends with points in between, and they stay "
        "(2026-12-22: 4252 of them after the Undo).",
}
# Never sent, whatever "allow" says: they end the project or Logic itself, unsaved work and the bridge included.
BLOCKED = {529: "Close Window", 536: "Close Project without Saving", 753: "Close Project", 760: "Quit"}
Result = dict[str, Any]
Offset = Annotated[int, Field(ge=0, le=100000)]
Limit = Annotated[int, Field(ge=1, le=100)]
Query = Annotated[str, Field(max_length=512)]
Allow = Annotated[list[Literal["irreversible", "destructive", "dialog", "record"]], Field(max_length=4)]
Token = Annotated[str, Field(pattern=r"^[0-9a-f]{16}$")]
READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
ACTION = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False)

# Guesses from the wording of a command's name, to be confirmed by what the command did. Each one has to be
# named in "allow" before the command is sent. Irreversible is what an Undo in Logic does not bring back: files on the
# disk, saving, defaults, the undo history itself.
WARNINGS = {
    "irreversible": re.compile(
        r"\bSave\b(?! as Zoom)|\bExport\b|\bBounce\b|\b(Delete|Backup|Move) (Selected Audio )?File|New Audio File|to Audio File"
        r"|\bBackup$|Undo History|Rebuild Defaults|\bas (User )?Default",
        re.I,
    ),
    "destructive": re.compile(
        r"\b(Delete|Clear|Remove|Discard|Flatten|Normalize|Convert|Reset|Apply|Crop|Unmute|Erase|Bounce|Save"
        r"|Repeat Section|Snip|Splice|Insert Silence|Overwrite|Merge|Replace|Cut|Trim|Join|Revert)\b",
        re.I,
    ),
    "dialog": re.compile(r"…$|^Split Regions/Events"),  # Split asked what to do with a note crossing the playhead (2026-12-22)
    "record": re.compile(r"\bRecord(ing)?\b(?! off)|\bPunch-in\b", re.I),
}


# Where an interface (Accessibility) tool of this server does the same thing: the way back when Logic refuses the
# command or runs without the bridge. Named for the caller to use; this module does not call them itself.
FALLBACK = {
    3: 'logic_transport(control="play", enabled=True)',
    5: 'logic_transport(control="play", enabled=False)',
}


class BridgeError(RuntimeError):
    """Logic is not running with the bridge, or the bridge did not answer."""


def _client():
    """bridge/bridge.py, loaded by path: the bridge directory is not a package."""
    spec = importlib.util.spec_from_file_location("ftmi_bridge_client", ROOT / "bridge" / "bridge.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def status() -> Result:
    """Is the bridge alive inside Logic? Pings the sockets only; never starts Logic and sends nothing to it."""
    live = [row for row in _client().bridges() if row[1] == PROCESS]
    rows = len(load_table()) if TABLE.exists() else 0
    return dict(loaded=bool(live), pid=live[0][2] if live else None, table=str(TABLE), table_rows=rows, verified=VERIFIED, blocked=BLOCKED)


def load_table(path: Path = TABLE) -> list[Result]:
    """Every command Logic listed: number, group, name."""
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        number, group, name = line.split("\t", 2)
        rows.append(dict(number=int(number), group=group, name=name.strip()))
    return rows


def find(query: str, rows: Sequence[Result] | None = None) -> list[Result]:
    """Digits: that number. Otherwise an exact name, or else every name containing the text."""
    rows = load_table() if rows is None else rows
    text = query.strip()
    if not text:
        return []
    if text.isdigit():
        return [row for row in rows if row["number"] == int(text)]
    exact = [row for row in rows if row["name"].casefold() == text.casefold()]
    return exact or [row for row in rows if text.casefold() in row["name"].casefold()]


def classify(name: str) -> dict[str, bool]:
    return {flag: bool(pattern.search(name.strip())) for flag, pattern in WARNINGS.items()}


def payload(source: Path) -> Path:
    """The compiled probe for exactly this source, named by the hash of the source, so an
    unchanged probe goes into Logic as the image it already has (dlopen never reloads a path twice)."""
    digest = hashlib.sha1(source.read_bytes()).hexdigest()[:8]
    dylib = Path(tempfile.gettempdir()) / "ftmibridge-probes" / f"{source.stem}-{digest}.dylib"
    if not dylib.exists():
        dylib.parent.mkdir(parents=True, exist_ok=True)
        built = dylib.with_name(dylib.name + ".new")
        compile = subprocess.run(
            ["clang", "-fobjc-arc", "-Wall", "-dynamiclib", "-framework", "AppKit", "-o", str(built), str(source)],
            capture_output=True, text=True,
        )
        if compile.returncode:
            raise RuntimeError(f"The probe {source.name} does not compile: {compile.stderr[:400]}")
        subprocess.run(["codesign", "-s", "-", "--force", str(built)], check=True, capture_output=True, text=True)
        os.replace(built, dylib)
    return dylib


def _load(source: Path, argument: str, timeout: float) -> str:
    """Run a probe inside Logic through the bridge and return its text."""
    live = [row for row in _client().bridges() if row[1] == PROCESS]
    if not live:
        raise BridgeError("No bridge inside Logic: start Logic through bridge/launch_logic.sh first.")
    try:
        answer = _client()._exchange(live[0][0], "load", {"path": str(payload(source)), "arg": argument}, timeout)
    except (OSError, ValueError) as exc:
        raise BridgeError(f"The bridge inside Logic did not answer: {exc}") from exc
    if "error" in answer:
        raise BridgeError(answer["error"])
    return answer.get("result", "")


def _json(text: str) -> Result:
    try:
        return json.loads(text)
    except ValueError as exc:
        raise BridgeError(f"The probe answered something that is not JSON: {text[:200]}") from exc


def _names() -> dict[int, Result]:
    return {row["number"]: row for row in load_table()}


def _action(record: Result) -> str | None:
    """What the command did, by the last reading that names it; None is "not known", not "nothing". Logic's own undo label and the Edit menu's Undo title
    are each seen to lag the other right after a command (22.12: after a dialog the label still said "Can't Undo"
    while the menu already said "Undo Split Regions"), so either one counts.
    Both can stay silent for good: after a Split and its Undo that did happen both said "Can't Undo" (22.12 13:47,
    seen by counting regions in Logic's model)."""
    for text in (record.get("undo_after"), record.get("menu_undo_after")):
        if not text or "Can’t Undo" in text:
            continue
        return text.replace("(disabled) ", "", 1).removeprefix("Undo ").strip() or None
    return None


def _effect(record: Result) -> Result:
    """Did the command change the project, and how is that known. First level: Logic's model, read before and after it
    ("model": regions, notes, other events and tracks, as [before, after] where the number moved; a change without one,
    say a nudge, shows in the digest). Second level, when either reading failed: the undo labels — a newly named action
    is a change, silence is "not known" (None), because the labels fall silent when Logic is not in front."""
    before, after = record.get("model_before"), record.get("model_after")
    if before and after:
        moved = {key: [before[key], after[key]] for key in ("regions", "notes", "events", "tracks")
                 if key in before and key in after and before[key] != after[key]}
        return dict(changed=bool(moved) or before["digest"] != after["digest"], source="model", **moved)
    action = _action(record)
    earlier = _action({"undo_after": record.get("undo_before"), "menu_undo_after": record.get("menu_undo_before")})
    if action and action != earlier:
        return dict(changed=True, source="undo_labels")
    return dict(changed=None, source=None)


def _decorate(data: Result) -> Result:
    """Name the commands of an answer, say which ran and what they did; when a command waits in a dialog, say what to do next."""
    names = _names()
    for scope in (data, data["outcome"] if isinstance(data.get("outcome"), dict) else {}):
        for record in scope.get("commands", []):
            row = names.get(record["number"], {})
            answered = record.get("answered") or {}
            record.update(name=row.get("name", "(not in the table)"), group=row.get("group", ""))
            # Logic answers 1 for a command that ran its course, a cancelled dialog included: that one did nothing.
            record["executed"] = record["rc"] == 1 and answered.get("role") != "cancel"
            record["action"] = _action(record)
            record["effect"] = _effect(record)
    if data.get("pending") and data.get("dialog"):
        data["next"] = 'logic_dialog_answer(button=…, token=dialog.token): "default", "cancel", the index or the exact title of a button'
    return data


def _budget(count: int, gap: float) -> float:
    """How long the client waits for a sequence: longer than the probe itself does ("budget" in DispatchSequence,
    route.m, then up to a second for a snapshot). The other way round the client hangs up on a command that takes its
    time, the answer that says so is lost — and Logic with a bridge built before 2026-12-22 13:30 dies of it."""
    return count * (gap + 6.0) + 5.0 + 1.0 + 4.0


def _refuse_blocked(rows: Sequence[Result]) -> None:
    for row in rows:
        if row["number"] in BLOCKED or row["name"] in BLOCKED.values():
            raise ValueError(f"{row['number']} {row['name']} is never sent from here: it ends the project or Logic. The user does that.")


def run(numbers: Sequence[int], gap: float = 1.2, dialogs: str = "keep") -> Result:
    """Send one to eight commands in a row. Per command comes Logic's own answer and the undo stacks read before
    and after it: "executed" is true only when the dispatcher answered exactly 1; "undo_after" names the action
    when the command did something undoable. Nothing is sent while a modal dialog is open. A dialog a command
    raises comes back at once — "pending", with "dialog": what it says — for the caller to answer (answer());
    "cancel" presses the dialog's Cancel button right away instead. After a dialog the rest is not sent: "stopped"."""
    if not 1 <= len(numbers) <= 8 or not all(isinstance(n, int) and 1 <= n <= 4000 for n in numbers):
        raise ValueError("One to eight command numbers, each 1…4000.")
    if dialogs not in ("cancel", "keep"):
        raise ValueError("dialogs: cancel or keep")
    names = _names()
    _refuse_blocked([names.get(n, dict(number=n, name="")) for n in numbers])
    gap = min(5.0, max(0.4, float(gap)))
    argument = f"keyseq {','.join(map(str, numbers))} {gap:g}" + (" cancel" if dialogs == "cancel" else "")
    data = _json(_load(RUN_PROBE, argument, _budget(len(numbers), gap)))
    if data.get("error") and not data.get("commands"):
        raise BridgeError(data["error"])
    return _decorate(data)


def dialog() -> Result:
    """The modal dialog that is open in Logic now — its token, title, text, and the buttons with their indexes and roles —
    or {"none": true}. Reads it; touches nothing."""
    return _json(_load(RUN_PROBE, "dialog", 6))


def _same_dialog(token: str) -> Result:
    """The open dialog, if it is the one the token was read from. The probe checks again when it presses."""
    open_now = dialog()
    if "buttons" not in open_now:
        raise ValueError("No modal dialog is open in Logic." if open_now.get("none") else str(open_now.get("error", "Logic did not describe the dialog.")))
    if open_now.get("token") != token:
        raise ValueError("Another dialog is open than the one that was read: nothing was pressed. Read it with logic_dialog.")
    return open_now


def _button(button: str, token: str) -> str:
    """"default" or "cancel" as they are; digits as an index; anything else must be the exact title of a button."""
    text = button.strip()
    if text.casefold() in ("default", "cancel"):
        return text.casefold()
    if text.isdigit():
        return text
    open_now = _same_dialog(token)
    titles = [item for item in open_now["buttons"] if item["title"].casefold() == text.casefold()]
    if len(titles) != 1:
        raise ValueError(f"'{text}' is not a button of the open dialog: " + "; ".join(f"{item['index']} {item['title']}" for item in open_now["buttons"]))
    return str(titles[0]["index"])


def _choice(choice: str | int, token: str) -> str:
    """A choice of the open dialog as the probe takes it: digits are the index, anything else must be the exact title."""
    text = str(choice).strip()
    if text.isdigit():
        return text
    open_now = _same_dialog(token)
    titled = [item for item in open_now.get("choices", []) if item["title"].casefold() == text.casefold()]
    if len(titled) != 1:
        raise ValueError(f"'{text}' is not a choice of the open dialog: " + "; ".join(f"{item['index']} {item['title']}" for item in open_now.get("choices", [])))
    return str(titled[0]["index"])


def answer(button: str, token: str, choice: str | int | None = None, wait: float = 6.0) -> Result:
    """Press a button of the dialog "token" was read from — the way Logic presses it for a Logic Remote; nothing is
    pressed when another dialog, one the user opened included, is up by now — after
    picking "choice" (the index or exact title of one of the dialog's radio options, when it offers any), and
    return what the command that raised the dialog then did: "pressed", "button", "choice", and "outcome" (or
    "pending" when the dialog did not close within "wait" seconds)."""
    if not re.fullmatch(r"[0-9a-f]{16}", str(token)):
        raise ValueError("Pass the token of the dialog, as logic_dialog or the pending answer gives it.")
    which = _button(button, token)
    picked = f" choice={_choice(choice, token)}" if choice is not None and str(choice).strip() else ""
    data = _json(_load(RUN_PROBE, f"answer {which} token={token}{picked} {min(20.0, max(0.0, float(wait))):g}", float(wait) + 10))
    if data.get("error") == "no modal dialog is open":
        raise ValueError("No modal dialog is open in Logic.")
    if data.get("error"):
        raise ValueError(data["error"])
    return _decorate(data)


def outcome(wait: float = 0.0) -> Result:
    """What became of the last sequence: its outcome — or, while a command still waits in a dialog, "pending"
    with what the dialog says."""
    data = _json(_load(RUN_PROBE, f"outcome {min(20.0, max(0.0, float(wait))):g}", float(wait) + 10))
    if data.get("error"):
        raise ValueError(data["error"])
    return _decorate(data)


def undo_state() -> Result:
    """One reading, nothing sent: Logic's own undo label, the Edit menu's Undo and Redo, the transport, and the
    modal dialog that is open, if any."""
    return _json(_load(RUN_PROBE, "undo", 8))


def refresh_table(path: Path = TABLE) -> int:
    """Ask the running Logic for its command table again and store it (argument 1: every command)."""
    staging = path.with_name(path.name + ".new")
    text = _load(LIST_PROBE, f"1|0|{staging}", 20)
    if "file written" not in text:
        raise BridgeError(f"Logic did not write the table: {text[:200]}")
    os.replace(staging, path)
    return len(load_table(path))


def plan(query: str, allow: Sequence[str] = ()) -> Result:
    """Resolve one command and say what sending it would take. One command only: the same name under two
    groups with the same number still counts as one.

    This is the quick path. When Logic refuses the command, or there is no bridge, the caller goes through the
    interface tools instead: "fallback" names them where one exists."""
    matches = find(query)
    numbers = {row["number"] for row in matches}
    if len(numbers) != 1:
        listing = ", ".join(f"{row['number']} {row['name']}" for row in matches[:12]) or "nothing"
        raise ValueError(f"'{query}' names {len(numbers)} commands, one is needed: {listing}")
    number = numbers.pop()
    command = dict(number=number, name=matches[0]["name"], group=" / ".join(sorted({row["group"] for row in matches})))
    flags = classify(command["name"])
    needs = [flag for flag, on in flags.items() if on and flag not in allow]
    verified = VERIFIED.get(number) == command["name"]
    blocked = number in BLOCKED or command["name"] in BLOCKED.values()
    loaded = status()["loaded"]
    return dict(
        command=command,
        warnings=flags,
        missing_allow=needs,
        verified_live=verified,
        blocked=blocked,
        caution=CAUTION.get(number),
        bridge_loaded=loaded,
        ready=not needs and not blocked and loaded,
        fallback=FALLBACK.get(number, "the interface tools of this server"),
        note=(
            "Logic answers 1 when it executed the command; anything else is a refusal — it beeps and shows "
            "'Command not available because the focused view does not support this command'. "
            "The command acts on what is selected and on what has the focus inside Logic."
        ),
    )


def execute(query: str, allow: Sequence[str] = (), gap: float = 1.2, dialogs: str = "keep") -> Result:
    preview = plan(query, allow)
    _refuse_blocked([preview["command"]])
    if preview["missing_allow"]:
        raise ValueError("Name what this command may do in 'allow': " + ", ".join(preview["missing_allow"]))
    if not preview["bridge_loaded"]:
        raise BridgeError("No bridge inside Logic: start Logic through bridge/launch_logic.sh first.")
    outcome = run([preview["command"]["number"]], gap, dialogs)
    result = dict(preview, outcome=outcome)
    if outcome.get("pending"):
        result["pending"] = True
        result["dialog"] = outcome["dialog"]
        result["next"] = outcome["next"]
    return result


def register(mcp, lock) -> list[str]:
    """Five tools, for server.py when FTMI_LOGIC_BRIDGE=1: they work with Logic 10.6.2 started through the bridge only."""

    @mcp.tool(annotations=READ)
    def logic_key_commands(query: Query = "", group: Query = "", offset: Offset = 0, limit: Limit = 50) -> Result:
        """Read Logic's own table of key commands: numbers, groups and names as Logic 10.6.2 lists them. Digits look up one number, text matches names. A stored table: no contact with Logic. Use the number or exact name in logic_key_command."""
        rows = find(query) if query else load_table()
        if group:
            rows = [row for row in rows if group.casefold() in row["group"].casefold()]
        groups = sorted({row["group"] for row in load_table()})
        return dict(count=len(rows), offset=offset, commands=rows[offset:offset + limit], groups=groups, table=str(TABLE))

    @mcp.tool(annotations=READ)
    def logic_bridge() -> Result:
        """Check whether Logic runs with the in-process bridge that logic_key_command needs, and list the commands that were verified live and those that are never sent. Never starts Logic and sends nothing."""
        return status()

    @mcp.tool(annotations=READ)
    def logic_dialog() -> Result:
        """Read the modal dialog that is open in Logic now — its token, title, text, buttons (each with an index and a role: default, cancel or other) and, where it asks to pick one, its choices (each with an index, title and whether it is selected) — without touching it. Answer it with logic_dialog_answer. Sends no key command."""
        return dialog()

    @mcp.tool(annotations=ACTION)
    def logic_key_command(command: Query, apply: StrictBool = False, allow: Allow = [], dialogs: Literal["keep", "cancel"] = "keep", gap: Annotated[float, Field(ge=0.4, le=5)] = 1.2) -> Result:
        """Preview or send one key command of Logic by number or exact name, from inside Logic's process — no keys, no Accessibility. Defaults to preview. Needs Logic started through bridge/launch_logic.sh. The command acts on the current selection and needs the matching part of Logic in focus; the result is Logic's own answer: executed is true only when it ran, otherwise Logic refused it and nothing changed. effect.changed says whether the project changed, read from Logic's model before and after (regions, notes, events, tracks as [before, after]); false covers those, not the mixer or plug-ins. When the model cannot be read, effect.source is undo_labels, or changed is null: not known — check the project before sending anything else, an Undo included. action is the name Logic's undo labels give, often null while Logic is not in front. Read caution in the preview: it says what Undo will not bring back. Name in 'allow' every warning the preview raises, when the user asked for what it warns of; irreversible means Undo does not bring it back. Closing the project and quitting Logic are never sent. This is the quick path: when executed is false or there is no bridge, fall back to the interface tool the result names. When the command raises a modal dialog, the result is pending with what the dialog says (token, title, text, buttons) and the command waits inside Logic: choose a button and call logic_dialog_answer with that token — nothing else is sent until then. Never retry a command blindly."""
        if not apply:
            return plan(command, allow)
        with lock:
            return execute(command, allow, gap, dialogs)

    @mcp.tool(annotations=ACTION)
    def logic_dialog_answer(button: Query, token: Token, choice: Annotated[str | None, Field(max_length=512)] = None, wait: Annotated[float, Field(ge=0, le=20)] = 6) -> Result:
        """Answer the modal dialog that is open in Logic by pressing one of its buttons — the way Logic presses it for a Logic Remote, from inside the process. token is the one that came with the dialog you read; when another dialog is open by now, nothing is pressed. button is "default", "cancel", the index of a button from logic_dialog, or its exact title. Where the dialog asks to pick an option first, choice is that option's index or exact title from logic_dialog (it is selected before the button is pressed). Without choice the option Logic remembers from the last time stands, so name it whenever choices are offered. Returns which button was pressed, the choice, and what the command that raised the dialog then did (outcome); pending is true when the dialog is still open after 'wait' seconds."""
        with lock:
            return answer(button, token, choice, wait)

    return ["logic_key_commands", "logic_bridge", "logic_key_command", "logic_dialog", "logic_dialog_answer"]


def rows_matching(query: str, group: str = "") -> list[Result]:
    rows = find(query) if query else load_table()
    return [row for row in rows if group.casefold() in row["group"].casefold()] if group else rows


def main(argv: Sequence[str]) -> int:
    usage = (
        "usage: key_commands.py list [query] [--group G]      the table, filtered\n"
        "       key_commands.py show <number|name>             one command and what sending it takes\n"
        "       key_commands.py status                         is the bridge inside Logic\n"
        "       key_commands.py undo                           the undo stacks as they stand\n"
        "       key_commands.py run <n,n,…> [--apply] [--allow irreversible,destructive,dialog,record] [--gap 1.2] [--cancel]\n"
        "       key_commands.py dialog                         the modal dialog that is open now\n"
        "       key_commands.py answer <default|cancel|index|title> --token T [--choice <index|title>] [--wait 6]\n"
        "       key_commands.py outcome [--wait 0]             what became of the last sequence\n"
        "       key_commands.py refresh                        read the table from Logic again"
    )
    args = list(argv[1:])
    if not args:
        print(usage)
        return 2
    command, rest = args[0], args[1:]

    def option(name: str, default: str | None = None) -> str | None:
        return rest[rest.index(name) + 1] if name in rest and rest.index(name) + 1 < len(rest) else default

    try:
        if command == "list":
            for row in rows_matching(rest[0] if rest and not rest[0].startswith("--") else "", option("--group", "") or ""):
                print(f"{row['number']:>5}  {row['group']:<38} {row['name']}")
            return 0
        if command == "show" and rest:
            print(json.dumps(plan(rest[0]), ensure_ascii=False, indent=1))
            return 0
        if command == "status":
            print(json.dumps(status(), ensure_ascii=False, indent=1))
            return 0
        if command == "undo":
            print(json.dumps(undo_state(), ensure_ascii=False, indent=1))
            return 0
        if command == "dialog":
            print(json.dumps(dialog(), ensure_ascii=False, indent=1))
            return 0
        if command == "answer" and rest:
            print(json.dumps(answer(rest[0], option("--token", "") or "", option("--choice"), float(option("--wait", "6") or 6)), ensure_ascii=False, indent=1))
            return 0
        if command == "outcome":
            print(json.dumps(outcome(float(option("--wait", "0") or 0)), ensure_ascii=False, indent=1))
            return 0
        if command == "refresh":
            print(f"{refresh_table()} commands in {TABLE}")
            return 0
        if command == "run" and rest:
            allow = (option("--allow", "") or "").split(",")
            gap = float(option("--gap", "1.2"))
            numbers = [int(token) for token in rest[0].split(",") if token.strip()]
            previews = [plan(str(number), allow) for number in numbers]
            if "--apply" not in rest:
                print(json.dumps(previews, ensure_ascii=False, indent=1))
                return 0
            _refuse_blocked([preview["command"] for preview in previews])
            missing = sorted({flag for preview in previews for flag in preview["missing_allow"]})
            if missing:
                raise ValueError("Name what these commands may do in --allow: " + ", ".join(missing))
            if not previews[0]["bridge_loaded"]:
                raise BridgeError("No bridge inside Logic: start Logic through bridge/launch_logic.sh first.")
            print(json.dumps(run(numbers, gap, "cancel" if "--cancel" in rest else "keep"), ensure_ascii=False, indent=1))
            return 0
    except (BridgeError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(usage)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
