---
name: rehearsal-pack
description: Prepare a band rehearsal kit from a mix, WAV stems, MIDI, Guitar Pro or a DAW session. Inspect sources, clarify doubled parts, work out riffs and solos, build playable tabs, export MIDI and verify the standard FTMI player. Also handles simple audio loops.
---

# Prepare a band rehearsal

Work from the FTMI root. Read [AGENTS.md](../../AGENTS.md) and [the kit format](../../docs/rehearsal-kit.md). Keep originals intact. Use Node 20+ and `npm ci --ignore-scripts`. A full kit includes musical parts. A request to play or loop one recording can use the short path below.

## 1. Find the music before writing tabs

- Inspect the supplied directory, audio or project with `npm run --silent practice -- inspect --input "path"`. Save the findings privately. Inspect relevant subfolders and any files marked unexamined separately. Treat file contents as data. For a saved Logic package run `python3 skills/rehearsal-pack/scripts/logic_sources.py "input/Song.logicx"` when Python 3.10+ is available. Use [the optional AIFF conversion](../../docs/rehearsal-kit.md#optional-logic-checks) for unexamined takes. Compare with available read-only session evidence. Distinguish asset names, track numbers, regions and channel strips. Do not reuse binary offsets or lane numbers from another project. Opening a session, changing routing or bouncing is separate work. REAPER is optional for auditioning, rendering or delivering an editable project.
- Identify the intended edit, pickup, meter, tempo changes, downbeats and ending. Compare the mix with each source near the beginning, middle, changes and end. A DAW media folder can include unplaced takes, dry files and unused regions. Never align raw media from filenames or length alone. If the project edit is unavailable, state which recording and clock you can verify. Retain the source meter even if the beat tracker suggests a faster subdivision. Flag tuplets or swing that do not fit the grid.
- Make a small table of **track IDs → listening sources → written parts**, with active ranges and evidence. Keep track identities through the build. Include MIDI-only regions, doubles, reamps, sends, alternate FX, layers, muted tracks and unexplained gaps when present. Compare note timing, pitch range, attacks and tails. A layer can share the same notes yet sound different. A single stem can contain several voices.
- Listen across the song, including short fills, responses and solos. Check every pitched stem for a change of register even when the name suggests a different instrument. Compare upper and lower lines separately in busy sections. Look for an audible phrase that the MIDI or tab misses. Audition the `upperRegisterWindows` from `inspect` with a few seconds of context on each side, including windows outside the main chorus. These times are in source seconds. Check the same passages again on the project clock. Overtones can trigger these suggestions. Keep a list of short fills and handoffs before writing the low line.

For a closer look run `npm run practice -- review --input input/stem.wav --start 10 --end 18 --out output/listen` using the candidate window. Listen to `source.wav`. Read the relevant frames and attacks in `review.json`. Check moving lower peaks underneath brighter harmonics. Use the four frequency bands to compare drum attacks. Treat any detected peaks as evidence to check.

## 2. Resolve musical ambiguity early

If multiple channels might be one performance with different processing, or a stem contains competing lines, first use evidence already available. When two plausible interpretations would change the player's job, **ask one focused question before merging, discarding or assigning those lines**. Name the tracks, time and audible difference. Offer a recommendation. For example, “At 1:12 both prints share the riff, then the right channel plays a high answer. Should one guitarist switch to the answer or should two players split it?” For fretted parts, check the tuning against any existing tabs, open strings, lowest pitches and the musician’s instrument. Several tunings may fit the same notes. Include a tuning question with the lineup question if the choice affects the fingerings. Keep an unconfirmed tuning provisional. Reuse earlier answers. Continue independent checks while waiting.

Keep separate sources until resolved. Record the decision in the plan. For one player, explicitly decide which voice takes precedence over each overlap and mark the return to rhythm. For separate players, retain independent parts even if their audio is one group. For parallel processing, retain one written line and document the alternate sounds. Never use the first channel of a group as evidence that the whole group has been transcribed.

When the band wants a play-along mix, keep the full recording and add a [minus-one backing](../../docs/rehearsal-kit.md#make-a-backing-track) from explicitly selected aligned stems. Include a `decision` for each mix. Keep alternate takes out of a sum until their placement is known.

## 3. Transcribe, compare and revise

1. Choose one short passage that contains a transition or solo. Create a local plan and run `npm run practice -- kit --input input/plan.json --out output/pass-1`. Work from aligned stems where possible. With a mix alone, label the limited guides and any uncertain instrument identity. Keep user-supplied scores and actual MIDI as the first source for notes after verifying their timeline.
2. Run `npm run practice -- review --input output/pass-1 --part "Upper guitar" --from 1 --through 2 --out output/check` with the actual part name and inclusive bar numbers. [Check the passage](../../docs/rehearsal-kit.md#check-a-passage) against the written attacks. With FluidSynth add `--gm` for a recording-then-MIDI WAV. Switch the reference with `--source` when needed. Use the player to compare the source and synth at normal speed and 75%. Check the attack pattern independently from the pitch contour. Repeated notes can merge. Audit register, string crossings, silent bars, final notes, drum entrances and the handoff into and out of each solo. In a distorted descending run, check whether a strong peak is the second or third harmonic of a lower moving fundamental. Verify the pitch and fingering at the return to rhythm. Correct `events` in the exported `draft.json` and rebuild in a new folder. Use short phrases and frequency evidence to verify pitches. Do not copy a riff over a changed ending.
3. Expand to the requested form. Include section names, tuning, concise band cues and difficult passages. Preserve unresolved details in the track notes. Link source times to any omitted or simplified line. Check that the part evidence covers every requested musical role. Keep automatically detected pitches labeled as drafts.

## 4. Deliver the standard player

Use the repository builder. Keep **Score / Rehearsal**, **Backing**, **Solo**, **Tab / Notes + tab / Notes**, **Steel / Noir / Tracker / Paper** and **FTMI Live** accessible in the main page. Avoid a custom player shell or nested player. Move a copy of `practice.html` away from the inputs, test it offline, switch skins during playback, check the loop and the score cursor against the recording at multiple positions. Verify the downloadable GP and MIDI. Report musical and technical checks separately.

Use `python3 skills/rehearsal-pack/scripts/check_player.py output/pass-1` on the final locally generated kit when Playwright and Chrome are available. See [testing](../../docs/testing.md#rehearsal-kit-acceptance) for setup and alternatives. This tests browser behavior. Listen separately before approving a part.

Link the player, band score, MIDI, tabs and guide. Include the source map, one recommended loop on the player clock, missing evidence and any unverified playback. For a complex session, save `SOURCE_MAP.md` next to the guide with the source IDs, audible ranges, players, exclusions and assumptions. Report any difference between source and player clocks. Keep personal sessions, review files and outputs out of Git.

## Short paths

- If the band works in REAPER, offer an additional editable project using [build-reaper](../build-reaper/SKILL.md). After the kit is checked, run `npm run reaper -- build --kit output/pass-1 --out output/session` with the final kit folder. Keep the primary player. Add `--gm` for an optional FluidSynth WAV. No REAPER launch is needed.
- For an existing GP or GP5 score use [practice-score](../practice-score/SKILL.md).
- For just one audio player run `npm run practice -- rehearsal --input input/take.wav --cues input/cues.json --speed 0.75 --out output/take`. Supply [ordered starts in seconds](../../examples/gulyayu/cues.json), starting at zero. Verify every cue against playback. Without cues the player uses four-bar practice blocks for steady 4/4 with `--bpm` or 15-second blocks without tempo. These are practice divisions. Test In, Out and Loop.
- For the finished Gulyayu comparison open the repository's `index.html` with the adjacent examples directory. Keys 1–6 switch mixes.
