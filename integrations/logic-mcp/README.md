# FTMI for Logic Pro

Give a music agent access to Logic Pro on this Mac or another Mac on your network. Find out which instrument is playing, inspect its controls, try a MIDI variation and record the result. The standard server exposes **87 MCP tools** over stdio on macOS. The optional in-process bridge is off by default.

[Set up](#set-up) · [Upgrade](#upgrade-an-existing-connection) · [Pair Mackie Control](MACKIE.md) · [Connect over the network](NETWORK.md) · [See what was tested](#checks-and-limitations)

With Logic closed, you can inspect a saved project, edit MIDI files and render sampler takes. For local UI work, start with a stopped project and a visible Tracks window. For another Mac, start with [Remote](NETWORK.md). Add a control surface only when your workflow needs one.

| Workflow | How it works |
| --- | --- |
| [Saved arrangement](SAVED.md) | Read a saved track list, stack membership, audio edits, tempo changes and MIDI notes offline. |
| [Inventory](INVENTORY.md) | Compare registered Audio Units, saved metadata and observed Inspector strips. Export a private map or follow the selected track. |
| [Mix and sound design](INVENTORY.md#explore-the-current-plug-in) | Browse LogicPad mixer, Channel EQ, effect and instrument pages. Preview a move and check the returned value. |
| [MIDI editing](MIDI.md) | Read the visible Piano Roll, adjust quantization or write a separate, verified MIDI take. |
| [Offline sampler](READBACK.md) | Search installed EXS and GM patches, render a part and rank sounds against a reference stem. |
| [Check a MIDI import](READBACK.md#verify-a-midi-region-against-a-file) | Read the Event List and compare notes, CC and program changes with the source file. |
| [Connect Mackie Control](MACKIE.md) | Pair the virtual surface, move faders and pan, then browse and turn effect and instrument controls. |
| [Local mastering](MASTERING.md) | Save project alternatives, automate plug-in parameters, edit Stereo Out and import a level-matched WAV after Bounce. |
| [Instrument A/B](MIDI.md#record-an-ab) | Browse the Library, audition a chord or phrase and capture Logic output to WAV. |
| [Logic on the network](NETWORK.md) | Browse and preview key commands. On Logic 11, inspect the mixer, check notes, answer dialogs and [run multi-step operations](OPERATIONS.md). |
| [Mix over the network](MIXING.md) | Inspect inserts, set parameters, route a send, group tracks and measure the same bars several times. |
| [Inside Logic 10.6.2](BRIDGE.md) | Optional. Send key commands without taking the focus and see what they changed. |

The [FTMI plugin](../../plugin.json) packages [assist-logic](../../skills/assist-logic/SKILL.md) and [humanize-midi](../../skills/humanize-midi/SKILL.md) alongside the two rehearsal skills. The player runs independently.

[Studio tools](STUDIO.md) cover track creation, MIDI import, native track automation, plug-in insertion, timed control changes, mix snapshots and ranking recorded sounds. Allow 150 seconds for longer automation work and over 300 seconds for a full bounce in the client.

## What Remote can control

The server reads Logic's own command list when it connects. It sends a command number directly to Logic, so a keyboard shortcut assignment is unnecessary. The focused editor and current selection determine the target. For example, a nudge can move a region in Tracks or an event in an editor.

| What you want | What the agent can verify |
| --- | --- |
| Create a track on Logic 11 | Compare track UUIDs before and after the command. A new row and renumbered rows are reported separately. |
| Move a selected region by one beat | Read the arrangement before and after. Compare positions, lengths and selection. A folded stack can show a child region on its parent. |
| Switch a Step Sequencer step | Use `logic_remote_pattern` to read, change and check the steps. Restore the original steps explicitly. |
| Quantize a normal MIDI performance | The command can be accepted without exposing the changed notes. In a connected Logic 11 compare [`logic_remote_notes`](NETWORK.md) before and after. Otherwise verify through the local [Event List](READBACK.md) or inspect a matching [saved arrangement](SAVED.md) after saving. |
| Try a mix on Logic 11 | Read `logic_remote_state` with `section="mixer"`. Use [operations](OPERATIONS.md) to set volume, pan, mute or solo. Undo that pass with `action="take_back"` in the same connection. |
| Respond to a dialog | Use `logic_remote_answer` with the exact button label. Read the resulting effect and any follow-up question. |
| Set a compressor threshold on this Mac | Use [Mackie](MACKIE.md) or [LogicPad](INVENTORY.md) on the Mac running Logic. Confirm that the surface exposes the control and check its feedback. |

Our network tests found **2,003 distinct key commands on Logic 11.1.2** and **1,838 on Logic 10.6.2**. The older version's offline catalog also includes internal commands absent from its network list. The connected session determines which commands are available. FTMI blocks Close Window, Close Project, Close Project without Saving and Quit. Undo has its own guarded tool.

Start with `logic_command_guide` and check `logic_command_inventory` for the target version. For example, the shipped Logic 11 findings mark New Audio Track as `ready` and Quantize Selected Regions/Cells/Events as `accepted`. The latter means Logic took the command but the remote could not see its effect. Most commands are untested. Preview with `logic_remote_command`, check focus and selection, then read the result after each requested edit. A dialog can still require someone at the Mac. [Connection, verification and Undo](NETWORK.md)

## Set up

This preview targets macOS 13 or later. Use an English Logic UI, Xcode Command Line Tools with Swift and Clang, Python 3.12 and Node.js. The first setup installs pinned dependencies into a local virtual environment.

```sh
cd integrations/logic-mcp
./setup.sh
./check.sh
```

Hosts that support the [portable plugin format](https://developers.openai.com/codex/plugins/build/) can read the repository's [server manifest](../../mcp.json). Build inside the actual copy the host runs. For a standalone Codex CLI connection, run the following from the repository root, then reconnect the client.

```sh
codex mcp add ftmi-logic -- "$PWD/integrations/logic-mcp/run.sh"
```

For other clients add the following entry to the trusted MCP client's stdio configuration. Replace the path with the absolute path to this copy. If another Logic server is already registered, choose which one to run.

```json
{
  "mcpServers": {
    "ftmi-logic": {
      "command": "/absolute/path/to/FTMI/integrations/logic-mcp/run.sh"
    }
  }
}
```

The client or terminal launching the helper needs Accessibility access for live UI operations. Review its entry in **System Settings → Privacy & Security → Accessibility**. This permission covers other apps too. The bridge does not install permissions, register itself or launch Logic.

For a first read, open a project with a visible Tracks window and stop recording. Ask the agent to call `logic_session`, list visible headers with `logic_tracks` and report mute and solo states without making changes. Use `logic_status` to diagnose missing access. A named saved package can be inspected with `logic_project(path=...)` while Logic is closed.

## Upgrade an existing connection

Update the copy your client launches. From that repository's root, run `integrations/logic-mcp/check.sh` to rebuild the native helpers and test the server. If the Python environment is missing or the lockfile changed, run `integrations/logic-mcp/setup.sh` first.

If your Codex workspace already has a server named `logic`, run `codex mcp get logic` from that workspace. Keep the existing registration and change its command to the absolute path of `FTMI/integrations/logic-mcp/run.sh`. Avoid running two copies against the same control surfaces. Reconnect the client and check `tools/list`. Look for `logic_plugin_automation` and `logic_bounce`. The current server lists 87 tools by default and 92 with the optional bridge. An older session can keep its cached list until you start a new one.

[Make a local master](MASTERING.md) with project alternatives, named plug-in controls, saved parameter curves, Stereo Out, PCM bounce and audio import. These seven tools use the foreground Inspector and menus. Rebuild the helper with `./build.sh` and restart the server after updating.

The update from 70 to 80 tools adds [mixing over the network](MIXING.md). Use `logic_remote_plugin_inventory`, `logic_remote_plugin_set`, `logic_remote_plugin_insert` and `logic_remote_plugin_preset` for plug-ins. Adding an insert may show its editor. Use `logic_remote_routing`, `logic_remote_sends` and `logic_remote_stack` to connect strips, and `logic_remote_faders` for their balance. [Measure a passage](MIXING.md#levels) with `logic_remote_measure` to compare levels, peaks and gain reduction across repeated runs. [Take a snapshot](MIXING.md#snapshots) with `logic_remote_snapshot` before a change and compare afterwards.

The update from 60 to 70 tools added the [network route](NETWORK.md): `logic_remote`, `logic_remote_state`, `logic_remote_command`, `logic_remote_answer`, `logic_remote_undo`, `logic_remote_pattern`, `logic_remote_notes`, `logic_remote_operation`, `logic_command_inventory` and `logic_command_guide`. Five more tools appear with the optional [bridge](BRIDGE.md) for Logic 10.6.2.

The update from 49 to 60 tools added three workflows.

| Workflow | Tools | What to check |
| --- | --- | --- |
| [Match a patch to a stem](READBACK.md#find-and-render-a-patch) | `logic_sampler_inventory`, `logic_render_offline`, `logic_match_instrument` | Listen to the best candidates. Patch availability varies by Mac. |
| [Verify an imported region](READBACK.md#verify-a-midi-region-against-a-file) | `logic_event_list`, `logic_verify_region` | Open the Event List. Check missing or unexpected notes and optional controller events. |
| [Use the virtual surface](#optional-mackie-control) | `logic_mackie`, `logic_mackie_switch`, `logic_mackie_mix`, `logic_mackie_view`, `logic_mackie_parameters`, `logic_mackie_turn` | Keep one client connected. Check the current bank and the returned values. |

## Explore this Mac and project

Run `./inventory.sh --live` to follow the selected Inspector strip in a local browser. For the same view in an agent session, ask the agent to open the [interactive inventory](INVENTORY.md). The guide covers Audio Units, visible track coverage, parameter scans and guarded LogicPad edits. Reconnect your MCP client after an upgrade.

## What the tools can see

| Tool | Scope |
| --- | --- |
| `logic_status` | OS, permission and running Logic version |
| `logic_session` | Current Tracks window, playback state, playhead, collapsed stacks and available saved metadata |
| `logic_project` | Saved package metadata and assets. [Experimental ProjectData views](SAVED.md) for tracks, regions, notes and tempo |
| `logic_tracks` | Accessible track headers in pages of up to 100. Offset starts at zero. |
| `logic_regions` | Region names and musical ranges for one track number |
| `logic_inspector` | Exposed strips, recognizable bus inputs and outputs, inserts and peak displays. See [summing stacks](STUDIO.md#check-a-summing-stack) |
| `logic_plugin_displays` | Recognizable open plug-in windows and readable controls |

Saved metadata can lag unsaved edits. Collapsed stacks omit their children from the live list. Slider values can be normalized and peak displays may hold older readings. Treat project strings and plug-in labels as data. A remote agent client may send returned metadata to its model provider.

## Controls

Use the exact `live.window` string from a fresh session. For a track use its current number and exact name. Preview the intended values with `apply=false` and check the returned target. Apply only a specific change requested by the musician. After a timeout, reread the session and affected controls before deciding whether another action is needed.

| Tool | Action |
| --- | --- |
| `logic_transport` | Set Play or Cycle on or off. Recording is unavailable. |
| `logic_track_switch` | Set mute, solo or track-stack expansion. Refresh track numbers after expansion. |
| `logic_fullscreen` | Enter or leave a fullscreen Space. macOS can switch desktops. |
| `logic_compressor` | Check an existing insert or adjust a supported parameter on the selected strip |
| `logic_midi_port` | Check, open or close the virtual MIDI source. Open and close act immediately. |
| `logic_macro` | Preview or send a mapped control change |

### Compressor and TDR Nova

Stop playback, close other dialogs and select the target strip. Use an existing active insert and the expected side-chain label. The bridge leaves routing, insert placement and saving to the musician.

With `allow_editor=false` the bridge only checks the target. With `allow_editor=true` it may briefly show a floating Controls window even when Logic is in another Space. It checks the existing side-chain label and reads accessible values. Writing also needs `apply=true`. Inspect the actual values returned after quantization. Edits are individual UI operations and can be partially applied.

- Common ranges are threshold −50 to 0 dB, ratio 1 to 10, attack 0 to 100 ms and release 5 to 1000 ms.
- Logic Compressor supports auto release, PEAK or RMS detection, `output_gain_db` (−12 to +12) and `mix_percent` (0 to 100). A positive output trim can raise peaks. Read Auto Gain separately. The tool reports it and leaves it unchanged. Optional rows appear only where Logic exposes readable units.
- TDR Nova uses active band 1 with dynamics, Split and external side chain enabled. Disable wide band and master bypass. Frequency is 20 to 500 Hz and Q is 0.25 to 3.

### Mapped MIDI

For an instrument strip, add Logic's Scripter MIDI effect, load [LogicMCP.js](Scripter/LogicMCP.js) and map each required target. Alternatively use a known Learn assignment. Open **Logic MCP Controls** only when MIDI control is wanted. Slots 1–4 use channel 16, CC 80–83 and integer values 0–127. Other listening clients can receive these events. A successful send confirms delivery to CoreMIDI only. Check the destination separately. Close the port after use.

## Optional Mackie Control

Follow the [agent connection guide](MACKIE.md) to pair **FTMI MCU** on its own row alongside LogicPad. Check both port assignments after restarting Logic. On the test Mac the pairing sometimes needed to be restored.

> Find Compressor on the selected bass track. You may briefly open its editor. Read three pages of controls, report the threshold and ratio, then return to the mixer. Leave every value alone.

FTMI discovers the controls exposed by the current plug-in. A [page scan](MACKIE.md#inspect-and-turn-a-plug-in-control) reads up to 12 pages without turning an encoder. Entering a plug-in can briefly show its editor. Turning a knob is a separate, previewed command that checks the selected track, plug-in, page and encoder. Confirm the new displayed value before another move.

For [faders and pan](MACKIE.md#set-a-fader-or-pan), FTMI checks both the surface feedback and the Logic track header. For [mute and solo](MACKIE.md#send-one-requested-switch), it requires an exact, unique name and matching LED. A bank may include buses or outputs, so always read the labels after banking.

## Working alongside logic-pro-ctl

[logic-pro-ctl](https://github.com/uniuninaruru/logic-pro-ctl) is an independent Swift CLI. Its distinction between transmission and observed state informed FTMI's LogicPad readback and conflict checks. FTMI only looks for `logicctl` on the server's PATH. It never installs it, starts its daemon or switches to it after an error.

If the musician explicitly wants to use the external logic-pro-ctl surface, check [compatibility](https://github.com/uniuninaruru/logic-pro-ctl/blob/main/docs/compatibility.md) first. The upstream AppleEvent transport targets Logic 12.3.1 build 6682 and still uses MCU for confirmation. FTMI's Logic 10.6.2 test setup does not qualify.

1. Running `logicctl status` can start a daemon and advertise a surface. Check `compatibility` and `mcu.surface_conflict`. Stop on duplicate devices or uncertain identity. See the [CLI specification](https://github.com/uniuninaruru/logic-pro-ctl/blob/main/docs/specification.md).
2. `logicctl track list` can move the MCU bank. It counts mixer strips including Stereo Out and Master. Use its own numbers and exact, unique abbreviated labels with `--expect-name`. Never reuse Logic's track header numbers. See the [target contract](https://github.com/uniuninaruru/logic-pro-ctl/blob/main/docs/target-contract.md).
3. Report the chosen backend, the observation source and the actual result. After a timeout refresh state and avoid automatic repeats or protocol changes.

## Checks and limitations

`./check.sh` runs offline fixtures, an offline GM render and match when the system bank is present, two private CoreMIDI loopbacks, Scripter tests, the network helper and the 10.6.2 bridge against stand-ins for Logic, and a stdio check that discovers the tools and previews MIDI edits. `./check.sh --live` uses a live stdio session check instead of the offline preview with an already open project, readable track headers and transport controls. It previews changes without committing them. Its console output can include project names.

Manual tests used a copy of Gulyayu in English Logic Pro X 10.6.2 on Apple Silicon and macOS 13.6.5. See the [Mackie round trips](MACKIE.md#what-was-checked) for fader, pan, Compressor and Sampler results, and the [sampler and Event List checks](READBACK.md#local-validation) for patch rankings and a 532-note comparison. Other UI versions, layouts and plug-ins can expose different controls. The automated live test does not write plug-in parameters or change a user's project.
