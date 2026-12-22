"""Checked MCU gestures. Only the dedicated FTMI port can transmit commands."""

import math
import re
import time
from typing import Annotated, Literal

from mcp.types import ToolAnnotations
from pydantic import Field, StrictBool

from musical.tools import Strip, Signature, Result, Text
from studio import mix

Slot = Annotated[int, Field(strict=True, ge=1, le=8)]
CONTROL = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=True)
# Empirical Logic 10.6.2 header step -> MCU fader feedback. Interpolate only
# to seed the move. The actual result always comes from a new header read.
FADERS = (
    (0, 0),
    (2, 129),
    (9, 495),
    (12, 1099),
    (16, 2099),
    (25, 3098),
    (29, 3990),
    (41, 4797),
    (51, 5484),
    (64, 6278),
    (79, 6986),
    (95, 7775),
    (102, 8571),
    (106, 9073),
    (111, 9582),
    (115, 9989),
    (123, 10450),
    (129, 10688),
    (148, 11445),
    (159, 11883),
    (161, 11963),
    (167, 12202),
    (173, 12441),
    (180, 12723),
    (204, 13692),
    (215, 14136),
    (233, 14865),
)


def fader_seed(target):
    if target == 0:
        return 0
    for (a, x), (b, y) in zip(FADERS, FADERS[1:]):
        if a < target <= b:
            return round(x + (target - a) * (y - x) / (b - a)) + 18
    raise ValueError("Invalid fader step.")


def target_step(control, value):
    if control == "volume_db":
        if not math.isfinite(value) or not -30 <= value <= 6:
            raise ValueError("Choose -30 to +6 dB, or volume_raw 0–233 for the whole range.")
        return round(173 + 10 * value if value >= -6 else 143 + 5 * value if value >= -18 else 89 + 2 * value)
    if control == "pan" and -64 <= value <= 63 and int(value) == value:
        return int(value) + 64
    if control == "volume_raw" and 0 <= value <= 233 and int(value) == value:
        return int(value)
    raise ValueError("Choose integer pan -64..63 or volume_raw 0..233.")


def led(data, key):
    return data["indicators"].get(key, {}).get("value")


def snapshot(surface):
    if surface.api is None:
        raise ValueError("Open the dedicated FTMI MCU pair and check its assignment first.")
    data = surface.read()
    if (
        data["dropped"]
        or "?" in data["assignment"]
        or led(data, "stop") != "on"
        or led(data, "record") != "off"
        or led(data, "play") != "off"
    ):
        raise ValueError("Incomplete MCU feedback or moving transport. Recheck Logic and the MCU.")
    if led(data, "flip") != "off" or any(
        led(data, k) != "off"
        for k in ("automation_write", "automation_touch", "automation_latch", "automation_trim")
    ):
        raise ValueError("Disable Flip and automation writing before using the MCU.")
    return data


def text(s, key):
    return s.get(key, {}).get("value", "").replace("·", "").strip()


def lines(data):
    return [[text(s, k) for s in data["slots"]] for k in ("upper", "lower")]


def raw_line(data, key):
    return "".join(s.get(key, {}).get("value", "") for s in data["slots"]).rstrip(" ·")


def context(request, strip, selected=False):
    data = request("mackie_context", window=strip.window, enabled=selected)
    matches = [r for r in data["tracks"] if r.get("number") == strip.number]
    if len(matches) != 1 or matches[0].get("name") != strip.name:
        raise ValueError("Track changed. Refresh the project.")
    if selected and (data.get("selected") != [strip.number] or data.get("channel") != strip.name):
        raise ValueError("Select exactly this track and show its Inspector.")
    return data, matches[0]


def identity(state):
    return [
        state["identity"],
        state.get("selected"),
        [(r.get("number"), r.get("name")) for r in state["tracks"]],
        state.get("inserts"),
    ]


def selected_slot(data):
    marked = [s["slot"] for s in data["slots"] if text(s, "select") == "on"]
    return marked[0] if len(marked) == 1 else None


def mix_target(data, state, strip, slot):
    if data["assignment"] != "PN" or led(data, "pan") != "on":
        raise ValueError("Return the surface to Pan mixer view first.")
    item = data["slots"][slot - 1]
    labels = lines(data)[0]
    name = labels[slot - 1]
    if not name or "?" in name or not item.get("upper", {}).get("complete"):
        raise ValueError("Missing or incomplete channel label.")
    exact = (
        labels.count(strip.name) == 1
        and name == strip.name
        and sum(r.get("name") == strip.name for r in state["tracks"]) == 1
    )
    selected = state.get("selected") == [strip.number] and selected_slot(data) == slot
    if not (exact or selected) or name in {"Volume", "Pan", "Mute", "Solo"}:
        raise ValueError("Need a unique full name, or matching selected track and one MCU Select LED.")
    if (
        exact
        and selected_slot(data) == slot
        and state.get("selected")
        and strip.number not in state["selected"]
    ):
        raise ValueError("Selected surface slot conflicts with the track header.")
    if selected and not exact:
        # A conflicting full name beats the select LED.
        if any(r.get("name") == name and r.get("number") != strip.number for r in state["tracks"]):
            raise ValueError("LCD and track selection conflict.")
    return labels, "name" if exact else "selected"


def verify_bank(data, labels, slot, control):
    names = lines(data)[0]
    allowed = {labels[slot - 1], "Pan" if control == "pan" else "Volume"}
    return (
        data["assignment"] == "PN"
        and led(data, "pan") == "on"
        and names[slot - 1] in allowed
        and all(n == old for i, (n, old) in enumerate(zip(names, labels), 1) if i != slot)
    )


def move(request, surface, strip, slot, control, value, token, apply):
    target = target_step(control, value)
    key = "pan_raw" if control == "pan" else "volume_raw"
    state, row = context(request, strip)
    data = snapshot(surface)
    labels, method = mix_target(data, state, strip, slot)
    before = row.get(key)
    if type(before) is not int:
        raise ValueError("Missing Logic slider value.")
    item = data["slots"][slot - 1]
    fader = item.get("fader_raw", {}).get("value")
    if type(fader) is not int or (
        control == "pan" and text(item, "lower") not in (str(before - 64), f"{before - 64:+d}")
    ):
        raise ValueError("Missing fader or pan mismatch. Wait for the mixer page to settle.")
    proof = [
        identity(state),
        surface.instance,
        strip.model_dump(),
        row,
        labels,
        method,
        slot,
        fader,
        control,
        value,
    ]
    result = mix.confirm(proof, token, apply)
    result.update(
        strip=strip.model_dump(),
        slot=slot,
        binding=method,
        control=control,
        value=value,
        target_raw=target,
        before_raw=before,
        before_display=row.get("volume_display") if key == "volume_raw" else before - 64,
        before_mcu=fader,
        restore=dict(
            control=key if key == "volume_raw" else "pan",
            value=before if key == "volume_raw" else before - 64,
        ),
        sends=[],
        warning="Stopped mix. Dedicated MCU pair. Stale feedback may require a port refresh. May send bounded corrections. Check actual slider and display.",
    )
    if not apply:
        return result
    if before == target:
        return dict(result, result="already_set", verified=True, after_raw=before)
    # Re-advertise only on explicit apply and only when this server owns the pair.
    if any(item.get(k, {}).get("stale", True) for k in ("upper", "fader_raw", "lower", "select")):
        surface.close()
        time.sleep(0.55)
        surface.run("open", True)
        time.sleep(0.25)
        result["refreshed"] = True
        state, row = context(request, strip)
        data = snapshot(surface)
        if (
            mix_target(data, state, strip, slot) != (labels, method)
            or identity(state) != proof[0]
            or row != proof[3]
            or data["slots"][slot - 1].get("fader_raw", {}).get("value") != fader
        ):
            raise ValueError("Bank changed during refresh. Nothing sent.")
    current = before
    estimate = fader_seed(target) if key == "volume_raw" else None
    low, high = 0, 16383
    result.update(result="unverified")
    try:
        for _ in range(10 if key == "pan_raw" else 5):
            data = snapshot(surface)
            if not verify_bank(data, labels, slot, control) or (
                method == "selected" and selected_slot(data) != slot
            ):
                raise ValueError("Mixer bank or assignment changed.")
            prior_cell = data["slots"][slot - 1]
            prior_word = prior_cell["fader_raw"]["value"]
            prior_pan = text(prior_cell, "lower")
            if key == "pan_raw":
                code = max(-15, min(15, target - current))
                rc = surface.api.mcu_turn(slot, code)
            else:
                code = max(low, min(high, estimate))
                rc = surface.api.mcu_fader(slot, code)
            result["applied"] = True
            entry = {"code": code, "delivery": rc}
            result["sends"].append(entry)
            if rc:
                raise ValueError("CoreMIDI delivery uncertain.")
            # MCU and AX update independently. Poll both, never resend on a timeout.
            stop = time.monotonic() + 2.3
            time.sleep(0.14)
            while True:
                after, actual = context(request, strip)
                if identity(after) != proof[0]:
                    raise ValueError("Project, selection or headers changed.")
                position = actual[key]
                data = snapshot(surface)
                if not verify_bank(data, labels, slot, control) or (
                    method == "selected" and selected_slot(data) != slot
                ):
                    raise ValueError("Surface bank changed during the move.")
                fb = data["slots"][slot - 1]
                word = fb["fader_raw"]["value"]
                if key == "pan_raw":
                    echo = prior_pan != text(fb, "lower") and text(fb, "lower") in (
                        str(position - 64),
                        f"{position - 64:+d}",
                    )
                else:
                    echo = (word - prior_word) * (position - current) > 0
                if echo and position != current or time.monotonic() >= stop:
                    break
                time.sleep(0.08)
            entry.update(raw=position, feedback=word if key == "volume_raw" else text(fb, "lower"), echo=echo)
            result.update(
                after_raw=position,
                after_display=actual.get("volume_display") if key == "volume_raw" else position - 64,
            )
            if any(
                r.get(key) != old.get(key)
                for r, old in zip(after["tracks"], state["tracks"])
                if r.get("number") != strip.number
            ):
                raise ValueError("Another track also moved. Check grouped channels before continuing.")
            if not echo or position == current or (position - current) * (target - current) <= 0:
                raise ValueError(
                    "Missing or contradictory readback. Inspect the strip before any further action."
                )
            if position == target:
                return dict(result, verified=True, result="verified")
            if key == "volume_raw":
                if position < target:
                    low = code + 1
                else:
                    high = code - 1
                if high < low:
                    break
                estimate = code + fader_seed(target) - fader_seed(position)
                if not low <= estimate <= high:
                    estimate = (low + high) // 2
            current = position
    except (ValueError, RuntimeError, KeyError) as err:
        result["detail"] = str(err)
    return result


def editing(mode):
    return mode == "IN." or bool(re.fullmatch(r"P[1-8]\.", mode))


def page_press(surface, key):
    if surface.api.mcu_page(key):
        raise ValueError("Surface delivery uncertain. Inspect Logic before another command.")


def page_data(data):
    names, values = lines(data)
    return dict(
        assignment=data["assignment"],
        upper=names,
        lower=values,
        selected_slot=selected_slot(data),
        upper_text=raw_line(data, "upper"),
        lower_text=raw_line(data, "lower"),
    )


def wait_display(surface, check, timeout=2.8):
    stop = time.monotonic() + timeout
    while time.monotonic() < stop:
        time.sleep(0.08)
        now = snapshot(surface)
        if check(now):
            return now
    raise ValueError("No matching MCU display update. Inspect the current surface before continuing.")


def active(request, surface, strip, expected, mode):
    state, _ = context(request, strip, True)
    now = snapshot(surface)
    if identity(state) != expected or now["assignment"] != mode:
        raise ValueError("The selected track, insert list or assignment changed.")
    return now


def finish_editor(request, strip):
    # A heavy instrument can momentarily replace AXMainWindow. The helper
    # fails at Session.init in that case, before even looking for a close button.
    # Never repeat a close after an AX timeout or an indeterminate press.
    deadline = time.monotonic() + 2
    while True:
        try:
            return request("pad_editor", **strip.model_dump(), apply=True)
        except RuntimeError as err:
            if (
                str(err) != "Logic has no main project window. Open the Tracks window."
                or time.monotonic() >= deadline
            ):
                raise
            time.sleep(0.12)


def navigate(request, surface, strip, action, slot, label, allow_editor, token, apply):
    bank = action in ("bank_next", "bank_previous")
    state, _ = context(request, strip, not bank and action not in ("select_track", "mixer"))
    data = snapshot(surface)
    mode = data["assignment"]
    names, values = lines(data)
    editor = action in ("open_effect", "open_instrument")
    ready = False
    if not editor and (slot is not None or label is not None):
        raise ValueError("Only open_effect and open_instrument use slot and label.")
    if editor:
        if (
            slot is None
            or label is None
            or values[slot - 1] != label
            or label in ("", "--", "-", "OFF")
            or "?" in label
        ):
            raise ValueError("Supply the displayed slot and exact nonempty label. No empty insert presses.")
        if not state.get("inserts"):
            raise ValueError("No matching plug-in chain is visible in the Inspector.")
        if action == "open_effect":
            if mode != "PL." or names[slot - 1] != f"Ins{slot}Pl" or led(data, "plugin") != "on":
                raise ValueError("First show the selected track's inserts.")
            destination = f"P{slot}."
        else:
            if (
                mode != "IN"
                or selected_slot(data) != slot
                or led(data, "instrument") != "on"
                or not names[slot - 1]
            ):
                raise ValueError("Choose only the lit Select slot on the Instrument mixer.")
            destination = "IN."
    elif bank:
        if (
            mode != "PN"
            or led(data, "pan") != "on"
            or not any(names)
            or any(t in names for t in ("Volume", "Mute", "Solo", "Pan"))
        ):
            raise ValueError("Check the original bank labels in Pan mixer before banking.")
        destination = "PN"
    elif action == "select_track":
        if mode != "PN" or len(state["selected"]) != 1:
            raise ValueError("Return to Pan mixer with one track selected.")
        destination = "PN"
        ready = state["selected"] == [strip.number]
    elif action in ("next", "previous"):
        if not editing(mode) or led(data, "zoom") != "off":
            raise ValueError("Enter parameter edit mode and turn Zoom off.")
        destination = mode
    else:
        destination = {"mixer": "PN", "inserts": "PL.", "instruments": "IN"}[action]
        ready = mode == destination
        if not ready and action != "mixer" and mode != "PN":
            raise ValueError("Start in Pan mixer before opening an assignment.")
    proof = [
        identity(state),
        surface.instance,
        strip.model_dump(),
        mode,
        names,
        values,
        selected_slot(data),
        action,
        slot,
        label,
        allow_editor,
    ]
    result = mix.confirm(proof, token, apply)
    result.update(
        action=action,
        strip=strip.model_dump(),
        before=page_data(data),
        insert_names=state.get("inserts"),
        warning="Opening a plug-in can briefly show its editor. Selection uses Accessibility and may auto-arm an instrument. Other navigation uses MCU.",
    )
    if not apply:
        return result
    if ready:
        return dict(result, result="already_set", verified=True, page=page_data(data))
    if editor and not allow_editor:
        raise ValueError("Opening an editor needs explicit allow_editor=true.")
    if editor:
        request("pad_editor", **strip.model_dump(), apply=False)
    result.update(result="unverified", applied=True)
    try:
        if action == "select_track":
            request("inventory_select", **strip.model_dump(), offset=state["selected"][0], apply=True)
            after, _ = context(request, strip, True)
            if after["identity"] != state["identity"]:
                raise ValueError("Project changed during selection.")
            time.sleep(0.25)
            current = snapshot(surface)
            return dict(result, verified=True, result="selected", page=page_data(current))
        current = snapshot(surface)
        if (
            current["assignment"] != mode
            or lines(current) != [names, values]
            or selected_slot(current) != selected_slot(data)
        ):
            raise ValueError("The surface changed after preview.")
        if editor:
            page_press(surface, 31 + slot)
            time.sleep(0.38)
            result["editor"] = finish_editor(request, strip)
            current = wait_display(surface, lambda d: d["assignment"] == destination)
            if result["editor"].get("appeared") and not result["editor"].get("closed"):
                raise ValueError("Inspect the new editor before continuing.")
        elif action in ("next", "previous"):
            page_press(surface, 99 if action == "next" else 98)
            time.sleep(2.15)
            current = snapshot(surface)
            if lines(current)[0] == names:
                return dict(result, result="no_page_change", page=page_data(current))
        elif bank:
            page_press(surface, 47 if action == "bank_next" else 46)
            time.sleep(0.55)
            current = wait_display(
                surface, lambda d: d["assignment"] == "PN" and any(lines(d)[0]) and lines(d)[0] != names
            )
        elif action == "inserts":
            page_press(surface, 43)
            current = wait_display(
                surface,
                lambda d: bool(re.fullmatch(r"P[1-8]|PL\.", d["assignment"])) and led(d, "plugin") == "on",
            )
            if current["assignment"] != "PL.":
                active(request, surface, strip, proof[0], current["assignment"])
                page_press(surface, 43)
            current = wait_display(surface, lambda d: d["assignment"] == "PL." and lines(d)[0][0] == "Ins1Pl")
        else:
            page_press(surface, 42 if action == "mixer" else 45)
            current = wait_display(
                surface, lambda d: d["assignment"] == destination and any(lines(d)[0]) and any(lines(d)[1])
            )
        time.sleep(0.30 if editor or action == "inserts" else 0.1)
        if action == "mixer" or bank:
            time.sleep(0.2 if bank else 2.0)
            after, _ = context(request, strip)
            if identity(after) != proof[0]:
                raise ValueError("Project or selection changed.")
            current = snapshot(surface)
            if bank and (
                lines(current)[0] == names or not any(lines(current)[0]) or led(current, "pan") != "on"
            ):
                raise ValueError("Unconfirmed bank change. Inspect labels before proceeding.")
        else:
            current = active(request, surface, strip, proof[0], destination)
        result["page"] = page_data(current)
        if current["assignment"] == destination:
            result.update(verified=True, result="observed")
    except (ValueError, RuntimeError) as err:
        result.update(detail=str(err))
    return result


def page_caption(data, strip, mode):
    header = raw_line(data, "upper")
    expected = f'Track {strip.number} "{strip.name}" '
    if not header.startswith(expected):
        raise ValueError("MCU name view does not identify this exact track.")
    rest = header[len(expected) :]
    if mode == "IN.":
        if not rest.startswith('"'):
            raise ValueError("Missing instrument name.")
    else:
        match = re.match(r'(?:Ins\.|Insert )(\d+) "', rest)
        if not match or int(match[1]) != int(mode[1]):
            raise ValueError("Insert position differs from the selected edit assignment.")
        rest = rest[match.end() - 1 :]
    name = rest[1:].split('"', 1)[0].strip()
    if not name or '"' not in rest[1:]:
        raise ValueError("MCU plug-in identity is incomplete or truncated.")
    return name


def capture_page(request, surface, strip, expected, mode):
    # The Name display includes the complete track and insert. A V-Pot must
    # never be rotated in the insert chooser where it would preselect a patch.
    data = active(request, surface, strip, expected, mode)
    if not editing(mode) or led(data, "instrument" if mode == "IN." else "plugin") != "on":
        raise ValueError("Open the correct effect or instrument first.")
    switched = not raw_line(data, "upper").startswith("Track ")
    if switched:
        page_press(surface, 52)
        data = wait_display(
            surface, lambda d: d["assignment"] == mode and raw_line(d, "upper").startswith("Track ")
        )
    try:
        name = page_caption(data, strip, mode)
    except ValueError:
        # Leave a truncated name view as we found it, only when still ours.
        if switched:
            still = active(request, surface, strip, expected, mode)
            if raw_line(still, "upper") == raw_line(data, "upper"):
                page_press(surface, 52)
        raise
    header = raw_line(data, "upper")
    page_press(surface, 52)
    values = wait_display(
        surface, lambda d: d["assignment"] == mode and not raw_line(d, "upper").startswith("Track ")
    )
    time.sleep(0.16)
    values = active(request, surface, strip, expected, mode)
    labels, readings = lines(values)
    if not any(labels) or not any(readings) or raw_line(values, "upper").startswith("Track "):
        raise ValueError("Empty parameter page.")
    return dict(
        assignment=mode,
        context_key=mix.digest([expected, surface.instance]),
        strip=strip.model_dump(),
        plugin=name,
        header=header,
        parameters=[
            dict(
                slot=i + 1,
                label=key,
                value=readings[i],
                ring=values["slots"][i].get("ring_raw", {}).get("value"),
            )
            for i, key in enumerate(labels)
        ],
    )


def page_key(page):
    return mix.digest(
        [
            page["context_key"],
            page["strip"],
            page["assignment"],
            page["plugin"],
            [(e["label"], e["value"]) for e in page["parameters"]],
        ]
    )


def parameters(request, surface, strip, pages, token, apply):
    state, _ = context(request, strip, True)
    data = snapshot(surface)
    mode = data["assignment"]
    if not editing(mode) or (pages > 1 and led(data, "zoom") != "off"):
        raise ValueError("Open an effect or instrument. Disable Zoom for page changes.")
    proof = [identity(state), surface.instance, strip.model_dump(), mode, lines(data), pages]
    result = mix.confirm(proof, token, apply)
    result.update(
        strip=strip.model_dump(),
        page=page_data(data),
        pages_requested=pages,
        warning="Switches the MCU Name/Value display. A scan advances pages and attempts to return. No V-Pot turns.",
    )
    if not apply:
        return result
    result.update(applied=True, verified=False, pages=[], view_restored=False, result="incomplete")
    try:
        first = capture_page(request, surface, strip, proof[0], mode)
        result["pages"].append(first)
        last = first
        moved = 0
        for _ in range(pages - 1):
            current = active(request, surface, strip, proof[0], mode)
            if led(current, "zoom") != "off":
                raise ValueError("Zoom active.")
            page_press(surface, 99)
            time.sleep(2.15)
            page = capture_page(request, surface, strip, proof[0], mode)
            if page["plugin"] != first["plugin"]:
                raise ValueError("Plug-in changed during scan.")
            if page_key(last) == page_key(page):
                result["boundary"] = "no_change"
                break
            result["pages"].append(page)
            last = page
            moved += 1
        for expected in reversed(result["pages"][:moved]):
            current = active(request, surface, strip, proof[0], mode)
            if led(current, "zoom") != "off":
                raise ValueError("Zoom active.")
            page_press(surface, 98)
            time.sleep(2.15)
            page = capture_page(request, surface, strip, proof[0], mode)
            if page_key(page) != page_key(expected):
                raise ValueError("Page restoration mismatch.")
        for offset, seen in enumerate(result["pages"]):
            seen.update(offset=offset, page_signature=page_key(seen))
        result.update(verified=True, view_restored=True, result="observed", page_signature=page_key(first))
    except (ValueError, RuntimeError) as err:
        result["detail"] = str(err)
    return result


def overlay(before, temporary, slot):
    # Logic temporarily spans several neighbouring LCD cells when showing
    # a full parameter name. Keep the two original LCD lines as evidence too.
    if temporary["assignment"] != before["assignment"]:
        return None
    a, b = lines(before)[0], lines(temporary)[0]
    changed = [i for i in range(8) if a[i] != b[i]]
    if slot - 1 not in changed or changed != list(range(min(changed), max(changed) + 1)):
        return None
    start, end = 7 * min(changed), 7 * (max(changed) + 1)
    return {k: raw_line(temporary, k)[start:end].strip() for k in ("upper", "lower")}


def turn(request, surface, strip, slot, signature, steps, token, apply):
    if not steps:
        raise ValueError("Choose a nonzero step count.")
    state, _ = context(request, strip, True)
    data = snapshot(surface)
    mode = data["assignment"]
    if not editing(mode):
        raise ValueError("Choose an edit page first.")
    names, values = lines(data)
    name = names[slot - 1]
    if (
        name in ("", "-", "--")
        or not values[slot - 1]
        or "?" in name
        or raw_line(data, "upper").startswith("Track ")
    ):
        raise ValueError("Select a populated encoder on the Value page.")
    proof = [
        identity(state),
        surface.instance,
        strip.model_dump(),
        mode,
        slot,
        signature,
        steps,
        names,
        values,
    ]
    result = mix.confirm(proof, token, apply)
    result.update(
        strip=strip.model_dump(),
        slot=slot,
        steps=steps,
        parameter=name,
        before=values[slot - 1],
        sent=False,
        warning="A relative V-Pot gesture. Ranges, nonlinear steps and units depend on this plug-in. Read the resulting value.",
    )
    if not apply:
        return result
    page = capture_page(request, surface, strip, proof[0], mode)
    if page_key(page) != signature or [(e["label"], e["value"]) for e in page["parameters"]] != list(
        zip(names, values)
    ):
        raise ValueError("Page or parameter changed. Read the current page before turning.")
    result.update(plugin=page["plugin"], applied=True, result="unverified")
    if surface.api.mcu_turn(slot, steps):
        raise RuntimeError("CoreMIDI delivery uncertain. Inspect the parameter.")
    result["sent"] = True
    try:
        time.sleep(0.22)
        transient = snapshot(surface)
        result["temporary_display"] = page_data(transient)
        result["overlay"] = overlay(data, transient, slot)
        time.sleep(2.05)
        actual = capture_page(request, surface, strip, proof[0], mode)
        after = actual["parameters"][slot - 1]
        result.update(after=after["value"], page=actual, page_signature=page_key(actual))
        if (
            actual["plugin"] == page["plugin"]
            and names == [e["label"] for e in actual["parameters"]]
            and after["value"]
            and result["before"] != after["value"]
        ):
            result.update(
                result="display_changed",
                verified=True,
                verification="MCU display on the same plug-in and page. Confirmed change only, no audio inference.",
            )
    except (ValueError, RuntimeError) as err:
        result["detail"] = str(err)
    return result


def register(mcp, request, lock, surface):
    @mcp.tool(annotations=CONTROL)
    def logic_mackie_mix(
        strip: Strip,
        slot: Slot,
        control: Literal["volume_db", "volume_raw", "pan"],
        value: Annotated[float, Field(strict=True, allow_inf_nan=False)],
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Set a channel fader or pan using an already paired MCU in PN view. Use -30 to +6 dB, Logic steps 0..233 or integer pan -64..63. Match the exact name or select the same strip in Logic and on the surface. Preview, confirm token. May briefly reopen owned ports on stale feedback. Inspect actual values after every move."""
        with lock:
            return move(request, surface, strip, slot, control, value, token, apply)

    @mcp.tool(annotations=CONTROL)
    def logic_mackie_view(
        strip: Strip,
        action: Literal[
            "mixer",
            "select_track",
            "bank_next",
            "bank_previous",
            "inserts",
            "instruments",
            "open_effect",
            "open_instrument",
            "next",
            "previous",
        ],
        slot: Slot | None = None,
        label: Text | None = None,
        allow_editor: StrictBool = False,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Navigate a paired MCU. Use bank_previous/bank_next only in mixer. Read the new labels. Use select_track via Accessibility if needed, show inserts or instruments, then open a populated slot with its displayed label and allow_editor=true. A new editor may appear briefly. Page next/previous only in edit mode. Preview and confirm with token."""
        with lock:
            return navigate(request, surface, strip, action, slot, label, allow_editor, token, apply)

    @mcp.tool(annotations=CONTROL)
    def logic_mackie_parameters(
        strip: Strip,
        pages: Annotated[int, Field(strict=True, ge=1, le=12)] = 1,
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Read the selected effect or instrument via MCU Name/Value. Preview, confirm with token to check the full track and plug-in identity. Optionally scan up to 12 pages and return to the start. Use page_signature for a turn on the current page. No parameter writes."""
        with lock:
            return parameters(request, surface, strip, pages, token, apply)

    @mcp.tool(annotations=CONTROL)
    def logic_mackie_turn(
        strip: Strip,
        slot: Slot,
        page_signature: Signature,
        steps: Annotated[int, Field(strict=True, ge=-15, le=15)],
        token: Signature | None = None,
        apply: StrictBool = False,
    ) -> Result:
        """Turn one physical V-Pot on a verified MCU plug-in edit page using a signed nonzero step count. Preview and confirm with token. Read the actual formatted value. A step is plugin-specific. No automatic retries."""
        with lock:
            return turn(request, surface, strip, slot, page_signature, steps, token, apply)
