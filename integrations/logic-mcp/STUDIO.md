# Track creation, automation and mix comparisons

These commands extend the [local Logic MCP](README.md). Start with `logic_session`. Use the current `window` string, the track number and the exact name from `logic_tracks`. A `strip` contains those three fields. Stop playback and recording unless a tool explicitly supports playback. Use a copy of the project and disable Write, Touch and Latch.

For writes, preview the exact arguments with `apply=false`. Check the target and side effects, then repeat the authorized request with `apply=true` and its top-level `token`. A token checks the preview against current state. After any error inspect the project before another action. A partial batch may have moved some controls already.

[Verify a region against MIDI](READBACK.md#verify-a-midi-region-against-a-file) after import. A successful drop confirms the region appeared. Compare its notes separately. For offline instrument choices, [rank sampler patches](READBACK.md) against a stem. For an optional mixer display, [connect Mackie Control](MACKIE.md).

## Master a mix

Use the [local mastering workflow](MASTERING.md) for project alternatives, selecting and renaming tracks, plug-in parameters by name, native insert automation, Stereo Out, offline PCM bounces and importing a comparison print.

## Build a part

| Tool | Purpose |
| --- | --- |
| `logic_create_track` | Pass the selected `strip` and `kind` of `instrument` or `audio`. The background path uses Logic's New Track sheet. Keep Details expanded, track count at one, monitoring and recording off. The sheet may be visible inside Logic. `foreground=true` allows a temporary switch for the Track menu. The `duplicate` option copies settings via that menu. |
| `logic_insert_plugin` | For the selected `strip` choose `effect` or `instrument`. With `allow_editor=true` and no `menu`, preview then apply to browse actual menu paths. Filter with `query` and page with `offset`. Preview a new request with one exact `menu` array, including its format. To replace the instrument, supply its exact current label as `replace`. |
| `logic_repeat_region` | Repeat the final selected audio or MIDI region once in the open project. Use `strip`, the one-based `index` and `description` from `logic_regions`, and `allow_editor=true`. Check the adjacent region's start and duration. Logic can extend the arrangement. |
| `logic_create_region` | Build and verify a new type-0 MIDI file under `~/Music/FTMI/Takes` from notes, controller curves or both. Use `logic_audition` for notes or `logic_import_midi` to place a performance on an empty instrument track. |

Plug-in menus and Repeat may briefly bring Logic forward. Only load trusted components. The helper tries to dismiss an identifiable new editor. Check `observed` and `editor` afterwards. Logic can abbreviate plug-in names. An unknown dialog or ambiguous label needs inspection.

### Check a summing stack

Read `logic_inspector` after selecting one child. On English Logic 10.6.2 a typical child exposes `output="Bus 5"`. The receiving aux can expose `input="Bus 5"` and `output="Stereo Output"`. Check both ends. Unrecognized button layouts and custom labels can leave these fields absent. A send is a separate path. Confirm stack membership after saving with `logic_project(view="tracks")`.

The header and mixer strip can have independent names after AAF import. When they differ, get the header from `logic_tracks` and the selected strip from `logic_inspector.inspector_strips[0]`. Preview an effect request like this one, using the actual project and names.

```json
{
  "strip": {"window":"Band - Tracks","number":2,"name":"Kick In"},
  "inspector_name":"Audio 1",
  "kind":"effect",
  "allow_editor":true,
  "query":"Channel EQ"
}
```

Apply with the preview token to read available paths. For insertion, specify the exact menu path with its format, preview again, check both names and apply that preview. The helper checks both identities again before the final menu choice. Omitting `inspector_name` keeps the same-name requirement. Instrument replacement still requires the original identity checks.

Creating and wiring summing stacks still needs a separate local route. For Auto Gain and reverb dry/wet inspect the actual menu or dial rows with `logic_plugin_controls`. See [local mastering](MASTERING.md) for WAV import and verified offline bounce. A project copy preserves the routing and inserts that mixer snapshots omit.

### Import a MIDI performance

**Watch the first rest.** `source.first_note_tick` is measured in the original `source.ppq`. When the file represents a complete arrangement, compare events to project zero. The drop only verifies the region. Logic can round away whole bars of leading silence or keep a pickup before the region boundary. After saving, use `logic_project` with `view="notes"` and the saved lane, following all pages. Compare the multiset of absolute start, length, pitch, velocity and channel with the original MIDI at 960 PPQ. Use the actual project origin when the file is a fragment. A single uniform whole-bar difference with all other fields equal calls for moving the one selected region on the working copy. Verify the meter at both ends first. Check again after saving. Never correct a nonuniform error with a global offset.

Select one empty software instrument track with a patch loaded. Show the Inspector, hide automation, put the playhead on a visible bar line and stop Logic. Preview `logic_import_midi` with your actual strip and absolute file path.

```json
{
  "strip": {"window":"Band - Tracks","number":8,"name":"Classic Electric Piano"},
  "path":"/absolute/path/to/band.mid",
  "track":1,
  "notes_only":true,
  "foreground":true
}
```

Pass the preview token with `apply=true` only after checking the project and source. Leave the mouse and keyboard idle for two seconds before the operation and through the transfer. Logic comes forward for a short file drag. The helper uses a temporary copy, declines the recognized tempo prompt and checks the resulting region name, type, start and displayed tempo. Check `observed` if Logic snaps to another position. Read `logic_regions` before any retry. A successful region check does not compare the notes. Use `logic_verify_region` for an exact comparison with the source file. For a notes-only import, leave `include_controls=false`.

- Use a local type 0 or 1 PPQ file with notes, up to 16 MB and 250,000 selected events. File track numbers start at zero. Logic track numbers start at one.
- Omit `track` to merge the parts into one region. For separate instruments, select each source track and import it into its own empty destination.
- The default preserves channel messages including program changes. The staging copy omits source metadata and SysEx. Check `source_controllers` for CC7 and CC10 before writing volume or pan. Use `notes_only=true` to retain just the notes and their timing. This also removes sustain and pitch bend.
- Logic 10.6.2 crashed during a previous test of File → Import → MIDI File. This tool uses a file drop. Keep an independent project copy and inspect any unfamiliar dialog.

### Write or sample a native track automation lane

Use `logic_automation_lane` on a stopped project copy. Keep the Inspector visible. Set the track to **Read**, select **Track** automation and choose **Main → Volume**. Hide automation before previewing to compare the region inventory on a regular track with up to 100 regions. The helper briefly shows automation when writing and tries to restore the prior view and playhead. If the view is already open, the tool checks the displayed parameter and skips region traversal. Reading expanded automation sublanes caused a crash on Logic 10.6.2.

```json
{
  "strip": {"window":"Band - Tracks","number":8,"name":"Classic Electric Piano"},
  "control":"volume_raw",
  "points":[{"tick":42240,"value":129},{"tick":88320,"value":149},{"tick":134400,"value":125}],
  "foreground":true
}
```

These positions are bars 12, 24 and 36 in 4/4. Use 1–16 strictly increasing positions measured from project start at 960 ticks per quarter note. Volume uses the Logic slider scale 0–233. Pan uses 0–127, centered at 64, and requires a matching Main pan lane. Pan write support is experimental. The tool does not write arbitrary plug-in parameters.

Preview first, then supply `token` and `apply=true`. The helper seeks to each tick and invokes **Mix → Create Track Automation → Create 1 Automation Point for Visible Parameter**. Existing curves may change. Omit `value` on every point to sample the fader without inserting points. Sampling also requires a preview, foreground access and confirmation because it moves the playhead. The position dialog supports whole ticks. Restoring a stopped cursor can lose a fraction of a tick.

Check `points_sent`, `observed`, `verified`, `regions_checked`, `regions_unchanged`, `view_restored` and `playhead_restored`. Verification compares fader values at requested positions. It does not enumerate all points or save the project. During interrupted tests a selected region disappeared. Keep input idle and work on a copy. A focus change, input or timeout can leave a partial edit. Check the region and automation before continuing. There is no automatic rollback.

Logic Pro X 10.6.2 can label an existing volume lane simply `Volume`. The helper accepts that label for a track in Read mode with a mono or stereo strip, empty inserts, no processing chain and no sends. Check `bare_volume_lane` in the reply. A plug-in or send can have its own volume. If the target is ambiguous, select `Main: Volume` explicitly. Pointer motion alone is tolerated during this tool. Key presses, mouse clicks and scrolling can interrupt it.

**Local validation on Logic Pro X 10.6.2.** The Heavy arrangement of Gulyayu supplied the bass part. After a notes-only import, saving and reopening the test copy, all 532 pitches, start ticks and lengths matched the source. The volume lane read −4.4, −2.4 and −4.8 dB at the three positions above. A version containing program and controller changes returned a constant +0.7 dB in that session.

### One bar with an expression swell

Preview `logic_create_region` with

```json
{
  "name": "Swell",
  "ppq": 960,
  "bpm": 80,
  "length": 3840,
  "notes": [{"start": 0, "length": 3600, "pitch": 57, "velocity": 76}],
  "curves": [{
    "controller": 11,
    "step": 60,
    "points": [{"tick": 0, "value": 55}, {"tick": 3360, "value": 105}]
  }]
}
```

MIDI note and controller channels are one-based. All file positions use ticks. A positive `step` interpolates the controller between points. Zero preserves just the supplied points. The built-in audition path can play CC11 and pitch bends with `phrase.expression=true`. Other controllers require a compatible sequencer and mapping.

## Move a control

These live tools schedule steps in seconds relative to the call. They leave the last confirmed setting in place. They do not draw native Logic automation lanes. Use a CC curve in a MIDI file for an editable sequence.

| Tool | Timing and limits |
| --- | --- |
| `logic_fader_ride` | Pass `strip`, `control` of `volume_raw` or `pan_raw` and `points` like `[{"seconds":0,"value":164},{"seconds":0.5,"value":167}]`. Read raw units first. The minimum interval is 50 ms. Some headers advance in individual steps. Allow extra time for larger moves. |
| `logic_parameter_ride` | With transport stopped, use `window` and a fresh LogicPad `handle`. Schedule normalized values from 0 to 1 at least 300 ms apart. Check each feedback display. The proposed `restore` is a separate edit. |
| `logic_macro_ride` | Set up [Scripter or Learn](README.md#mapped-midi), open the MIDI port and select the target strip. Use slot 1–4 and integer values 0–127 at least 20 ms apart. This sends CC80–83 on channel 16. All local listeners may receive them. Verify the destination independently. |

Fader and macro rides accept `during_playback=true` when already playing. No tool starts playback implicitly. UI and CoreMIDI timing can vary under load. Keep the target unchanged throughout a ride.

## Save A and compare B

1. Ask `logic_mix_snapshot` to `save` the current `window`, a `label` and optionally up to 64 visible track `numbers`. Check the scope and keep the returned ID. `list` shows local snapshots under `~/Music/FTMI/Mixes`.
2. After an edit, call `diff` with `snapshot` set to the ID. Preview `restore`. Recall requires a saved project path and matching track identities. It saves an `undo_id` first. Check `remaining` and `verified`. Recall is sequential and can partially succeed.
3. For EQ, FX or instrument settings, use `logic_control_snapshot` on the current LogicPad page. Save `label` and chosen `handles`, then use `diff` or `restore` on the same page with the returned `snapshot` ID. These snapshots expire on surface disconnect.

Local track headers identify a strip by its visible number and name. Each target name must be unique among all visible headers, including tracks outside the scope. With two tracks named Guitar, a snapshot of Kick and Bass still works. Give the doubles distinct names before including them. This check cannot identify a replacement with the same name and number or see a hidden child. Take a new snapshot after structural changes.

The disk snapshot includes exposed volume, pan, mute and solo. Hidden stack children, routing, sends, plug-in internals and automation lanes are outside its scope. A control snapshot covers only the requested exposed parameters. Keep a project backup for full recovery.

## Pick an instrument by sound

`logic_choose_sound` takes a `window`, two to five existing software instrument tracks in `targets` (each with `number` and `name`), a MIDI `chord` and a `goal`. It selects each track, plays the same chord, captures Logic audio and ranks the recordings. Selection may auto-arm an instrument. Check [capture permissions](MIDI.md#record-an-ab), mute other MIDI listeners and close LogicPad first. The default restores the original selection. `keep_winner=true` selects the winner when scores differ by more than 0.001.

`logic_rank_sounds` accepts two to eight existing `clips` with `label` and absolute PCM WAV `path`. Choose `bright`, `warm`, `punchy`, `sustained` or `reference` with a reference WAV. The analysis uses relative frequency-band energy and the amplitude envelope. Use matching notes and register. Effects, background sounds, panning and patch dynamics affect the result. Inspect the recordings and the score margin before choosing a sound.
