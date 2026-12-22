# FTMI for Logic Pro

Give a music agent a local connection to Logic Pro. Find out which instrument is playing, inspect its controls, try a MIDI variation and record the result. The bridge exposes **67 MCP tools** over stdio on macOS.

[Set up](#set-up) · [Upgrade](#upgrade-an-existing-connection) · [Pair Mackie Control](MACKIE.md) · [Connect over the network](NETWORK.md) · [See what was tested](#checks-and-limitations)

With Logic closed, you can inspect a saved project, edit MIDI files and render sampler takes. For live work, start with a stopped project and a visible Tracks window. Add a control surface only when your workflow needs one.

| Workflow | How it works |
| --- | --- |
| [Inventory](INVENTORY.md) | Compare registered Audio Units, saved metadata and observed Inspector strips. Export a private map or follow the selected track. |
| [Mix and sound design](INVENTORY.md#explore-the-current-plug-in) | Browse LogicPad mixer, Channel EQ, effect and instrument pages. Preview a move and check the returned value. |
| [MIDI editing](MIDI.md) | Read the visible Piano Roll, adjust quantization or write a separate, verified MIDI take. |
| [Offline sampler](READBACK.md) | Search installed EXS and GM patches, render a part and rank sounds against a reference stem. |
| [Check a MIDI import](READBACK.md#verify-a-midi-region-against-a-file) | Read the Event List and compare notes, CC and program changes with the source file. |
| [Connect Mackie Control](MACKIE.md) | Pair the virtual surface, move faders and pan, then browse and turn effect and instrument controls. |
| [Instrument A/B](MIDI.md#record-an-ab) | Browse the Library, audition a chord or phrase and capture Logic output to WAV. |
| [Logic on the network](NETWORK.md) | Connect to Logic 10.6.2 or 11 on this or another Mac as a Logic Remote. Send any key command, read regions and edit patterns. |
| [Inside Logic 10.6.2](BRIDGE.md) | Optional. Send key commands without taking the focus and see what they changed. |

The [FTMI plugin](../../plugin.json) packages [assist-logic](../../skills/assist-logic/SKILL.md) and [humanize-midi](../../skills/humanize-midi/SKILL.md) alongside the two rehearsal skills. The player runs independently.

[Studio tools](STUDIO.md) cover track creation, MIDI import, native track automation, plug-in insertion, timed control changes, mix snapshots and ranking recorded sounds. Allow at least 150 seconds for longer audio workflows in the client.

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

Update the copy your client launches. From that repository's root, run `integrations/logic-mcp/check.sh` to rebuild the native helpers and test the server. If the Python environment is missing or the lockfile changed, run `integrations/logic-mcp/setup.sh` first. Reconnect the client and check `tools/list`. An older session can keep its cached list until you start a new one.

The update from 60 to 67 tools adds the [network route](NETWORK.md): `logic_remote`, `logic_remote_state`, `logic_remote_command`, `logic_remote_undo`, `logic_remote_pattern`, `logic_command_inventory` and `logic_command_guide`. Five more tools appear with the optional [bridge](BRIDGE.md) for Logic 10.6.2.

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
| `logic_project` | Saved package metadata, alternative and optional asset names from a local .logicx package |
| `logic_tracks` | Accessible track headers in pages of up to 100. Offset starts at zero. |
| `logic_regions` | Region names and musical ranges for one track number |
| `logic_inspector` | Exposed channel strips, output, inserts and peak displays |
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
- Logic Compressor supports auto release and PEAK or RMS detection.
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
