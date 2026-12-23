"""How to work through Logic's key commands: the rules, and recipes for what takes several of them or behaves otherwise than
its name says. For the agent; logic_command_guide hands it out. "tested" names the Logic it was done in (2026-12-22),
"source" what it was read from instead."""

RULES = [
    "Find commands with logic_command_inventory, by words or group. Logic gives names and groups, no descriptions; the group says which area has to be in focus.",
    "A command acts on what is selected and focused in Logic at that moment. Logic 11 tells its remote which regions are selected: logic_remote_state section=regions, and selection in the preview. From 10.6.2 the network gets nothing of it: make the selection yourself first, or ask the user.",
    "One command at a time. Read the result before the next one, and never repeat a command blindly.",
    "A new edit may replace the Redo history even if you immediately undo it. On a working project check the Redo label first.",
    "For a generic key command verified=false means there is no command-specific verification. Inspect effect and read back the intended result. After Undo check restore_checks when available.",
    "Refused (taken=false over the network, executed=false through the bridge): nothing happened. The network gives Logic's reason. Mend what it names, then try once more.",
    "effect.changed=true: the project changed; compare what moved with what you meant.",
    "effect.changed=null: not known, which is not nothing. Views and selections do that, and over the network an action named like the last one. Read the state or ask the user; build nothing on it.",
    "effect.changed=false through the bridge covers regions, notes, events and tracks. Mixer and plug-ins are not in it. Over the network it comes only when nothing but the selection moved.",
    "Over the network effect.mixer lists what a command moved on the strips, before and after: volume, pan, mute, solo, record, automation, sends, plug-ins on or off. Mute and solo are not in the Undo menu: send the command again to take them back. logic_remote_state section=mixer shows the values now; a missing field is not told, not zero.",
    "A command on notes proves nothing by its undo name: over the network call logic_remote_notes for the track before and after it and compare. complete=false means Logic left some out.",
    "For a dialog raised in this session, use logic_remote_answer or logic_dialog_answer on the bridge. Use the exact button label when the request determines the choice. Ask for unresolved choices. Each new network question needs its own preview. Check next_question and effect.",
    "Use logic_remote_undo for one command or logic_remote_operation with action=take_back for a sequence in this connection. Check recovery status before continuing.",
    "allow: name irreversible, destructive, dialog or record only when the user asked for what the preview warns of. Irreversible is not brought back by Undo.",
    "Logic omits the project name. Use the requested Mac, track list and selection. Ask only if the target is still unclear.",
]

RECIPES = [
    dict(
        title="Copy, quantize, transpose, move or repeat whole tracks", words="copy duplicate double quantize tighten transpose octave move nudge repeat loop marker track region drums", tested="protocol-9 over the network", commands=[2351, 2754, 1520, 373, 2276, 111, 1191],
        steps="In Logic 11 use logic_remote_operation: it finds the focus by itself, compares every step with what it should give, for MIDI note by note, and undoes all of it when one differs. Single commands are for what it does not have.",
        watch="By single commands: Copy may be refused until the focus is turned (2315), and Paste then leaves its name in the Undo menu and nothing else. Regions copied from two tracks are pasted onto those two tracks. Quantize can make audio longer.",
    ),
    dict(
        title="Write notes one by one", words="notes melody chord bass line write enter insert step input piano roll midi", tested="protocol-9 over the network", commands=[1796, 149, 682, 739, 922, 916, 933, 900],
        steps="Create a software instrument track (1796) and a MIDI region (149), playhead to its start (682), Piano Roll in focus (739 shows or hides it, 2315 turns the focus). Then set the note value (920-927), octave (913-919) and velocity (930-937), and send the notes by name (900-911). Each goes in at the playhead and moves it on by its value; 912 is a rest.",
        watch="All notes of one run have the same undo name. Do not send Select All (766) unless a Piano Roll command such as 2263 was taken just before: with the focus on the tracks it selects every region of the project. Selected notes can bring up a question with no Cancel in it.",
    ),
    dict(
        title="Switch steps of a pattern", words="pattern step sequencer beat", tested="protocol-9 over the network", commands=[1796, 151, 2909, 2968, 2875],
        steps="Select or create a software instrument track (1796). Create the pattern region (151): it stays selected. logic_remote_pattern without arguments reads its rows, pitches and steps; with row and on or off it switches steps and reads them back.",
        watch="To take a switch back, switch the step back: it is no undo step, and Undo takes the action before it, the whole region if that was its creation. By key commands it goes blind: Open Step Sequencer in its own window (2909), Toggle Selected Step (2968), Select Next Step (2875). There each toggle is an undo step of its own, all with one name; Show/Hide Step Sequencer (2894) opens it without the focus, and step commands are refused. The window stays open: tell the user.",
    ),
    dict(
        title="Turn a pattern into notes", words="convert pattern midi region", tested="10.6.2 through the bridge", commands=[151, 1122],
        steps="With the pattern region selected send Convert to MIDI Region/Cell (1122).",
        watch="The focus goes to the Piano Roll, and Undo was refused there: Deselect All (347) first, then Undo. The way back, Convert to Pattern Region/Cell (2566), is in the newer Logic only, and Apple's iPad guide says it cuts regions longer than four bars into pieces.",
    ),
    dict(
        title="Copy and paste a region", words="copy paste duplicate clipboard", tested="10.6.2 through the bridge", commands=[763, 764, 360],
        steps="Select the region, Copy (763), put the playhead and the track where it should go, Paste (764).",
        watch="Copy changes nothing in the project and shows no effect: that is right. Paste at Original Position (360) adds one more copy where the region already is.",
    ),
    dict(
        title="Quantize", words="quantize timing tighten dequantize", tested="10.6.2 through the bridge", commands=[110, 381, 102],
        steps="Select the regions, Quantize Selected Regions/Cells/Events (110). 381 takes it back; Apply Quantization Permanently (102) makes it final.",
        watch="No note is added or lost, so the counts stay: only effect.changed says that something happened. Use 102 only when the user wants the original timing gone.",
    ),
    dict(
        title="Split at the playhead", words="split cut divide note crossing", tested="10.6.2 through the bridge", commands=[574],
        steps="Select the regions, put the playhead inside them, Split Regions/Events at Playhead Position (574).",
        watch="Every selected region under the playhead is split. A note across the cut makes Logic ask: Keep leaves it whole, Split cuts it in two. Nothing selected, or the playhead outside: taken, and nothing happens.",
    ),
    dict(
        title="Join regions", words="join merge glue combine", tested="10.6.2 through the bridge", commands=[90],
        steps="Select two or more regions of one track, Join Regions/Notes (90).",
        watch="Undo does not bring everything back: pitch bends stay smoothed with thousands of points in between. Work on a copy when the part has bends.",
    ),
    dict(
        title="Delete a region or a track", words="delete remove track region", tested="10.6.2 through the bridge (765 only)", commands=[765, 88],
        steps="Delete (765) takes the selected regions. Delete Track (88) takes the track.",
        watch="Logic only beeps when nothing is selected. Look at the effect: regions one less, or something else than you meant.",
    ),
    dict(
        title="Add a track", words="new track audio instrument drummer bass keyboard session player", tested="protocol-9 over the network", commands=[1795, 1796, 1860, 1861, 1862],
        steps="New Audio Track (1795), New Software Instrument Track (1796); in the newer Logic also Drummer (1860), Bass (1861) and Keyboard Player (1862).",
        watch="The track shows up one or two seconds later, its name in the undo label last. A trial version may flash a notice; it goes away by itself.",
    ),
    dict(
        title="A command that should work is refused", words="refused focus area window locked", tested="both", commands=[2315],
        steps="Read the reason. 'The focused view': click there, or Cycle Through Window Views (2315) and try again. 'No key focus window': the screen of that Mac is locked, or Logic has no active window.",
        watch="Undo is refused too when the focus is in the wrong place; that does not mean there is nothing to undo.",
    ),
    dict(
        title="Set plug-ins, routing, sends and stacks", words="mix mixer plugin plug-in parameter compressor eq reverb preset insert effect bus output input send stack group", tested="protocol-9 over the network", commands=[1793],
        steps="Use the tools and no key commands: logic_remote_plugin_inventory for the strips, their track_uuid, plug-ins and parameters, then logic_remote_plugin_set, _plugin_insert, _plugin_preset, logic_remote_routing, _sends or _stack. Preview, apply with the token, read verified and after.",
        watch="Keep put_back from a change of parameters or of the level of a send: Undo does not have those. logic_remote_undo takes back the rest. A closed stack hides its tracks. Volume, pan, mute and solo are steps of logic_remote_operation.",
    ),
    dict(
        title="Undo a fader or a plug-in", words="undo mixer fader plugin plug-in volume", tested="protocol-9 over the network", commands=[761],
        steps="What logic_remote_plugin_insert, _plugin_preset, _routing, _sends and _stack did, logic_remote_undo takes back. For parameters call logic_remote_plugin_set with put_back.",
        watch="By hand: faders and parameters are in the project's undo history only when 'Include Mixer Undo Steps…' and 'Include Plug-In Undo Steps in Project Undo History' are on (Apple, support.apple.com/101876). An Undo sent for a fader may take back an edit instead: remember the old value and set it again.",
    ),
]


def guide(topic: str = "") -> dict:
    """The rules, and the recipes that have to do with the topic; without one, their titles."""
    asked = {w for w in topic.casefold().replace("/", " ").split() if len(w) > 2}
    if not asked:
        return dict(rules=RULES, recipes=[r["title"] for r in RECIPES])
    found = [r for r in RECIPES if any(w in f"{r['title']} {r['words']}".casefold() for w in asked)]
    return dict(rules=RULES, recipes=[{k: v for k, v in r.items() if k != "words"} for r in found])
