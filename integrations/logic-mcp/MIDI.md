# MIDI takes in FTMI

> Give the guitar a little more movement in bars 37–44. Show me the note changes first. Keep my original, then let me hear both versions through the same patch.

[Build the server](README.md#set-up) and use the [MIDI skill](../../skills/humanize-midi/SKILL.md). File editing works with Logic closed. The Piano Roll, Library and Logic audio capture need an open session. [Render EXS and GM takes offline or match a reference](READBACK.md) with Logic closed. Use the [Event List comparison](READBACK.md#verify-a-midi-region-against-a-file) to check actual note velocities in an open project.

## Try it on Gulyayu

Start with the included [progressive lead](../../examples/gulyayu/midi/progressive/lead.mid). Resolve the absolute path and call `logic_notes(path=…)`. Note the file signature, track list and pulses per quarter note (PPQ). This file has 960 PPQ and the lead is on file track 1. Counting from bar 1 in 4/4 gives a start of 36 × 4 × 960 ticks and an exclusive end of 44 × 4 × 960.

Preview `logic_humanize` with these arguments, replacing the path.

```json
{
  "source": {
    "path": "/absolute/path/to/FTMI/examples/gulyayu/midi/progressive/lead.mid",
    "track": 1,
    "start": 138240,
    "end": 168960
  },
  "feel": "guitar",
  "timing": 16,
  "velocity": 6,
  "length_percent": 5,
  "strum": 0,
  "seed": 42,
  "apply": false
}
```

Read `selected`, `changed`, `trimmed` and the first ten differences in `preview`. To create B, repeat the approved request with the returned `signature` inside `source` and `apply=true` at the top level. If the file changed, inspect it again. A successful export creates `humanize.mid` and `changes.json` in a new `~/Music/FTMI/Takes/Take-…/` folder. Check `verified` and keep both paths. The original file and open Logic region stay untouched. To keep the result in the project, import B on a separate track at the original start.

## Choose a file operation

| Tool | What to supply |
| --- | --- |
| `logic_notes` | Absolute `path` and optional zero-based `track`. Page through notes with `offset` and `limit` up to 100. Read a new take again before editing it. |
| `logic_quantize` | `source`, `division` of 4, 8, 12, 16, 24 or 32, and `strength` in percent. File `swing` delays alternating subdivisions by up to half a step on 8, 16 or 32. |
| `logic_humanize` | `source` and a repeatable `seed`. Choose `straight`, `guitar`, `keys`, `bass` or `drums`. Timing and ascending chord spread (`strum`) use ticks. Velocity uses MIDI steps. |
| `logic_edit_notes` | `source` and `edits` such as `[{"index":3,"velocity":86,"length":240}]`. Optional `pitch` and `start` are absolute. Omit `source.indices` for this operation. |

Use Standard MIDI Files of type 0 or 1 up to 16 MB. Selection is based on note starts in `[start, end)`. `source.indices` can narrow quantization and humanization to specific one-based note indices. Bends, controllers and tempo events keep their original ticks. Listen around expressive slides and phrase boundaries. Check the trim count for repeated notes. File verification rereads the output, checks note events, other event positions and untouched tracks.

## Work in the Piano Roll

1. Call `logic_session`. Stop playback and recording before editing. Check the selected track with `logic_inspector`, the selected MIDI region with `logic_regions` and its already visible editor with `logic_piano_roll`. Read `logic_notes()` without a path. Live indices and file indices are independent. Compare musical positions and pitches before assuming they refer to the same part.
2. Preview `logic_select_notes` with `live` containing the exact `window`, track `number`, track `name`, `region` description and one-based `indices`. This replaces the selection. An empty list clears it. Selection may sound notes. The editor supports regions up to 8,192 notes and selections up to 128.
3. For each authorized operation, copy its returned token into `live.token` and repeat with `apply=true`. Reinspect the selection after each edit. A different selection, value, target or grid needs a new preview.
4. Use `logic_quantize` with the exact selected `live.indices` and one `control` at a time. `Strength` uses `strength` and `Swing` uses `swing`. Both can retime notes immediately. The `quantize` action presses Q on the displayed grid. Choose that grid in Logic first. Compare resulting note positions separately.
5. The live `logic_edit_notes` operation sets the Velocity slider for the selection. On Logic 10.6.2 this display could stay unchanged across selections. That slider alone cannot verify per-note velocity. Compare the Event List with the expected MIDI take. For precise velocity, pitch, timing and length use a matching MIDI export.

## Audition a sound

Call `logic_preset_browser(query="Lead")` to filter entries in the visible Library. A patch can replace the strip, effects and routing. For an explicitly requested change preview the exact `strip`, one-based `column` and `item`. Pass the resulting top-level `token` on apply. Confirm the new strip and inserts before playing. The browser was tested through preview on Logic 10.6.2. Patch replacement depends on the Library layout.

Preview `logic_audition` with an instrument selected, the Inspector visible and transport stopped. Replace the three example strip fields with live values.

```json
{
  "strip": {"window": "<Tracks window>", "number": 1, "name": "<instrument strip>"},
  "phrase": {"chord": [60, 64, 67], "velocity": 72, "hold": 0.6},
  "apply": false
}
```

Only apply when sound is wanted. Other local clients can hear the CoreMIDI source. A sent message confirms delivery to CoreMIDI. Use audio capture to check for sound.

## Record an A/B

`logic_capture_audio` uses the same `strip` and `phrase` fields. Allow Screen Recording for the launching process when macOS asks. The helper registers only an audio output with ScreenCaptureKit and saves 48 kHz stereo WAVs. It records **all sound from Logic**, including other sounding instruments and effects. It captures no microphone or screen frames.

1. Choose one patch and leave its gain and routing unchanged. Replace the chord with `{"path":"/absolute/path/to/lead.mid","track":1,"start":138120,"end":168960}`. The 120-tick lead-in includes slightly early notes. Allow equal release tails. Each phrase supports up to 90 seconds and 1,600 notes. Include a time margin in the client's tool timeout.
2. Preview A, then apply with the returned `signature` inside `phrase`. Repeat with B's path and its own signature. Optional `expression=true` sends CC11 and pitch bends, resetting used controls to 127 and center on completion. Other MIDI controllers and program changes are omitted.
3. Check `same_target`, `verified` and the observed peak, duration, `gaps_in_phrase` and `max_late_ms`. Verification covers non-silent audio, the target and timing. It cannot identify each sounded note. Reject dropouts or a switched strip. Match perceived loudness before judging groove.
4. For current output alone, supply `seconds` instead of `phrase`. Recording in Logic must remain off. Keep the files local unless asked to share them.
