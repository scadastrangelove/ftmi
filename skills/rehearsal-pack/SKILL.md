---
name: rehearsal-pack
description: Turn recordings, stems, MIDI or DAW sessions into a band kit with playable tabs, solos, Guitar Pro, MIDI and synchronized backing. Also make audio practice loops.
---

# Prepare a band rehearsal

Use the FTMI root, Node 20+ and a fresh output folder. Keep recordings private. No DAW launch is needed.

- **Existing GP/GP5 alone** — use [practice-score](../practice-score/SKILL.md).
- **Audio loops alone** — `npm run practice -- rehearsal --input take.wav --cues cues.json --speed 0.75 --out output/take`. Verify [cue starts](../../examples/gulyayu/cues.json) in seconds from zero, In, Out and Loop. Without cues, expect four-bar blocks with steady 4/4 and `--bpm`, otherwise 15 seconds.
- **Playable parts with recordings** — follow the steps below.

## Map the band

1. Run `npm run --silent practice -- inspect --input "path"`. Check unexamined files and subfolders. In a [saved Logic session](../../docs/rehearsal-kit.md#optional-logic-checks) page tracks, regions, MIDI notes and tempo. Trace `parent_lane` and `same_source_lanes`. Verify placement from the edit or a common-start render. Raw files can include unused takes.
2. Map **track IDs → listening sources → players**, with active ranges, evidence and gaps. Include MIDI-only parts, doubles, reamps, sends and muted layers. Compare the mix at the beginning, changes and end. Check pickup, meter, tempo and source versus player time.
3. Listen for fills, solos and responses on every pitched source. Audition `upperRegisterWindows` in context on both clocks. Check whether a bright peak is a separate line or a harmonic of the moving riff. Check the return. MIDI can miss a whole voice.
4. If plausible groupings or tunings change what someone plays, **ask before merging or dropping lines**. Name the tracks, time and difference. Reuse earlier answers. Keep sources separate. For one player mark which line wins each overlap and when rhythm resumes. For two, write separate parts even on shared audio. For parallel FX keep one line. Record the decision.

## Check one transition before expanding

1. [Write a plan](../../docs/rehearsal-kit.md#write-a-plan) using aligned scores or MIDI first. Label pitch estimates, uncertain tuning and mix-only guides. For [minus-one](../../docs/rehearsal-kit.md#make-a-backing-track) keep the full recording too.
2. Run `npm run practice -- kit --input input/plan.json --out output/pass-1`. [Review](../../docs/rehearsal-kit.md#check-a-passage) the hard passage against the recording at normal speed and 75%. Check attacks separately from pitch, then fingering, rests, drums and endings. [Correct events](../../docs/rehearsal-kit.md#correct-the-draft) and rebuild in a fresh folder.
3. Cover the requested form and all roles. Mark simplified lines with source times. Keep section cues, tuning and handoffs.

## Deliver

Use the standard player. [Test offline](../../docs/testing.md#rehearsal-kit-acceptance) away from inputs. Verify Score / Rehearsal, Backing, Solo, tab and notation, skins, Live, loops, cursor sync and GP/MIDI downloads. Run `python3 skills/rehearsal-pack/scripts/check_player.py output/pass-1` on the final kit with Playwright and Chrome. Report listening separately.

Link `practice.html` first, then GP, MIDI, tabs and guide. Give a loop on the player clock, source offsets and uncertainties. Save `SOURCE_MAP.md` for complex sessions. For an editable REAPER handoff, [build from the checked kit](../build-reaper/SKILL.md#make-the-session).
