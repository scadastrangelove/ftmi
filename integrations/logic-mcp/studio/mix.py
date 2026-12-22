"""Small, project-bound track snapshots with dry runs and independent readback."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile
import uuid

KEYS = ("volume_raw", "pan_raw", "mute", "solo")


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def confirm(plan, token, apply):
    key = digest(plan)
    if apply and key != token:
        raise ValueError("Missing or stale token. Read the target and preview this request again.")
    return dict(token=key, applied=False, verified=False)


def session(request, window, playing=False):
    live = request("session")
    if live["window"] != window or live.get("recording") is not False or live.get("playing") is not playing:
        raise ValueError("Check window, playback and recording.")
    return dict(window=window, path=live.get("project_path"), pid=request("status")["pid"])


def read(request, window, numbers=None, *, snapshot_scope=False):
    rows = []
    for offset in range(0, 2000, 100):
        page = request("tracks", offset=offset, limit=100)
        if page["window"] != window or page["total"] > 2000:
            raise ValueError("Unexpected window or track count.")
        rows.extend(page["tracks"])
        if len(rows) >= page["total"]:
            break
    if len(rows) != page["total"] or len(set(r["number"] for r in rows)) != len(rows):
        raise ValueError("Track list changed or ambiguous.")
    # Local track headers expose names and numbers, not stable track IDs.
    # A same-name double outside the requested scope can trade places with a target.
    counts = Counter(r.get("name") for r in rows) if snapshot_scope else None
    if numbers is not None:
        rows = [r for r in rows if r["number"] in numbers]
        if len(rows) != len(numbers):
            raise ValueError("Hidden, missing or duplicate track numbers.")
    if not 1 <= len(rows) <= 64:
        raise ValueError("Choose 1–64 visible tracks.")
    result = []
    for r in rows:
        if not r.get("name") or len(r["name"]) >= 180:
            raise ValueError("Check track names.")
        if counts is not None and counts[r["name"]] > 1:
            raise ValueError(f'Duplicate visible track name "{r["name"]}". Choose uniquely named tracks for a snapshot.')
        result.append({k: r[k] for k in ("number", "name", *KEYS) if k in r})
    return result


def folder():
    return Path.home() / "Music" / "FTMI" / "Mixes"


def save(identity, rows, label):
    path = folder()
    path.mkdir(parents=True, mode=0o700, exist_ok=True)
    data = dict(format=1, identity=identity, tracks=rows, label=label)
    ident = uuid.uuid4().hex
    with tempfile.NamedTemporaryFile(dir=path, mode="w", delete=False) as f:
        json.dump(data, f, ensure_ascii=False)
    Path(f.name).rename(path / (ident + ".json"))
    return ident


def load(identity, ident):
    if uuid.UUID(hex=ident).hex != ident:
        raise ValueError("Invalid snapshot ID.")
    path = folder() / (ident + ".json")
    if path.is_symlink() or path.stat().st_size > 262144:
        raise ValueError("Invalid snapshot.")
    snap = json.loads(path.read_text())
    old = snap["identity"]
    if (
        snap["format"] != 1
        or old["window"] != identity["window"]
        or old["path"] != identity["path"]
        or (not old["path"] and old["pid"] != identity["pid"])
    ):
        raise ValueError("Snapshot belongs to another project.")
    return snap


def check_state(wanted, actual):
    if len(wanted) != len(actual):
        raise ValueError("Snapshot scope changed.")
    changes = []
    for a, b in zip(wanted, actual):
        if set(a) != set(b) or (a["number"], a["name"]) != (b["number"], b["name"]):
            raise ValueError("Track identity, order or available controls changed.")
        for k in KEYS:
            if k not in a:
                continue
            if type(a[k]) is not type(b[k]) or type(a[k]) not in (int, bool):
                raise ValueError("Invalid mixer data.")
            if a[k] != b[k]:
                changes.append(dict(number=a["number"], name=a["name"], control=k, before=b[k], value=a[k]))
    return changes


def mix(request, action, window, numbers=None, label=None, snapshot=None, token=None, apply=False):
    identity = session(request, window)
    if action == "list":
        out = []
        for file in sorted(folder().glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)[:500]:
            try:
                entry = load(identity, file.stem)
                out.append(dict(id=file.stem, label=entry["label"], tracks=len(entry["tracks"])))
            except (OSError, ValueError, TypeError, KeyError):
                continue
        return dict(snapshots=out)
    if action == "save":
        if not label or snapshot:
            raise ValueError("Supply a label for a new snapshot.")
        rows = read(request, window, numbers, snapshot_scope=True)
        res = confirm([action, identity, label, rows], token, apply)
        res.update(
            tracks=rows,
            label=label,
            scope="Uniquely named visible track faders, pans, mute and solo only. Hidden children, plug-ins, sends and routing excluded.",
        )
        if apply:
            ident = save(identity, rows, label)
            res.update(id=ident, applied=True, verified=load(identity, ident)["tracks"] == rows)
        return res
    if not snapshot or numbers or label:
        raise ValueError("Use a saved ID and its original scope.")
    data = load(identity, snapshot)
    wanted = data["tracks"]
    numbers = [r["number"] for r in wanted]
    before = read(request, window, numbers, snapshot_scope=True)
    changes = check_state(wanted, before)
    if action == "diff":
        return dict(changes=changes)
    if action != "restore":
        raise ValueError("Unknown action.")
    res = confirm([action, identity, snapshot, before, wanted], token, apply)
    res.update(changes=changes, items=[])
    if not apply or not changes:
        res["verified"] = not changes
        return res
    if not identity["path"]:
        raise ValueError("Restoration requires a saved project path.")
    if len(changes) > 64:
        raise ValueError("Restore a smaller snapshot (64 changes maximum).")
    res["undo_id"] = save(identity, before, "Before restoring " + snapshot)
    expected = [dict(row) for row in before]
    for move in changes:
        try:
            if session(request, window) != identity or check_state(
                expected, read(request, window, numbers, snapshot_scope=True)
            ):
                raise ValueError("Project, controls or transport changed.")
            row = next(x for x in expected if x["number"] == move["number"])
            target = dict(
                window=window, number=row["number"], name=row["name"], control=move["control"], apply=True
            )
            res["applied"] = True
            if move["control"] in ("mute", "solo"):
                response = request("set_switch", **target, enabled=move["value"])
                ok = response.get("result") == "verified"
            else:
                response = request(
                    "ride", **target, value=move["before"], points=[dict(seconds=0, value=move["value"])]
                )
                ok = response.get("verified")
            res["items"].append(dict(move=move, verified=bool(ok)))
            if not ok:
                raise ValueError("Unconfirmed change.")
            row[move["control"]] = move["value"]
        except (ValueError, RuntimeError, OSError) as exc:
            res["problem"] = str(exc)
            break
    try:
        res["remaining"] = check_state(wanted, read(request, window, numbers, snapshot_scope=True))
        res["verified"] = (
            "problem" not in res and not res["remaining"] and session(request, window) == identity
        )
    except (ValueError, RuntimeError, OSError) as exc:
        res["problem"] = str(exc)
    return res
