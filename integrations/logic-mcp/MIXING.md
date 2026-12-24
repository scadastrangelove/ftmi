# Mix over the network

Eight tools set plug-ins, routing, sends, faders and stacks of a Logic on this Mac or another one, over the [network route](NETWORK.md). A ninth plays a passage and reads the meters, and a tenth remembers the whole mixer and tells what is different later. They use the messages Logic's own remote has for this. Accessibility is not needed and nothing is loaded into Logic. Reading and setting parameters opens no window. Adding a plug-in can open its window on that Mac.

## A first request for the agent

> Read the plug-ins of the vocal track. Lower the compressor threshold by 2 dB, send the track to the short plate at -12 dB and tell me how to take both back.

Connect with `logic_remote`. `logic_remote_plugin_inventory` without arguments lists every channel strip with its `track_uuid`, plug-ins and slots.

## Recipes for the agent

`logic_command_guide` hands out recipes with the exact calls, what to check and how to take it back. It needs no connection. Name the task in a few English words, and the closest recipe comes first.

| Ask for | Recipe |
| --- | --- |
| `mix the song` | Mix over the network, from reading to taking back |
| `group the backing vocals` | Group tracks and process them as one |
| `compressor threshold` | Set an EQ or a compressor by value |
| `shared reverb` | Share one reverb between several tracks |
| `another preset` | Try another preset and come back |
| `balance the tracks` | Balance the tracks with faders and leave headroom |
| `snapshot` | Take a snapshot of the mixer, and see what is different |
| `measure the level` | Measure levels, and compare two versions at the same loudness |
| `compressor gain reduction` | Set a compressor by the reduction it gives |
| `bounce the mix` | Print the mix onto a track instead of a bounce |
| `take the mix back` | Take a mixing pass back |

The recipes are in `netremote/guide.py`. Their numbers are examples. The request and the ear of the user decide the settings: the agent reads the meters of the other Mac but does not hear it.

## Tools

| Tool | What it does | How to take it back |
| --- | --- | --- |
| `logic_remote_plugin_inventory` | Strips with their plug-ins. With `track` the settings of that strip. With `slot` as well every parameter: value, unit, position, range, default and menu options | Changes nothing |
| `logic_remote_plugin_set` | Sets up to 64 parameters by value or position, reads all of them again | The same tool with `put_back` from the result |
| `logic_remote_plugin_insert` | `list`, `add`, `replace`, `copy`, `move`, `remove`, `bypass` | `logic_remote_undo`. For bypass the other value of `on` |
| `logic_remote_plugin_preset` | Lists the presets of a plug-in or loads one | `logic_remote_undo` |
| `logic_remote_routing` | Inputs and outputs of all strips, the choices of one, or a new input or output | `logic_remote_undo` |
| `logic_remote_sends` | Bus, mode, level and on or off of a send | `logic_remote_undo` for bus and mode, `put_back` for level and on or off |
| `logic_remote_faders` | Faders and pans of up to 64 strips in one call, auxes and Stereo Out as well: `by` so many dB, to `db`, or to a `position` | The same tool with `put_back` from the result |
| `logic_remote_stack` | A summing or folder stack from tracks that lie one below the other, with a check of the routing | `logic_remote_undo` |
| `logic_remote_measure` | Plays a passage and reads for every strip that sounds the peak, the average and the loudest level in dB and the gain reduction | Changes nothing. It is heard on that Mac |
| `logic_remote_snapshot` | Remembers every strip with plug-ins, settings, routing, sends and regions, and compares that with the project now or with a second snapshot | Changes nothing. With `select_tracks` it selects tracks |

A change is a preview first. Send the same call with `apply=true` and the `token` of the preview. `logic_remote_plugin_set` may go at once when `plugin` names the plug-in exactly.

## Values

```json
{"track": "…", "slot": 0, "plugin": "Compressor", "apply": true,
 "changes": [{"name": "Threshold", "value": -23}, {"name": "Ratio", "value": "2:1"}, {"name": "Auto Release", "value": "On"}]}
```

- Logic tells the reading of the present position only. For a value the tool moves the control in small steps until the nearest position is found and then reads it. This takes a fraction of a second and can be heard while Logic plays. `after` has what the plug-in shows: a ratio of 4 can become 4.1.
- If one change fails, all parameters are put back and the error says so.
- `slot` counts effects from 0. The instrument is -1. It can be read, set and given a preset, and is never replaced or removed.
- Two parameters can have the same name. The error then lists their ids.

## Faders

```json
{"changes": [{"track": "…", "by": 2}, {"track": "…", "by": -1.5, "pan": -20}, {"track": "…", "db": -8}]}
```

- `by` is dB more or less than now. The same `by` on several strips keeps the balance between them. `db` is where the fader goes, `position` is Logic's own number, as `put_back` has it.
- A return that gets post-fader sends follows its tracks by itself. Do not move it by the same amount as well.
- If one strip fails, all are put back. `also_moved` names strips that moved without being asked for: a group in the Mixer links them.
- Where the volume is automated the fader goes back to its curve when Logic plays. The network does not tell which volumes are automated. Measure the passage again: a strip that did not follow its fader is automated.
- Tracks are selected one after another, one for every eleven strips or so, and the first one again at the end.

## Levels

- `bar` and `to_bar` choose the passage: 9 and 13 are bars 9 to 12. Without `to_bar` it lasts `seconds`. Give the same ones for two versions. The playhead is left at `bar`.
- `times` repeats the passage. `level_db` is then the mean, and `spread_db` tells how far the runs lie apart. A smaller difference between two versions means nothing.
- `level_db` is the average of the meter over the passage, not LUFS. `peak_db` is the peak hold of the strip, `over` tells whether it was above 0 dB.
- `gain_reduction` has the typical value while the compressor works, the highest one and the share of the time.
- `silent` names strips without sound. `not_metered` names strips whose meter Logic did not tell, which is not silence. It tells the meter of a return only while it is among the eleven strips around the selected one, so one return is selected for the measurement and the former track again after it. More returns than fit there need another call with `tracks`.
- The meters are read after the fader, unless Pre-Fader Metering is on in Logic.
- While Logic plays or records already, the tool only listens and needs no preview. With `to_bar` it answers when that bar is reached, in time to send Stop.
- `logic_remote_state` has the bar of the playhead and the tempo there, also during a recording.

## Snapshots

```json
{"action": "take", "name": "before the pass", "select_tracks": true}
{"action": "compare", "name": "before the pass"}
```

- `same: true` means that nothing Logic tells its remote is different. Look at `not_compared` as well: it counts what could not be compared. Faders and the levels of sends are compared to 0.01 dB.
- Each difference names the strip, what it is, `before` and `after`. A setting has `put_back`, ready for `changes` of `logic_remote_plugin_set`, and a fader or a pan one for `logic_remote_faders`. A plug-in put in above others is one difference, not one for each below it.
- Logic tells pan, automation mode and the levels of sends for eleven strips around the selected track. `select_tracks: true` reads them for all strips by selecting tracks one after another, and then the first one again. Other regions may be selected afterwards.
- `read_only: true` marks a value that a plug-in shows and nobody can set. The Deviation of a Tape Delay follows the tempo at the playhead, so compare with the playhead at the same bar.
- Not in a snapshot: notes, audio, automation curves, record enable, and settings a plug-in does not tell, such as the Output Gain of the Compressor and the side chain input.
- Logic has to be stopped. If the project changes while it is read, nothing is remembered and the error says so.
- Twelve snapshots are kept in memory. They outlast a lost connection, not a restart of the MCP server. Nothing is written to a disk.

## Bounce

Bounce opens a window on that Mac that the network cannot read or close, so no tool sends it. The recipe `bounce the mix` records the mix onto a new track in real time instead. That is audio in the project, not a file, and undoing removes it from the project. The plug-ins of Stereo Out are not in that recording. For a file in a chosen folder and format, bounce with Command-B on that Mac.

## What Undo covers

- `logic_remote_undo` looks at the strips before and after. If the last action is somebody else's with the same name, it sends Redo at once and says so.
- If a strip is not as the step left it, nothing is sent and `differs` names what has changed.
- `own_actions` lists what can be taken back. For plug-ins, routing, sends and stacks it outlives a lost connection: connect again and go on. Restarting the MCP server clears it.
- Loading a preset is not in Logic's Undo menu. The tool makes an entry for it by copying an effect to the end of the chain and removing it. So the preset has two entries, and one Undo in Logic's own menu leaves the copy on the strip. Stop playback before loading a preset.
- Logic lists only strips that something is routed to. One that loses its last source leaves the list, and `strips_gone` names it. It comes back with its plug-ins when something is routed to it.
- Undo is refused while a plug-in window has the focus. The tool then turns the focus with Cycle Through Windows and tries again.
- After a preset of an instrument Logic can rename the track. Undo does not bring the old name back.

## Limits

- Some settings are never told, among them the Output Gain of the Compressor and the side chain input. Use the [local tools](README.md) for those.
- Audio Units answer with their own list of parameters. One can take seconds to load, and the tool selects its track for a moment to learn that it is ready. `loaded: false` marks one that did not come up. Third-party Audio Units were not tried: the other Mac had only Apple's.
- Plug-in windows, saving presets, MIDI effects and file dialogs are not covered.
- The tracks of a stack have to be next to each other. The tracks area needs the focus on that Mac.
- Tracks inside a closed stack are not listed. Open the stack first.
- A strip in Touch, Latch or Write records what is set while Logic plays. The tool refuses when it knows the mode. Logic tells it for the eleven strips around the selected track only.
- Setting the level of a send or a fader selects tracks for a moment.

## What was checked

On 23 December 2026 with Logic Pro 11.1.2 on another Mac: 108 plug-ins of 20 kinds read in one second, and every action of the table done on trial tracks and taken back, one parameter during playback. After each run all plug-in settings, routing, sends and faders of the 27 strips were equal to those before. With Logic Pro X 10.6.2: reading 23 plug-ins, whose settings agreed with an earlier inventory made over Accessibility, and moving five parameters and back. The recipes were followed on the same Mac by an agent that had only this server: ten vocals grouped, EQ and compressor on the group, one new reverb for three of them, another preset with its level matched. It needed no other help on the way there. Taking it back failed at the first send to a new bus. That was corrected, and the same pass was then taken back step by step, with the connection closed in between. The other actions were not tried in 10.6.2, and the previews there say so. `Tests/netdesk.py` runs the tools against a stand-in Logic.

The scales of the meters come from a tone of -12 dB and a compressor at 14 thresholds. Four bars measured three times agreed within 0.3 dB on every strip. A compressor was brought from 12.5 dB of reduction to the wanted 4.0 dB in two corrections, and its level matched within 0.1 dB. A mix of 25 strips was recorded onto a track: played back it was 0.1 dB from the original in level and 0.4 dB in peak. Afterwards the project was again equal to the one before. An agent that had only this server then did all three from the words of a musician and took them back in 30 steps. About 8,800 values read before and after were equal. It stumbled over the print recipe, which made Stereo Out leave the list, over a parameter name with two spaces and over measuring by seconds. That was corrected and tried again step by step, not by a second agent.

On 24 December 2026 a snapshot of the same project, 27 strips with 108 plug-ins, 2,847 settings, 23 sends and 42 regions, took 4 seconds, and 7 with every strip selected in turn. Nine different changes were made: compare named those nine and nothing else. After they were taken back it found one more, a send that had come back at -32.30 instead of -32.32 dB because `put_back` was rounded. That was corrected. The strips were then the same by the snapshot and by a separate comparison with readings from the day before. The same work showed that an aux and Stereo Out can have one number, and that the pan of the aux was told as that of Stereo Out. Strips are now told apart by name as well.

On the same day the faders of 25 strips were moved by -3 dB in one call and put back exactly, except where the old value lay between two steps of the network: there the ninth digit differs. An agent that had only this server then followed the balance recipe from the words of a musician: four faders by 1 or 2 dB, then 6 dB of room on Stereo Out. The meters of the three tracks followed within 0.1 dB, the peak of Stereo Out went from 0.0 to -6.0 dB, and the snapshot named those five faders and nothing else. One call put them back, and the snapshot was the same. The agent found that returns were called silent although they sounded. That was corrected: a return lowered by 2 dB then read 1.9 dB less. The corrections were tried step by step, not by a second agent.
