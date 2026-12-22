"""What is known about each of Logic's key commands, by version and by route (the bridge inside Logic, the network).

The tables of names come from Logic itself; there are no descriptions, a name and its group are all Logic gives. The
statuses gather by themselves as commands are used, one line per finding, the last one that counts wins (see mark):
remote/data/command-status.tsv ships with FTMI, what this Mac adds goes to the user's own file. They inform and hold nothing back: an untested command is an ordinary command.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from inproc import key_commands as kc

DATA = Path(__file__).resolve().parents[1] / "remote" / "data"
SEED = DATA / "command-status.tsv"
STATUS = Path.home() / "Library" / "Application Support" / "FTMI" / "command-status.tsv"
VERSIONS = {  # a version is a table of names; the protocol number is what a Logic announces on the network
    "10.6.2": dict(protocol=8, table=DATA / "logic-10.6.2-key-commands.tsv", listed=DATA / "logic-10.6.2-key-commands-without-internal.tsv"),  # listed: what the network gives, the internal commands left out
    "protocol-9": dict(protocol=9, table=DATA / "logic-protocol9-key-commands.tsv"),
}
ROUTES = ("bridge", "network")
MEANING = {
    "ready": "worked: its effect was seen, and Undo put it back (or, for the transport and selection, it did just that)",
    "seen": "worked: its effect was seen; nobody has undone it from here yet",
    "accepted": "Logic took it; nothing to see from this route",
    "caution": "works, but Undo does not bring everything back: see the note",
    "refused": "refused the last time: the note says what was missing, mostly a focus or a selection",
    "untested": "not used from here yet: send it and look at the effect",
    "blocked": "never sent: it ends the project or Logic",
}
Result = dict[str, Any]


def version_of(protocol: int) -> str:
    return next((name for name, v in VERSIONS.items() if v["protocol"] == protocol), f"protocol-{protocol}")


def table(version: str) -> list[Result]:
    if version not in VERSIONS:
        raise ValueError(f"No table for {version}. Known: {', '.join(VERSIONS)}.")
    return kc.load_table(VERSIONS[version]["table"])


def names(version: str) -> dict[int, str]:
    return {row["number"]: row["name"] for row in table(version)}


def statuses(path: Path | None = None) -> dict[tuple[str, str, int], Result]:
    found = {}
    for file in [path] if path else [SEED, STATUS]:
        for line in file.read_text(encoding="utf-8").splitlines() if file.exists() else ():
            if line.strip() and not line.startswith("#"):
                version, route, number, name, status, day, note = (line.split("\t") + [""] * 7)[:7]
                found[version, route, int(number)] = dict(name=name, status=status, date=day, note=note)
    return found


def mark(version: str, route: str, number: int, name: str, status: str, note: str = "", path: Path | None = None) -> bool:
    """Write a finding down, unless it says less than what is known: a refusal depends on the focus and takes nothing back,
    and neither does "accepted"; "caution" stays until someone edits the file, and holds for the command in every version."""
    if route not in ROUTES or status not in ("ready", "seen", "accepted", "caution", "refused"):
        raise ValueError("Unknown route or status.")
    everything = statuses(path)
    known = everything.get((version, route, number))
    if status in ("seen", "ready"):  # what the bridge saw Undo leave behind, the network would not see: a warning holds everywhere
        for (v, r, n), entry in everything.items():
            if n == number and entry["name"] == name and entry["status"] == "caution" and (v, r) != (version, route):
                status, note = "caution", f"as in {v} ({r}): {entry['note']}"
    order = ("refused", "accepted", "seen", "ready", "caution")
    if known and known["name"] == name and order.index(status) <= order.index(known["status"]):
        return False
    clean, path = " ".join(note.split()), path or STATUS
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write("\t".join((version, route, str(number), name, status, date.today().isoformat(), clean)) + "\n")
    return True


def ready(version: str, route: str, path: Path | None = None) -> dict[int, str]:
    """The commands known to work and to be undone on this route, by number and the name they were used under."""
    return {n: s["name"] for (v, r, n), s in statuses(path).items() if (v, r) == (version, route) and s["status"] == "ready"}


def compare(old: str = "10.6.2", new: str = "protocol-9") -> Result:
    a, b = ({row["number"]: row["name"] for row in kc.load_table(VERSIONS[v].get("listed", VERSIONS[v]["table"]))} for v in (old, new))
    return dict(
        added=sorted(set(b) - set(a)),
        gone=sorted(set(a) - set(b)),
        renamed={n: a[n] for n in sorted(set(a) & set(b)) if a[n] != b[n]},
    )


def inventory(version: str = "protocol-9", query: str = "", group: str = "", status: str = "", change: str = "", offset: int = 0, limit: int = 50, path: Path | None = None) -> Result:
    """The commands of a version with what is known of each. change: new or renamed, against the other version; gone lists
    what this version no longer has."""
    if status and status not in MEANING:
        raise ValueError(f"Status: {', '.join(MEANING)}.")
    if change not in ("", "new", "renamed", "gone"):
        raise ValueError("Change: new, renamed or gone.")
    known, other = statuses(path), next(v for v in VERSIONS if v != version)
    diff = compare(other, version)
    if change == "gone":
        rows = [row for row in table(other) if row["number"] in set(diff["gone"])]
    else:
        rows = table(version)
    added, items, seen = set(diff["added"]), [], set()
    for row in rows:
        number, name = row["number"], row["name"]
        if number in seen:
            continue
        seen.add(number)
        item = dict(number=number, group=row["group"], name=name)
        for route in ROUTES:
            if route == "bridge" and version != "10.6.2":
                continue  # the bridge knows that build only
            entry = known.get((version, route, number))
            current = entry if entry and entry["name"] == name else None
            item[route] = "blocked" if number in kc.BLOCKED or name in kc.BLOCKED.values() else current["status"] if current else "untested"
            if current and current["note"]:
                item[f"{route}_note"] = current["note"]
        if number in added:
            item["change"] = "new"
        elif number in diff["renamed"]:
            item.update(change="renamed", was=diff["renamed"][number])
        items.append(item)
    routes = [r for r in ROUTES if items and r in items[0]]
    counts = {route: {s: sum(item[route] == s for item in items) for s in MEANING} for route in routes}
    wanted = {row["number"] for row in kc.find(query, rows)} if query else None
    picked = [
        item for item in items
        if (wanted is None or item["number"] in wanted) and group.casefold() in item["group"].casefold()
        and (not status or status in (item[r] for r in routes)) and (change in ("", "gone") or item.get("change") == change)
    ]
    return dict(
        version=version, against=other, total=len(items), counts=counts,
        changes=dict(new=len(added), renamed=len(diff["renamed"]), gone=len(diff["gone"])),
        found=len(picked), offset=offset, commands=picked[offset:offset + limit], meaning=MEANING,
    )
