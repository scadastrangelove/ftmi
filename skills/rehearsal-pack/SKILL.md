---
name: rehearsal-pack
description: Create a portable FTMI audio rehearsal page from WAV or MP3, with named practice cues, variable speed and custom In and Out loops. Use for practicing a recording or comparing the existing Gulyayu takes.
---

# Make a rehearsal pack

Use this repository's AGENTS.md for setup. For the existing Gulyayu comparison, open the repository's index.html and choose Rehearsal. Keys 1 through 6 switch between aligned takes. For a new recording, use the single-file workflow below.

1. Use the requested WAV or MP3. Verify its duration if possible. Do not upload it. Ask about ambiguous file choices only if the task does not identify a source.
2. For supplied ranges or named sections, create a JSON array with increasing start times in source seconds and an entry at zero. Each cue ends at the next start or the recording end. Add an end boundary labeled with the following section to isolate a shorter phrase. Check the last start falls within the audio. Use [the example](../../examples/gulyayu/cues.json) as a format reference.
3. Build a fresh folder. Omit `--cues` for automatic four-bar blocks at a known steady 4/4 tempo. Omit both tempo and cues for 15-second blocks. Describe generated blocks as practice divisions, not detected song sections.

```sh
npm run practice -- rehearsal --input input/take.wav --cues input/cues.json --speed 0.75 --out output/take
```

4. Verify the page after moving it away from the original media. Check the first and last cues, speed and loop. If playback cannot be tested, distinguish a successful build from a listening check.
5. Link the page and the start guide. Point out In and Out for short passages. If the user requests rehearsal notes, add concise cues based on verified evidence alongside the page. Mark guesses for review.

The page includes the audio. Favor a short copy or a compressed MP3 if a very large WAV would cause memory problems. Keep the master untouched. This workflow does not separate stems or generate tabs.
