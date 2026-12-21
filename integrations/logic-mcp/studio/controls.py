"""Recall explicitly selected plug-in parameters while the same LogicPad is connected."""

import time
import uuid
import midi
from logicpad import same
from .mix import confirm, session


class Pages:
    def __init__(self, surface):
        self.pad = surface
        self.entries = {}

    def observe(self, window, keys):
        info = self.pad.view()
        if (
            info["window"] != window
            or info["page"] not in (3, 4, 5)
            or info["playing"] is not False
            or info["recording"] is not False
        ):
            raise ValueError("Check the selected plug-in page and stop transport.")
        identity = {
            k: info.get(k)
            for k in ("window", "tracks", "strip", "page", "plugin", "insert", "parameter_page")
        }
        choices = {
            c["address"]: c
            for c in info["controls"]
            if c.get("handle") and (info["page"] == 4 or c["kind"] == "parameter")
        }
        if any(k not in choices for k in keys):
            raise ValueError("Parameter missing or read-only.")
        values = []
        for k in keys:
            c = choices[k]
            values.append(dict(address=k, label=c.get("label"), value=c["value"], display=c.get("display")))
        return identity, values, choices

    def snapshot(self, window, action, label=None, handles=None, snapshot=None, token=None, apply=False):
        self.entries = {k: v for k, v in self.entries.items() if v[0] is self.pad.wire}
        if action == "list":
            return dict(
                snapshots=[
                    dict(id=k, label=v[1], target=v[2])
                    for k, v in self.entries.items()
                    if v[2]["window"] == window
                ]
            )
        if action == "save":
            if not handles or not label or snapshot:
                raise ValueError("Supply label and fresh control handles.")
            keys = [
                self.pad.resolve(window, dict(handle=h, mode="normalized", value=0.5))[0]["address"]
                for h in handles
            ]
            if len(set(keys)) != len(keys):
                raise ValueError("Choose distinct controls.")
            who, values, _ = self.observe(window, keys)
            res = confirm([action, label, who, values], token, apply)
            res.update(target=who, values=values, scope="Selected parameters on this page until disconnect.")
            if apply:
                key = uuid.uuid4().hex
                if len(self.entries) >= 128:
                    raise ValueError("Snapshot limit reached. Reconnect for a new session.")
                self.entries[key] = (self.pad.wire, label, who, values)
                res.update(id=key, applied=True, verified=True)
            return res
        if not snapshot or snapshot not in self.entries or label or handles:
            raise ValueError("Use a snapshot ID from the same connected surface.")
        _, _, expected, wanted = self.entries[snapshot]
        keys = [v["address"] for v in wanted]
        who, actual, choices = self.observe(window, keys)
        if who != expected or any(v["label"] != a["label"] for v, a in zip(wanted, actual)):
            raise ValueError("Target, plug-in or parameter page changed.")
        pairs = [(a, b) for a, b in zip(actual, wanted) if not same(a["value"], b["value"])]
        changes = [dict(before=a, target=b) for a, b in pairs]
        if action == "diff":
            return dict(changes=changes)
        if action != "restore":
            raise ValueError("Unknown snapshot action.")
        res = confirm([action, snapshot, expected, actual, wanted], token, apply)
        res.update(changes=changes)
        if not apply or not pairs:
            return res
        edits = [
            dict(handle=choices[b["address"]]["handle"], mode="normalized", value=b["value"])
            for _, b in pairs
        ]
        result = self.pad.edit(window, edits, True)
        res.update(applied=bool(result["sent"]), response=result, verified=result["verified"])
        if result["verified"]:
            after, values, _ = self.observe(window, keys)
            res.update(
                observed=values,
                verified=after == who
                and all(
                    a["label"] == b["label"] and same(a["value"], b["value"]) for a, b in zip(values, wanted)
                ),
            )
        return res


def macros(request, strip, slot, points, playing, apply, token):
    window = strip["window"]
    if any(b["seconds"] - a["seconds"] < 0.019999 for a, b in zip(points, points[1:])):
        raise ValueError("Space CC points at least 20 milliseconds apart.")

    def check():
        identity = session(request, window, playing)
        ins = request("inspector")
        if (
            ins.get("window") != window
            or ins.get("selected_track_numbers") != [strip["number"]]
            or (ins.get("inspector_strips") or [{}])[0].get("name") != strip["name"]
        ):
            raise ValueError("Selected MIDI target changed.")
        return identity

    ctx = check()
    res = confirm([ctx, strip, slot, points, playing], token, apply)
    res.update(
        channel=16,
        cc=79 + slot,
        points=points,
        backend="coremidi",
        sent=0,
        warning="Requires manual Scripter or Learn mapping. Other MIDI listeners may respond. Delivery alone cannot verify a parameter.",
    )
    if not apply:
        return res
    if not midi.port("status")["open"]:
        raise ValueError("Open the mapped MIDI port and check the receiver first.")
    start = time.monotonic()
    # Revalidate selection and transport at most 250 ms apart while sending.
    due = 0.0
    for p in points:
        time.sleep(max(0, start + p["seconds"] - time.monotonic()))
        try:
            if time.monotonic() - start >= due:
                if check() != ctx:
                    raise ValueError("Project changed.")
                due = time.monotonic() - start + 0.25
            if time.monotonic() - start - p["seconds"] > 0.2:
                raise ValueError("Timing fell behind.")
            midi.macro(slot, p["value"], True)
            res["sent"] += 1
            res["applied"] = True
        except (ValueError, RuntimeError, OSError) as exc:
            res["problem"] = str(exc)
            break
    return res
