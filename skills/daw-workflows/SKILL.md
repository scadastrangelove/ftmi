---
name: daw-workflows
description: Diagnose a mix, audit stems, repair artifacts, rebuild parts, match a synth, mix or master in any DAW. Includes Soundcheck, Soundfix and Neurofix.
---

# Work from the sound

Identify what the musician wants to change and what must survive. Keep audio local. Pick one route. **Soundcheck** reports timecoded findings. **Soundfix** edits a recoverable multitrack. **Mastering** is a separate request.

## Find a musical procedure

Use short English terms from the FTMI root. For a standalone skill use `node scripts/lookup.mjs` instead of the npm prefix. `show` returns the selected recipe and shared checks.

```sh
npm run --silent daw -- find "metallic cymbals"
npm run --silent daw -- show cymbals
npm run --silent daw -- show kick-bass --style hip-hop
```

Known IDs include `prepare`, `balance`, `bus-processing`, `soundfix`, `neurofix`, `rebuild`, `synth-match`, `mastering` and `deliver`. Use the musician's existing DAW for execution. See [tool coverage](references/tools.md) if needed.

## Run a file check

Append one command to `npm run --silent daw --`. Use a fresh output folder.

| Goal | Command |
| --- | --- |
| [Multitrack audit](references/audit.md) | `audit --input stems --out output/audit` |
| [Separated stems](references/stem-qc.md) | Add `--stem-qc --reference original.wav` to audit |
| [Mix or master review](references/review.md) | `review master.wav --before mix.wav --out output/review`. Omit missing baseline. |
| [Artificial textures](references/first-listen.md#run-soundcheck) | Add `--artifacts` and available `--sources stems` to review |
| [Trace a sound](references/first-listen.md#which-track-changes-the-sum) | `contribution --input stems --listen 0 30 --out output/parts`. Add [`--trials`](references/first-listen.md#try-one-change) for local edits. |
| [Matched A/B](references/tools.md#compare-two-renders) | `compare A.wav B.wav --start 48 --end 60 --out output/ab` |

Check timing and active sources. Treat measurements as leads. Only describe sound you auditioned. For edits, isolate one cause, compare a short passage at matched loudness and expand where it helps. Keep the original on a tie. Return the artifact, listening cues, limitations and undo path.
