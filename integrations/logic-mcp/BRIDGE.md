# Send commands from inside Logic 10.6.2

An optional route for **Logic Pro X 10.6.2 only**. A small library is loaded into Logic when you start it through FTMI. The agent can then send Logic's own key commands without keystrokes, without Accessibility and without bringing Logic to the front. It also sees what a command changed in the project. For newer versions use the [network tools](NETWORK.md).

This runs FTMI code inside Logic. A fault in it can take Logic down with unsaved work. Use it on a copy of a project and save first.

## Start

1. Run `bridge/build.sh`.
2. Save and quit Logic, then run `bridge/launch_logic.sh`. It checks the version and refuses while Logic is running. The application itself is not modified: started the usual way, Logic runs without the bridge.
3. Set `FTMI_LOGIC_BRIDGE=1` in the environment of the MCP server and reconnect the client. `tools/list` grows from 87 to 92.
4. Call `logic_bridge` to confirm that the bridge answers.

## Tools

| Tool | What it does |
| --- | --- |
| `logic_key_commands` | Search the 10.6.2 command table |
| `logic_bridge` | Check whether the bridge answers and list the commands verified live |
| `logic_key_command` | Preview or send one command. `executed` is Logic's own answer, `effect` compares regions, notes, events and tracks before and after |
| `logic_dialog` | Read the dialog Logic is showing, with its buttons and choices |
| `logic_dialog_answer` | Press one of its buttons, only if it is still the dialog that was read |

## Read the result

- `executed=false` means Logic refused, mostly because another part of its window has the focus.
- `effect.changed=false` covers regions, notes, events and tracks. The mixer and plug-ins are not in it. `null` means not known.
- A command that raises a dialog returns at once with what the dialog says. Name the `choice` whenever the dialog offers one, because Logic keeps the last one used.
- After Join Regions, Undo leaves pitch-bend points behind. The preview says so.

## How it is guarded

- Before a command goes out, the start of the Logic function about to be called is compared with what 10.6.2 has there. On any difference nothing is sent.
- The socket is `/tmp/ftmi-bridge/<pid>.sock`, in a folder only you can open. Any program running as you can use it to load code into that Logic, so start Logic this way only when you need it.
- Commands that close the project or quit Logic are never sent.

## What was checked

On 22 December 2026, on macOS 13.6.5 and Apple Silicon: transport, selection, nudge, split with its dialog, new audio track, pattern creation, copy and paste, quantize, delete and undo. `Tests/inproc.py` runs offline. `Tests/dialogs.py` uses a stand-in host in place of Logic.
