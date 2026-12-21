# Logic MCP

A local stdio bridge for Logic Pro on macOS. It combines saved project metadata, a Swift Accessibility helper and an optional CoreMIDI source. The FTMI player works independently.

## Set up

This preview targets macOS 13 or later. Use an English Logic UI, Xcode Command Line Tools with Swift and Clang, Python 3.12 and Node.js. The first setup installs pinned dependencies into a local virtual environment.

```sh
cd integrations/logic-mcp
./setup.sh
./check.sh
```

Add the following entry to a trusted MCP client's stdio configuration. Replace the path with the absolute path to this copy. If another Logic server is already registered, choose which one to run.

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

## Checks and limitations

`./check.sh` runs offline fixtures, a private CoreMIDI loopback and Scripter tests. `./check.sh --live` adds a stdio session check with an already open project, readable track headers and transport controls. It previews changes without committing them. Its console output can include project names.

Read-only integration and previews were exercised with Logic Pro X 10.6.2 on Apple Silicon and macOS 13.6.5. Other UI versions, layouts and plug-ins can expose different controls. The live test does not write plug-in parameters or change a user's project.
