"""Read-only Logic bundle metadata. Do not interpret or change binary ProjectData."""
from datetime import datetime, timezone
from pathlib import Path
import math
import os
import plistlib
import stat
from typing import Any

MAX_PLIST = 16 * 1024 * 1024


def _plist(root: Path, relative: str):
    path = root / relative
    if not path.resolve(strict=True).is_relative_to(root):
        raise ValueError("Metadata path leaves the Logic project.")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as src:
        head = os.fstat(fd)
        if not stat.S_ISREG(head.st_mode) or head.st_size > MAX_PLIST:
            raise ValueError("Invalid metadata file.")
        blob = src.read(MAX_PLIST + 1)
        if len(blob) > MAX_PLIST:
            raise ValueError("Metadata exceeds size limit.")
        obj = plistlib.loads(blob)
    if not isinstance(obj, dict):
        raise ValueError("Expected a metadata dictionary.")
    return obj, head.st_mtime


def _value(value):
    if isinstance(value, str):
        return value[:256]
    if type(value) in (float, int) and math.isfinite(value):
        return value
    return None


def metadata(path: str, alternative: int | None = None, assets: bool = False) -> dict[str, Any]:
    pkg = Path(path).expanduser().resolve(strict=True)
    if pkg.suffix.lower() != ".logicx" or not pkg.is_dir():
        raise ValueError("Expected a .logicx package directory.")
    top, _ = _plist(pkg, "Resources/ProjectInformation.plist")
    names = top.get("VariantNames", {})
    folder = pkg / "Alternatives"
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Unsupported Alternatives directory.")
    variants = {int(f.name): f.name for f in folder.iterdir()
                if f.name.isascii() and f.name.isdigit() and len(f.name) in (3, 4)
                and f.is_dir() and not f.is_symlink() and (f / "MetaData.plist").is_file()}
    if not variants:
        raise ValueError("No readable alternatives.")
    active = top.get("ActiveVariant")
    if active is not None and str(active).isdigit():
        active = int(active)
    else:
        active = next(iter(variants)) if len(variants) == 1 else None
    selected = active if alternative is None else alternative
    if selected not in variants:
        raise ValueError(f"Choose an alternative from {sorted(variants)[:100]}.")
    def title(i):
        return _value(names.get(str(i))) if isinstance(names, dict) else None
    meta, mtime = _plist(pkg, f"Alternatives/{variants[selected]}/MetaData.plist")
    out = {
        "source": "saved_metadata", "project": pkg.name,
        "saved_alternative": active, "alternative": selected, "alternative_name": title(selected),
        "alternatives": [{"id": i, "name": title(i)} for i in sorted(variants)[:100]],
        "metadata_modified_utc": datetime.fromtimestamp(mtime, timezone.utc).isoformat(),
        "logic_version": _value(top.get("LastSavedFrom")),
    }
    for normalized, key in {"track_count": "NumberOfTracks", "bpm": "BeatsPerMinute",
                            "sample_rate_hz": "SampleRate", "key": "SongKey",
                            "mode": "SongGenderKey", "meter_numerator": "SongSignatureNumerator",
                            "meter_denominator": "SongSignatureDenominator"}.items():
        if (value := _value(meta.get(key))) is not None:
            out[normalized] = value
    for name, key in {"audio": "AudioFiles", "unused_audio": "UnusedAudioFiles",
                      "sampler": "SamplerInstrumentsFiles", "quick_sampler": "QuicksamplerFiles"}.items():
        entries = meta.get(key)
        if isinstance(entries, list):
            out[name + "_count"] = len(entries)
            if assets:
                out[name + "_files"] = [Path(f).name[:256] for f in entries[:100] if isinstance(f, str)]
    return out


def attach_saved(live: dict) -> dict:
    if path := live.get("project_path"):
        try:
            saved = metadata(path)
        except (OSError, ValueError, TypeError, plistlib.InvalidFileException, OverflowError):
            return {"live": live, "saved": None, "note": "The last saved state is unavailable."}
        if live.get("collapsed_stacks"):
            return {"live": live, "saved": saved, "same_track_count": None,
                    "note": "The live list excludes tracks in collapsed Track Stacks."}
        return {"live": live, "saved": saved,
                "same_track_count": saved.get("track_count") == live["track_count"] if "track_count" in saved else None}
    return {"live": live, "saved": None, "note": "No project URL exposed."}
