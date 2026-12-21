"""LogicPad 10.6.2. A route is valid only in its current bank, slot and page."""

from __future__ import annotations

import re
from dataclasses import dataclass

PAGES = {1: "mixer", 2: "sends", 3: "channel", 4: "eq", 5: "instrument"}
EMPTY = ("", "-", "--", "- none -", None)


@dataclass(frozen=True)
class Control:
    key: str
    label: str
    display: str = ""
    kind: str = "knob"
    slot: int = 0
    name_key: str = ""
    section: str = ""
    index: int = 0

    @property
    def page(self):
        return int(self.key[1])


def layout():
    for i in range(1, 9):
        yield Control(f"/1/volume{i}", "Volume", f"/1/level{i}", "fader", i)
        yield Control(f"/2/pan{i}", "Pan", f"/2/panval{i}", "pan", i)
        for p in (1, 2):
            for button in ("mute", "solo"):
                yield Control(f"/{p}/{button}/1/{i}", button.title(), kind="switch", slot=i)
        for j in range(1, 4):
            yield Control(f"/2/send{j}{i}", f"Send {j}", f"/2/sendval{j}{i}", "send", i, f"/2/sendname{j}{i}")
    for i in range(1, 4):
        p = "/1/" if i == 1 else "/2/"
        yield Control(f"{p}auxvolume{i}", f"Aux {i}", f"{p}auxlevel{i}", "aux", name_key=f"{p}auxname{i}")
    yield Control("/1/mastervolume", "Master", "/1/masterlevel", "master", name_key="/1/mastername")
    yield Control("/3/volume", "Volume", "/3/trkvolval", "fader")
    yield Control("/3/pan", "Pan", "/3/trkpanval", "pan")
    for button in ("mute", "solo"):
        yield Control("/3/" + button, button.title(), kind="switch")
    for i in range(1, 6):
        yield Control(f"/3/sendlevel{i}", f"Send {i}", f"/3/sendval{i}", "send", name_key=f"/3/sendname{i}")
    for i in range(1, 13):
        # The matrix counts from the bottom. 1 = active, not bypassed.
        yield Control(
            f"/3/insertbypass/{13 - i}/1",
            f"Insert {i} active",
            kind="insert",
            name_key=f"/3/insertname{i}",
            index=i,
        )
    for p, count, text in [(3, 16, "value"), (5, 24, "parval")]:
        for i in range(1, count + 1):
            yield Control(
                f"/{p}/par{i}", "", f"/{p}/{text}{i}", "parameter", name_key=f"/{p}/parname{i}", index=i
            )
    yield Control("/4/eqmstgain", "Output gain", "/4/eqmstgainval", "eq_gain")
    yield Control("/4/qcoupling", "Q-Couple", kind="switch")
    names = ("High pass", "Low shelf", "Bell 1", "Bell 2", "Bell 3", "Bell 4", "High shelf", "Low pass")
    for i, (prefix, band) in enumerate(
        zip(("hpf", "loslv", "lo", "lomid", "himid", "hi", "hislv", "lpf"), names), 1
    ):
        p = "/4/" + prefix
        yield Control(f"/4/eqbandbyp/1/{i}", "Enabled", kind="switch", section=band)
        yield Control(p + "frq", "Frequency", p + "frqval", "frequency", section=band)
        yield Control("/4/lowq" if i == 3 else p + "q", "Q", p + "qval", section=band)
        if i in (1, 8):
            yield Control(p + "slp", "Slope", p + "slpval", section=band)
        else:
            yield Control(f"/4/gain/{i - 1}", "Gain", p + "gainval", "eq_gain", section=band)


CONTROLS = {c.key: c for c in layout()}


def infer_page(data):
    """Use feedback unique to a page. Shared selector LEDs can belong to another page."""
    scores = {}
    for key, (_, seq, _) in data.items():
        if re.fullmatch(r"/[12]/track#[1-8]|/[345]/track#|/[35]/pluginname|/4/eqmstgain", key):
            scores[int(key[1])] = max(seq, scores.get(int(key[1]), 0))
    return max(scores, key=scores.get, default=None)


def slots(values, page):
    p = f"/{page}/"
    result = []
    for i in range(1, 9) if page < 3 else [0]:
        idx = str(i) if i else ""
        number = str(values.get(p + "track#" + idx, ""))
        name = values.get(p + "trackname" + idx)
        if number.isdecimal() and len(number) <= 6 and isinstance(name, str) and name not in EMPTY:
            result.append(dict(slot=i, number=int(number), label=name))
    return result


def plugin_context(d, page):
    prefix = f"/{page}/"
    if page not in (3, 5):
        return {}
    active = [i for i in range(1, 13) if d.get(f"/3/mInsertEdit/{13 - i}/1") == 1] if page == 3 else []
    return {
        "plugin": d.get(prefix + "pluginname"),
        "parameter_page": d.get(prefix + "page#"),
        "insert": active[0] if len(active) == 1 else None,
    }


def exact_label(value, full):
    # The surface collapses spaces and abbreviates longer names. Match words
    # conservatively and require the independent Logic track number as well.
    if not value or not full:
        return False
    return "".join(value.split()).casefold() == "".join(full.split()).casefold()


def presentation(c, d):
    label = d.get(c.name_key) if c.name_key else c.label
    if not isinstance(label, str) or label in EMPTY:
        return None
    if c.name_key and c.label:
        label = f"{c.label} · {label}"
    v = d.get(c.key)
    if type(v) not in (int, float) or not 0 <= v <= 1:
        return None
    row = dict(address=c.key, label=label, kind=c.kind, value=v)
    if c.section:
        row["band"] = c.section
    if c.index:
        row["index"] = c.index
    if c.display:
        row.update(display=d.get(c.display), display_address=c.display)
    if c.kind in ("switch", "insert"):
        row["enabled"] = bool(v)
    return row


def selected_label(label, full, strip):
    """Logic can compress a long name to a consonant-heavy 12-character label.
    Require the exact AX strip, full header and independent selected number first.
    """
    if not full or not label or strip != full or len(label) < 10 or len(label) >= len(full):
        return False
    source = iter(full.casefold())
    return all(letter in source for letter in label.casefold())
