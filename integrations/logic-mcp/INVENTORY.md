# Explore a Logic setup with FTMI

Start with the [macOS setup](README.md#set-up). Restart the MCP client connection after upgrading. The server exposes 78 tools. Only an explicit request opens a control surface or starts an HTTP listener.

## Find a sound

> Inventory this Mac and the current Logic project. Find all registered instruments, show me which effects are on my selected track, and tell me what you could not inspect. Leave playback, selection and windows alone.

Start with `logic_session` and `logic_inventory`. If Logic is closed or Accessibility access is unavailable, the installation inventory still works. The macOS Audio Component registry lists AU names, versions, types and manufacturer codes, including system components. A registration does not establish that Logic validated the component. Logic's own effects may only appear on channel strips.

| Question | Tool call |
| --- | --- |
| Which parts of the project have we seen? | `logic_inventory()` |
| Where does a name occur? | `logic_inventory(query="Compressor")` |
| Which EXS and GM choices can I render? | [Offline sampler](READBACK.md) with `logic_sampler_inventory` |
| What does the separate MCU display show? | [Mackie setup](MACKIE.md) and `logic_mackie()` on the owning connection |
| Which effect and instrument controls can I reach on the current strip? | Select the strip and assignment with `logic_mackie_view`, then inspect [parameter pages](MACKIE.md#inspect-and-turn-a-plug-in-control) with `logic_mackie_parameters`. Entering a plug-in can briefly show its window. |
| Which instruments are registered? | `logic_inventory(section="units", query="aumu")` |
| Which strips have been seen? | `logic_inventory(section="tracks", offset=0, limit=40)` |
| What did the control surface reveal? | `logic_inventory(section="routes")` for assignments, `controls` for current feedback and `pages` for observations |
| What is exposed in an existing window? | `logic_inventory(section="editors")` |
| What does a fresh AU declare? | `logic_unit_probe(unit_id=…, name=…)`, then `logic_inventory(section="probes")` |

Available sections support substring search, zero-based offsets and up to 100 results per call. Search matches field names as well as values. Use the actual IDs and names from the registry. A probe requires explicit approval with `apply=true`. The helper loads one trusted unit in a separate process, potentially running vendor code or showing a license window. It reports declared global parameter names, IDs, ranges, defaults, unit codes and flags. These values belong to a fresh instance. A timeout or failed component can leave the probe incomplete. Ordinary inventory never instantiates units.

The installation summary includes `logicctl.on_path`. This is a presence check only. See [working alongside logic-pro-ctl](README.md#working-alongside-logic-pro-ctl) for its separate MCU requirements.

## Build a project map

Keep Logic's Inspector visible. Select one track and refresh to capture its exposed strip. Repeat with other tracks. The map stores observation times and lists additional visible strips such as Stereo Out separately. A saved track count can include hidden children or lag unsaved changes. Collapsed stacks stay closed. A pending row has no observed insert chain yet. An observed row can still have controls that Logic does not expose.

For an automatic pass, preview `logic_inventory_walk(window=…, numbers=[1, 3, 5])`. Read the plan and apply only with permission to change selection. Use up to 32 named, visible tracks at a time. Stop transport and close the pad and floating editors first. A selection change can auto-arm an instrument. The helper checks the previous selection and target, verifies each change and returns to the original track after a successful pass. On uncertainty, inspect `problem` and the current selection before doing anything else. Some layouts require manual selection.

The session map resets when the process, project identity or visible track list changes. Inspector observations can become stale between visits. Parameter pages retain the most recent observations for up to 1,024 page identities. Refresh the target before editing. A new server process starts a new map.

## Open the interactive dashboard

Ask the agent to start `logic_inventory_report(action="live", apply=true)` and open the returned private URL. Enable **Follow selection** to refresh every few seconds. Click a highlighted plug-in on a track to search its observed controls. **Export JSON** saves the current snapshot. The dashboard reads from the same MCP session, including plug-in pages the agent scanned. It accepts no commands to change Logic. Stop it with `logic_inventory_report(action="close", apply=true)` or disconnect the MCP process.

For an offline copy, `logic_inventory_report(action="export", apply=true)` creates a new private folder under `~/Library/Application Support/FTMI/Inventories` with `index.html` and `inventory.json`. These include project and plug-in names. Keep the files and the private dashboard URL local. Control handles and project paths are omitted from the report.

You can also run the dashboard in its own session without an agent. The live command prints a private loopback URL. Press Control-C to stop.

```sh
cd integrations/logic-mcp
./inventory.sh --live
```

Run `./inventory.sh` alone to print the path to a fresh offline copy. A standalone process has its own observation history. Use the MCP dashboard to follow an MCP scan.

## Explore the current plug-in

> Read the selected instrument's first four pages. Show me anything related to filter cutoff and restore the initial page. You may briefly show the editor. Leave every knob alone.

1. With transport stopped, preview `logic_pad(action="open")`. Apply when requested. The virtual FTMI LogicPad uses local Bonjour and loopback UDP. Logic may ask to add the device the first time. Check `logic_pad()` for registration and feedback. Defaults are port 17931 for FTMI and 7000 for Logic. The helper checks socket ownership. It never writes the control surface preferences.
2. Use `logic_pad_navigate(window=…, action="page", page=5)` to preview. Pages 3–5 require the exact selected track number and name from the preview, `allow_editor=true` and `apply=true`. Logic can briefly open a floating editor. The helper refuses pre-existing dialogs and attempts to close a newly opened, recognizable editor on the selected strip. Inspect the returned editor status. Page 4 requires an existing active Channel EQ.
3. On page 3 use `logic_channel` to find the slot, then preview `action="insert"` with `index`. Confirm the track number and exact slot label as `name`. The surface and Inspector can list inserts in different orders. Use the surface slot. Navigation also supports `bank_previous`, `bank_next`, `select`, `previous` and `next`.
4. Preview `logic_parameter_scan(window=…, max_pages=4)`. With approval, apply to read forward from the current page and attempt to restore the initial one. Check `restored` and `problem`. A missing reply can resemble a page boundary. Page counts measure positions. The same parameter can occur more than once.
5. Search `logic_inventory(section="pages", query="cutoff")`. Historical observations have no write handles. Navigate to the desired page and read again before editing. Close the surface with `logic_pad(action="close", apply=true)` when finished.

| Page | Read tool | Reference layout |
| --- | --- | --- |
| 1 | `logic_mixer` | Bank of eight faders, switches, aux and master |
| 2 | `logic_mixer` | Bank pan, three sends per strip, aux and switches |
| 3 | `logic_channel` and `logic_plugin_parameters` | Selected strip, five sends, twelve insert switches, up to 16 FX positions per page |
| 4 | `logic_eq` | Channel EQ bands, output gain and Q-Couple |
| 5 | `logic_instrument_parameters` | Up to 24 instrument positions per page |

The reference layout describes 171 positions, including 116 with separate display addresses. The inventory compares the local assignments to this layout and shows extra routes for discovery. A mapped position may be unavailable on a specific strip. Meter and gain-reduction displays in `logic_meters` can hold old readings. There is no raw OSC sender.

## Preview a move and check the return

Use a current handle from a read tool. Preview a small edit such as the following request to `logic_set_controls`.

```json
{
  "window": "<exact Tracks window>",
  "edits": [{"handle": "<current handle>", "mode": "eq_db", "value": -0.5}],
  "apply": false
}
```

`eq_db` sets absolute Channel EQ gain. `pan` sets an integer from −64 to 63. `normalized` uses 0 to 1, `delta` adds a normalized amount, and `step127` adds integer steps only on a confirmed 127-step plug-in control. Use 0 or 1 for switches. Parameter scaling can be nonlinear. Avoid command-like parameters and confirm the exact insert, page and destination. Use the established mixer or Compressor tool where it gives better validation.

With authorization, apply the same request and compare `actual` and the fresh `display`. Handles expire after five minutes and are checked against the session, binding and current value. Playback and recording must be stopped. Edits can mark a project as modified. Disable write automation and use a test copy. Batches of up to 32 edits are sequential and can partially succeed. A returned `restore` is a proposed edit that requires its own validation. A surface echo only proves the reported surface value. Verify critical changes independently in Logic, especially insert switches. After missing feedback, stop and inspect before reconnecting. Never repeat a transmission blindly.


## Interpret feedback

`logic_set_controls` reports `backend` and `readback_backend`. Inspect each item's `requested`, `observed` and `verified`. A verified batch needs at least one sent change, matching fresh feedback for every sent control and a complete batch. A no-op needs no transmission. An insert switch can return `osc_only` and needs a separate check. An unchanged display may be stale even with a fresh numeric value. Multiple feedback peers on the receiver port block the session. Review Logic's control surface setup before reconnecting.
