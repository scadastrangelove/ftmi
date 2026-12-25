# From a listening note to a Logic master

These local MCP tools use the visible Inspector and English Logic menus on macOS. They work with the standard server. The first live checks used Logic Pro 10.6.2. Other layouts, versions and languages can have different labels and controls. For another Mac, see [network mixing](MIXING.md).

## Start with a copy

1. Read `logic_session`, `logic_inventory`, `logic_tracks` and `logic_inspector`. Confirm the project path, alternative, stopped transport, cycle, selection and audio routing. Use a saved working copy for edits. Each tool takes the exact current window. New alternatives change the window title and can change the track numbers.
2. Preview the same arguments with `apply=false`. Check the target. For the seven tools here, include `foreground=true` and send `apply=true` with that preview's `token` to execute. The insert browser uses `allow_editor=true`. These operations can bring Logic forward. Allow time for plug-in editors, automation, file panels and bounces. Leave the keyboard and mouse buttons idle.
3. For an editable comparison use `logic_alternative` with `operation="new"`, `name` and `save_current=true`. This **saves the current alternative** before creating another one. Use `operation="rename"` with an unused name to rename the active alternative. Use the same arguments with `operation="switch"` for an existing name in `logic_session.saved.alternatives`. Use `operation="save"` to save alone. Check the observed window and saved metadata. A [mixer snapshot](STUDIO.md#save-a-and-compare-b) covers a smaller set of changes.
4. A `strip` is the current `window`, exact track `name` and one-based `number`. With `logic_track_edit` choose `select`, `rename` with `new_name`, `show_automation` or `hide_automation`. Read the Inspector again. A header can differ from its channel strip. Keep the header in `strip.name` and supply the actual strip as `inspector_name`. A project can contain two tracks with identical names.

## Check the source

Use the project tempo map and the real region offset. A stem timestamp can point to silence or another take in the arrangement. Compare a short section of the mix with each plausible contributor muted in turn. Use `logic_track_switch` with an observed starting state. Restore each mute before moving on. Check sends, returns and solo states. A large drop can establish where a note comes from. It cannot establish how the note was made or whether it belongs there.

## Check the cycle against the arrangement

1. Read the actual saved tempo map and the last intended region. On a stopped copy with cycle enabled, preview and apply `logic_alternative` with `operation="left_locator"` and then `"right_locator"`. Record each `observed_tick`. These commands **move the playhead** and leave the cycle bounds in place. Save the original cursor position for restoration.
2. To audition a longer ending, select the target strip and call `logic_track_edit` with `operation="seek"` and the desired integer `tick` (zero-based at 960 PPQ). Check `observed_tick`. On a paired local session check that the Remote peer, track selection, stopped state and playhead agree with the local session. Preview `logic_remote_command` by the exact name `Set Right Locator by Playhead`. Apply its current token on the same peer. This command can bring Logic forward.
3. Check by moving to the opposite locator and back. Require the exact intended right tick and unchanged left tick before bouncing. A Remote send alone cannot verify the boundary. Return to the start, check the cycle and inspect the actual WAV frame count, last audible region and decay. Repeat this check in the listening alternative because it can have its own shorter cycle. Restore the original boundary by the same method when the stop was intentional.

This sequence was checked on Logic Pro X 10.6.2 in 4/4. The local menu labels and Remote command availability depend on the installation. Keep a fixed range for matched listening. Audition any extra decay separately.

## Edit one parameter

In `logic_inspector`, look up `processing_order` in the relevant `inspector_strips` row. It lists visible inserts from top to bottom by screen position. The older `inserts` array retains its accessibility order and bypass flags. On some versions these run in opposite directions.

Read `logic_plugin_controls` with the exact `plugin` label and no settings. Applying this read temporarily opens Controls and closes the editor. If a name occurs twice, supply the one-based `insert_index` from the processing order. Send a new preview with a small `settings` object. Use exact keys, numeric values in displayed units, booleans for switches and strings for menu entries. For example, `{"Peak 3 Frequency":700,"Peak 3 Q-Factor":2.8}`. Read the resulting `display`, `step` and switches. Repeated row names, unsupported layouts, bypassed inserts and values between available steps can fail. A failed batch may have already changed earlier rows. Read it again before deciding how to continue.

For a **saved curve** use Track automation, mode Read, with a matching numeric parameter in the automation menu. The following preview illustrates a second Channel EQ in slot three. Replace all example identifiers and ticks with values from the actual project.

```json
{
  "strip": {"window":"Demo - B - Tracks","number":13,"name":"Keys"},
  "plugin":"Channel EQ",
  "slot":3,
  "insert_index":3,
  "parameter":"Peak 3 Gain",
  "foreground":true,
  "points":[
    {"tick":9600,"value":0},
    {"tick":9840,"value":-2},
    {"tick":11280,"value":-2},
    {"tick":11520,"value":0}
  ]
}
```

- Call `logic_plugin_automation` with ticks only first to sample the existing values. Plan anchors on both sides. Use 1–12 strictly increasing project ticks, 960 PPQ, beginning at tick zero. The menu slot is one-based. For duplicate names its number must agree with the Inspector index. Use a track where the slot and control labels match both views.
- For a write supply every value. Logic inserts one point for the visible parameter, then the tool revisits the positions and compares lane steps with the dial. Check `sent_ticks`, `observed`, `verified` and `restored`. The chosen lane can remain displayed. Sampling reads values at positions. It does not enumerate nodes or certify the curve between them. Check the transitions by ear.
- An interruption can leave changes, a moved playhead or a visible lane. Read the actual state before any more work. Hide automation before inspecting regions on legacy Logic. Keep existing automation and use [volume and pan automation](STUDIO.md) for faders. Plug-in curves here operate on the selected track. Output controls below are static.

## Print and compare

1. To edit the master, select a track routed directly to the desired output. Confirm the second Inspector strip is **Stereo Out**. Keep the selected track in `strip`. Pass `target="output"` and `inspector_name="Stereo Out"` to `logic_insert_plugin`, `logic_plugin_controls` or `logic_strip_edit`. The latter accepts `volume_raw`, `bypass` with `plugin` and `bypassed`, or `remove` with one unique insert name. Raw fader positions are device steps. Read the dB display afterwards. Removing a processor discards its settings. Check the chain and bypass after saving and switching. Verify that a final limiter really follows the other inserts.
2. Use `logic_bounce` on a stopped project with the desired cycle active. Supply a **new absolute WAV path**, expected stereo sample `frames` per channel, `rate` and `depth`. A previous known-good render of the same range is a useful length reference. Use PCM alone, interleaved Wave, Offline, no dithering, normalization off, no tail, no library or project additions. The tool checks existing settings and reports the range shown. It uses a unique temporary name in the current Bounce folder and moves the file without replacing a destination. Inspect the returned range and actual audio header. File verification covers rate, depth, channels and exact frame count. Check loudness, true peak, timing and sound separately.
3. After bouncing, Logic can place the playhead before the first tick. Use `logic_alternative` with `operation="left_locator"` and check `observed_tick`. For matching, preserve the full-level render. Apply a constant loudness correction to a separate listening copy. Check lag across several sections and document any alignment. Compare the same musical passage and its release.
4. For in-project A/B, use an alternative with a clean output and no active source tracks. Make one empty unarmed audio track per print with monitoring off. Use `logic_import_audio` at the expected current `tick`, with automation hidden, and the absolute path of an existing integer PCM WAV. Use List view in the Open panel. Check the new region, stereo format, source file, tempo map, origin and end. Save. Solo exactly one print. A separate bounce of that solo through a unity path should match the imported PCM.
5. Both file tools can need `panel_directory`, the absolute folder already shown by the corresponding macOS panel. This can differ between Open and Bounce. For a different source folder, import temporarily creates a uniquely named folder link in that directory and removes it. Confirm the exact location, particularly with repeated folder names. Unexpected dialogs, changed panels and permissions require checking the current state. Never approve a replacement prompt or repeat a timed-out bounce blindly.

### Recover a comparison import

On Logic Pro X 10.6.2 another soloed track can add `, muted` to an audio region's accessible description. An applied import can return `region_marked_muted` with `verified=false`. Keep playback stopped, record the current solos and check `logic_regions` on the same track. If the solo belongs to the comparison, clear it temporarily and read the region again. Check both kinds of mute, the start, source, channel format and audio length. Restore a single solo before playback. Do not retry an import into an occupied lane.

If macOS locks during a file panel, resume with `logic_session`, `logic_tracks` and `logic_regions` once the session is available. A WAV in the media folder can confirm a copy without proving placement. Inspect the live lane and then the saved alternative. Logic can change the WAV container when importing. Compare decoded PCM rather than a checksum of the entire file.

## What was checked

On a local 48 kHz session with 19 tempo events, the standard stdio server read back 20 existing points, targeted the second of two Channel EQ instances and wrote four points. A mute render located a sustained tone. A 5 dB reduction on the dial yielded about 1.4 dB less energy in the narrow band in a loudness-matched print. The new Stereo Out chain, cycle bounce, imported comparison print and solo re-bounce were checked. The comparison print and solo bounce matched sample for sample. Other plug-ins, menu labels, channel layouts and versions need their own readback.
