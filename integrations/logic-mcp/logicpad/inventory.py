"""Private per-process inventory. Registry, project observations and live feedback are different sources."""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

from project import attach_saved

from .layout import CONTROLS, PAGES


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def mappings(blob):
    # The observed file uses a little-endian FORM envelope. Find FADR records
    # independently so that a damaged length cannot walk beyond the file.
    if not blob.startswith(b"MROF") or blob[8:12] != b"FCSS":
        raise ValueError("Unrecognized control surface file")
    for marker in re.finditer(rb"RDAF(.{4})", blob, re.S):
        size = int.from_bytes(marker[1], "little")
        if not 30 < size < 1024 or marker.end() + size > len(blob):
            continue
        chunk = blob[marker.end() : marker.end() + size]
        row = {}
        for match in re.finditer(rb"(/[A-Za-z0-9#+_/-]+)\x00", chunk):
            j = match.start()
            if j < 2:
                continue
            tag, length = chunk[j - 2 : j]
            if tag in (7, 8, 9, 10) and length == len(match[1]) + 1:
                row[tag] = match[1].decode("ascii")
        if row:
            yield row


def assignments(path=None):
    path = path or Path.home() / "Library/Preferences/com.apple.logic.pro.cs"
    observed = {}
    paths = set()
    warning = None
    try:
        if path.stat().st_size > 32 * 1024 * 1024:
            raise ValueError("Surface file exceeds the read limit.")
        for row in mappings(path.read_bytes()):
            paths.update(row.values())
            key = row.get(7, "")
            if re.fullmatch(r"/[1-5]/[A-Za-z0-9#+_/-]{1,60}", key):
                observed.setdefault(key, set()).add((row.get(9, ""), row.get(10, "")))
    except (OSError, ValueError):
        warning = "No readable LogicPad profile. Only the reference layout is available."
    routes = []
    for key, c in CONTROLS.items():
        candidates = observed.get(key)
        ok = bool(
            candidates
            and len(candidates) == 1
            and (not c.display or next(iter(candidates))[1] == c.display)
            and (not c.name_key or c.name_key in paths)
        )
        routes.append(
            dict(
                address=key,
                page=PAGES[c.page],
                kind=c.kind,
                slot=c.slot,
                label=" ".join(filter(None, [c.section, c.label or f"Parameter {c.index}"])),
                display=c.display,
                profile="mapped" if ok else "mismatch" if candidates else "reference",
            )
        )
    # Include other observed routes for investigation, never make them executable.
    for key in sorted(observed.keys() - CONTROLS.keys()):
        routes.append(
            dict(
                address=key,
                page=PAGES[int(key[1])],
                kind="other",
                label="Unclassified",
                profile="discovery only",
            )
        )
    return dict(
        observed=len(observed),
        mapped=sum(r["profile"] == "mapped" for r in routes),
        supported=len(CONTROLS),
        warning=warning,
        routes=routes,
    )


def clean_controls(rows):
    return [
        {k: v for k, v in row.items() if k != "handle"} for row in rows if row.get("label") not in ("-", "--")
    ]


class Inventory:
    def __init__(self, request, surface):
        self.request = request
        self.surface = surface
        self.identity = None
        self.seen = {}
        self.pages = {}
        self.probes = {}

    def headers(self, s):
        rows = []
        while len(rows) < 10000:
            batch = self.request("tracks", offset=len(rows), limit=100)
            if batch["window"] != s["window"] or batch["total"] != s["track_count"]:
                raise ValueError("Track list changed. Refresh the inventory.")
            rows.extend(batch["tracks"])
            if not batch["tracks"] or len(rows) >= batch["total"]:
                break
        if len(set(t["number"] for t in rows)) != len(rows):
            raise ValueError("Track numbers are ambiguous. Check the Tracks window.")
        return rows

    def remember(self, ins, tracks):
        chosen = ins.get("selected_track_numbers", [])
        strips = ins.get("inspector_strips", [])
        if len(chosen) != 1 or not strips or chosen[0] not in tracks:
            return False
        n = chosen[0]
        old = self.seen.get(n, {}).get("strip", {})
        if old.get("inserts") != strips[0].get("inserts") or old.get("name") != strips[0].get("name"):
            self.pages = {k: v for k, v in self.pages.items() if k[0] != n}
        self.seen[n] = dict(strip=strips[0], observed=now(), library=ins.get("library_display"))
        return True

    def record(self, info, pages):
        if not self.identity or info.get("window") != self.identity[1] or info.get("page") not in (3, 4, 5):
            return
        if len(info.get("tracks", [])) != 1 or not info["tracks"][0].get("matched"):
            return
        n = info["tracks"][0]["number"]
        if n not in self.seen or self.seen[n]["strip"].get("name") != info.get("strip"):
            return
        for p in pages:
            key = (n, info["view"], info.get("insert"), info.get("plugin"), p["page"])
            slot = next(
                (x.get("name") for x in info.get("inserts", []) if x.get("slot") == info.get("insert")), None
            )
            self.pages[key] = dict(
                number=n,
                view=info["view"],
                insert=info.get("insert"),
                slot_name=slot,
                plugin=info.get("plugin") or ("Channel EQ" if info["page"] == 4 else None),
                page=p["page"],
                observed=now(),
                controls=clean_controls(p["controls"]),
            )
        while len(self.pages) > 1024:
            self.pages.pop(next(iter(self.pages)))

    def snapshot(self):
        installation = self.request("installation")
        units = sorted(
            installation.pop("units"), key=lambda x: (x["vendor"].casefold(), x["name"].casefold())
        )
        # Presence only. Running logicctl can start a daemon and register an MCU.
        installation["logicctl"] = dict(on_path=shutil.which("logicctl") is not None, invoked=False)
        installation["by_type"] = dict(Counter(x["type"] for x in units))
        profile = assignments()
        routes = profile.pop("routes")
        installation["profile"] = profile
        lookup = {(r["id"], r.get("version")): r for r in units}
        result = dict(
            checked=now(),
            installation=installation,
            units=units,
            routes=routes,
            tracks=[],
            pages=[],
            editors=[],
            controls=[],
            issues=[],
            project={},
            pad=self.surface.connect(),
            probes=[v for k, v in self.probes.items() if k in lookup],
        )
        pid = installation.pop("pid", None)
        if not installation.get("logicRunning"):
            self.identity = None
            result["issues"].append("Logic is closed. Showing the installation only.")
            return result
        try:
            s = self.request("session")
            rows = self.headers(s)
            tracks = {row["number"]: row for row in rows}
            ident = (
                pid,
                s["window"],
                s.get("project_path"),
                tuple((n, t.get("name")) for n, t in tracks.items()),
            )
            if self.identity != ident:
                self.seen.clear()
                self.pages.clear()
                self.identity = ident
            p = {
                k: s[k]
                for k in (
                    "window",
                    "playing",
                    "recording",
                    "track_count",
                    "collapsed_stacks",
                    "tempo_display",
                )
                if k in s
            }
            saved = attach_saved(s).get("saved") or {}
            if saved:
                p["saved"] = {
                    k: saved[k]
                    for k in ("track_count", "sample_rate_hz", "metadata_modified_utc", "alternative")
                    if k in saved
                }
            if len(rows) < s["track_count"]:
                result["issues"].append("Only part of the track list was returned.")
            for action in ("inspector", "plugin_displays"):
                try:
                    data = self.request(action)
                    if data.get("window") != s["window"]:
                        raise ValueError("Tracks window changed.")
                    if action == "inspector":
                        p["selection_method"] = data.get("selection_method", "manual")
                        p["selected"] = data.get("selected_track_numbers", [])
                        p["other_strips"] = data.get("inspector_strips", [])[1:]
                        if not self.remember(data, tracks):
                            result["issues"].append(
                                "Select one track with the Inspector visible to capture its inserts."
                            )
                    else:
                        result["editors"] = data["editors"]
                except (RuntimeError, ValueError) as exc:
                    result["issues"].append(str(exc))
            if result["pad"]["open"]:
                try:
                    info = self.surface.view(issue=False)
                    result["controls"] = clean_controls(info.pop("controls"))
                    result["pad"].update(info)
                    if info.get("page") in (3, 4, 5):
                        subset = [
                            r for r in result["controls"] if info["page"] != 3 or r["kind"] == "parameter"
                        ]
                        self.record(info, [dict(page=info.get("parameter_page"), controls=subset)])
                except (ValueError, RuntimeError, OSError) as exc:
                    result["issues"].append(str(exc))
            check = self.request("session")
            if any(s.get(k) != check.get(k) for k in ("window", "project_path", "track_count")):
                self.identity = None
                raise ValueError("Project changed. Refresh the inventory.")
            for n, row in tracks.items():
                row.update(self.seen.get(n, {}))
                row["selected"] = n in p.get("selected", [])
            p.update(inspected=len(self.seen), pending=[n for n in tracks if n not in self.seen])
            result.update(project=p, tracks=rows, pages=list(self.pages.values()))
        except (ValueError, RuntimeError, KeyError) as exc:
            result["issues"].append(str(exc))
            result.update(controls=[], editors=[])
            self.identity = None
        return result

    def query(self, section="summary", query="", offset=0, limit=40):
        report = self.snapshot()
        summary = {k: report[k] for k in ("checked", "installation", "project", "pad", "issues")}
        summary["counts"] = {k: len(v) for k, v in report.items() if isinstance(v, list) and k != "issues"}
        if section == "summary" and not query:
            return summary

        def items_for(part):
            rows = report[part]
            if part in ("pages", "editors", "probes"):
                for r in rows:
                    parent = {k: v for k, v in r.items() if k != "controls"}
                    for c in r.get("controls", []) or [None]:
                        yield {**parent, "control": c}
            else:
                yield from rows

        if section == "summary":
            rows = (
                dict(source_section=k, **row)
                for k in ("tracks", "units", "controls", "pages", "editors", "probes", "routes")
                for row in items_for(k)
            )
        else:
            rows = items_for(section)

        def matches(row):
            return query.casefold() in json.dumps(row, ensure_ascii=False).casefold()

        items = [r for r in rows if not query or matches(r)]
        return dict(
            checked=report["checked"],
            window=report["project"].get("window"),
            section=section,
            total=len(items),
            offset=offset,
            items=items[offset : offset + limit],
            issues=report["issues"],
        )

    def probe(self, unit_id, name, apply=False):
        candidates = [
            u
            for u in self.request("installation")["units"]
            if u["id"] == unit_id
            and u["name"] == name
            and u["type"] in ("aumu", "aufx", "aumf", "aumi", "augn")
        ]
        if len(candidates) != 1:
            raise ValueError("Choose one exact effect, generator or instrument from the registry.")
        unit = candidates[0]
        if not apply:
            return dict(
                result="preview",
                applied=False,
                unit=unit,
                note="Creates a fresh instance outside Logic. Vendor code runs and may display a licensing dialog.",
            )
        result = self.request("probe_unit", plugin=unit_id, name=name, apply=True)
        self.probes[(unit_id, unit.get("version"))] = dict(
            **result, version=unit.get("version"), observed=now()
        )
        return dict(
            unit=unit,
            count=len(result["controls"]),
            reported=result["reported"],
            source=result["source"],
            next="Use logic_inventory section=probes to search the returned declarations.",
        )

    def walk(self, window, numbers, apply=False):
        if not 1 <= len(numbers) <= 32 or len(set(numbers)) != len(numbers):
            raise ValueError("Choose 1–32 different track numbers.")
        report = self.snapshot()
        project = report["project"]
        sel = project.get("selected", [])
        if not project.get("window") and report["issues"]:
            raise ValueError(report["issues"][0])  # no permission, no Logic: not a matter of the window
        if (
            project.get("window") != window
            or len(sel) != 1
            or project.get("playing") is not False
            or project.get("recording") is not False
        ):
            raise ValueError(
                "Match the window, stop transport and select one track with its Inspector visible."
            )
        if project.get("selection_method") == "manual":
            raise ValueError(
                "This layout does not expose track selection. Select a track manually and refresh."
            )
        if report["editors"] or report["pad"]["open"]:
            raise ValueError("Close the pad and floating editors before walking tracks.")
        original = current = sel[0]
        tracks = {t["number"]: t["name"] for t in report["tracks"] if t.get("name")}
        if original not in tracks or original not in self.seen or set(numbers) - tracks.keys():
            raise ValueError("Choose named, visible tracks and show the selected channel strip.")
        plan = [dict(number=n, name=tracks[n]) for n in numbers]
        if not apply:
            return dict(
                result="preview",
                applied=False,
                tracks=plan,
                restore=original,
                note="Changes selection, potentially auto-arming instruments. Close any plug-in windows first.",
            )
        visited = []
        issue = None
        restored = False

        def select(n):
            status = self.request("status")
            s = self.request("session")
            if (status.get("pid"), s["window"], s.get("project_path")) != self.identity[:3] or s[
                "track_count"
            ] != len(tracks):
                raise ValueError("Session changed. Check selection.")
            if s.get("playing") is not False or s.get("recording") is not False:
                raise ValueError("Transport changed. Check selection.")
            self.request(
                "inventory_select", window=window, number=n, name=tracks[n], offset=current, apply=True
            )
            ins = self.request("inspector")
            if (
                ins.get("window") != window
                or ins.get("selected_track_numbers") != [n]
                or not self.remember(ins, tracks)
            ):
                raise ValueError("Could not confirm selection and strip. Inspect Logic.")

        try:
            for n in numbers:
                select(n)
                current = n
                visited.append(dict(number=n, name=tracks[n], **self.seen[n]))
            if current != original:
                select(original)
            restored = True
        except (ValueError, RuntimeError) as exc:
            issue = str(exc)
            # Never send another selection after an ambiguous write or a user intervention.
        return dict(visited=visited, original=original, restored=restored, problem=issue)

    def export(self, root=None):
        data = self.snapshot()
        parent = root or Path.home() / "Library/Application Support/FTMI/Inventories"
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="Logic-", dir=parent))
        doc = folder / "index.html"
        doc.write_text(render(data), encoding="utf-8")
        raw = folder / "inventory.json"
        raw.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"html": str(doc), "json": str(raw), "checked": data["checked"]}


def render(data, live=False):
    template = Path(__file__).with_name("inventory.html.in").read_text(encoding="utf-8")
    safe = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    return template.replace("__LIVE__", json.dumps(live)).replace("__DATA__", safe)
