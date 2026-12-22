# Try a sound and check the notes

> Render bars 4–7 of the Gulyayu bass through the installed electric bass patches. Compare them with the same phrase in the isolated bass recording. Keep the best three WAVs. Leave my Logic project alone.

The sampler tools work with Logic closed. The Event List tools read an open Logic project. Build both with the [local server](README.md#set-up). For a tool with a preview, first omit `apply`. Review the result, then repeat the exact authorized arguments with the returned `token` and `apply=true`. Changing an input requires another preview. Audio and project files stay on the Mac. The MCP client receives paths and analysis.

## Find and render a patch

1. Call `logic_notes` with the absolute path to the [original MIDI](../../examples/gulyayu/midi/original/band.mid). File track 1 contains the bass. Ticks start at zero. Bars 4–7 at 960 PPQ in 4/4 run from 11520 through 26879.
2. Run `logic_sampler_inventory(query="bass electric")`. Each search term can match the patch name, bank, folder or ID. Browse in pages with `offset` and `limit`. Copy the actual `exs:…` IDs from this Mac. The GM bank, when present, provides `gm:0` through `gm:127` and `gm:drums`. Discovery lists installed patch files. Samples can still be missing.
3. Preview `logic_render_offline` with a single ID. The example uses GM fingered bass.

```json
{
  "clip": {"path": "/absolute/path/to/band.mid", "track": 1, "start": 11520, "end": 26880},
  "preset": "gm:33",
  "reverb": 6,
  "shelf_db": 1.5,
  "tail": 1
}
```

`clip.end` is exclusive. Omit both bounds for a whole part. FTMI follows the MIDI tempo map unless `clip.bpm` overrides it. The selected track must contain notes. One sounding note per key is supported. Notes held across the left boundary restart. Notes cut by the right boundary release there. CC, program changes, bends, region parameters and the Logic insert chain are outside this renderer.

The Apple Sampler helper loads a local factory EXS or the macOS GM bank in a separate process. Optional effects are a 3.2 kHz high shelf in dB and a medium hall wet percentage. Tails are measured in seconds. Use 0.1–600 seconds including the tail. The helper applies constant gain to keep peaks below full scale, checks the stereo 44.1 kHz 16-bit PCM WAV and returns `take.path` under `~/Music/FTMI/Takes/`. Every render uses a fresh directory. A successful render establishes that the patch produced audio during the take. It cannot guarantee that every key has samples.

## Match a reference

Use the same `clip` and the [isolated bass](../../examples/gulyayu/audio/suno-bass.mp3). Preview `logic_match_instrument`. The following example runs with GM alone. Substitute or add locally discovered EXS IDs.

```json
{
  "clip": {"path": "/absolute/path/to/band.mid", "track": 1, "start": 11520, "end": 26880},
  "presets": ["gm:33", "gm:34", "gm:35", "gm:38"],
  "reference": "/absolute/path/to/suno-bass.mp3",
  "reference_start": 9,
  "keep": 3
}
```

- Use 2–32 distinct IDs and up to 24 seconds of matched music. Choose the reference offset in seconds. The helper reads local WAV, AIFF, MP3 and M4A formats decodable by AVAudioFile, mono or stereo at 16–192 kHz. A dry isolated phrase works best. Match register, notes and timing yourself.
- Each candidate uses the same MIDI and dry settings. The score compares relative energy in five bands, sustain and crest factor. Higher scores indicate closer matches within this set. A narrow `margin` calls for listening to both finalists. The score is a heuristic and cannot identify the original instrument with certainty.
- Check `failures` and `all_rendered` before reporting a winner. A partial ranking covers only successful renders. Fewer than two usable takes yields no winner. The top 1–8 WAVs remain available at `ranked[].path`. Source MIDI, reference and preset files are checked against the preview. External sample libraries can change independently.

## Verify a MIDI region against a file

> Compare the selected bass region with MIDI track 1. List any changes to timing, velocity, pitch, channel and note length. Check controllers too. Don't select notes or save the project.

Start with `logic_session` and `logic_tracks`. Stop playback and recording. Show the Inspector, hide automation, select a single MIDI region on its track, then open **List Editors → Event**. Confirm the region name and item count. A project-level list of regions is a different view. Enable Notes, use musical position and length columns and turn on Controller and Progr. Change for the optional control check. See [Apple's Event List guide](https://support.apple.com/en-ge/guide/logicpro/lgcp21586f37/mac).

1. Use `logic_regions` to copy the exact description. Preview `logic_event_list` with `strip` and `region`. This reads only visible rows. `complete=false` is expected at preview. A confirmed call reads the entire table twice, then returns a slice with zero-based `offset` and `limit` up to 100. `status_counts` covers all rows read. A new confirmed page request scans again.
2. To compare the entire region directly, preview `logic_verify_region` instead. Use real names and the absolute MIDI path.

```json
{
  "strip": {"window":"Band - Tracks","number":19,"name":"Bass"},
  "region": "Bass take",
  "path": "/absolute/path/to/band.mid",
  "track": 1,
  "meter": "4/4",
  "division": 16,
  "include_controls": true
}
```

3. Check the target. Confirm with its own token. Leave the list idle until the scan finishes. FTMI scrolls the existing Event table through Accessibility. It compares overlapping pages and checks the same region, track, event count, filters, selection and two complete passes. It attempts to restore the viewport and leaves selection untouched. It does not open editors or write events.
4. Require `complete`, `stable`, `view_restored` and `verified`. Inspect `matched`, `missing`, `unexpected` and optional `controls`. Examples contain up to ten distinct discrepancies per direction with multiplicities. An interrupted or partial scan cannot verify a region. Recheck the visible state before another attempt.

The comparison uses exact integer ticks at 960 PPQ, MIDI tick zero mapped to the region start and a fixed project meter and display division supplied by the caller. A 16th-note division uses `division=16`. Notes are compared as a multiset including duplicate counts. Ordering at the same tick is ignored. Optional `include_controls` includes ordinary CC and Program Change events. Bends, aftertouch, note-off velocity, automation, region playback transformations and audible results are outside this comparison. Split overlapping unisons on the same MIDI channel first. Mixed meters, sub-tick timing, non-English layouts and alternate column modes are unsupported. The limit is 4,096 displayed events with a 68-second scan deadline. Large regions can time out earlier than that row limit.

## Local validation

On macOS 13.6.5 with English Logic Pro X 10.6.2, a copy of Gulyayu produced the following results. These are examples from one installation.

| Check | Observed |
| --- | --- |
| Factory catalog | 1,102 EXS entries and 129 GM choices |
| Offline audio | GM drums and an EXS bass rendered through MCP with reverb and high shelf |
| Control reference | Prog Rock Bass ranked first among ten candidates for its dry render and first among four for a different processed phrase |
| Isolated Suno bass | All ten candidates rendered. The top three were Prog Rock Bass, GM 33 Bass Fingered and Subby Bass |
| Heavy bass region, notes only | All 532 notes matched. Altering one velocity in a separate file produced 531 matches, one missing note and one unexpected note |
| Same part including controls | 532 notes, CC 7, 10 and 91 and a Program Change matched. Both scans agreed and the viewport returned to its original position |

The offline Apple Sampler and independent Event List checks were inspired by [MongLong0214/logic-pro-mcp](https://github.com/MongLong0214/logic-pro-mcp/tree/46f13bae69bc9d456af7e4170ecf8feabcec8a9b). FTMI implements them locally with its own Swift helpers and Python MCP tools.
