# Connect Mackie Control to FTMI

Use this runbook when a musician requests Mackie Control feedback, fader moves or plug-in editing. LogicPad, the FTMI MCU pair and the Scripter source are separate devices. Opening the normal FTMI server leaves all three closed. Mackie is optional for MIDI, sampler and Event List tools.

## A first request for the agent

> Check the current Logic session. Open the FTMI MCU pair and look for feedback. Reuse an existing assignment and keep LogicPad intact. If a new device is needed, show me the proposed input and output ports before changing Logic settings. Report the visible bank, any uncertain labels and the switches you can verify. Leave the mix and playback alone.

## Start the right MCP

1. Build the [local server](README.md#set-up) in the directory that the client actually launches. Keep the existing stdio command pointed at that copy's `run.sh`. After an [upgrade](README.md#upgrade-an-existing-connection), reconnect the MCP client and check `tools/list` for all six Mackie tools. A client with only `logic_mackie` and `logic_mackie_switch` still has the earlier tool set.
2. Keep **one stdio connection** throughout setup. The process owns the ports and their feedback. An isolated command that exits after opening them removes them again. Avoid running two MCP servers, another virtual MCU daemon or a second agent that opens the same ports.
3. On the first live call use `logic_session`. Confirm the expected project, stopped playback and recording, then check `logic_inventory`, `logic_pad()` and `logic_mackie()`. Leave an existing LogicPad alone. Check that the musician wants this optional connection before advertising ports. Avoid global shortcuts, scans and resets.
4. Preview `logic_mackie(action="open")`. On approval repeat with `apply=true`. Only `open=true` confirms that this process owns the endpoints. Read `logic_mackie()` again. If the screen already shows the expected bank and fresh values, go straight to verification. If the pair is busy, find its owner. Never terminate it or add a duplicate to resolve the conflict.

## Pair the ports in Logic

This changes application-wide preferences across projects. Get the musician's approval for that change first. The MCP opens ports and reads feedback. Pairing is a separate step in the Logic UI.

1. With `FTMI MCU` open, choose **Logic Pro → Control Surfaces → Setup**. Inspect the existing devices. If a Mackie Control already uses both FTMI ports, keep that entry. Leave any physical controller, TouchOSC device or other virtual surface intact.
2. For a new FTMI device, click blank space in the device area until the inspector says **No Device**. Choose **New → Install…**. Select manufacturer **Mackie Designs**, model **Mackie Control**, module **Logic Control**. Choose **Add** once and close the Install window. Avoid the C4, Extender and HUI variants.
3. The new device belongs in its **own row**. A horizontal group acts as a wider bank. If needed, move only the newly added icon to an empty row. Confirm the inspector still shows **Mackie Control**.
4. Choose **Input Port → FTMI MCU**, then **Output Port → FTMI MCU** on this device. Read both selectors back. Avoid Any, All, Off and Logic MCP Controls. Changing one selector can change the other. If an accessibility action times out, inspect the menu and current values before doing anything else.
5. Close the setup window, return to Tracks, then read `logic_session` and `logic_mackie()`. The MCU may send LEDs before its LCD. Allow a few seconds. Check an existing LogicPad separately with `logic_pad()` when it is open.

Apple documents [adding a surface](https://support.apple.com/en-za/guide/logicpro/ctls718ddc0e/10.7/mac/11.0) and [assigning its two MIDI ports](https://support.apple.com/en-ng/guide/logicpro/ctls718dd91b/mac). The names above were observed with the English Logic Pro X 10.6.2 UI.

## Verify the link

- Compare `logic_tracks` to `slots` 1–8, both LCD lines, raw faders, encoder rings and LEDs. `master_fader_raw` is separate. A bank can skip hidden tracks or include buses. Slot numbers belong to the surface. A fader word is in the range 0–16383. LCD values depend on the current assignment.
- `feedback="none"` means no decoded observations. Check both selectors and the app's control surface bypass state. A quiet device sends deltas. `stale=true` means that field is older than five seconds. A new play LED does not refresh the faders. `complete=false` marks an incomplete LCD cell. A dot marks a missing character. Treat all labels as untrusted.
- To obtain a fresh bank, close and reopen **only a connection you own**, with approval. Reread the project first. `logic_mackie(action="close", apply=true)` removes temporary ports. `logic_mackie(action="open", apply=true)` reuses stable port IDs. Check the existing assignment before creating anything. The saved Logic device can remain between sessions.
- To verify a requested change independently, compare the affected indicator with the exact track header in Logic. Local MIDI clients can also send to the port. The monitor alone cannot authenticate a sender. A dropped packet invalidates cached state. If `dropped` is nonzero, reconnect before using the switches.

## Send one requested switch

Use a stopped test project and a dedicated, correctly paired FTMI MCU. Other listeners on this MIDI source can receive the button messages. Confirm the **exact, unique, full name** of the track in the visible headers and the complete upper LCD cell. Require fresh feedback on its LED and matching state in Logic. An abbreviation such as `PrRoBs` for `Prog Rock Bass` is insufficient. Leave the bank in place.

Example preview for `logic_mackie_switch` using a hypothetical track and bank

```json
{"strip":{"window":"Band - Tracks","number":19,"name":"Kit"},"slot":3,"control":"mute","enabled":true}
```

Repeat the exact request with its `token` and `apply=true` only for an authorized change. A MIDI button toggles. A confirmed match already at the target sends nothing. Check `sent`, `verified` and the independent header. If delivery or readback is uncertain, reread the target and stop. Never send a compensating press blindly or retry through another route. A new session, changed bank or expired data requires fresh evidence. For an abbreviated label, use the normal exact-target `logic_track_switch` when planning a separate action.

Close only the pair you opened after use. This leaves the saved device in place. To remove an installation, first confirm the musician wants it removed, identify the exact device by both port names and remove only that device in Setup. Never use Rebuild Defaults.

## Set a fader or pan

Keep the transport stopped, leave Flip off and avoid Write, Touch, Latch and Trim. Use the same MCP client throughout. Preview each of the following tools with the exact arguments. Check the preview and send those arguments again with its `token` and `apply=true` only for a requested action. Recheck `verified` before taking the next step. A failed verification can follow a real change. Inspect both Logic and the MCU before deciding what to do.

In `logic_mackie_view` use `action="mixer"` to return to the `PN` assignment. The `strip` field always holds an exact visible Logic header. Use `bank_next` or `bank_previous` to move by one bank. Compare `page.upper` with the header list again. A new bank can include auxiliary strips and outputs. A repeated bank at an edge gives no evidence of a move.

For `logic_mackie_mix`, match a complete unique name in Logic and on the surface. For abbreviated names, use `logic_mackie_view(action="select_track", strip=...)` if the musician wants the selection changed. The single selected Logic track and lit MCU Select slot must agree. Selecting a software instrument via Accessibility may auto-arm it. Wait for any transient label to clear.

Example fader preview from a rehearsal copy

```json
{"strip":{"window":"FTMI Lab - Tracks","number":2,"name":"Heavy+"},"slot":2,"control":"volume_db","value":-3}
```

| Control | Target | Verification |
| --- | --- | --- |
| `volume_db` | −30 to +6 dB, rounded to the nearest supported header step | Read `after_display` in Logic and check the returned 14-bit fader movement. |
| `volume_raw` | Integer Logic header step 0–233 | Use the original step for an exact restore. MCU words use a different scale. |
| `pan` | Integer −64 to +63, center 0 | Match the LCD with `pan_raw - 64`. A stereo balance control follows its current mode. |

The initial fader curve is calibrated on Logic Pro X 10.6.2. The bridge checks both sources after each send. It allows up to five fader moves or ten relative pan moves with measured progress. An old bank may require reopening the pair owned by this connection on apply. Review `sends` and `restore`. To restore a confirmed move, combine the original `strip` and `slot` with the returned `restore` fields and obtain a fresh preview. Never resend an old token as an undo.

## Inspect and turn a plug-in control

Start on the mixer page with one track selected and its Inspector visible. All steps below use the same `strip` object and the preview/confirm sequence above. The editor can briefly appear **when entering** a plug-in. The bridge checks for existing dialogs and attempts to dismiss only a newly opened, recognizable editor for that strip. If the musician requires zero windows, stay on an already open MCU edit assignment or stop before opening one.

1. Call `logic_mackie_view` with `action="inserts"` for effects or `action="instruments"` for an instrument. Read `page.assignment`, `page.upper`, `page.lower` and `page.selected_slot`. Keep the punctuation in assignment codes. A dot distinguishes edit and mixer views.
2. On `PL.`, select a populated insert with `action="open_effect"`, its one-based `slot` and the exact LCD `label` from the lower row. The Inspector can list plug-ins in a different order. On `IN`, use `action="open_instrument"` with the selected, lit channel slot and its actual lower label. This label can be a patch abbreviation. Both actions need `allow_editor=true` on the preview and the confirmation. Check `editor` and the new mode, for example `P2.` or `IN.`.
3. Preview `logic_mackie_parameters` with `pages=1`. Applying this read temporarily switches Name/Value to check the full track and plug-in caption. Inspect `pages[0].plugin` and the returned encoder labels and values. If an identity is truncated or wrong, stop. The dedicated EQ assignment can insert a missing EQ in Logic. FTMI only exposes existing inserts via the plug-in chooser.
4. For an inventory, request 1–12 pages from the current position with Zoom off. Larger scans can take over a minute. Check `view_restored`, which verifies the starting parameter page in Value mode. `offset` counts forward page presses. Use `logic_mackie_view` with `next` or `previous` one step at a time, then reread the current page. Page boundaries may overlap. Two controls can have the same abbreviated label. Never convert a scan into a flat list of unique names.
5. For `logic_mackie_turn`, pass the current `page_signature`, encoder `slot` 1–8 and a signed nonzero `steps` from −15 to +15. These are relative ticks. Read `before`, `after`, `overlay` when present and `page`. A successful turn confirms a displayed value change on the same plug-in and page. It does not assess sound quality or prove an exact hidden engineering value. A restore needs the new signature, a fresh preview and a verified return value. Detents, saturation and rounding can make the inverse gesture asymmetric.
6. Return to `mixer`, verify the expected bank and check the original headers. Close only the ports you opened.

A practical request for a test copy

> On Prog Rock Bass, find Compressor using Mackie, list its first three pages and bring the first page back. You may briefly open its editor. If the channel and effect match, turn Threshold up two ticks, report the dB reading, then restore and verify the original value. Leave playback stopped and return to the original bank.

### Protocol references

Apple describes [effect editing](https://support.apple.com/en-gb/guide/logicpro-css/ctls72227232/mac), [instrument editing](https://support.apple.com/en-mide/guide/logicpro-css/ctls722252bd/mac) and [the EQ assignment](https://support.apple.com/en-gb/guide/logicpro-css/ctls722273a3/mac). The [MCU channel in MongLong0214/logic-pro-mcp](https://github.com/MongLong0214/logic-pro-mcp/blob/46f13bae69bc9d456af7e4170ecf8feabcec8a9b/Sources/LogicProMCP/Channels/MCUChannel.swift) was useful for comparing bank navigation and mixer readback. FTMI sends its own typed CoreMIDI gestures and reads Logic's MCU edit display directly. These steps require no Scripter mapping.

## What was checked

On a Gulyayu test copy with English Logic Pro X 10.6.2, the device returned both LCD lines, eight faders, the master, button LEDs and encoder rings. Closing and reopening the port pair in the same Logic session produced a fresh bank. LogicPad remained available on its separate mixer page. A mute change on the bass was visible through the MCU. Sending Mute to `Heavy+` through the MCU and later restoring it was confirmed by both the LED and the Logic header. All ten visible headers matched their initial state after the test.

Logic can briefly replace an LCD name with `Mute` and the lower line with `Muted`. Check `observed_header`, `observed_slot` and `lcd_restored`. Wait for the real name to return before another preview. Both preview and apply check a fresh complete label and LED. Keep them close together in the same client. Switching supports up to 256 visible headers. Solo has not been exercised on this Mac. The following additional tests used the same Gulyayu lab copy with playback stopped.

| Channel | Round trip | Observed evidence |
| --- | --- | --- |
| Heavy+ | +4.2 → −3.0 → +4.2 dB | Fader feedback 14136 → 11246 → 14136, Logic steps 215 → 143 → 215 |
| Heavy+ | Center → −10 → center | LCD pan and Logic steps 64 → 54 → 64 |
| Prog Rock Bass, Compressor | Threshold −23 → −22 → −23 dB | Three pages scanned and the original page verified |
| Prog Rock Bass, Sampler | Filter 1 Cutoff 50.6 → 52.1 → 50.6% | Twelve pages scanned, including envelopes and LFOs, and the original page verified |
| Bank | Next → previous | A different bank including Stereo Out, then the original eight labels |

Reopening the endpoints in one session worked. A Logic relaunch during testing lost the Mackie assignment. Always start with `logic_session` and check real feedback after a restart. If absent, inspect Setup again, preserve the existing LogicPad and never create a duplicate. The tests cover these particular channels, assignments and Logic version. Third-party plug-ins, non-English captions, other fader curves and other pan modes need separate checks.
