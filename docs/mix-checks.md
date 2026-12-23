# Mix workflow checks

A [roadmap](../roadmap.json) entry can cite a file test, a controlled trial or a session report. This report covers a local 19-track band recording in Logic Pro X 10.6.2. The engineer used the FTMI tools and a project-specific macOS Accessibility helper. Several decisions were made by ear. These checks cover the stated workflow on this session. They do not establish unattended operation on other projects.

## Source map

The session kept seven drum tracks, three bass performances, four guitars, two keyboards and three voices. The two kick microphones stayed separate. A bowed bass, plucked upright and electric bass retained their individual timing. The prepared project contained 19 matching PCM sources. The saved arrangement retained those 19 children and five group tracks after processing.

## Audit

The [timecoded audit](roadmap.md#timecoded-audit) ran on both a recorded multitrack and separated stem sets. One flagged drum pair lost 9.1 dB against the sum of separate powers in the 40–120 Hz band over 100 ms. At the same instant, the complete first mix lost about 0.02 dB in that band on mono fold-down. We left the microphone timing and polarity alone. The development build also exercised the detector on short synthetic files with known defects.

## Balance

The flat render used centered panning and a common trim. The first pass changed faders, pans and region gain, leaving EQ and compression for the next pass. Both prints were 48 kHz stereo, 24-bit PCM. The first mix measured −23.0 LUFS integrated and −3.0 dBTP. Six matched passages covered quiet sections, the band entrance and the last chorus.

## Routing

A separate copy of the first mix routed all 19 children through five unity-gain summing stacks. The helper created the groups. We checked each child output against the receiving input and each parent output against Stereo Out. Before adding effects we compared the routing-only bounce with the first mix using [a PCM null check](roadmap.md#compare-dry-renders). Across 13,835,748 stereo frames, zero samples differed. This check depends on deterministic renders.

## Processing

The pass used 13 Channel EQs, eight Compressors and two ChromaVerbs. The renamed strip check distinguished track headers from channel names. The local MCP adjusted the drum compressor blend to 72% and the vocal compressor output to +1.5 dB. We verified settings by reading the editors again. Stack creation, some insert operations, EQ and reverb settings, Auto Gain and native bounce used the helper. The Remote protocol alone was not exercised for those controls.

The processed print measured −24.2 LUFS integrated and −3.8 dBTP. The six [matched pairs](../skills/daw-workflows/references/tools.md#compare-two-renders) agreed within 0.1 LU at the displayed precision. In the last chorus the low end was lighter. Before keeping a similar change on another song, listen to the bass and keyboard together at equal levels.

The recording, private listening pages and working projects stay outside this repository.

## Logic Remote

The network mixing trial used a development build on Logic Pro 11.1.2. The inventory read 108 plug-ins across 20 types. The test covered parameter changes, inserts, presets, routing, sends and stacks. After undo or explicit restoration, visible plug-in settings, routing, sends and faders matched the initial state across 27 strips.

The Logic Pro X 10.6.2 trial read 23 plug-ins and compared them with an earlier Accessibility inventory. Five parameter changes were made and restored. The trial did not cover routing edits, stacks or third-party Audio Units on that version.

See the [verification steps](roadmap.md#logic-remote-checks) before trying a different build or session.
