# Operations that prove themselves

`logic_remote_operation` does a musical job of several steps in Logic 11 over the [network](NETWORK.md). It says beforehand what the arrangement will look like and compares it with what Logic shows after every step: region by region, track by track and, for MIDI, note by note. If one step differs, all of it is undone.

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

`verified=true` means compared and found right. `stopped` says why an operation ended, and `restored` whether the project is as it was.

## How notes are read

Logic tells its remote the contents of pattern regions only. To read a MIDI region the tool converts it to a pattern, reads every step with its pitch, velocity and offset from the grid, and undoes the conversion. Eight bars take two to three seconds. Two notes of one pitch within the same sixteenth could be told as one.

## What Logic does behind a key command

Seen live on Logic Pro 11.1.2, and the reason for the rules above:

- A command can be taken and do nothing because another area of the window has the focus. The tool turns through the areas until the effect shows.
- Paste after a Copy that was refused left "Undo Paste" in the menu and pasted nothing. The name of an action proves nothing by itself.
- Regions copied from two tracks were pasted onto those same tracks, on top of the originals. The count was right and the result wrong.
- Quantize made an audio region of 87 bars three bars longer. Audio is refused unless `audio=true`, and the result is then reported as not proven.
- Transpose sets a region parameter. The notes show it only after the parameters are applied, so the tool applies them, compares and undoes that.
- Two nudges in a row are one step to Undo.

## How far this goes

A sorting of the 2003 commands of Logic 11.1.2 by name and group, a forecast and not a test of each:

| What could prove the result over the network | Commands |
| --- | --- |
| Regions, selection, playhead, tracks or markers | 407 |
| Notes and pattern steps | 102 |
| Only the name in the Undo menu, or nothing | 574 |
| Needs an editor of its own open: Score, Audio File, Sampler and others | 462 |
| Views and tools, no change to the project | 419 |
| Dialogs and files | 39 |

## Limits

- Logic 11 only. 10.6.2 does not tell its remote about regions.
- Playback has to be stopped. The project needs one time signature for `bars`.
- An operation uses up the Redo history. Logic may save the project automatically in the middle of one.
- Drum tracks may be set to No Transpose: the tool notices and takes the step back.
- Mute, gain, fades, colors and automation are not in the set, because their result cannot be read back here.
- Splitting MIDI by pitch creates tracks Logic does not report to its remote, so it is left out as well.

## What was checked

On 23 December 2026 against Logic Pro 11.1.2 on another Mac: copying drums and quantizing the copy five times out of five, 113 notes read back each time; transposition by -12 and -13 on a bass part; triplets; moving, shortening, repeating, looping, deleting and markers; parts of three vocal tracks at once. Every operation was taken back and the project compared with its state before. `Tests/operations.py` runs the same rules against a stand-in that has the habits listed above.
