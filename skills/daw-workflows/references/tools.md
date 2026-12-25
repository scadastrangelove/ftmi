# Execution options

A workflow describes a musical decision. Check the actual capabilities on this machine before claiming an action. Use the existing session and tools when requested. A file-only audit should not start a DAW. If the required control or listening path is missing, use the next suitable method or report precisely what remains unverified.

## Files and any DAW

For pre-mix comparisons of separated exports use [Soundcheck for stems](stem-qc.md) with `audit --stem-qc`. Audition the original, sum, solos, mutes and gated difference before assigning a cause.

For a folder of aligned audio files, run the [multitrack audit](audit.md) to create a timecoded queue, source and sum loops, a CSV marker list and JSON measurements. Separate different performances and technical difference tracks before interpreting the sum.

- A stereo file supports listening, timing and bounded mix comparisons. Soloing an instrument requires additional material. With only a project inventory, report structural findings. Do not label a source noisy or well balanced from filenames.
- For a local inventory and a closer look at an excerpt, run the commands below from the FTMI root. Change the range to a real passage and choose an unused output folder. The audio tools need the repository's Node dependencies. The workflow lookup itself uses only Node built-ins.

```sh
npm run --silent practice -- inspect --input examples/gulyayu/audio/suno-bass.mp3
npm run --silent practice -- review --input examples/gulyayu/audio/suno-bass.mp3 --start 9 --end 15 --out output/bass-review
```

Inspect `review.json` and listen to `source.wav`. The [passage review](../../../docs/rehearsal-kit.md#check-a-passage) gives attack and spectral candidates for checking parts. Use original stereo audio for mono compatibility, channel alignment, exact edit points and fidelity judgments. For matched comparisons use a monitoring trim in the DAW or a verified local loudness tool. A preview, peak list or processing receipt cannot establish which mix sounds better.

Try the same range on `suno-drums.mp3` and `suno-band.mp3` with different output folders. In the bundled edit, look near 12 seconds. All three reports flag a strong onset there. The peak in the drum report is a few milliseconds earlier. This is a useful landmark for [a clock check](moves.md#clock). A single pair of detected attacks on different instruments is insufficient evidence to move a track, classify every attack as a kick or apply a sidechain.

- For transcription and a listening guide use [rehearsal-pack](../../rehearsal-pack/SKILL.md). For edits to existing Standard MIDI Files use [humanize-midi](../../humanize-midi/SKILL.md) when its tools are available. Confirm that polyphonic lines, drums and slides survived any conversion.
- Other DAWs can use track sheets, timecoded markers, MIDI takes, trigger lists, automation points or common-origin WAVs. Say which artifacts were created and which moves are recommendations. Never imply that writing an edit list changed the session.

## Check a routing change

Print A and the same mix with the new buses at unity. Disable normalization and dither for these diagnostic prints. Preserve the same start, length, sample rate, channel count and bit depth. Run from the repository root with Python and NumPy installed.

```sh
npm run --silent daw -- null Before.wav Routed.wav
```

An installed skill can use `node scripts/lookup.mjs null Before.wav Routed.wav`. The command subtracts corresponding samples from two mono or stereo integer PCM WAVs (16, 24 or 32 bit). It ignores file metadata, leaves both sources untouched and performs no alignment or gain correction. Use Python 3.12 or newer for extensible PCM headers.

Read `identical` in the JSON report. Both matching and different valid files return success. On an exact null, residual levels and the first differing frame are null. Otherwise divide `firstDifferentFrame` by `rateHz` for the first differing time in seconds. A nonzero residual alone cannot identify its cause. Incomplete, silent or incompatible inputs fail the check.

## Compare two renders

Choose the same phrase in two local renders. Use WAV, AIFF, FLAC or MP3 and a fresh output folder. The command needs FFmpeg with the ebur128 filter. For an installed skill replace `npm run --silent daw --` with `node scripts/lookup.mjs` from the skill folder.

```sh
npm run --silent daw -- compare A.wav B.wav --start 48 --end 60 --b-start 50 --out output/chorus
```

Times are seconds. This example compares 48–60 seconds of A with 50–62 seconds of B. Omit `--b-start` for common-origin renders. The command uses the selected starts exactly. Check for drift by ear or with [landmarks](moves.md#clock) before comparing different performances.

- `A-matched.wav` and `B-matched.wav` are 48 kHz stereo 16-bit listening copies. Keep the original renders for mastering and sample comparisons.
- `comparison.json` records the source names, start positions and length in 48 kHz frames, integrated loudness before and after, fixed gain changes in dB and output true peaks in dBTP.
- Both clips are trimmed to the quieter measured level, with additional attenuation for peak headroom when needed. The command measures the copies again and requires agreement within 0.2 LU. It rejects silent or incomplete excerpts. Use at least 0.4 seconds and preferably several bars of music.
- A loudness match does not establish a preference. Listen to the attack, release and space around the focal part. Compare a second section when the change affects the whole track.

## Logic

Use [assist-logic](../../assist-logic/SKILL.md) for access, target checks, previews and verification. Inspect available tools on the connected server. Use a saved path for offline work. Keep edit, remote and file clocks distinct.

| Need | Local route | Limits to report |
| --- | --- | --- |
| Source map and tempo | [Saved project](../../../integrations/logic-mcp/SAVED.md) with `logic_project` or [file inventory](../../../docs/rehearsal-kit.md#optional-logic-checks) | Check supported layout, alternative, time of save, routing, hidden layers and unsaved edits |
| Live layout | `logic_session` on the local Mac or [Remote](../../../integrations/logic-mcp/NETWORK.md) on another Mac | Match unique UUIDs where available. A folded parent can represent a child. A command name does not guarantee a usable target |
| Try a tighter region copy | When available, preview `logic_remote_operation` on Logic 11 with duplicate and quantize steps for verified MIDI targets | This can temporarily convert regions to patterns to check notes. Dense same-pitch events can merge. Use a disposable copy for experiments. Skip on read-only jobs |
| Adjust the mix over the network | On Logic 11 read `logic_remote_state` with `section="mixer"` and use [operations](../../../integrations/logic-mcp/OPERATIONS.md) for absolute volume, pan, mute and solo | Use track UUIDs. Check `mixer_before` and the result. Take back in the same connection. Plug-in parameters require a local route |
| Fader, pan, EQ, compressor | [Mackie](../../../integrations/logic-mcp/MACKIE.md) or [LogicPad](../../../integrations/logic-mcp/INVENTORY.md) with actual feedback | Check the exposed control, units and return value. Verify any sidechain input independently. Never assume a particular third-party plug-in is present |
| Native plug-in curves, mastering and print comparisons | [Logic mastering](../../../integrations/logic-mcp/MASTERING.md) via `logic_alternative`, `logic_track_edit`, `logic_plugin_controls`, `logic_plugin_automation`, `logic_strip_edit`, `logic_bounce` and `logic_import_audio` | Test the mute, anchor the change, then measure the actual matched print. Confirm routing, file length, stereo and latency. Solo only one print. |
| A/B and automation | [Studio](../../../integrations/logic-mcp/STUDIO.md) via `logic_mix_snapshot`, `logic_control_snapshot` or `logic_automation_lane` when appropriate | A mixer snapshot covers limited fields. Check what it excludes. Keep a project copy for routing and plug-in work. A timed ride is different from a written lane |
| Similar instrument | [Sampler and Event List](../../../integrations/logic-mcp/READBACK.md) for `logic_sampler_inventory` and `logic_match_instrument` | Compare 2–32 compatible EXS/GM candidates on up to 24 seconds of matched music. This renderer omits bends, CC and the project insert chain |
| Other synth or recorded patch | [Studio comparisons](../../../integrations/logic-mcp/STUDIO.md) with `logic_rank_sounds` for 2–8 local PCM WAVs, or `logic_choose_sound` on 2–5 existing instrument tracks | Use equivalent performances. The live tool selects tracks and plays a chord. For a moving pad, glide or rhythmic patch compare phrase renders |

## REAPER

Use [build-reaper](../../build-reaper/SKILL.md) for a portable file, supported inventory or a requested render. The file builder runs without opening REAPER and leaves an existing mix unchanged. For a live chorus edit, follow the [optional REAPER MCP guide](../../../integrations/reaper-mcp/README.md). Verify the scope of any snapshot before editing items and check the rendered result after restoration. Confirm access separately for edits to buses, FX, sends or automation. When a live route is unavailable, supply the grouping plan, edits and comparison files the musician can actually use.
