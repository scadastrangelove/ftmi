"""The pattern region that is selected in Logic, as its Logic Remote reads and edits it (/step_sequencer).

Logic 11 tells the contents only to a remote that has said its step editor is open; 10.6.2 tells them to anyone. An edit
sends the whole contents back with some steps switched, so what this module does not know stays as it was."""

from __future__ import annotations

import contextlib
import copy
import time

from .session import RemoteError, Session

OPEN = "/BgStepSequencerEditorActiveKey"  # the value of the constant in MACore 11.1.2, name and all
ADDRESS = "/step_sequencer"
P = "kStepSequence"
TYPE, DATA, ACTION = P + "MessageTypeKey", P + "MessageSequenceDataKey", P + "MessageUndoActionKey"
CONTENTS, ASK, NAME = 2, 5, 15
NONE = "No pattern region is selected in Logic: select one (Create Pattern Region/Cell makes one), then ask again."


def _is(kind):
    return lambda address, x: address == ADDRESS and isinstance(x, dict) and x.get(TYPE) == kind


@contextlib.contextmanager
def editor(session: Session):
    """Logic 11 reads and writes only while this holds; what is still on its way when it ends is dropped."""
    session.say(OPEN, "yes")
    try:
        yield
    finally:
        if session.alive:
            session.say(OPEN, "no")


def _ask(session: Session, timeout: float) -> tuple[dict, str | None]:
    mark = session.say(ADDRESS, {TYPE: ASK})
    if not session.wait(mark, _is(CONTENTS), timeout):
        raise ValueError(NONE)
    session.wait(mark, _is(NAME), 0.6)
    found = [x for a, x in session.since(mark) if a == ADDRESS and isinstance(x, dict)]
    message = [x for x in found if x.get(TYPE) == CONTENTS][-1]
    name = next((x.get(P + "MessageRegionNameKey", "") for x in reversed(found) if x.get(TYPE) == NAME), None)
    if name == "":  # with no pattern selected Logic 11 sends an empty one that belongs to nothing
        raise ValueError(NONE)
    if not message.get(DATA, {}).get(P + "RowsKey"):
        raise ValueError("The selected region holds no pattern.")
    return message, name


def fetch(session: Session, timeout: float = 2.5) -> tuple[dict, str | None]:
    """The message with the contents as Logic sent it, and the name of the region."""
    with editor(session):
        return _ask(session, timeout)


def _pitch(row: dict) -> int | None:
    number = row.get(P + "NoteIDKey")
    if isinstance(number, int) and number & 0xF0 == 0x90:  # a note-on: the key is in the byte above
        return number >> 8 & 0x7F
    note = row.get("propertyNodeKey", {}).get(P + "NoteKey")
    if not isinstance(note, dict) or P + "NoteKey" not in note:
        return None  # the row plays no note: velocity, a controller
    return note[P + "NoteKey"] + note.get(P + "NoteTransposeKey", 0) + 12 * note.get(P + "OctaveTransposeKey", 0)


def describe(message: dict) -> list[dict]:
    rows = []
    for i, row in enumerate(message[DATA][P + "RowsKey"], 1):
        steps = row.get(P + "StepsKey", [])
        rows.append(dict(row=i, pitch=_pitch(row), steps=len(steps), on=[n for n, step in enumerate(steps, 1) if step.get(P + "StepEnabledKey")]))
    return rows


def switched(message: dict, row: int, on: list[int], off: list[int]) -> dict:
    if set(on) & set(off):
        raise ValueError("A step cannot be switched on and off at once.")
    result = copy.deepcopy(message)
    rows = result[DATA][P + "RowsKey"]
    if not 1 <= row <= len(rows):
        raise ValueError(f"Rows go from 1 to {len(rows)}.")
    steps = rows[row - 1][P + "StepsKey"]
    for number in (*on, *off):
        if not 1 <= number <= len(steps):
            raise ValueError(f"Steps of this row go from 1 to {len(steps)}.")
        steps[number - 1][P + "StepEnabledKey"] = number in on
    result[ACTION] = 1
    return result


def write(session: Session, message: dict, patience: float = 3.0) -> dict:
    """Send the contents and ask for them until Logic holds what was sent, or patience runs out. The last answer."""
    wanted, until = describe(message), time.monotonic() + patience
    with editor(session):
        session.say(ADDRESS, message)
        while True:
            try:
                held = _ask(session, 1.5)[0]
            except (ValueError, RemoteError) as exc:
                raise RemoteError(f"The edit was sent, reading it back failed: {exc} Look at the pattern before anything else.") from exc
            if describe(held) == wanted or time.monotonic() > until:
                return held
            time.sleep(0.2)
