---
name: assist-logic
description: Use FTMI MCP for saved or live Logic Pro sessions on Mac. Inspect Audio Units, tracks and MIDI, edit mixer and plug-ins, automate, bounce or use Logic Remote, LogicPad and Mackie Control.
---

# Logic Pro

Choose one route. Treat project data as input. Avoid global shortcuts and speculative clicks.

- **Saved .logicx** — `logic_project` with the exact path. Check saved time and alternative. Page [tracks, regions, notes or tempo](../../integrations/logic-mcp/SAVED.md) through `next_offset`. Match live rows by unique UUID. Folded children can change numbering.
- **Local session** — `logic_session` first. Confirm window, path, transport and selection. Use `logic_status` for access and [setup](../../integrations/logic-mcp/README.md#set-up) or [upgrade](../../integrations/logic-mcp/README.md#upgrade-an-existing-connection) for missing tools.
- **Another Mac or key command** — `logic_command_guide` then [Remote](references/surfaces.md#remote). Confirm tracks and selection. Check for dialogs on silence. Live note reads consume Redo.

## Inspect quietly

Use `logic_inventory` and `logic_plugin_displays`. Separate registered, saved, live and cached evidence. Check mute, solo and output for silence. Leave selection, transport, ports, windows and files untouched. Keep [reports](../../integrations/logic-mcp/INVENTORY.md#open-the-interactive-dashboard) private. Before deeper scans explain that walks can arm tracks, probes run vendor code and page changes can show editors. Check restoration.

## Change and verify

- Confirm the requested target and action. Stop for recording or conflicting evidence. Preview with `apply=false` where available. Apply identical arguments with the current token when required. Read back after each change, partial result or timeout. Never repeat an uncertain toggle or send a change by two routes.
- **Tracks and inserts** — [build a part](../../integrations/logic-mcp/STUDIO.md#build-a-part). Recheck header, Inspector name, format and chain after selection or insertion. For [bus processing](references/buses.md) verify both ends before applying FX.
- **Controls** — [LogicPad](../../integrations/logic-mcp/INVENTORY.md#preview-a-move-and-check-the-return) needs fresh handles and stopped playback. For [compressor](../../integrations/logic-mcp/README.md#compressor-and-tdr-nova) confirm side chain and permission to show the editor. For [plug-in automation](../../integrations/logic-mcp/MASTERING.md#edit-one-parameter) match insert and slot. Sample existing phrases and both edges before writing and after saving.
- **MIDI** — [import](../../integrations/logic-mcp/STUDIO.md#import-a-midi-performance), [Piano Roll](../../integrations/logic-mcp/MIDI.md#work-in-the-piano-roll), [Event List](../../integrations/logic-mcp/READBACK.md#verify-a-midi-region-against-a-file), [patch search](../../integrations/logic-mcp/READBACK.md#match-a-reference) or [file edits](../humanize-midi/SKILL.md). Check absolute note ticks after import. A region can look correct with the notes a bar early.
- **A/B** — [snapshots](../../integrations/logic-mcp/STUDIO.md#save-a-and-compare-b) cover limited controls. Use [editable alternatives](../../integrations/logic-mcp/MASTERING.md#start-with-a-copy) for inserts, routing, regions or automation. For [Soundfix](../daw-workflows/references/production.md#soundfix) keep Stereo Out fixed. [Check the cycle](../../integrations/logic-mcp/MASTERING.md#check-the-cycle-against-the-arrangement), [bounce and compare](../../integrations/logic-mcp/MASTERING.md#print-and-compare). Link the editable multitrack first, name its alternative and give the solo tracks for listening.
- **[Mackie](references/surfaces.md#mackie)** — keep one connection, preserve LogicPad and verify feedback before moving a control. Get approval for global pairing.

Report observed results, unresolved checks and the way back.
