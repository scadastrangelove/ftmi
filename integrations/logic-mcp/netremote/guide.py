"""How to work through Logic's key commands: the rules, and recipes for what takes several of them or behaves otherwise than
its name says. For the agent; logic_command_guide hands it out. "tested" names the Logic it was done in (2026-12-22),
"source" what it was read from instead. The recipes for mixing carry "calls": the tools in their order with their arguments."""

import re

CALLS = "A recipe with calls: send them in order. <…> stands for a value from an earlier answer or from the user. A call that changes something is sent twice: as written for the preview, then the same with its token and apply=true. Go on only after verified=true."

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
    CALLS,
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
        title="Mix over the network, from reading to taking back", words="mix mixing mixer first pass balance channel strip plugin plug-in parameter routing sends whole song", tested="protocol-9 over the network", commands=[],
        steps="One pass: read, group what belongs together, shape the group, share one room, set the balance, let the user listen, then keep it or take it back. Each part has its own recipe: ask for group, compressor, reverb, balance, preset, take back. Do only the parts the request needs.",
        calls=[
            dict(tool="logic_remote_snapshot", args=dict(action="take", name="before the pass", select_tracks=True), read="Everything the last step compares with. not_told is empty, or name to the user what is in it."),
            dict(tool="logic_remote_state", args=dict(section="mixer"), read="Volume, mute and solo of every strip, pan of those near the selected one."),
            dict(tool="logic_remote_plugin_inventory", args={}, read="track_uuid, row and plug-ins of every strip. Names repeat: tell tracks apart by row, and confirm which are meant when the request does not say."),
            dict(tool="logic_remote_routing", args={}, read="Only if inputs matter, the outputs are in the first answer. A strip whose input is a bus is a return or a group."),
            dict(tool="logic_remote_faders", args=dict(changes=[dict(track="<track_uuid>", by=-1.5)]), read="by is dB more or less than now, db the level to go to. Any strip, up to 64 in one call. Keep put_back."),
            dict(tool="logic_remote_snapshot", args=dict(action="compare", name="before the pass"), read="With the playhead where it was for the first one. All that the pass changed, strip by strip. Tell the user this."),
        ],
        check="The differences of the last call: only what you meant is in it.",
        back="Recipe 'Take a mixing pass back'.",
        watch="Nothing is heard here. Do not call a setting better by its numbers: say what changed, name the bar to listen at, and let the user judge. Stop playback before presets and stacks.",
    ),
    dict(
        title="Group tracks and process them as one", words="group vocals backing drums guitars stems bus subgroup submix summing stack glue route output mix", tested="protocol-9 over the network, ten vocals", commands=[1793],
        steps="Put the tracks into a summing stack, prove that all of them go into its bus, then insert effects on the group only.",
        calls=[
            dict(tool="logic_remote_routing", args={}, read="The tracks have to lie one below the other: their rows follow each other."),
            dict(tool="logic_remote_stack", args=dict(tracks=["<track_uuid>", "<track_uuid>"], kind="summing"), read="stack[0] is the group: its track_uuid, and input is its bus. after: the output of every track is that bus."),
            dict(tool="logic_remote_plugin_insert", args=dict(track="<group>", action="add", plugin="Channel EQ"), read="after: the chain of the group."),
            dict(tool="logic_remote_plugin_insert", args=dict(track="<group>", action="add", plugin="Compressor"), read="It comes after the EQ. Set both with the recipe for EQ and compressor."),
        ],
        check="logic_remote_routing: every member goes to the bus of the group, the group to where the members went before, all other strips as they were. The sends of the members stay.",
        back="logic_remote_undo with apply=true, once for each effect and once for the stack.",
        watch="Members that went to different outputs all go into the group: compare the outputs in the preview first. Rows below the group move by one, track_uuid stays: never keep row numbers. A folder stack has no bus and is closed at once, so its tracks are not listed any more.",
    ),
    dict(
        title="Set an EQ or a compressor by value", words="equalizer channel eq compressor compression threshold ratio attack release gain frequency low cut mud harsh parameter plug-in plugin mix", tested="protocol-9 over the network", commands=[],
        steps="Read the parameters with their units, change several in one call by name and value, read what Logic shows.",
        calls=[
            dict(tool="logic_remote_plugin_inventory", args=dict(track="<track_uuid>", slot=0), read="Name, value, unit and choices of each parameter; query narrows it down, for example 'peak 2'. Two with one name: use their ids."),
            dict(tool="logic_remote_plugin_set", args=dict(track="<track_uuid>", slot=0, plugin="Channel EQ", changes=[dict(name="Low Cut On/Off", value="On"), dict(name="Low Cut Frequency", value=90), dict(name="Peak 2 Frequency", value=300), dict(name="Peak 2 Gain", value=-2.5), dict(name="Peak 2 Q-Factor", value=1.0)]), read="after is what Logic shows. Keep put_back."),
            dict(tool="logic_remote_plugin_set", args=dict(track="<track_uuid>", slot=1, plugin="Compressor", changes=[dict(name="Auto Gain", value="Off"), dict(name="Threshold", value=-18), dict(name="Ratio", value=2), dict(name="Attack", value=30)]), read="Keep put_back."),
        ],
        check="Every row of changes has the wanted value in after, or the nearest step: Attack goes from 29 to 31 ms or so.",
        back="logic_remote_plugin_set with changes=<put_back>. Undo in Logic does not have parameters.",
        watch="The values are an example, not advice: take them from the request or from listening. A new Compressor has Auto Gain on, which makes it louder: switch it off, or louder is taken for better. The bands of a new Channel EQ are very wide (Q 0.3): set Q along with the gain. The remote is not told the Output Gain and the side chain input of the Compressor. For a comparison by ear use logic_remote_plugin_insert with action=bypass and on true and false.",
    ),
    dict(
        title="Share one reverb between several tracks", words="reverb room space hall plate delay send sends return aux bus wet dry shared vocals mix", tested="protocol-9 over the network, three vocals", commands=[],
        steps="One reverb on a return, and a send to it from each track, so all of them stand in one room. If a return with a fitting reverb is there already, send to that one and insert nothing.",
        calls=[
            dict(tool="logic_remote_sends", args=dict(track="<track_uuid>", query="Bus"), read="The sends there are, and the buses: 'Bus 3 → Plate' leads to a strip, 'Bus 20' alone is free."),
            dict(tool="logic_remote_sends", args=dict(track="<track_uuid>", to="Bus 20", mode="post pan", level_db=-14), read="strips_added=1: Logic made the return. level_after is the level it reads. The same call for each further track adds no strip."),
            dict(tool="logic_remote_routing", args=dict(query="Bus 20"), read="The strip whose input is Bus 20 is the return: take its track_uuid."),
            dict(tool="logic_remote_plugin_insert", args=dict(track="<return>", action="add", plugin="ChromaVerb"), read="after: the reverb is alone in the chain."),
            dict(tool="logic_remote_plugin_inventory", args=dict(track="<return>", slot=0, query="dry"), read="Dry has to be 0 % (ChromaVerb) or Mute (Space Designer): both came so on a return."),
            dict(tool="logic_remote_plugin_set", args=dict(track="<return>", slot=0, plugin="ChromaVerb", changes=[dict(name="Low Cut On/Off", value="On"), dict(name="Low Cut Freq", value=180)]), read="Optional: keeps the lows out of the room. Keep put_back."),
        ],
        check="logic_remote_sends for every track: bus, mode, level. logic_remote_routing: the outputs of the tracks are as before, so the dry way is whole.",
        back="logic_remote_undo with apply=true, once for each step. The return goes with the first send.",
        watch="If Dry is not off, set it off: the dry sound would be there twice. A send after the fader follows the fader of its track, not that of a group above it: the return plays on when the group is turned down. Setting a level selects the track for a moment.",
    ),
    dict(
        title="Try another preset and come back", words="preset patch setting sound character try compare audition listen reverb eq compressor a/b", tested="protocol-9 over the network", commands=[3, 5],
        steps="Read the settings now, load one preset, make its level equal to what was there (measured: recipe Measure levels), let the user listen, then keep it or undo it.",
        calls=[
            dict(tool="logic_remote_plugin_inventory", args=dict(track="<track_uuid>", slot=0), read="The settings before. Mind the levels: Wet, Dry, Mix, Gain."),
            dict(tool="logic_remote_plugin_preset", args=dict(track="<track_uuid>", slot=0, query="vocal"), read="Full paths, such as 'Rooms/Vocal Room'."),
            dict(tool="logic_remote_plugin_preset", args=dict(track="<track_uuid>", slot=0, preset="Rooms/Vocal Room"), read="changes: what the preset moved."),
            dict(tool="logic_remote_plugin_set", args=dict(track="<track_uuid>", slot=0, changes=[dict(name="Wet", value=50)]), read="The level parameter back to its value before, if the preset moved it."),
            dict(tool="logic_remote_command", args=dict(command="3"), read="Play, if the user is at that Mac and wants to hear it now: first tell them the sound starts there. Stop is 5."),
        ],
        check="changes of the preset against the settings before: a level that moved makes the comparison unfair.",
        back="logic_remote_undo with apply=true: the whole strip as it was before the preset.",
        watch="Two ChromaVerb presets moved Wet from 50 to 24 and to 30 %: without that last step the user compares loudness. What was set on this strip after the preset goes with the undo as well. Load presets one after another only if each is undone first, or remember how many there are. A preset of an instrument can rename its track.",
    ),
    dict(
        title="Balance the tracks with faders and leave headroom", words="balance rebalance level fader volume pan louder quieter loud quiet raise lower forward front down lead vocal bass drum guitar chorus verse db headroom room slammed zero clip clipping overload red over peak too loud master rough static first gain staging", tested="protocol-9 over the network", commands=[],
        steps="Measure the loudest passage, move the faders the request is about, measure again, then bring the whole mix down until Stereo Out has the room that is wanted.",
        calls=[
            dict(tool="logic_remote_measure", args=dict(bar=33, to_bar=37, times=2), read="The chorus or what else is loudest, all strips. level_db of each, and peak_db and over of Stereo Out."),
            dict(tool="logic_remote_snapshot", args=dict(action="take", name="before the balance", select_tracks=True), read="The way to say at the end what was moved. After the first measurement, which leaves the playhead at its bar: the comparison is made from the same place then."),
            dict(tool="logic_remote_faders", args=dict(changes=[dict(track="<vocal>", by=2), dict(track="<guitar>", by=-1.5, pan=-20)]), read="What the request asks for: 1 to 2 dB are heard, 3 are a lot. The highest a fader goes is 6 dB: if one is there already, bring the others down instead. A return with post-fader sends follows its tracks by itself."),
            dict(tool="logic_remote_measure", args=dict(bar=33, to_bar=37, times=2), read="Each strip whose fader was moved went by as much, within 0.3 dB or spread_db if that is more. If one is far off, its volume is probably automated: tell the user. A return has no fader of its own in this: it goes with its tracks, or by its own fader as well."),
            dict(tool="logic_remote_faders", args=dict(changes=[dict(track="<stereo_out>", by=-4)]), read="by: the peak that is wanted minus peak_db of Stereo Out now. -6 dB is usual before mastering, -1 for a mix that is only to be heard. One fader: the balance and what the plug-ins of Stereo Out do stay as they are. With a limiter there tell the user that the room comes after it: it works as hard as before."),
            dict(tool="logic_remote_measure", args=dict(bar=33, to_bar=37, times=2), read="Stereo Out: peak_db as wanted, no over. The other strips as in the measurement before."),
            dict(tool="logic_remote_snapshot", args=dict(action="compare", name="before the balance"), read="Only faders and pans that were meant. Tell the user these, and the bars to listen at."),
        ],
        check="The last two calls.",
        back="logic_remote_faders with put_back of each step, the last one first. Or the put_back of the comparison, all in one call.",
        watch="Which track is too loud is for the request and the user's ear: level_db orders the strips, it does not judge them. Measure a verse as well: what is right in the chorus can bury the vocal there. over on another strip than Stereo Out does no harm by itself. If the room is wanted before the plug-ins of Stereo Out, move by the same dB every strip that goes to Stereo Output, but not a return that has only post-fader sends: it would go down twice. A compressor on Stereo Out then does less, so measure again.",
    ),
    dict(
        title="Take a snapshot of the mixer, and see what is different", words="snapshot remember save state mixer before after compare difference diff what changed same prove recall go back two versions a/b", tested="protocol-9 over the network", commands=[],
        steps="Take a snapshot before the work. Compare after it: that is the list of what was done. Compare once more after taking it back: same=true is the proof.",
        calls=[
            dict(tool="logic_remote_snapshot", args=dict(action="take", name="version A", select_tracks=True), read="How much was read, and not_told. Without select_tracks pan and levels of sends come for eleven strips only, and no track is selected."),
            dict(tool="logic_remote_snapshot", args=dict(action="compare", name="version A"), read="same, counts and differences. More than limit: go on with offset."),
            dict(tool="logic_remote_snapshot", args=dict(action="take", name="version B", select_tracks=True), read="Only to keep a second version. compare with name and to tells the two apart later."),
            dict(tool="logic_remote_plugin_set", args=dict(track="<track_uuid>", slot=0, changes="<put_back>"), read="Back to version A: the put_back of all differences with what=setting that have the same track and slot, in one call."),
            dict(tool="logic_remote_faders", args=dict(changes="<put_back>"), read="The put_back of all differences with what=volume_db or pan, all strips in one call. One strip with both is one change: {track, position, pan}."),
        ],
        check="compare with version A: same=true and not_compared empty.",
        back="A snapshot changes nothing. forget drops one: twelve are kept.",
        watch="Take back what logic_remote_undo knows first (plug-ins, routing, sends, stacks), then set the rest by hand. Differences with read_only=true follow something else, such as the tempo at the playhead: put the playhead where it stood. logic_remote_measure leaves it at its bar, command 1222 takes it to the beginning. Notes, automation, audio, Compressor Output Gain and the side chain are not in it. Snapshots are gone when the MCP server is restarted. Logic has to be stopped, and nobody should work in the project meanwhile.",
    ),
    dict(
        title="Measure levels, and compare two versions at the same loudness", words="measure level loudness loud meter peak clip clipping over headroom match equal a/b version quieter louder db hear listen", tested="protocol-9 over the network", commands=[3, 5],
        steps="Measure a passage, make the change, measure the same passage again, take the difference in level out, measure once more. Then judge.",
        calls=[
            dict(tool="logic_remote_measure", args=dict(tracks=["<track_uuid>"], bar=9, to_bar=13, times=2), read="level_db and spread_db before. Bars 9 to 12 here: choose some where the part plays. Leave tracks out for every strip that sounds."),
            dict(tool="logic_remote_plugin_set", args=dict(track="<track_uuid>", slot=0, changes=[dict(name="Threshold", value=-26)]), read="The change to be judged: this, a preset, a new plug-in."),
            dict(tool="logic_remote_measure", args=dict(tracks=["<track_uuid>"], bar=9, to_bar=13, times=2), read="The same bars. level_db before minus level_db now is the gain that is missing."),
            dict(tool="logic_remote_plugin_set", args=dict(track="<track_uuid>", slot=0, changes=[dict(name="Make Up", value=4.3)]), read="That gain on the plug-in itself: Make Up of the Compressor with Auto Gain off, Master Gain of the Channel EQ. Without such a control use the fader."),
            dict(tool="logic_remote_measure", args=dict(tracks=["<track_uuid>"], bar=9, to_bar=13, times=2), read="level_db within 0.5 dB of the first one, or within spread_db if that is more."),
        ],
        check="The last level_db against the first. passage.start the same in all three.",
        back="Measuring changes nothing. For the rest put_back or logic_remote_undo.",
        watch="Every measurement is heard on that Mac: tell the user first. A difference smaller than spread_db means nothing: take more bars or times=4. level_db is an average of the meter, not LUFS. A peak above 0 (over) is a fault on Stereo Out, on other strips it is only a warning. Numbers say how loud it is, not whether it is good: that is for the user's ear.",
    ),
    dict(
        title="Set a compressor by the reduction it gives", words="compressor compress reduction squeeze glue tame dynamics measure", tested="protocol-9 over the network", commands=[],
        steps="A new compressor first, then ratio, a guess for the threshold, measure how much it takes away, correct the threshold, then give the lost level back.",
        calls=[
            dict(tool="logic_remote_measure", args=dict(tracks=["<track_uuid>"], bar=9, to_bar=13, times=2), read="level_db and peak_db without the compressor."),
            dict(tool="logic_remote_plugin_insert", args=dict(track="<track_uuid>", action="add", plugin="Compressor"), read="Its slot is in after, the last one. Use that slot below, not the 0 of the example. Leave this out if it is there already."),
            dict(tool="logic_remote_plugin_set", args=dict(track="<track_uuid>", slot=0, changes=[dict(name="Auto Gain", value="Off"), dict(name="Ratio", value="4:1"), dict(name="Threshold", value=-22)]), read="The first guess: peak_db minus volume_db minus 12. The meter is after the fader, the compressor before it. volume_db is in logic_remote_state section=mixer. after says what the plug-in took: 4:1 can become 3.9:1."),
            dict(tool="logic_remote_measure", args=dict(tracks=["<track_uuid>"], bar=9, to_bar=13, times=2), read="gain_reduction: typical_db while it works, most_db, share_of_time."),
            dict(tool="logic_remote_plugin_set", args=dict(track="<track_uuid>", slot=0, changes=[dict(name="Threshold", value=-24)]), read="Threshold plus (typical_db minus wanted) / (1 - 1/ratio). Measure again. Once or twice is enough."),
            dict(tool="logic_remote_plugin_set", args=dict(track="<track_uuid>", slot=0, changes=[dict(name="Make Up", value=4)]), read="The level_db of the start minus the one now."),
        ],
        check="A last logic_remote_measure: typical_db as wanted, level_db as at the start.",
        back="put_back for the parameters, logic_remote_undo if the compressor is new.",
        watch="How much reduction is wanted comes from the request. With two compressors on one strip it is not known which of them gain_reduction shows. The Compressor's own Output Gain is not told over the network. A side chain is not either.",
    ),
    dict(
        title="Print the mix onto a track instead of a bounce", words="bounce print render export mixdown master record stem file audio mix real time", tested="protocol-9 over the network", commands=[1728, 7, 5],
        steps="Bounce opens a window on that Mac that cannot be read or closed from here. Without it: a new stereo track takes a free bus as its input and stays on Stereo Output, everything else that goes to Stereo Output goes to that bus instead, and the track records it.",
        calls=[
            dict(tool="logic_remote_routing", args={}, read="Every strip with output Stereo Output, auxes too, except Stereo Out and Master: that is the list to reroute. And an audio track with channels=2 and no plug-ins as the pattern for the new one."),
            dict(tool="logic_remote_measure", args=dict(bar=9, to_bar=13), read="Stereo Out before, to compare with."),
            dict(tool="logic_remote_command", args=dict(command="1728", track="<track_uuid>"), read="New Track with Duplicate Settings, stereo and without regions. New Audio Track (1795) made a mono one. Find its track_uuid with logic_remote_routing."),
            dict(tool="logic_remote_routing", args=dict(track="<print_track>", way="input", to="Bus 60"), read="A bus nobody uses: the choices name those in use. Its output stays Stereo Output, never this bus: that would be a loop."),
            dict(tool="logic_remote_routing", args=dict(track="<track_uuid>", to="Bus 60"), read="For every strip of the list. strips_gone must not name Stereo Out."),
            dict(tool="logic_remote_operation", args=dict(tracks=["<print_track>"], steps=[dict(do="volume", db=0)]), read="The fader came with the pattern."),
            dict(tool="logic_remote_measure", args=dict(bar=9, to_bar=10), read="Leaves the playhead at that bar. The strips of the list still sound, Stereo Out may be silent."),
            dict(tool="logic_remote_command", args=dict(command="7", track="<print_track>", allow=["record"]), read="recording goes to true. It runs in real time."),
            dict(tool="logic_remote_measure", args=dict(to_bar=13), read="Listens while Logic records and answers when bar 13 is reached. For a long passage call it again until it does."),
            dict(tool="logic_remote_command", args=dict(command="5"), read="Stop, at once. effect.undo ends with Undo Recording."),
            dict(tool="logic_remote_measure", args=dict(bar=9, to_bar=13), read="Now only the print is heard. Stereo Out within 0.5 dB of the first measurement."),
        ],
        check="logic_remote_state section=regions: one region on the print track, at the right bar and as long as the passage.",
        back="logic_remote_undo until own_actions is empty: the routing, the recording and the track. With 25 strips that is some 30 steps, a second each.",
        watch="Tell the user what this is: audio on a track of the project, not a file they were sent, and undoing takes it away again. The plug-ins of Stereo Out are not in the print: it is the mix before them, and playing it through Stereo Out gives the whole. The audio file lies in the project's Audio Files folder on that Mac, and the network does not tell whether Undo removes it. If a file is wanted, ask the user to bounce with Command-B there: never send Bounce blindly.",
    ),
    dict(
        title="Take a mixing pass back", words="take back undo refused blocked possible restore revert original mix pass reset before", tested="protocol-9 over the network", commands=[796],
        steps="In the connection the pass was made in: one undo after another until own_actions is empty, then the put_back lists of what Undo does not know, the last call of the pass first.",
        calls=[
            dict(tool="logic_remote_operation", args=dict(action="take_back", apply=True), read="Only if the very last thing done was a logic_remote_operation. No preview."),
            dict(tool="logic_remote_undo", args={}, read="takes_back names the step, own_actions all that can be taken back. possible=false: differs or why gives the reason. Nothing in own_actions: go on with the next call."),
            dict(tool="logic_remote_undo", args=dict(apply=True), read="verified=true, then again until own_actions is empty."),
            dict(tool="logic_remote_faders", args=dict(changes="<put_back>"), read="Faders and pans, exactly to where they stood. The last call of a pass first."),
            dict(tool="logic_remote_plugin_set", args=dict(track="<track_uuid>", slot=0, changes="<put_back>"), read="For parameters of plug-ins that were there before the pass. Those of new plug-ins go with them."),
            dict(tool="logic_remote_sends", args=dict(track="<track_uuid>", slot=1, level_db="<put_back>"), read="The same for the level of a send that was there before."),
        ],
        check="logic_remote_snapshot action=compare with the snapshot from the start, the playhead at the same bar: same=true. What it still names has a before to set. Without a snapshot compare mixer, routing and plug-ins with the answers from the start.",
        back="logic_remote_command with Redo (796), as long as nothing new was done.",
        watch="If undo is refused, differs names what is not as you left it. If it is the user's work, stop there: tell them what of yours is still in the project and how many steps of Undo that is in Logic's own menu, two for a preset and one for every other step. Do not take the rest apart with new edits: each is one more step, and the redo is lost. logic_remote_command never sends Undo. The list outlives a lost connection for plug-ins, routing, sends and stacks: connect again and go on. Logic keeps one connection from this Mac, so a second program that connects ends yours.",
    ),
    dict(
        title="Undo a fader or a plug-in", words="undo mixer fader plugin plug-in volume", tested="protocol-9 over the network", commands=[761],
        steps="What logic_remote_plugin_insert, _plugin_preset, _routing, _sends and _stack did, logic_remote_undo takes back. For parameters call logic_remote_plugin_set with put_back.",
        watch="By hand: faders and parameters are in the project's undo history only when 'Include Mixer Undo Steps…' and 'Include Plug-In Undo Steps in Project Undo History' are on (Apple, support.apple.com/101876). An Undo sent for a fader may take back an edit instead: remember the old value and set it again.",
    ),
]


SMALL = {"and", "the", "with", "for", "not", "this", "that", "from", "how", "into", "one", "some", "out", "all", "logic", "are", "were"}


CLOSE = 0.3  # of the best: what comes in full, the rest by title


def guide(topic: str = "") -> dict:
    """The rules, and the recipes that have to do with the topic; without one, their titles."""
    asked = {w[:-1] if len(w) > 4 and w.endswith("s") else w for w in re.findall(r"\w+", topic.casefold()) if (len(w) > 2 or w == "eq") and w not in SMALL}
    if not asked:
        return dict(rules=RULES, recipes=[r["title"] for r in RECIPES])
    has = lambda text, w: w in (text if len(w) > 2 else text.split())  # eq is in sequencer too
    met = {w: [has(r["title"].casefold(), w) + has(r["words"], w) for r in RECIPES] for w in asked}
    rare = {w: 1 / max(1, sum(n > 0 for n in hits)) for w, hits in met.items()}  # a word that is in many recipes says little
    hits = [(sum(met[w][i] * rare[w] for w in asked), r) for i, r in enumerate(RECIPES)]
    best = max(n for n, _ in hits)
    order = sorted((hit for hit in hits if hit[0]), key=lambda hit: -hit[0])  # the closest first
    full = [r for n, r in order if n >= best * CLOSE][:6]
    more = [r["title"] for _, r in order if r not in full]
    return dict(how=CALLS, rules="Without a topic this gives the rules for key commands and dialogs; logic_remote gives them on connecting.", recipes=[{k: v for k, v in r.items() if k != "words"} for r in full], **({"more": more, "more_how": "Other recipes that touch on it: name a title as the topic for the text."} if more else {}))
