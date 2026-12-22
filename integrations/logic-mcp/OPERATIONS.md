# Operations that prove themselves

`logic_remote_operation` does a musical job of several steps in Logic 11 over the [network](NETWORK.md). It says beforehand what the arrangement will look like and compares it with what Logic shows after every step: region by region, track by track and, for MIDI, note by note. If a step differs, the tool attempts to undo its own changes. Check `restored` if it stops.

## A first request for the agent

> Find the drum tracks. Copy them to new tracks, quantize the copies to 1/16 and leave the originals alone. Tell me how many notes moved.

The agent reads `logic_remote_state` with `section="regions"`, picks the tracks by name and passes their `track_uuid`:

```json
{"tracks": ["…"], "steps": [{"do": "duplicate"}, {"do": "quantize", "grid": "1/16"}]}
```

The first call is a preview with a token. The same call with `apply=true` and the token does it. `action="take_back"` with `apply=true` undoes the whole operation, as long as nothing was done since.

## Steps

| Step | What it does | What is compared |
| --- | --- | --- |
| `duplicate`, optional `bars: [9, 17]` | Copies the track with its sound and regions to a new one. With `bars` only the regions that start there stay. The steps after it act on the copy | Regions of every track |
| `quantize`, `grid` | `1/1` to `1/64`, `1/4T` to `1/32T`, `off` | Regions, and time, pitch and velocity of every note |
| `transpose`, `semitones` | Up to two octaves either way | Regions and every note |
| `move`, `lengthen` with `bar`, `beat`, `tick` | Moves the regions or their ends | Regions, exact to the tick |
| `repeat`, `times` | Puts copies of a single region after it | Regions |
| `loop` | Loops the regions | Regions and their loop |
| `delete` | Empties the track | Regions |
| `markers` | A marker from the start to the end of each region | The marker list |
| `volume`, `db` | The track's fader, from -40 to 6 dB | The fader, the list of all faders and the number the strip reads |
| `pan`, `to` | -64 to 63 | The control and the number the strip reads |
| `mute`, `solo`, optional `on: false` | Switches the strip | The strip and the list of all faders |

`verified=true` means compared and found right. `stopped` says why an operation ended, and `restored` whether the project is as it was.

## How notes are read

Logic tells its remote the contents of pattern regions only. To read a MIDI region the tool converts it to a pattern, reads every step with its pitch, velocity and offset from the grid, and undoes the conversion. Eight bars take two to three seconds. Two notes of one pitch within the same sixteenth could be told as one.

Notes that overlap can be merged by the conversion, or Logic asks because some of them do not fit into a pattern. An operation answers that question with Cancel, again if Logic 11 puts the same one a second time, takes back what Logic did all the same, and says the notes could not be read: a proof needs all of them. `logic_remote_notes`, which reads the notes of a track without changing anything, goes on instead and marks the list with `complete=false`.

## Try a mix

> Turn the bass down 2 dB from its current level. Leave the rest of the mix alone.

Read `logic_remote_state` with `section="mixer"`. Use the track UUID and an absolute fader level. For a bass at −4 dB the request is

```json
{"tracks": ["…"], "steps": [{"do": "volume", "db": -6}]}
```

The preview includes `mixer_before` for the requested controls. A null means that Logic has no current reading for that control. Previewing leaves the selection alone. Moving a reported target invalidates the preview. Use a fresh preview if the musician moves it. The agent can handle preview and apply within one request.

## How the mixer is put back

Logic shows its remote eleven strips at a time, and they follow the selected track. A step selects the track, finds its strip by the track number and sets the control. These changes made no entry in the Undo menu, so the tool remembers the old value and sets it again when the operation is taken back. Explicit take-back checks for intervening moves before it starts. Automatic recovery stops if it encounters a different manual setting. Check `warning` and `restored` for a partially recovered pass. Disconnecting ends the opportunity to take back that operation. Points of track automation can move a fader again during playback.

## What Logic does behind a key command

Seen live on Logic Pro 11.1.2, and the reason for the rules above:

- A command can be taken and do nothing because another area of the window has the focus. The tool turns through the areas until the effect shows.
- Paste after a Copy that was refused left "Undo Paste" in the menu and pasted nothing. The name of an action proves nothing by itself.
- Regions copied from two tracks were pasted onto those same tracks, on top of the originals. The count was right and the result wrong.
- Quantize made an audio region of 87 bars three bars longer. Audio is refused unless `audio=true`, and the result is then reported as not proven.
- Transpose sets a region parameter. The notes show it only after the parameters are applied, so the tool applies them, compares and undoes that.
- Two nudges in a row are one step to Undo.
- Audio keeps its length in seconds. In a project with tempo changes a region that was moved has a slightly different length in ticks, so a move allows it a hundredth.
- Select All selects every region of the project while the tracks have the focus, and the next command acts on all of them. For notes make sure first that the piano roll has it.
- While Logic asks something it does nothing else, Undo included, and it may take no new connection.
- Cancel can mean something else than nothing: regions were converted to patterns after it.
- Some questions have no Cancel, "Shorten, Delete, Keep" for one. The tool does not choose there: the question stays open for `logic_remote_answer`.

## How far this goes

A sorting of the 2003 commands of Logic 11.1.2 by name and group, a forecast and not a test of each:

| What could prove the result over the network | Commands |
| --- | --- |
| Regions, selection, playhead, tracks or markers | 407 |
| Notes and pattern steps | 102 |
| Mixer strips: mute, solo, record enable, automation mode, inserts, sends | 25, of which 13 were seen live |
| Entering notes step by step in the piano roll, read back as notes | 49, of which 9 were seen live |
| Only the name in the Undo menu, or nothing | 549 |
| Belongs to an editor of its own: Score, Audio File, Sampler and others. Sorted by name only, none tried | 413 |
| Views and tools, no change to the project | 419 |
| Dialogs and files | 39 |

## Limits

- Logic 11 only. 10.6.2 does not tell its remote about regions.
- Playback has to be stopped. The project needs one time signature for `bars`.
- An operation uses up the Redo history. Logic may save the project automatically in the middle of one.
- Drum tracks may be set to No Transpose: the tool notices and takes the step back.
- The MIDI channel and the articulation of a note are not in what is read back, and its length comes to within a few ticks.
- Region gain, fades, colors and automation points are not in the set: no way to read them back has been found here.
- Splitting MIDI by pitch creates tracks Logic does not report to its remote, so it is left out as well.

## What was checked

On 23 December 2026 against Logic Pro 11.1.2 on another Mac: copying drums and quantizing the copy five times out of five, 113 notes read back each time; transposition by -12 and -13 on a bass part; triplets; moving, shortening, repeating, looping, deleting and markers; parts of three vocal tracks at once. Every operation was taken back and the project compared with its state before. `Tests/operations.py` runs the same rules against a stand-in that has the habits listed above.

The mixer steps were run the same day on copies of two tracks, one of them outside the first eleven strips: volume from -40 to 6 dB, pan from -64 to 63, mute and solo, 15 changes in all. Everything was put back, and the faders of all tracks compared. A question that came up during an operation was answered by the tool, and the operation taken back. Notes were also read with the piano roll open and in focus.
