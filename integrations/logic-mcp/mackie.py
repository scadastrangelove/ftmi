"""Opt-in MCU monitor. A surface slot or LCD cell never identifies a Logic track."""

import atexit
import time
import uuid
import ctypes as c
from pathlib import Path
from typing import Literal, Annotated

from pydantic import StrictBool, Field
from mcp.types import ToolAnnotations
from musical.tools import Result, Strip, Signature
from studio import mix
import mackie_controls

CAPACITY = 8192
# Display observations expire independently. One blinking LED cannot refresh a fader.
MAX_AGE = 5000


class Frame(c.Structure):
    _fields_ = [("stamp", c.c_uint64), ("first", c.c_uint32), ("second", c.c_uint32)]


class Display:
    def __init__(self):
        self.senses = {}
        self.pending = None
        self.last = None
        self.messages = 0
        self.losses = 0

    def observe(self, key, data, t):
        self.senses[key] = (data, t)
        self.last = t
        self.messages += 1

    def sysex(self, part, body, t):
        # UMP SysEx7 packets omit F0/F7. Accept bounded partial LCD writes only.
        if part in (0, 1):
            self.pending = b""
        if (
            part > 3
            or self.pending is None
            or len(self.pending) + len(body) > 118
            or any(v >= 128 for v in body)
        ):
            self.pending = None
            return
        self.pending += body
        if part in (1, 2):
            return
        message = self.pending
        self.pending = None
        if len(message) < 7 or message[:5] != b"\x00\x00\x66\x14\x12":
            return
        start = message[5]
        if start + len(message) - 6 > 112:
            return
        for i, b in enumerate(message[6:], start):
            self.senses[("lcd", i)] = (chr(b) if 32 <= b <= 126 else "?", t)
        self.last = t
        self.messages += 1

    def feed(self, frame):
        t, a, b = frame.stamp, frame.first, frame.second
        if a >> 24 == 0x30:
            size = (a >> 16) & 15
            if size > 6:
                self.pending = None
                return
            body = (a.to_bytes(4, "big")[2:] + b.to_bytes(4, "big"))[:size]
            self.sysex((a >> 20) & 15, body, t)
        elif a >> 24 == 0x20:
            status, x, y = (a >> 16) & 255, (a >> 8) & 255, a & 255
            if x > 127 or y > 127:
                return
            if 0xE0 <= status <= 0xE8:
                self.observe(("fader_raw", status - 0xE0), x + 128 * y, t)
            elif status == 0xB0 and 48 <= x < 56:
                self.observe(("ring_raw", x - 48), y, t)
            elif status == 0xB0 and x in (74, 75):
                self.observe(("assignment_left" if x == 75 else "assignment_right", None), y, t)
            elif status in (0x80, 0x90):
                light = (
                    "off"
                    if status == 0x80 or y == 0
                    else "blink"
                    if y == 1
                    else "on"
                    if y == 127
                    else "unknown"
                )
                if x < 32:
                    self.observe((("arm", "solo", "mute", "select")[x // 8], x % 8), light, t)
                elif x in (40, 41, 42, 43, 44, 45, 50, 51, 74, 75, 76, 77, 78, 100):
                    names = {
                        40: "track",
                        41: "send",
                        42: "pan",
                        43: "plugin",
                        44: "eq",
                        45: "instrument",
                        50: "flip",
                        51: "global_view",
                        74: "automation_read",
                        75: "automation_write",
                        76: "automation_trim",
                        77: "automation_touch",
                        78: "automation_latch",
                        100: "zoom",
                    }
                    self.observe((names[x], None), light, t)
                elif x in (86, 93, 94, 95):
                    self.observe(({86: "cycle", 93: "stop", 94: "play", 95: "record"}[x], None), light, t)

    def report(self, now):
        def age(t):
            return max(0, (now - t) // 1_000_000)

        def reading(value, t):
            return dict(value=value, age_ms=age(t), stale=age(t) > MAX_AGE)

        slots = [dict(slot=i + 1) for i in range(8)]
        global_indicators = {}
        for (kind, i), (v, t) in self.senses.items():
            if kind == "lcd":
                continue
            if i is None or i == 8:
                global_indicators["master_fader_raw" if i == 8 else kind] = reading(v, t)
            else:
                slots[i][kind] = reading(v, t)
        for i, slot in enumerate(slots):
            for name, start in (("upper", 7 * i), ("lower", 56 + 7 * i)):
                cell = [self.senses.get(("lcd", j)) for j in range(start, start + 7)]
                if any(cell):
                    val = "".join(x[0] if x else "·" for x in cell)
                    slot[name] = dict(**reading(val, min(x[1] for x in cell if x)), complete=all(cell))

        def digit(raw):
            value = raw & 63
            return chr(value + 64 if value < 32 else value) + ("." if raw & 64 else "")

        assignment = "".join(
            digit(global_indicators[k]["value"]) if k in global_indicators else "?"
            for k in ("assignment_left", "assignment_right")
        )
        return dict(
            assignment=assignment,
            slots=slots,
            indicators=global_indicators,
            observations=self.messages,
            latest_ms_ago=None if self.last is None else age(self.last),
            feedback="none" if self.last is None else "stale" if age(self.last) > MAX_AGE else "observed",
            dropped=self.losses,
        )


class Monitor:
    def __init__(self):
        self.api = None
        self.display = Display()

    def open(self):
        api = c.CDLL(str(Path(__file__).parent / ".build" / "logic-midi.dylib"))
        api.mcu_open.argtypes = api.mcu_close.argtypes = []
        api.mcu_open.restype = api.mcu_close.restype = c.c_int32
        api.mcu_drain.argtypes = [c.POINTER(Frame), c.c_uint, c.POINTER(c.c_uint), c.POINTER(c.c_uint64)]
        api.mcu_drain.restype = c.c_uint
        for name in ("mcu_fader", "mcu_turn", "mcu_page"):
            command = getattr(api, name)
            command.argtypes = [c.c_int] * (1 if name == "mcu_page" else 2)
            command.restype = c.c_int32
        rc = api.mcu_open()
        if rc:
            raise RuntimeError(
                f"Cannot create the FTMI MCU pair ({rc}). Check for an existing FTMI MCU or port ID conflict."
            )
        api.mcu_switch.argtypes = [c.c_int, c.c_int]
        api.mcu_switch.restype = c.c_int32
        self.instance = uuid.uuid4().hex
        self.api = api
        self.display = Display()
        atexit.register(self.close)

    def close(self):
        if self.api is not None:
            if self.api.mcu_close():
                raise RuntimeError("CoreMIDI did not confirm closing FTMI MCU.")
            self.api = None
            self.display = Display()
            atexit.unregister(self.close)

    def read(self):
        data = (Frame * CAPACITY)()
        dropped = c.c_uint()
        now = c.c_uint64()
        n = self.api.mcu_drain(data, CAPACITY, c.byref(dropped), c.byref(now))
        if dropped.value:
            lost = self.display.losses + dropped.value
            self.display = Display()
            self.display.losses = lost
        else:
            for i in range(n):
                self.display.feed(data[i])
        return self.display.report(now.value)

    def run(self, action, apply):
        if action not in ("open", "close", "status"):
            raise ValueError("Invalid MCU action.")
        changed = False
        if apply and action == "open" and self.api is None:
            self.open()
            # Logic normally delivers channel data first, then the two LCD lines.
            deadline = time.monotonic() + 3.2
            while time.monotonic() < deadline:
                time.sleep(0.06)
                if any(
                    "upper" in slot and "mute" in slot and "fader_raw" in slot
                    for slot in self.read()["slots"]
                ):
                    break
            changed = True
        if apply and action == "close" and self.api is not None:
            self.close()
            changed = True
        result = dict(
            action=action,
            applied=changed,
            open=self.api is not None,
            port="FTMI MCU",
            confirmed_by_logic=False,
            scope="Monitoring only. MIDI clients may send arbitrary data. Slot numbers 1–8 and LCD cells have no guaranteed track mapping. Missing values are unknown. Stale after 5 s.",
        )
        if self.api is not None:
            result.update(self.read())
        return result


monitor = Monitor()


def binding(snapshot, rows, strip, slot, control):
    if snapshot["dropped"] or snapshot["feedback"] != "observed":
        raise ValueError("Missing or stale MCU feedback, or dropped events.")
    cells = snapshot["slots"]
    labels = [s.get("upper", {}).get("value", "").strip() for s in cells]
    item = cells[slot - 1]
    lcd = item.get("upper", {})
    led = item.get(control, {})
    if not all(r.get("name") and r.get("number") for r in rows):
        raise ValueError("Logic track names or numbers are missing.")
    matches = [r for r in rows if r["name"] == strip.name]
    if (
        len(matches) != 1
        or matches[0]["number"] != strip.number
        or not lcd.get("complete")
        or labels.count(strip.name) != 1
        or labels[slot - 1] != strip.name
        or "?" in strip.name
        or lcd.get("stale", True)
        or led.get("stale", True)
        or led.get("value") not in ("on", "off")
        or matches[0].get(control) is not (led["value"] == "on")
    ):
        raise ValueError(
            "Need a fresh unique full LCD name and matching Logic header and LED. No abbreviation matching."
        )
    return labels, matches[0][control]


def switch(request, surface, strip, slot, control, enabled, token, apply):
    if surface.api is None:
        raise ValueError("Open and bind FTMI MCU first.")
    state = request("mackie_context", window=strip.window)
    identity, rows = state["identity"], state["tracks"]
    labels, current = binding(surface.read(), rows, strip, slot, control)
    result = mix.confirm(
        [identity, surface.instance, rows, labels, slot, strip.model_dump(), control, enabled], token, apply
    )
    result.update(
        strip=strip.model_dump(),
        slot=slot,
        control=control,
        before=current,
        desired=enabled,
        sent=False,
        warning="One MIDI toggle on FTMI MCU. Other listeners may react. Never repeat an unverified press.",
    )
    if not apply:
        return result
    if current == enabled:
        return dict(result, verified=True, result="already_set")
    # Apply already reread the whole bank and matched its preview token above.
    if binding(surface.read(), rows, strip, slot, control) != (labels, current):
        raise ValueError("MCU state changed before the press.")
    if surface.api.mcu_switch(slot, int(control == "solo")):
        raise RuntimeError("CoreMIDI delivery uncertain. Inspect Logic before any further action.")
    result.update(sent=True, applied=True, result="unverified")
    try:
        # A changed LED and a fresh Logic header must agree after the send.
        for _ in range(10):
            time.sleep(0.06)
            if surface.read()["slots"][slot - 1].get(control, {}).get("value") == (
                "on" if enabled else "off"
            ):
                break
        state = request("mackie_context", window=strip.window)
        after = state["tracks"]
        if state["identity"] != identity or [(r.get("number"), r.get("name")) for r in after] != [
            (r.get("number"), r.get("name")) for r in rows
        ]:
            return result
        snapshot = surface.read()
        result["observed_header"] = next(
            (r.get(control) for r in after if r.get("number") == strip.number), None
        )
        result["observed_slot"] = snapshot["slots"][slot - 1]
        # Logic briefly replaces the name with "Mute" / "Muted" after a press.
        # Check the changed LED and the same AX header, never rebind to that overlay.
        observed = result["observed_slot"]
        led = observed.get(control, {})
        caption = observed.get("upper", {}).get("value", "").strip()
        names = [s.get("upper", {}).get("value", "").strip() for s in snapshot["slots"]]
        others_stable = all(a == b for i, (a, b) in enumerate(zip(labels, names), 1) if i != slot)
        result["lcd_restored"] = names == labels
        if (
            result["observed_header"] is enabled
            and not snapshot["dropped"]
            and not led.get("stale", True)
            and led.get("value") == ("on" if enabled else "off")
            and others_stable
            and caption in (strip.name, control.capitalize())
        ):
            result.update(result="verified", verified=True, after=enabled)
    except (ValueError, RuntimeError) as err:
        result.update(detail=str(err))
    return result


def register(mcp, request, lock):
    mackie_controls.register(mcp, request, lock, monitor)

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=True
        )
    )
    def logic_mackie(
        action: Literal["status", "open", "close"] = "status", apply: StrictBool = False
    ) -> Result:
        """Monitor optional Mackie Control feedback. Opening or closing a dedicated virtual CoreMIDI pair requires apply=true. No MIDI sends or Logic setup changes. Read status for raw LCD, faders, encoder rings and LEDs. Never infer track identity or confirmation of a Logic edit from this port."""
        with lock:
            return monitor.run(action, apply)

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=True
        )
    )
    def logic_mackie_switch(
        strip: Strip,
        slot: Annotated[int, Field(strict=True, ge=1, le=8)],
        control: Literal["mute", "solo"],
        enabled: StrictBool,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Preview a single MCU mute or solo on a stopped project. Requires a dedicated, correctly bound MCU, an exact unique LCD name and fresh matching Logic state. Apply only with token and user authorization. Other listeners may react. Never retry a toggle automatically."""
        with lock:
            return switch(request, monitor, strip, slot, control, enabled, token, apply)
