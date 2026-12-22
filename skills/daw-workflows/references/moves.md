# Operations

These small checks can be performed in the current DAW or on local files. Record only the evidence needed for the decision. Tool availability is in [execution options](tools.md).

## map

Identify the musical source behind each lane.

Record stable source ID, label, parent, audible range, channel layout, output, sends, mute and treatment where observable. Distinguish take, mic, reamp, double, wet return, submix, sidechain key and guide. Match common media by source range and placement. A different name, identical waveform or shared file alone cannot establish the intended number of players. Keep unknowns separate.

## clock

Check the timeline against three landmarks.

Pick a clear onset near the first downbeat, another after a transition and one near the end. Measure signed offsets to the same events in the guide. Similar offsets suggest a fixed shift. Growing offsets suggest a rate, tempo or stretch issue. A jump suggests an edit. Verify a fourth onset after correction. Record project position and source time separately. Preserve preroll, count-ins and intentional groove.

## listen

Build a repeatable comparison passage.

Take a few bars around the defect with enough lead-in for bus processing and enough tail for releases. Include a comparable passage without the problem. Listen to the full mix first, the suspected part alone, the interacting pair and the full mix again. Use the same monitoring path. Log the event, timestamp, context and which mute or bypass made it appear or disappear.

## compare

Make an A/B that can lose.

Save A. Make B with one meaningful change. Render or switch the same range, bus path, lead-in and tails. Trim **monitoring copies** by fixed gain so comparable active phrases have similar perceived level. A loudness meter over the same passage is a starting point. Keep headroom and avoid peak normalization as the loudness test. For a dynamics change use one offset across the whole passage so the verse-to-chorus contrast survives. Switch blind when practical. Confirm on another passage and at low playback level. Keep A if the benefit vanishes or comes at an unacceptable musical cost.

For two aligned renders use `npm run --silent daw -- compare A.wav B.wav --start 48 --end 60 --out output/chorus` with FFmpeg installed. Add `--b-start 50` if B has two seconds of extra count-in.

## mono-check

Separate stereo cancellation from a balance change.

Use one level-compensated mono fold-down, then compare left, right and stereo at similar apparent level. If a part disappears, bypass widening and parallel paths one at a time. For two versions of the same event, audition polarity reversal on a copy and inspect the arrival time at several hits. Restore the original if one note improves while another gets thinner. A correlation reading alone cannot identify the cause.

## route

Trace the path from a track to the listener.

On a copy, follow source → inserts → output bus → mix bus. Note pre/post-fader sends, returns, sidechain-only paths and master processing. Check one source at a time, then the whole family. A folder may only organize tracks. A bus changes the audio path. Verify one intended dry path, the intended parallel paths and no feedback. Confirm that mute, solo and fader changes affect the expected destinations. Restore audition states.

## edit

Repair a bounded event on a duplicate.

Mark the smallest affected range. Listen for an edit discontinuity and compare both sides. Try a short fade or crossfade on a splice, a local gain dip on an isolated noise, or a matched alternate take under a sustained note. Link stereo and multi-mic edits where needed. Keep handles. Listen across both boundaries at normal speed and through the downstream compressor. Undo if the cure makes a hole or blunts the attack.

## band

Test a suspected frequency problem.

Locate a repeated audible moment. Compare a clean moment, several pitches and the surrounding arrangement. Look for a persistent line or a moving harmonic. Audition a modest temporary cut, compensate output level and bypass. Use the narrowest time and frequency range that fixes the complaint. Inspect what is removed if a difference monitor exists. Reject cuts that remove a note, the vowel, the pick or the room without improving the mix.

## detector

Make a silent key or an event list.

On a copy, filter for the desired transient and listen to the detector. Mark wanted hits and obvious non-hits including fills, quiet strokes and overlaps. Adjust threshold and retrigger spacing against both sets. Check for late hits, doubles, misses and bleed. Compare trigger and sound on the timeline, accounting for silence at the sample head. Keep the key out of the audible sum while confirming it still drives the processor. A usable key can sound awful in solo.

## envelope

Choose where gain should change in time.

For isolated events, ride clip gain or automation. For a repeating problem, listen to the sidechain or detector and watch gain reduction. Set attack against the leading edge and recovery against the next musical event. Check long notes, rests and the fastest passage. Match bypass loudness. If the detector responds to unrelated sources or pumps between notes, narrow it, automate only the problem area or remove it.

## notes

Make an editable performance from evidence.

Use native MIDI where present. Check pitch including octave, start, duration, dynamics, bends, pedal, rests and pickup against the recording. A detected pitch or onset is a candidate. Mark uncertain notes and polyphony. Preserve expressive offsets and phrase endings. Play the draft through a plain sound, listen with the source muted and then in context. Save a separate MIDI take with its tempo map and origin.

## layer

Test a replacement alongside the original.

Keep three states when relevant — original, replacement alone and a blend. Decide which element owns the attack, sustain, low end and tail. Remove or lower the displaced component before adding its substitute. Check the crossover, timing and polarity in context at several notes. Mute each layer in turn. Remove any layer that only adds level, doubles a transient or destabilizes mono.

## print

Prove the handoff works.

Export into a fresh location with the agreed range, rate, channel layout, naming and bus treatment. Include actual starts, tails and any tempo information the recipient needs. Reimport to an empty session or equivalent isolated timeline. Check start and end sync, clipping, channel swaps, missing parts, effects returns and alignment. Document intentional differences from the reference and the route back to the untouched source.
