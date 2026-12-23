# Mix over the network

Seven tools set plug-ins, routing, sends and stacks of a Logic on this Mac or another one, over the [network route](NETWORK.md). They use the messages Logic's own remote has for this. Accessibility is not needed and nothing is loaded into Logic. Reading and setting parameters opens no window. Adding a plug-in can open its window on that Mac.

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
| `take the mix back` | Take a mixing pass back |

The recipes are in `netremote/guide.py`. Their numbers are examples. The request and the ear of the user decide the settings: the agent does not hear the other Mac.

## Tools

| Tool | What it does | How to take it back |
| --- | --- | --- |
| `logic_remote_plugin_inventory` | Strips with their plug-ins. With `track` the settings of that strip. With `slot` as well every parameter: value, unit, position, range, default and menu options | Changes nothing |
| `logic_remote_plugin_set` | Sets up to 64 parameters by value or position, reads all of them again | The same tool with `put_back` from the result |
| `logic_remote_plugin_insert` | `list`, `add`, `replace`, `copy`, `move`, `remove`, `bypass` | `logic_remote_undo`. For bypass the other value of `on` |
| `logic_remote_plugin_preset` | Lists the presets of a plug-in or loads one | `logic_remote_undo` |
| `logic_remote_routing` | Inputs and outputs of all strips, the choices of one, or a new input or output | `logic_remote_undo` |
| `logic_remote_sends` | Bus, mode, level and on or off of a send | `logic_remote_undo` for bus and mode, `put_back` for level and on or off |
| `logic_remote_stack` | A summing or folder stack from tracks that lie one below the other, with a check of the routing | `logic_remote_undo` |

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

## What Undo covers

- `logic_remote_undo` looks at the strips before and after. If the last action is somebody else's with the same name, it sends Redo at once and says so.
- If a strip is not as the step left it, nothing is sent and `differs` names what has changed.
- `own_actions` lists what can be taken back. For plug-ins, routing, sends and stacks it outlives a lost connection: connect again and go on. Restarting the MCP server clears it.
- Loading a preset is not in Logic's Undo menu. The tool makes an entry for it by copying an effect to the end of the chain and removing it. So the preset has two entries, and one Undo in Logic's own menu leaves the copy on the strip. Stop playback before loading a preset.
- Undo is refused while a plug-in window has the focus. The tool then turns the focus with Cycle Through Windows and tries again.
- After a preset of an instrument Logic can rename the track. Undo does not bring the old name back.

## Limits

- Some settings are never told, among them the Output Gain of the Compressor and the side chain input. Use the [local tools](README.md) for those.
- Audio Units answer with their own list of parameters. One can take seconds to load, and the tool selects its track for a moment to learn that it is ready. `loaded: false` marks one that did not come up. Third-party Audio Units were not tried: the other Mac had only Apple's.
- Plug-in windows, saving presets, MIDI effects and file dialogs are not covered.
- The tracks of a stack have to be next to each other. The tracks area needs the focus on that Mac.
- Tracks inside a closed stack are not listed. Open the stack first.
- A strip in Touch, Latch or Write records what is set while Logic plays. The tool refuses when it knows the mode. Logic tells it for the eleven strips around the selected track only.
- Setting the level of a send selects the track for a moment.

## What was checked

On 23 December 2026 with Logic Pro 11.1.2 on another Mac: 108 plug-ins of 20 kinds read in one second, and every action of the table done on trial tracks and taken back, one parameter during playback. After each run all plug-in settings, routing, sends and faders of the 27 strips were equal to those before. With Logic Pro X 10.6.2: reading 23 plug-ins, whose settings agreed with an earlier inventory made over Accessibility, and moving five parameters and back. The recipes were followed on the same Mac by an agent that had only this server: ten vocals grouped, EQ and compressor on the group, one new reverb for three of them, another preset with its level matched. It needed no other help on the way there. Taking it back failed at the first send to a new bus. That was corrected, and the same pass was then taken back step by step, with the connection closed in between. The other actions were not tried in 10.6.2, and the previews there say so. `Tests/netdesk.py` runs the tools against a stand-in Logic.
