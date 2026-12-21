---
name: humanize-midi
description: Use FTMI to inspect a Standard MIDI File, quantize a phrase, edit notes, vary timing, dynamics, lengths or chord spread, and compare the original and a new take through a Logic Pro instrument. Use for requests to loosen a programmed part, tighten a riff or hear a MIDI A/B.
---

# Shape a MIDI performance

Read the [MIDI guide](../../integrations/logic-mcp/MIDI.md) for tool arguments and a worked example. Use the local FTMI MCP. File work can run with Logic closed. For an open Piano Roll or an instrument, also follow [assist-logic](../assist-logic/SKILL.md).

## Find the phrase

1. Inspect the absolute file path with `logic_notes`. Check the note-bearing track, PPQ, tempo, meter, pickup and first downbeat. Resolve any uncertainty about bar numbers before editing. A file track is zero-based. Note indices start at one and belong to this exact take.
2. Keep the original as A. Identify the desired change and choose a short representative phrase. Listen for intentional pushes, grace notes, pickup notes, repeated pitches and accents. If the source is only a Logic region, request a MIDI export for file operations. Never equate live and file indices.
3. For tighter time use `logic_quantize` with partial strength. For a looser take use `logic_humanize` with a fixed seed. Scale timing to PPQ. Start small, for example 10 ticks at 960 PPQ and four velocity steps. Choose `bass` or `drums` for a rhythm section. Use `strum` only for a deliberate low-to-high spread. Use `logic_edit_notes` for isolated repairs.

## Make a take

Preview with `apply=false`. Report the range, selected and changed counts, trimmed overlaps and a few before/after events. Check for moved boundaries against fixed bends and controller events. With authorization repeat the same request with `source.signature` from the preview and `apply=true`. Require verified file readback. Keep the new path, change log and settings. Reinspect B before further edits.

## Hear the difference

For a requested A/B, use the same confirmed strip, tempo, tick range, lead-in, release tail and gain for both takes. Include enough room for early notes. Preview `logic_capture_audio` with each file as `phrase`, then use its own signature when applying. Inspect target, gaps, timing and peak. Discard inconclusive comparisons and say why. Offer A and B files with a brief musical observation grounded in the results. Keep exports local and leave the open region untouched.
