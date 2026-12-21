"""Session-scoped controls. Every action is serialized by the host MCP server."""

from __future__ import annotations

import math
import secrets
import time

from .inventory import assignments
from .layout import (
    CONTROLS,
    EMPTY,
    PAGES,
    exact_label,
    infer_page,
    plugin_context,
    presentation,
    selected_label,
    slots,
)
from .osc import LocalPad


def values(data):
    return {k: v[0] for k, v in data.items()}


def same(a, b):
    return isinstance(a, (float, int)) and abs(a - b) < 1e-6


def unit_target(c, old, edit):
    """Only convert physical units with a known mapping for this control."""
    mode, x = edit["mode"], edit["value"]
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError("A finite number is required.")
    if mode == "normalized":
        target = x
    elif mode == "delta":
        target = old + x
    elif (
        mode == "step127"
        and c.kind == "parameter"
        and int(x) == x
        and abs(old * 127 - round(old * 127)) < 1e-4
    ):
        target = (round(old * 127) + x) / 127
    elif mode == "eq_db" and c.kind == "eq_gain":
        target = 0.5 + x / 48
    elif mode == "pan" and c.kind == "pan" and int(x) == x:
        target = (64 + x) / 127
    else:
        raise ValueError(
            "Unsupported unit. Use normalized or delta, or eq_db for Channel EQ gain and pan for pan knobs."
        )
    if not 0 <= target <= 1 or (c.kind in ("switch", "insert") and target not in (0, 1)):
        raise ValueError("Target outside the control range. Switches take 0 or 1.")
    return float(target)


class Surface:
    def __init__(self, request, factory=LocalPad):
        self.request = request
        self.factory = factory
        self.wire = None
        self.page = None
        self.project = None
        self.handles = {}
        self.tainted = set()
        self.pending = False
        self.epoch = 0
        self.profile = None

    def close(self):
        if self.wire:
            self.wire.close()
        self.wire = None
        self.page = None
        self.pending = False
        self.invalidate()

    def invalidate(self):
        self.epoch += 1
        self.handles.clear()

    def connect(self, action="status", receiver=17931, port=7000, apply=False):
        if action in ("open", "close") and not apply:
            return dict(
                result="preview",
                action=action,
                open=bool(self.wire),
                note="Opening advertises a local LogicPad. Logic can show its Add dialog.",
            )
        if action == "close":
            self.close()
        if action == "open" and not self.wire:
            state = self.request("session")
            if state.get("recording") is not False:
                raise ValueError("Cannot connect during recording or while recording state is unknown.")
            pid = self.request("status")["pid"]
            self.wire = self.factory(pid, receiver, port)
            self.project = (state["window"], state.get("project_path"))
            self.tainted.clear()
            self.profile = None
            try:
                self.wire.start()
                if self.wire.error:
                    raise RuntimeError(self.wire.error)
            except BaseException:
                self.close()
                raise
        if not self.wire:
            return {"open": False}
        w = self.wire
        data = w.snapshot()
        self.learn_page(data)
        return dict(
            open=True,
            registered=w.registered,
            receiver_port=w.receiver,
            logic_port=w.port,
            feedback_port=w.peer,
            addresses=len(data),
            page=self.page,
            view=PAGES.get(self.page),
            window=self.project[0],
            error=w.error,
            needs_reconnect=self.pending,
            note="If no feedback arrives, add the surface in Logic and recheck status.",
        )

    def learn_page(self, data):
        if self.page is None and not self.pending:
            self.page = infer_page(data)

    def state(self, window=None, write=False):
        if not self.wire:
            raise ValueError("Open logic_pad first.")
        s = self.request("session")
        if (s["window"], s.get("project_path")) != self.project or self.request("status").get(
            "pid"
        ) != self.wire.pid:
            self.close()
            raise ValueError("Logic process or project changed. Reopen LogicPad for the new session.")
        if window is not None and window != s["window"]:
            raise ValueError("Unexpected Tracks window.")
        if write and (s.get("recording") is not False or s.get("playing") is not False):
            raise ValueError("Stop playback and recording before editing or navigating.")
        self.wire.validate()
        if self.profile is None and self.wire.peer is not None:
            self.profile = {r["address"]: r["profile"] for r in assignments()["routes"]}
        self.learn_page(self.wire.snapshot())
        if self.pending:
            raise ValueError("Unconfirmed context change. Close and reopen the pad to resynchronize.")
        return s

    def tracks(self, window, numbers):
        out = {}
        offset = 0
        while numbers - set(out) and offset < 5000:
            res = self.request("tracks", offset=offset, limit=100)
            if res["window"] != window:
                raise ValueError("Tracks window changed.")
            out.update({r["number"]: r.get("name") for r in res["tracks"]})
            offset += len(res["tracks"])
            if not res["tracks"] or offset >= res["total"]:
                break
        return out

    def context(self, s, data):
        d = values(data)
        page = self.page
        if not page:
            raise ValueError("No current page. Check logic_pad and select a page.")
        bank = slots(d, page)
        names = self.tracks(s["window"], {r["number"] for r in bank})
        for row in bank:
            row["name"] = names.get(row["number"])
            row["matched"] = exact_label(row["label"], row["name"])
        info = dict(
            window=s["window"],
            page=page,
            view=PAGES[page],
            tracks=bank,
            playing=s.get("playing"),
            recording=s.get("recording"),
            **plugin_context(d, page),
        )
        strip = {}
        if page >= 3:
            ins = self.request("inspector")
            if ins["window"] != s["window"]:
                raise ValueError("Inspector changed.")
            if len(bank) != 1 or ins.get("selected_track_numbers") != [bank[0]["number"]]:
                raise ValueError("Surface and selected track disagree. Inspect the selection and resync.")
            strip = (ins.get("inspector_strips") or [{}])[0]
            info["strip"] = strip.get("name")
            row = bank[0]
            if not row["matched"] and selected_label(row["label"], row["name"], info["strip"]):
                row.update(matched=True, identity="confirmed by selected number, full header and Inspector")
            if page == 3:
                info["inserts"] = [
                    dict(slot=i, name=d.get(f"/3/insertname{i}"), active=d.get(f"/3/insertbypass/{13 - i}/1"))
                    for i in range(1, 13)
                    if d.get(f"/3/insertname{i}") not in EMPTY
                ]
                info["automation"] = [
                    m for m in ("read", "off", "touch", "latch", "write") if d.get("/3/atm" + m) == 1
                ]
        return info, strip

    def rows(self, s, data):
        d = values(data)
        info, strip = self.context(s, data)
        bank = {r["slot"]: r for r in info["tracks"]}
        result = []
        for c in CONTROLS.values():
            if c.page != self.page:
                continue
            row = presentation(c, d)
            if not row:
                continue
            track = bank.get(c.slot)
            reason = None
            if c.kind not in ("master", "aux"):
                if not track:
                    continue
                row.update(number=track["number"], name=track["name"])
                if not track["matched"]:
                    reason = "Abbreviated or unmatched track label"
            if c.kind == "parameter":
                if row.get("display") in EMPTY:
                    reason = "No parameter display. This could be a command."
                if info.get("plugin") in EMPTY or info.get("parameter_page") in EMPTY:
                    reason = "Missing plug-in or page"
                if c.page == 3 and not info.get("insert"):
                    reason = "Ambiguous active insert"
            if (
                c.page == 4
                and len(
                    [
                        i
                        for i in strip.get("inserts", [])
                        if i.get("name") == "Channel EQ" and i.get("bypassed") is False
                    ]
                )
                != 1
            ):
                reason = "Select a strip with one active Channel EQ"
            if c.page == 3 and set(info["automation"]) & {"write", "touch", "latch"}:
                reason = "Disable write automation first"
            if self.profile and self.profile.get(c.key) == "mismatch":
                reason = "The local surface assignment differs from the reference layout"
            if c.key in self.tainted:
                reason = "No confirmed readback. Reconnect for a fresh snapshot"
            if (
                c.kind == "parameter"
                and c.page == 3
                and info.get("insert")
                and not any(x["slot"] == info["insert"] for x in info["inserts"])
            ):
                reason = "Active slot has no plug-in label"
            if c.kind == "insert":
                row["warning"] = "Experimental. 1 = active. Inspector bypass may disagree."
            if c.kind in ("aux", "master", "send"):
                row["warning"] = "Experimental. Confirm the named destination and returned level."
            if c.kind == "parameter":
                row["warning"] = "Normalized automation parameter. Inspect the actual returned display."
            if reason:
                row["read_only"] = reason
            result.append(row)
        return info, result

    def binding(self, info, row, data):
        c = CONTROLS[row["address"]]
        p = f"/{c.page}/"
        idx = str(c.slot or "")
        keys = [c.key, c.name_key, c.display, p + "track#" + idx, p + "trackname" + idx]
        if c.kind == "parameter":
            keys += [p + "pluginname", p + "page#"]
            if c.page == 3:
                keys += [p + f"mInsertEdit/{i}/1" for i in range(1, 13)]
                keys.append(p + "insertname" + str(info.get("insert")))
        return (
            self.epoch,
            self.project,
            self.page,
            info.get("strip"),
            row.get("name"),
            row.get("number"),
            row["label"],
            tuple((k, data[k][:2]) for k in keys if k in data),
        )

    def issue(self, info, row, data):
        if "read_only" not in row:
            key = secrets.token_urlsafe(12)
            self.handles[key] = (time.monotonic(), row["address"], self.binding(info, row, data))
            row["handle"] = key
        return row

    def view(self, kind="all", query="", issue=True):
        s = self.state()
        data = self.wire.snapshot()
        info, rows = self.rows(s, data)
        prefix = {
            "mixer": (1, 2),
            "channel": (3,),
            "plugin": (3,),
            "instrument": (5,),
            "eq": (4,),
            "all": (1, 2, 3, 4, 5),
        }[kind]
        if self.page not in prefix:
            raise ValueError(f"Current page {self.page}. Use logic_pad_navigate to select {prefix}.")
        if issue and len(self.handles) > 1600:
            self.handles.clear()
        if kind == "plugin":
            rows = [r for r in rows if r["kind"] == "parameter"]
        query = query.strip().casefold()
        info["controls"] = [
            (self.issue(info, r, data) if issue else r)
            for r in rows
            if not query or query in " ".join(map(str, r.values())).casefold()
        ]
        return info

    def meters(self):
        s = self.state()
        data = self.wire.snapshot()
        p = f"/{self.page}/"

        def sample(key):
            if key in data:
                val, _, t = data[key]
                return dict(value=val, age_ms=round((time.monotonic() - t) * 1000))

        strips = []
        try:
            ins = self.request("inspector")
            if ins["window"] == s["window"]:
                for x in ins["inspector_strips"]:
                    strips.append(
                        {k: x[k] for k in ("name", "peak_display", "reduction_display", "output") if k in x}
                    )
        except (RuntimeError, KeyError):
            pass
        return dict(
            window=s["window"],
            playing=s.get("playing"),
            position=s.get("position"),
            clock=sample(p + "time"),
            bar=sample(p + "bar"),
            inspector=strips,
            note="Clock is cached. Peak and reduction displays can hold. Fader labels are not audio meters.",
        )

    def resolve(self, window, edit):
        ident = edit["handle"]
        entry = self.handles.get(ident)
        if not entry or time.monotonic() - entry[0] > 300:
            raise ValueError("Unknown or expired control. Read the current page again.")
        _, key, expected = entry
        s = self.state(window, True)
        data = self.wire.snapshot()
        info, rows = self.rows(s, data)
        row = next((x for x in rows if x["address"] == key), None)
        if not row or row.get("read_only") or expected != self.binding(info, row, data):
            raise ValueError(f"Target or value changed for {key}. Read the page again.")
        target = unit_target(CONTROLS[key], row["value"], edit)
        if expected != self.binding(info, row, self.wire.snapshot()):
            raise ValueError("Surface changed during validation.")
        return row, target, info

    def edit(self, window, edits, apply=False):
        if not 1 <= len(edits) <= 32:
            raise ValueError("Choose 1–32 controls.")
        plan = [self.resolve(window, e) for e in edits]
        if len({r["address"] for r, _, _ in plan}) != len(plan):
            raise ValueError("A control can appear only once.")
        backend = dict(backend="logicpad_osc", readback_backend="logicpad_osc")
        if not apply:
            return dict(
                **backend,
                verified=False,
                result="preview",
                applied=False,
                window=window,
                edits=[
                    dict(before=r, target=v, plugin=i.get("plugin"), parameter_page=i.get("parameter_page"))
                    for r, v, i in plan
                ],
            )
        results = []
        for edit in edits:
            try:
                row, target, info = self.resolve(window, edit)
            except (RuntimeError, ValueError, OSError) as exc:
                if not results:
                    raise
                return dict(
                    **backend,
                    verified=False,
                    result="partial",
                    sent=sum(r["sent"] for r in results),
                    items=results,
                    error=str(exc),
                    untouched=len(edits) - len(results),
                )
            key = row["address"]
            c = CONTROLS[key]
            item = dict(
                before=row,
                target=target,
                plugin=info.get("plugin"),
                sent=False,
                requested=dict(address=key, value=target),
                observed=None,
                verified=False,
            )
            results.append(item)
            if same(row["value"], target):
                item.update(result="already_set", observed=dict(value=row["value"], fresh=False))
                continue
            self.handles.pop(edit["handle"], None)
            self.tainted.add(key)
            try:
                seq = self.wire.send(key, target)
                item["sent"] = True
                self.wire.settle(seq, key=key)
                after = self.wire.snapshot()
                v, n, _ = after[key]
                if n <= seq:
                    raise RuntimeError("No fresh reply. Check Logic before retrying.")
                # Text values are delta-encoded. Do not describe a cached string as a new reply.
                fresh = bool(c.display and after.get(c.display, (None, 0))[1] > seq)
                item.update(actual=v, display_updated=fresh, display=after[c.display][0] if fresh else None)
                s = self.state(window, True)
                info2, _ = self.context(s, after)
                if info2["tracks"] != info["tracks"] or (
                    c.kind == "parameter"
                    and any(info.get(k) != info2.get(k) for k in ("plugin", "parameter_page", "insert"))
                ):
                    raise RuntimeError("Surface context changed during the write.")
                if not isinstance(v, (int, float)) or not 0 <= v <= 1:
                    raise RuntimeError("Unexpected feedback.")
                exact = same(v, target)
                item.update(
                    observed=dict(value=v, display=item["display"], fresh=True),
                    verified=exact and c.kind != "insert",
                )
                self.tainted.discard(key)
                item["result"] = "matched" if exact else "different_readback"
                if c.kind == "insert":
                    item["result"] = "osc_only"
                current = self.wire.snapshot()
                post, rows = self.rows(s, current)
                actual = next((x for x in rows if x["address"] == key), None)
                if actual and same(actual["value"], v):
                    self.issue(post, actual, current)
                    if actual.get("handle"):
                        item["restore"] = dict(handle=actual["handle"], value=row["value"], mode="normalized")
                if not exact or c.kind == "insert":
                    break
            except (RuntimeError, ValueError, OSError, KeyError) as exc:
                item.update(result="unconfirmed", verified=False, error=str(exc))
                break
        complete = len(results) == len(edits) and all(
            r["result"] in ("matched", "already_set") for r in results
        )
        return dict(
            **backend,
            verified=complete
            and any(r["sent"] for r in results)
            and all(r["verified"] for r in results if r["sent"]),
            result="complete" if complete else "check_readback" if len(results) == len(edits) else "partial",
            sent=sum(r["sent"] for r in results),
            items=results,
            untouched=len(edits) - len(results),
        )

    def navigate(
        self, window, action, page=None, index=None, number=None, name=None, allow_editor=False, apply=False
    ):
        s = self.state(window, True)
        data = self.wire.snapshot()
        now = values(data)
        cur = self.page
        val = None
        pulse = False
        can_show = False
        target = {}
        if action == "page":
            if page not in PAGES:
                raise ValueError("Choose a page from 1 to 5.")
            target = {"page": page, "view": PAGES[page]}
            can_show = page >= 3
            addr = f"/{page}"
            if cur == page:
                return dict(result="already_set", applied=False, **target)
            if page >= 3:
                ins = self.request("inspector")
                selected = ins.get("selected_track_numbers", [])
                if ins.get("window") != window or len(selected) != 1:
                    raise ValueError("Select exactly one track and show its inspector.")
                track = selected[0]
                header = self.tracks(window, {track}).get(track)
                if not header:
                    raise ValueError("The selected track has no accessible name.")
                target.update(number=track, name=header)
                if apply and (track != number or name != header):
                    raise ValueError("Supply the exact number and name from the preview.")
                inserts = (ins.get("inspector_strips") or [{}])[0].get("inserts", [])
                if page == 4 and not any(
                    i.get("name") == "Channel EQ" and i.get("bypassed") is False for i in inserts
                ):
                    raise ValueError("No current Channel EQ. Entering the EQ page can insert one.")
        elif action in ("bank_next", "bank_previous", "select"):
            if cur not in (1, 2):
                raise ValueError("Select the mixer or sends page first.")
            bank = slots(now, cur)
            if not bank:
                raise ValueError("No current bank.")
            pulse = True
            val = 1.0
            target = {"bank": bank}
            if action == "select":
                t = next((x for x in bank if x["number"] == number), None)
                if (
                    not t
                    or not name
                    or not exact_label(t["label"], name)
                    or self.tracks(window, {number}).get(number) != name
                ):
                    raise ValueError("Track must match the current bank, number and full Logic name.")
                i = t["slot"]
                if now.get(f"/{cur}/sel-rec") != 0 or now.get(f"/{cur}/selectlabel{i}") != "Sel":
                    raise ValueError("The surface selector is not in Select mode.")
                if self.request("inspector").get("selected_track_numbers") == [number]:
                    return dict(result="already_set", applied=False, number=number, name=name)
                addr = f"/{cur}/select/1/{i}"
                target.update(number=number, name=name)
            else:
                addr = f"/{cur}/bank" + ("+" if action == "bank_next" else "-")
        elif action in ("next", "previous", "insert"):
            if cur not in (3, 5) or (action == "insert" and cur != 3):
                raise ValueError("Choose the channel or instrument page first.")
            info, _ = self.context(s, data)
            if not info["tracks"][0]["matched"]:
                raise ValueError("Abbreviated track identity. Verify the header first.")
            t = info["tracks"][0]
            target = {"number": t["number"], "name": t["name"], **plugin_context(now, cur)}
            val = 1.0
            if action == "insert":
                if index not in range(1, 13):
                    raise ValueError("Choose a populated insert between 1 and 12.")
                label = now.get(f"/3/insertname{index}")
                if label in EMPTY or (apply and (number != t["number"] or name != label)):
                    raise ValueError("Supply the track number and the exact slot label from the preview.")
                if info.get("insert") == index:
                    return dict(result="already_set", applied=False, slot=index)
                # Sending a release here would select the first slot again.
                addr = f"/3/mInsertEdit/{13 - index}/1"
                target.update(slot=index, slot_label=label)
                can_show = True
            else:
                if info["plugin"] in EMPTY or info["parameter_page"] in EMPTY:
                    raise ValueError("No plug-in or page feedback.")
                pulse = True
                addr = f"/{cur}/page" + ("+" if action == "next" else "-")
        else:
            raise ValueError("Unknown navigation operation.")
        preview = dict(action=action, target=target, may_open_editor=can_show)
        if not apply:
            return dict(result="preview", applied=False, **preview)
        if can_show and not allow_editor:
            raise ValueError("This operation may open an editor. It requires allow_editor=true.")
        guard = None
        if can_show:
            inspector = self.request("inspector")
            strip = (inspector.get("inspector_strips") or [{}])[0]
            if not strip.get("name") or inspector.get("selected_track_numbers") != [target["number"]]:
                raise ValueError("Check the selected channel and Inspector.")
            guard = dict(window=window, number=target["number"], name=strip["name"])
            self.request("pad_editor", **guard)
        self.state(window, True)
        fresh = values(self.wire.snapshot())
        if cur and (
            slots(fresh, cur) != slots(now, cur) or plugin_context(fresh, cur) != plugin_context(now, cur)
        ):
            raise ValueError("Context changed before navigation.")
        if action == "select" and (
            fresh.get(f"/{cur}/sel-rec") != 0 or fresh.get(f"/{cur}/selectlabel{i}") != "Sel"
        ):
            raise ValueError("The selector mode changed.")
        if action == "insert" and fresh.get(f"/3/insertname{index}") != label:
            raise ValueError("Insert changed before navigation.")
        self.invalidate()
        self.pending = True
        seq = self.wire.send(addr, val)
        if guard:
            try:
                preview["editor"] = self.request("pad_editor", **guard, apply=True)
            except RuntimeError as exc:
                preview["editor"] = {"error": str(exc)}
        if pulse:
            time.sleep(0.055)
            self.wire.send(addr, 0.0)
        self.wire.settle(seq)
        time.sleep(0.12)
        after = self.wire.snapshot()
        current = values(after)
        self.pending = False
        recent = {k for k, x in after.items() if x[1] > seq}
        if action == "page":
            ok = any(k.startswith(addr + "/") for k in recent) and bool(slots(current, page))
            if ok and page >= 3:
                ok = slots(current, page)[0]["number"] == target["number"]
            if ok:
                self.page = page
            else:
                self.pending = True
        elif action.startswith("bank"):
            ok = slots(current, cur) != bank and bool(slots(current, cur))
        elif action == "select":
            ok = current.get(addr) == 1 and self.request("inspector").get("selected_track_numbers") == [
                number
            ]
        elif action == "insert":
            ok = (
                addr in recent
                and current.get(addr) == 1
                and plugin_context(current, 3).get("insert") == index
            )
            self.pending = not ok
        else:
            ok = current.get(f"/{cur}/page#") != target["parameter_page"]
        return dict(
            **preview,
            sent=True,
            result="changed" if ok else "unconfirmed",
            confirmed=ok,
            feedback_fields=len(recent),
            page=self.page,
            current=plugin_context(current, self.page),
            needs_reconnect=self.pending,
        )

    def scan(self, window, max_pages):
        """Read several parameter pages, restoring the initial page on a stable target."""
        s = self.state(window, True)
        if self.page not in (3, 5):
            raise ValueError("Choose channel or instrument view first.")
        page = self.page
        kind = "plugin" if page == 3 else "instrument"
        first = self.view(kind, issue=False)
        initial = first.get("parameter_page")
        if first.get("plugin") in EMPTY or not str(initial).isdigit() or int(initial) < 1:
            raise ValueError("No paged plug-in selected.")

        def same_target():
            st = self.state(window, True)
            info, _ = self.context(st, self.wire.snapshot())
            if any(info.get(k) != first.get(k) for k in ("tracks", "plugin", "insert", "strip", "page")):
                raise ValueError("Target changed during scan. Inspect the active plug-in.")
            return info["parameter_page"]

        def step(op):
            same_target()
            r = self.navigate(window, op, apply=True)
            return r["confirmed"]

        pages = []
        problem = None
        restored = False
        try:
            for n in range(max_pages):
                active = same_target()
                if active in [x["page"] for x in pages]:
                    break
                observed = self.view(kind, issue=False)
                if observed.get("parameter_page") != active or any(
                    observed.get(k) != first.get(k) for k in ("tracks", "plugin", "insert", "strip", "page")
                ):
                    raise ValueError("The plug-in changed before capture.")
                pages.append(dict(page=active, controls=observed["controls"]))
                if n + 1 == max_pages or not step("next"):
                    break
        except (ValueError, RuntimeError, OSError) as exc:
            problem = str(exc)
        finally:
            try:
                for _ in range(max_pages + 1):
                    pos = same_target()
                    if pos == initial:
                        restored = True
                        break
                    if not str(pos).isdigit() or int(pos) < int(initial) or not step("previous"):
                        break
            except (ValueError, RuntimeError, OSError) as exc:
                problem = str(exc)
        self.invalidate()
        return dict(
            window=s["window"],
            plugin=first["plugin"],
            first_page=initial,
            pages=pages,
            restored=restored,
            problem=problem,
            note="Last page can overlap. A boundary and missing feedback can look alike. Refresh handles before editing.",
        )
