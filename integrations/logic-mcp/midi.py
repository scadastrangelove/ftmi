"""One local, on-demand CoreMIDI source. The process owns the port for its lifetime."""
from pathlib import Path
import atexit
import ctypes
from functools import lru_cache


@lru_cache(maxsize=1)
def _load():
    lib = ctypes.CDLL(str(Path(__file__).parent / ".build" / "logic-midi.dylib"))
    for name in ("open", "close", "is_open", "send"):
        f = getattr(lib, "logic_midi_" + name)
        f.argtypes = [ctypes.c_int, ctypes.c_int] if name == "send" else []
        f.restype = ctypes.c_int32
    atexit.register(lib.logic_midi_close)
    return lib


def port(action):
    api = _load()
    if action not in ("open", "status", "close"):
        raise ValueError("Invalid port action")
    if action != "status":
        rc = getattr(api, "logic_midi_" + action)()
        if rc:
            raise RuntimeError(f"CoreMIDI {action} failed ({rc}).")
    return {"open": bool(api.logic_midi_is_open()), "source": "Logic MCP Controls",
            "channel": 16, "controllers": [80,81,82,83],
            "scope": "Any local MIDI client listening to this source may receive CCs. No commands sent by opening."}


def macro(slot, value, apply):
    if type(slot) is not int or type(value) is not int or slot not in range(1,5) or value not in range(128):
        raise ValueError("Invalid CC mapping.")
    info = port("status")
    result = {"channel":16, "cc":79+slot, "value":value, "open":info["open"], "sent":False}
    if apply is True:
        if not info["open"]:
            raise RuntimeError("Open the Logic MCP Controls port first and confirm the mapping.")
        rc = _load().logic_midi_send(slot, value)
        if rc:
            raise RuntimeError(f"CoreMIDI delivery status {rc}. Check receiver before retrying.")
        result.update(sent=True, confirmed_by_logic=False)
    return result
