---
name: humanize-midi
description: Edit, quantize or humanize a MIDI file with FTMI MCP and compare takes through a Logic instrument.
---

# Shape a MIDI take

File work runs with Logic closed. Use [live Logic](../assist-logic/SKILL.md) for a Piano Roll or instrument. Obtain a MIDI export for file edits on a live region.

1. Inspect the absolute path with `logic_notes`. Check PPQ, tempo, meter, pickups and bar boundaries. File tracks start at 0, note indices at 1. Indices belong to this take only.
2. Keep A. Pick a representative phrase. Preserve intentional pushes, grace notes and accents. For [file operations](../../integrations/logic-mcp/MIDI.md#choose-a-file-operation) use `logic_quantize` at partial strength, seeded `logic_humanize` scaled to PPQ, or `logic_edit_notes` for individual events.
3. Preview with `apply=false`. Check range, changed counts, trimmed overlaps, sample events and fixed controllers or bends. For authorized edits repeat with `source.signature` and `apply=true`. Verify readback. Reinspect B before further edits. Return both paths, settings and log.
4. For requested [A/B capture](../../integrations/logic-mcp/MIDI.md#record-an-ab) use the same strip, tempo, tick range, lead-in, tail and gain. Preview each `phrase`, then apply with its own signature. Check target, gaps, timing and peak. Report inconclusive results. Leave the live region intact.
