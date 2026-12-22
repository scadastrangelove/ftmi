# A rehearsal kit from recordings

Use the [rehearsal workflow](../skills/rehearsal-pack/SKILL.md) with an agent. The only required runtime is Node 20 or newer. After installation, processing runs locally. No DAW, Python, FFmpeg or API key is required for the builder.

## Try eight bars

```sh
npm ci --ignore-scripts
npm run --silent practice -- inspect --input examples/gulyayu/audio/suno-guitar.mp3
npm run practice -- kit --input examples/gulyayu/kit.json --out output/opening
```

Open `practice.html`. Choose **Upper guitar**, **Solo** and **75%**. Compare **Backing → Guitars** and **Band**, then switch to **Minus guitars** and take the part yourself. In the first bar, listen for repeated attacks on E, G and F sharp. A sustained pitch estimate can mask repeated picking. The [finished example](../examples/gulyayu/rehearsal.md) includes manual musical decisions. Use it as a reference after trying the draft.

## Inventory

`inspect` accepts a file, a folder of media or a Logic project package. It reports local WAV/MP3 duration, approximate activity and candidate pulses, MIDI note counts, tick ranges and pitch ranges, or GP/GP5 tracks and tuning. For each recording, `upperRegisterWindows` lists up to four brief passages with moving upper pitches, in source seconds. Listen to these in context before reducing a part to its bass notes. These candidates may be vocals or overtones. Unsupported files are listed separately. A folder scan is one level deep. A Logic scan examines `Media/Audio Files` only. Verify the project arrangement, effects and MIDI independently. Use a render from a common origin when cuts, time stretch, routing or effects matter. Keep dry and wet sources available for comparison. For a DAW handoff use [build-reaper](../skills/build-reaper/SKILL.md) with the finished kit folder. It keeps sources separate and uses the same excerpt offset. Transcription runs independently of REAPER.

Before writing the plan, list each source ID, timeline, player, treatment and remaining doubt. Prefer a question about a specific overlap to a guess about how many people play it. Keep the answers in `decision`. If a guide and a recording disagree, check which edit they follow.

### Optional Logic checks

For a saved Logic package, the [source inventory](../skills/rehearsal-pack/scripts/logic_sources.py) uses the Logic MCP metadata reader directly. Python 3.10+ suffices for metadata. No server, Logic installation or Accessibility permission is needed. It reports the selected alternative, saved meter and tempo when available, asset names and the files on disk. Use `--alternative N` to select another saved alternative. For the [experimental arrangement views](../integrations/logic-mcp/SAVED.md), read `saved.arrangement.items` and pass `next_offset` to `--offset` until null. Keep doubles with identical source ranges separate until the musician confirms how they want to play them.

```sh
python3 skills/rehearsal-pack/scripts/logic_sources.py "input/Song.logicx"
python3 skills/rehearsal-pack/scripts/logic_sources.py "input/Song.logicx" --view tracks
python3 skills/rehearsal-pack/scripts/logic_sources.py "input/Song.logicx" --view regions --lane 3
python3 skills/rehearsal-pack/scripts/logic_sources.py "input/Song.logicx" --view notes --lane 3 --limit 100
python3 skills/rehearsal-pack/scripts/logic_sources.py "input/Song.logicx" --view tempo
python3 skills/rehearsal-pack/scripts/logic_sources.py "input/Song.logicx" --aiff-out output/takes
npm run --silent practice -- inspect --input output/takes
```

The second command uses local FFmpeg to make numbered 16 kHz mono WAVs from AIFF takes and records their original names in `sources.json`. Keep the output separate from the project. Verify the take selection before using any of these clips in a band mix. The saved tempo is a starting point for finding downbeats. Raw media can start before bar one. Effect chains and track placement still need separate evidence.

## Write a plan

Start from [kit.json](../examples/gulyayu/kit.json). Put your own plan and music under `input/`. Review paths before running a plan. The file names are relative to the plan. A minimal excerpt could look like this.

```json
{
  "title": "First rehearsal",
  "start": 10,
  "bars": 8,
  "bpm": 100,
  "meter": "4/4",
  "grid": 16,
  "sources": [
    {"name": "Mix", "file": "mix.mp3"},
    {"name": "Guitars", "file": "group.wav", "members": ["DI", "Amp"],
     "decision": "One performance through two chains. One player takes the high answer in bars 5 and 6."}
  ],
  "tracks": [
    {"name": "Riff and answer", "role": "guitar", "source": "Guitars",
     "range": [40, 57], "tuning": [40, 45, 50, 55, 59, 64],
     "passages": [{"bar": 5, "through": 6, "range": [55, 82]}]}
  ],
  "sections": [
    {"bar": 1, "name": "Riff", "hint": "Keep the last eighth short."},
    {"bar": 5, "name": "Answer", "hint": "Return to the riff on bar 7."}
  ]
}
```

- `start` is the first downbeat in every aligned file, in seconds. `bars` counts entire written bars. `bpm` is integer quarter notes per minute. For a live tempo map, supply `barSeconds` as all downbeat times relative to `start`, beginning at zero and including the final end. Playback interpolates inside each bar. MIDI stores per-bar tempo. GP rounds each bar to whole BPM. Use separate excerpts for meter changes, pickups without a full bar or internal tempo jumps.
- One meter per plan, denominator 4 or 8. The grid is 8 or 16. Sections use ascending one-based bars starting at 1. Optional `hint` and `chords` appear in the player. Omit sections for neutral four-bar blocks.
- `sources` are aligned WAV or MP3 listening references. A source may be a mix, one isolated stem or an existing group render. Source names must be unique. For a grouped render list its `members`. Document a `decision` for multiple members or several parts reading the same recording. Only an explicit `mix` sums recordings. The page embeds 16 kHz mono previews, so compare against the original stereo before approving tone or timing. Silent handles and different offsets require alignment first.
- `tracks` are named playable parts, up to seven including at most one drum kit. Roles are `bass`, `guitar`, `lead` and `drums`. Several players may use the same role. Set `source` to the exact listening source name. Standard tuning is the default. For alternate tunings supply open-string MIDI pitches from low to high. Use `note` to describe an interpretation or unresolved detail.
- With no `events` the builder estimates one dominant pitch per grid cell within `range`, using harmonic peaks and spectral changes. Ordered non-overlapping `passages` can change the range for selected bars, inclusive. For low ranges, check `upperRegisterChecks` against the recording. These are candidates ranked by changing high-frequency content. Distortion also produces high partials. Drum guesses use low, mid and high attacks. Review hits, gaps, reattacks, octaves and bleed. A mix is harder than a stem. This process cannot isolate instruments or infer full chords, bends or precise picking.

## Make a backing track

Add a mix to the `sources` array alongside its named recordings. This example lets guitarists practice over bass and drums.

```json
{
  "name": "Minus guitars",
  "mix": [{"source": "Bass", "gainDb": -2}, {"source": "Drums"}],
  "decision": "Keep the rhythm section while both guitarists play live."
}
```

Use each input once per mix. Inputs must be named file sources with a common start and durations within 25 ms. Confirm the alignment by ear. Optional `gainDb` defaults to zero. FTMI sums the mono copies and applies the same trim to all derived mixes if any peak exceeds 0.95. File sources stay unchanged. These are rehearsal balances. The example uses level-adjusted stems, so adding them will sound different from the artist mix.

The build stores a full-length `mix-N.wav` for each mix. The player embeds only the selected excerpt. The draft keeps the recipe alongside the file path so a rebuild can regenerate the mix. Keep the original file sources accessible for rebuilds. Keep full-length media out of shared folders unless intended.

## Check a passage

```sh
npm run practice -- review --input examples/gulyayu/audio/suno-guitar.mp3 --start 0 --end 6 --out output/listen
npm run practice -- review --input output/opening --part "Upper guitar" --from 1 --through 2 --gm --out output/check
```

Use seconds with a WAV or MP3. With a kit folder use the exact written part name and inclusive bar numbers, starting at 1. Omit `--through` for one bar. Add `--source Band` to compare that same part with a different recording. Choose a passage between 50 ms and 60 seconds. Use a new output directory.

- `source.wav` is an excerpt of the selected recording. `review.json` reports spectral peaks every 60 ms, candidate attacks, and, for kits, written pitches and timings. The source clock starts at the beginning of the recording. The player clock starts at bar one of the exported kit. A sustained note may start before the requested bars. Check `playerStart` when comparing to a loop.
- Compare several peaks. For example, a 600 Hz peak can be a harmonic of a 200 Hz note. The strongest component alone cannot identify the part. `bandDb` follows `bandsHz` from low to high. Check low energy, midrange crack and cymbal energy independently. The attack detector can count a bend as several attacks.
- `--gm` uses local FluidSynth and the installed SONiVOX bank for a kit. `compare.wav` plays the recording, half a second of silence, then the written part. Playback levels are adjusted for comparison. `compare.score` gives the start of the second excerpt. The renderer keeps sustained notes across the left boundary. Omit `--gm` for a Node-only review.

## Correct the draft

Open `START_HERE.md`, `tabs.txt` and `draft.json`. Listen to the named checks. Use `events` to replace guesses with checked notes, including chords or a manual line from an aligned MIDI file. Each event uses a zero-based grid step, length in steps and sounding MIDI pitches. Rests are gaps. Keep events in time order. Give simultaneous notes the same duration in one event. Use `strings` to force fingering, with 1 the highest string. Mark doubts with `review: true`. Drums support GM 36, 38, 42, 46 and 49.

```json
[
  {"step": 0, "length": 2, "notes": [40, 47, 52], "strings": [6, 5, 4]},
  {"step": 4, "length": 1, "notes": [67], "review": true}
]
```

Rebuild after editing. Existing events always take priority over estimation. To reanalyze a part after changing its search range, remove its `events` and old `upperRegisterChecks`. Revisit all tracks after changing the timing. Keep the draft in place so the rebased audio paths resolve.

```sh
npm run practice -- kit --input output/opening/draft.json --out output/revision
```

The export includes `practice.html`, `band.gp`, `band.mid`, individual MIDI files, text tabs, a rehearsal guide and the editable draft. The builder reads the written GP back to check attack positions and pitches. Only the HTML travels alone. Test it offline and review the musical result with the band before treating the draft as a finished score.
