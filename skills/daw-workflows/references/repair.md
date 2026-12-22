# Diagnose and repair

## noise

**Find hum, hiss, room noise, distortion and accidental clicks.**

[Listen](moves.md#listen) to silence, a sustained sound and a loud passage. Compare the raw source, track output and mix bus. If the fault appears only after processing, bypass one stage at a time at similar level. If only a playback device crackles, check an offline print elsewhere before editing audio.

- A steady pitched tone across rests → check for mains-related harmonics or a sustained musical pitch. [Test a local band](moves.md#band) on the offending channel.
- A continuous noise floor → try automation in exposed gaps and preserve room continuity. Use a noise profile only from confirmed matching noise. If consonants smear or tails become watery, back off.
- Flattened peaks with audible breakup → locate the first clipped stage. Lowering a later fader will not reconstruct the source. Compare an alternate recording, a bounded repair or [a new performance](production.md#replace).
- Isolated impulses → [classify the events](repair.md#clicks). Continuous moving fizz → check [extracted stems](production.md#rebuild).

**Return** a ranked list of audible events with source ID, timestamp, candidate cause, confidence and a small [before/after](moves.md#compare). Separate measurements from confirmed distractions.

## clicks

**Remove lip smacks, mouth clicks, ticks and bad splices without losing consonants.**

[Locate](moves.md#listen) the event at normal speed and in a short loop. Compare neighboring channels, edit points, a repeated syllable and the drum pattern. Determine whether the event is in the source or appears at a cut. Repeated metallic textures over a long tail go to [cymbals](rhythm.md#cymbals).

- Splice or isolated digital tick → [edit locally](moves.md#edit). Try a short crossfade or interpolation on a duplicate. Never delete time from a synchronized track.
- Mouth noise between words → reduce that event with handles, leaving room tone. For one embedded in a vowel try a mouth de-click tool on the selection, audition the removed signal if available and keep the original if words leak into it.
- A sustained “s” or “sh” → [check sibilance](repair.md#sibilance). A pick, breath, rim hit or intentional mechanical tick may belong to the part.

**Return** a marked edit list with repaired and deliberately retained events. [Check](moves.md#compare) consonants, edit boundaries and the compressed vocal in the mix.

## sibilance

**De-ess a vocal that hisses or whistles on S and T sounds.**

[Listen](moves.md#listen) to the lead, doubles, cymbals and vocal return in turn. If the problem grows when backing vocals enter, compare their consonant timing and level. If it occurs only after a bright reverb, inspect its feed or return.

Use clip gain for exceptional syllables. For repeated bursts, audition a de-esser detector on the offending singer. [Find the band](moves.md#band) where the hiss separates from vowel brightness. [Set the envelope](moves.md#envelope) to release before the next vowel. Compare a band-limited reduction with a brief full-vocal dip. Check before and after vocal compression.

**Return** the affected layer and a matched example. Stop when words lose definition, the voice lisps or a cymbal starts driving the treatment.

## resonance

**Find ringing, harsh whistles, boomy notes or a boxy snare.**

Mark the time and pitch of at least two suspect events when possible. [Check the band](moves.md#band) in solo and context. A peak that tracks changing notes may be a musical harmonic. A fixed frequency may be a room mode, drum ring, filter, effect or mains tone. Check the source, return and another listening system.

For constant excess, compare a small static cut with bypass. For intermittent ringing, [limit the reduction](moves.md#envelope) to problem hits using dynamic EQ or automation. For a single note, try a bounded gain edit before touching the entire performance. For a mix that clears when a second source is muted, test [masking](repair.md#masking).

**Return** location, frequency range, triggering notes, the smallest useful intervention and a clean counterexample. Reject a flatter spectrum if the body, tuning or attack suffers.

## masking

**A muddy mix hides the lead under guitars even though each part sounds good alone.**

Use [pair listening](moves.md#listen) on a collision and a gap. Lower the competing part briefly. If the target stays unclear alone, inspect its tone, distortion or performance. If the collision only happens on certain notes, compare their durations and voicings.

Choose which sound should lead **at that instant**. Test a fader ride, pan or shorter release. With permission to rearrange, move a voicing or rest. For persistent overlap [test complementary EQ](moves.md#band) on the less important layer. For brief collisions [duck only during overlap](moves.md#envelope). Use [kick and bass](rhythm.md#kick-bass) for low-end pairs.

**Return** both sources, the collision time and the [comparison](moves.md#compare) with the target playing and resting. Similar spectra alone do not prove masking.

## vocal

**Keep the lead vocal present and even without crushing the performance.**

[Listen](moves.md#listen) to a soft phrase, a strong vowel and a fast lyric. Check if level varies before processing, only in the full arrangement, or mainly in the reverb tail. Resolve [mouth noises](repair.md#clicks) and [stacked sibilants](repair.md#sibilance) locally where distracting.

Try pre-compressor gain on exceptional words, modest [envelope control](moves.md#envelope) for repeated peaks, then post-processing fader rides for storytelling. If consonants vanish under the band, try moving the competitor. If the space washes out the next line, shorten or ride the send. For printed ambience compare a drier alternate before aggressive restoration.

**Return** two contrasting phrases at low playback level and a [matched check](moves.md#compare) through the full bus. Keep breaths, vowel shape and the intended change of intensity.

## space

**The reverb is muddy or the mix lacks depth.**

[Trace](moves.md#route) printed space, sends, returns and delays. Listen to the dry lead, the return alone and the next phrase. With a wet stem, compare a drier alternative before trying to remove the room.

If the leading edge is hidden, compare less send and a little pre-delay. If tails obscure the next line, shorten decay, filter the return where it clouds the arrangement or ride the send only on chosen endings. If the mix is too flat, place one supporting family farther back with early reflections and compare the focus of the lead. Check that ducking releases into gaps instead of exposing breathing noise.

**Return** a [matched comparison](moves.md#compare) spanning a line ending, the gap and the next entrance. Check for intelligibility, natural decay, mono stability and missing tails in any instrumental export.
