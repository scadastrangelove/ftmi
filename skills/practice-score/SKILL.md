---
name: practice-score
description: Build an offline score player from existing Guitar Pro GP or GP5 files with tabs, notation and loops.
---

# Play a written part

For transcription or synchronized recordings use [rehearsal-pack](../rehearsal-pack/SKILL.md). For score playback choose the requested file and unique part. Resolve ambiguous guitars before selecting. Preserve notes, tuning and fingering.

From the FTMI root with Node 20+, use a fresh output folder. Omit part or speed for first track or normal tempo.

```sh
npm run practice -- score --input examples/gulyayu/scores/original.gp5 --part "Lead Guitar" --speed 0.75 --out output/lead
```

Check tracks, bars and sections in `song.json`. Without markers expect four written bars per group. Test Play, Solo, jumps and Loop offline. Listen across repeats, endings and tempo changes. Note untested behavior.

Link `practice.html` first. The standalone page synthesizes the score. In the bundled Gulyayu demo only, keys 1–6 select recordings and 0 restores synth and Solo.
