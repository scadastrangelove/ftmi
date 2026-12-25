# Control surfaces

## Remote

1. Read `logic_command_guide` and [connect](../../../integrations/logic-mcp/NETWORK.md#connect) to the requested Mac with `logic_remote`. Match the track list and selection. Check `logic_remote_state` for `dialog` on silence, even if cached tracks are available.
2. On Logic 11 prefer [operations](../../../integrations/logic-mcp/OPERATIONS.md#steps) for sequences and [mixer recipes](../../../integrations/logic-mcp/MIXING.md#recipes-for-the-agent) for control changes. Use fresh UUIDs. Check `mixer_before` and absolute dB, preview and apply on the same connection. Read `verified`, `stopped`, `restored` and warnings. For a requested reversal use `take_back` there.
3. [Live note reads](../../../integrations/logic-mcp/OPERATIONS.md#how-notes-are-read) temporarily convert MIDI to patterns, change selection and consume Redo. Check `complete` and `restored`. Dense hits can merge. Use saved notes for read-only inspection. Restore pattern edits explicitly.
4. For one command use `logic_command_inventory` and `logic_remote_command`. Inspect [taken and effect](../../../integrations/logic-mcp/NETWORK.md#read-the-result). A null change is inconclusive. Preview each `logic_remote_answer` with the exact button label. Ask only for an unresolved choice. Check `next_question` and `effect`. After `logic_remote_undo` inspect `restore_checks`.
5. Use the [10.6.2 bridge](../../../integrations/logic-mcp/BRIDGE.md) only if already active. Never relaunch to obtain it. Use [logicctl](../../../integrations/logic-mcp/README.md#working-alongside-logic-pro-ctl) only on request.

## Mackie

- Keep [one connection](../../../integrations/logic-mcp/MACKIE.md#start-the-right-mcp) with exclusive ownership and preserve LogicPad. Global [pairing](../../../integrations/logic-mcp/MACKIE.md#pair-the-ports-in-logic) requires approval. Reuse an existing FTMI assignment. Never scan or reset devices. [Verify feedback](../../../integrations/logic-mcp/MACKIE.md#verify-the-link) against live headers. Bank slots differ from track numbers.
- [Mute or solo](../../../integrations/logic-mcp/MACKIE.md#send-one-requested-switch) needs a stopped project, unique name, matching LED and header. Stop on stale, abbreviated or conflicting evidence. Never retry a toggle through another route.
- [Fader or pan](../../../integrations/logic-mcp/MACKIE.md#set-a-fader-or-pan) needs stopped playback, Flip off and no automation writing. Save the original raw step. Verify bank and header after selection, which can auto-arm a track.
- [Plug-ins](../../../integrations/logic-mcp/MACKIE.md#inspect-and-turn-a-plug-in-control) can open editors. Skip those actions for a quiet desktop. Match the full caption, current page signature and encoder slot. A display change verifies only a relative move.
- After timeouts or lost feedback refresh state before continuing. Restore the original bank or page when verified and close only ports you opened.
