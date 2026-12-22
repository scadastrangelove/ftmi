"""Pack the synthetic FTMI trial into a self-contained AAF for Logic Pro."""

import argparse
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import wave

import aaf2

RATE = 48000
HALF = 4 * RATE
SOURCES = (("Kick", 1), ("Bass", 1), ("Guitar-L", 0.65), ("Guitar-R", 0.3))


def pcm(path):
    if path.is_symlink():
        raise ValueError(f"Unexpected symlink {path}")
    with wave.open(str(path), "rb") as f:
        if f.getparams()[:4] != (1, 2, RATE, HALF * 2):
            raise ValueError(f"Unexpected WAV format or length on {path}")
        data = f.readframes(2 * HALF)
        if len(data) != 4 * HALF:
            raise ValueError(f"Truncated WAV on {path}")
        return data


def prepare(root, temp):
    expected = []
    target = temp / "Trial.aaf"
    with aaf2.open(str(target), "w") as archive:
        comp = archive.create.CompositionMob("FTMI Trial")
        archive.content.mobs.append(comp)
        comp.usage = "Usage_TopLevel"
        for name, gain in SOURCES:
            raw = pcm(root / (name + ".wav"))
            # Print the initial guitar trims so that every Logic fader starts at unity.
            if gain != 1:
                raw = b"".join(struct.pack("<h", round(value * gain)) for value, in struct.iter_unpack("<h", raw))
            expected.append(raw)
            scratch = temp / "source.wav"
            with wave.open(str(scratch), "wb") as out:
                out.setparams((1, 2, RATE, 0, "NONE", ""))
                out.writeframes(raw)
            master = archive.create.MasterMob(name)
            archive.content.mobs.append(master)
            source = master.import_audio_essence(str(scratch), edit_rate=RATE)
            slot = comp.create_sound_slot(edit_rate=RATE)
            slot.name = name
            for start in (0, HALF):
                clip = master.create_source_clip(
                    slot_id=source.slot_id, start=start, length=HALF, media_kind="sound"
                )
                slot.segment.components.append(clip)
            slot.segment.length = 2 * HALF

    with aaf2.open(str(target), "r") as archive:
        comp = next(archive.content.compositionmobs())
        if len(comp.slots) != 4 or len(list(archive.content.essencedata)) != 4:
            raise ValueError("Missing tracks or embedded audio")
        for slot, (name, _), raw in zip(comp.slots, SOURCES, expected):
            clips = list(slot.segment.components)
            if (slot.name, slot.edit_rate, slot.length) != (name, RATE, 2 * HALF):
                raise ValueError(f"Wrong track, rate or duration on {name}")
            if [(c.mob.name, c.start, c.length) for c in clips] != [(name, 0, HALF), (name, HALF, HALF)]:
                raise ValueError(f"Wrong source or chorus boundary on {name}")
            if clips[0].mob_id != clips[1].mob_id:
                raise ValueError(f"Source changed at chorus on {name}")
            check = temp / "check.wav"
            clips[0].mob.slots[0].segment.mob.export_audio(str(check))
            if pcm(check) != raw:
                raise ValueError(f"Embedded samples differ on {name}")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    folder = parser.parse_args().fixture.resolve(strict=True)
    with TemporaryDirectory(dir=folder) as tmp:
        result = prepare(folder, Path(tmp))
        dest = folder / result.name
        dest.hardlink_to(result)
        print(dest)
