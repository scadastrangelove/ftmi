---
name: build-reaper
description: Build a portable REAPER .rpp from a kit, MIDI or recordings. Inspect live sessions, assign Apple GM or request a native render.
---

# REAPER

For quiet work use file-only `build`. Add `--gm` for a FluidSynth listening copy. Neither launches REAPER. For transcription or uncertain player assignments start with [rehearsal-pack](../rehearsal-pack/SKILL.md).

## Make the session

From the FTMI root with Node 20+, choose one command and a fresh destination.

```sh
npm run reaper -- build --kit output/opening --out output/session
npm run reaper -- build --midi input/band.mid --audio input/A.wav --audio input/B.mp3 --play 1 --out output/comparison
```

- Confirm edit, downbeat, meter, tempo map and end. A kit uses `draft.json`, `band.mid` and the recording offset. Standalone files start at zero. Audio alone gets a placeholder 120 BPM. Keep sources available until copied.
- Repeat `--audio` for aligned references. `--play` is one-based and defaults to 1. The optional GM guide comes last. Its WAV includes release time, trimmed to the MIDI end inside REAPER.
- MIDI starts muted without instruments. Type 0 stays one track. Preserve originals for unsupported metadata. Convert SysEx or SMPTE separately. Program changes can reset patches.
- Check `session.json` against part counts, mutes, first and last notes and solo transitions. Compare one reference at a time. Mute audio before auditioning assigned instruments. Report what you actually heard.
- Link `Practice.rpp`, `session.json` and any guide. Move the folder together. **Media includes complete recordings**, even for an excerpt.

## Only for requested DAW work

- [Inventory or Apple GM](references/actions.md) in a verified open tab.
- [REAPER MCP](../../integrations/reaper-mcp/README.md#connect-an-existing-reaper-session-deliberately) for live edits. Confirm project path and transport. Use full-chunk snapshots for items. Index-only recall after reordering can affect another track. The [trial](../../integrations/reaper-mcp/README.md#run-the-mcp-comparison) uses a synthetic project and can take focus.
- [Native macOS render](references/render.md) only when windows are acceptable. A plug-in scan can interrupt the desktop.
