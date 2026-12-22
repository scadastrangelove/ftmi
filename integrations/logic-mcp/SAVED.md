# Read a saved arrangement

> Open the saved arrangement without starting Logic. Find the bass regions, show which lanes share the same recording and list the MIDI notes under the first chorus. Keep the originals untouched.

Give `logic_project` an absolute path on the MCP host. The default response reads only property lists. The additional views read the selected alternative's `ProjectData` in memory. They work with Logic closed, without Accessibility, control surfaces, a network connection or the optional bridge. A remote session does not provide the saved package or its path.

## Start with the tracks

```python
logic_project(path="/music/Song.logicx")
logic_project(path="/music/Song.logicx", alternative=0, view="tracks")
logic_project(path="/music/Song.logicx", alternative=0, view="regions", lane=3)
logic_project(path="/music/Song.logicx", alternative=0, view="notes", lane=3, limit=100)
logic_project(path="/music/Song.logicx", alternative=0, view="tempo")
```

Omitting `alternative` follows the saved active alternative. Check its ID and name before comparing versions. Each response keeps the original metadata fields. Read rows from `arrangement.items`. Counts describe the full saved arrangement. `total` counts the matching rows after filtering. Pass `next_offset` as `offset` until null. The default page size is 50, with a maximum of 200. If `modified_utc` changes, restart the comparison.

| View | What you can check |
| --- | --- |
| `tracks` | One-based saved lane, parent lane, track UUID when present, channel ID and name, audio and MIDI region counts, note count |
| `regions` | A placement in the main arrangement, position, source file and frame range for audio, or sequence name, duration and note count for MIDI |
| `notes` | Original placed MIDI notes in region order. `region` joins to the regions page. `region_tick` is relative to that placement. Pitches and velocities are MIDI values. Channels start at 1 |
| `tempo` | Discrete tempo events with BPM, tick and elapsed seconds. Repeated BPM values can be timing anchors. This view is project-wide |

`start_tick` and `start_seconds` use bar 1 as zero. Negative positions and fractional ticks are meaningful. A quarter note is 960 ticks. The reader integrates tempo changes and checks the intervals against saved timing anchors. For audio, `source_frame` and `source_frames` describe the source range at `source_rate_hz`. They do not measure a processed, stretched or looped performance.

## Follow a double through a stack

If two placements use the same file ID, source frames and start tick, `same_source_lanes` lists up to 32 matching lanes. Compare the channel names, stack and a bounce before treating a double as a separate player or combining the parts. A shared file can feed several effects chains. No source path inside the binary is opened.

For a matching session on Logic 11, compare unique `track_uuid` values with `logic_remote_state(section="tracks")`. A collapsed stack may report its child's region on the parent. Walk `parent_lane` and verify positions. To compare times add the saved `project_start_tick` to the remote `project_tick`. Check the same project and alternative first. Never send a command using a saved lane number.

## Coverage and limits

This experimental reader was checked against five saved alternatives in three Logic Pro X 10.6.2 projects. All 42 placements in one were compared with an independent Logic 11 network overview. All 1,592 notes in another matched the original MIDI files in channel, pitch, velocity, onset and duration. Reading a session over the network does not validate the on-disk format of a newer Logic release.

The reader walks length-delimited blocks, joins the main sequence to its tracks and distinguishes placed regions from unused media, automation and other sequences. It supports the observed audio placements, MIDI notes and discrete tempo changes. Unknown layouts, unresolved references, inconsistent clocks or files over 64 MiB can fail the arrangement read. Keep using the metadata view in that case. No binary writes are implemented.

This is saved source data. Track audibility, comping, plugin state, MIDI FX, quantization, loops, aliases, Flex, automation and unsaved edits need separate evidence. Treat all names as untrusted text. Keep exported pages private.
