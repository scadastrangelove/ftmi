# Reach Logic over the network

FTMI can connect to Logic the way Apple's Logic Remote does. The Logic may run on this Mac or on another one in the same network. Nothing is loaded into Logic and Accessibility is not needed. Tested with Logic Pro X 10.6.2 and Logic Pro 11.1.2.

## A first request for the agent

> Find the Logics on my network and connect to the one on my MacBook. Tell me what is selected, list the regions of each track and leave everything as it is.

## Connect

1. Build with `./build.sh` and reconnect the MCP client. `tools/list` shows seventeen tools named `logic_remote…` and `logic_command…`.
2. Open a project in Logic. Call `logic_remote` to list the Logics, then connect with the exact name and `apply=true`.
3. The first time Logic asks its user whether to let **scadasl FTMI** in. Answer on that Mac.
4. If macOS asks about incoming connections for **mcprobe**, allow them. The helper installs itself as `~/Library/Application Support/FTMI/mcprobe` and runs from there, because the macOS firewall keeps no rule for a program inside Documents. After a rebuild the first attempt can fail. The next one follows by itself.

Logic omits the project name. Use the requested Mac and project, the track list and the selection to identify the session. Ask only if the target is still unclear.

## Tools

| Tool | What it does |
| --- | --- |
| `logic_remote` | List the Logics on the network, connect to one or disconnect |
| `logic_remote_state` | Transport, undo names and selected track. The default summary also includes `dialog` while a question from Logic is open, including on a silent connection. Sections add tracks, regions with bars and selection (Logic 11), the mixer, or inputs, outputs and plug-ins |
| `logic_remote_notes` | The notes of one track's MIDI regions (Logic 11): bar, beat, pitch, velocity and length |
| `logic_remote_command` | Preview or send one key command by number or exact name. A refusal comes with Logic's own reason |
| `logic_remote_answer` | Presses a button of a question Logic asked in this session. Preview first, then the token. What the answer let happen can be taken back with `logic_remote_undo`. Logic may put the same question twice in a row: read the result, a new question has its own token |
| `logic_remote_undo` | Take back the last action, only if it was sent from this session |
| `logic_remote_pattern` | Read the selected Step Sequencer pattern, or switch steps and read them back |
| `logic_remote_operation` | [Copy, quantize, transpose, move or repeat whole tracks](OPERATIONS.md) in several steps, with readback and recovery status (Logic 11) |
| [`logic_remote_plugin_inventory`, `_plugin_set`, `_plugin_insert`, `_plugin_preset`, `logic_remote_routing`, `_sends`, `_faders`, `_stack`](MIXING.md) | Plug-ins with their parameters and presets, inputs and outputs, sends, faders with pan and track stacks, with readback |
| [`logic_remote_measure`](MIXING.md#levels) | Peak, level and gain reduction of the strips while a passage plays |
| [`logic_remote_snapshot`](MIXING.md#snapshots) | Remembers the whole mixer and the regions, and tells what is different later |
| `logic_command_inventory` | Search every key command of either version, with what is known of each from use |
| `logic_command_guide` | Rules for results, refusals, dialogs and undo, with recipes for tasks that take several commands |

Start with `logic_command_guide`. A command acts on what is selected and focused in Logic at that moment. In Logic 11 the preview names the regions it will act on.

## Read the result

- `taken=false` means Logic refused and nothing happened.
- `effect.changed=true` names what moved. `null` means Logic took the command and showed nothing, which is not the same as no change.
- Commands that delete, record, open a dialog or cannot be undone need to be named in `allow`. The names are matched by words, so this is a safety net and not a guarantee. Commands that close the project or quit Logic are never sent.
- Switching pattern steps is not an undo step in Logic. To take it back, switch the steps back.

## Match a saved project and check Undo

For a project on another Mac start with `logic_command_guide` and `logic_remote`. Use `logic_session` for the local Logic only. When a matching saved package is available locally, use [the saved arrangement views](SAVED.md) for the MIDI notes and audio sources.

- `row` joins tracks and regions within an unchanged listing. Track numbers can shift. Several mixer rows may have number -1. Match a unique `track_uuid` across listings when available. A collapsed stack can report a child region on its parent.
- `project_tick` and `duration_ticks` convert the raw overview clock to 960 ticks per quarter. Positions start at the project boundary, which can precede bar 1.
- Check `redo_notice`. An edit followed by Undo may replace an existing Redo branch. The label alone cannot identify its content.
- Inspect `track_change` for added, removed and renumbered rows. A track creation can verify a single new arrangement UUID. For other commands `verified=false` may mean there is no specific check. Read `verification_scope` and check the actual result.
- With a full overview, `logic_remote_undo` compares the visible track list, region positions and selection, transport and Undo label against the pre-command state. Check `restore_checks`. If the command moved something in the mixer, that is compared too. This cannot verify notes, plug-in parameters or history. Read the relevant sections again before the next change.

## Limits

- `effect.mixer` in the answer to a command lists what moved on which track: volume, pan, mute, solo, record enable, automation mode, sends, output or plug-ins switched on and off, each with the value before and after. Mute and solo made no entry in the Undo menu: send the command again to take them back. Soloing a track also shows the auxes it feeds as soloed.
- `logic_remote_state` with `section="mixer"` has volume, mute, solo, output and plug-ins of every track. Pan, record enable, automation mode and sends come for the eleven strips around the selected track only. A field that is missing was not told. It is not zero.
- To check a command on notes, call `logic_remote_notes` before and after it. Logic tells its remote the contents of patterns only, so the tool turns the regions into patterns, reads them and undoes that. It selects the track and uses up the Redo history. `complete=false` means that Logic left some events out. MIDI channel and articulation are not told, and a note entered as a quarter reads 958 ticks instead of 960.
- Setting volume and pan to a value is a step of an [operation](OPERATIONS.md), and so are mute and solo. Plug-in parameters, routing and sends have [their own tools](MIXING.md). File dialogs are not available on this route. Use the [Mackie](MACKIE.md), [LogicPad](INVENTORY.md) and [Event List](READBACK.md) tools on the local Mac.
- Logic 10.6.2 comes to the front on every network command and does not report regions. On that version prefer the [bridge](BRIDGE.md).
- A locked screen on the other Mac makes Logic refuse most commands with "no key focus window".
- If the server was killed while connected, the next connection takes about 11 seconds.
- What the helper learns about single commands is kept in `~/Library/Application Support/FTMI/command-status.tsv`. Project contents stay in memory.

FTMI is not affiliated with Apple. The protocol is undocumented and can change with any Logic update.

## What was checked

On 22 December 2026, against Logic Pro 11.1.2 on another Mac: connecting, reading 27 tracks and 42 regions with their selection, creating a track and a pattern, switching steps with read-back and undoing all of it. With Logic Pro X 10.6.2: transport and the full command table. Commands without a finding in the inventory are untested. `Tests/netremote.py` runs the real helper against a stand-in Logic.
