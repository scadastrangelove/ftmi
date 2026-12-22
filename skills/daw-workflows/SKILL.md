---
name: daw-workflows
description: Plan and carry out DAW production tasks from a musician's description. Use for preparing a multitrack, balancing a mix, diagnosing masking, noise or phase, repairing separated stems, replacing drums or bass, matching a synth by ear, or delivering mixes. Works across DAWs and with audio files alone. For a specific Logic control, REAPER export, MIDI edit or playable score, use the dedicated FTMI skill.
---

# Work from the sound

Use the local material below first. No network, plug-in purchase or particular DAW is required to look up a workflow. External links document the reasoning. Consult them only when the task needs research or a version-specific answer.

Identify **the musical goal, what must survive and what you can actually hear**. Respect the requested scope. An audit leaves the session untouched. If asked to make a mix, work on a recoverable version, compare on a short passage and extend the winning change where the evidence holds. Keep the musician's existing DAW. If two interpretations imply different performances or routing, inspect the sources first and ask one concrete question if still unresolved.

## Pick the closest request

| Request | Start here |
| --- | --- |
| Sort a session, fix drift, balance, check mono, comp takes, compare a reference, master or deliver | [Session](references/session.md) · `prepare`, `align`, `balance`, `mono`, `comp`, `reference`, `mastering`, `deliver` |
| Clean up mouth noises, hiss, an edit click, sharp S sounds, ringing, buried words, reverb or a muddy mix | [Repair](references/repair.md) · `noise`, `clicks`, `sibilance`, `resonance`, `masking`, `vocal`, `space` |
| Pull a kick out of drums, repair cymbals, get the low end right or change the groove | [Rhythm](references/rhythm.md) · `drum-split`, `cymbals`, `kick-bass`, `bass-body`, `groove` |
| Rebuild separated stems, match a synth, save a guitar part, choose MIDI or a new take, lift a chorus | [Production](references/production.md) · `rebuild`, `synth-match`, `guitars`, `replace`, `dynamics` |
| Quick A/B, routing, phase, trigger detection, tuning or other reusable checks | [Operations](references/moves.md) |
| The style, reference or intended feel matters | [Style notes](references/styles.md) |
| Need an actual FTMI tool, its limits or a file-only alternative | [Execution options](references/tools.md) |

Use the appropriate heading and its linked operations. Follow a linked workflow only when its condition applies. The local lookup below is optional. From the repository root with Node 20+ it prints the selected entries and their shared operations once. For an installed skill run `node scripts/lookup.mjs` from this skill's directory. Translate the intent into short English search terms when needed.

```sh
npm run --silent daw -- list
npm run --silent daw -- find "metallic cymbals"
npm run --silent daw -- show prepare balance
npm run --silent daw -- show kick-bass --style hip-hop
```

For a requested A/B with two renders, use [compare](references/tools.md#compare-two-renders). It needs FFmpeg and no open DAW. Check the musical landmarks in each render before choosing the range.

```sh
npm run --silent daw -- compare before.wav after.wav --start 48 --end 60 --out output/chorus
```

## Working agreement

- A mix request can span multiple cases. Start with the problem that most changes the song. For a broad first pass, map sources and time, establish balance, then isolate the most audible fault. Avoid running every repair on every track.
- If the material is unavailable, state which evidence would distinguish the options. If only measurements are available, report candidates with locations. Reserve listening judgments for audio actually auditioned.
- Keep the original, record what changed and leave a way back. Follow the relevant DAW skill for live changes. Do not send project material to a service as part of a lookup.
- Return the useful artifact for the request. For example, give a timecoded repair list, a grouped session, two comparable renders or an editable replacement part. Say where to listen, what improved or failed, what was left alone and how to restore the previous version. Retain the original when the comparison is inconclusive.

[Sources and scope](references/sources.md) explains the evidence behind the library. Style choices and listening criteria are FTMI recommendations. A musician's reference and stated intent take precedence.
