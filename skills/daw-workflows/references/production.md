# Arrangement, sound and reconstruction

## rebuild

**Bring a separated multitrack back to life, including Suno, Demucs, remixes and archival material.**

Establish the goal. Is the musician keeping a production they love, rescuing one part, making a playable arrangement or rebuilding a mix? Mark the irreducible hook. Ask only if that choice would change the work. For a live multitrack with independent microphones, start with [session prep](session.md#prepare).

1. **Reconstruct the starting point.** Keep the approved stereo mix as a switchable reference outside the stem sum. [Map](moves.md#map) full mixes, submixes, complementary splits, isolated parts, alternate separations and extracted MIDI. [Align](moves.md#clock) the same edit, including tempo drift. Compare one complete stem set at its intended gains with the mix. Preserve common origin and relative levels. Do not normalize individual stems or play the full mix under its own parts by default.
2. **Locate the fault.** [Listen](moves.md#listen) to an exposed decay, a crowded hook and a transition. Does the artifact exist in the source mix, appear only after splitting, or arise when processing or summing? Mute the suspected channel and listen for the missing part still present in other stems. A difference signal can contain mastering or ambience as well as separation residue.
3. **Choose by passage.** If the full mix already works, try [section dynamics](production.md#dynamics) or keep it intact. If a single source is broken, compare a broader group, an alternative separation and a local repair. Test a new separation together with its matching complement before mixing outputs from different methods. Check for holes and duplicate remnants on neighboring tracks. Crossfade at a musical boundary and confirm [mono](moves.md#mono-check).
4. **Escalate only where it helps.** Stable beat, damaged kit → [trigger or split](rhythm.md#drum-split). Swirling cymbals → [keep room and rebuild selected hits](rhythm.md#cymbals). Unsteady fundamental → [try a MIDI body](rhythm.md#bass-body). Strong vocal with noisy edges → [local repair](repair.md#clicks). Weak instrumental → [replace a phrase](production.md#replace). Stop when a small fix wins in the full arrangement.
5. [Compare](moves.md#compare) the original mix, best coherent stem sum and revised passage. Confirm that the hook, bass weight, consonants, groove and decay survive. Only extend a successful approach to similar passages. Keep an untouched fallback for every exception.

**Return** a per-part decision sheet with section, source, audible fault, chosen action, uncertainty and audition point. Actions can be keep, repair, alternate split, reinforce, replace or replay. Include a reversible listening comparison when requested and feasible. If only the stereo file is available, state the limits of isolated edits.

**Suno example.** The chorus is good but a hi-hat smears in the break. Check the same moment in the download and in each stem set. If only the isolated hats sound bad, keep the original kit. If the break itself fails, replace that pattern on a copy and listen through the next crash. Treat supplied MIDI as a draft until checked. A tempo-locked export and an unwarped download may follow different clocks.

## synth-match

**Find a similar synth sound or recreate a patch from a recording.**

[Listen](moves.md#listen) for the exposed attack, sustained body and release. Pick a second phrase in another register. Describe the musical role, octave, envelope, brightness movement, noise, pitch movement, stereo motion and space. If only a finished mix exists, note which traits could belong to another instrument or return.

1. Prepare the [same phrase](moves.md#notes) for each candidate, matching pitch, length, velocity, bends and articulation where supported. Include a short note, sustained note and natural gap where possible.
2. Search available patches by role and behavior. Compare dry candidates first when the target allows it. Existing WAVs, accessible instruments and a sampler bank are different search spaces. Report which was actually searched. Never imply that a sampler search covered every installed synth.
3. For synthesis, match pitch, oscillator family and amp envelope first. Then try filter shape and movement, glide, modulation and unison. Add distortion, delay and space last. If the motion cannot be reproduced, compare a short authorized sample or a replay with the right gesture.
4. Rank a shortlist using the envelope and relative bands when available. [Level-match](moves.md#compare) the finalists, switch them under the arrangement, then check the second phrase. Keep the one that performs the role. A close spectrum on one note may hide a slow attack or wrong key tracking.

**Return** a few labeled examples with instrument and patch IDs, MIDI range, changes, audible differences and any failed or unavailable sounds. Distinguish a similar timbre from identifying the original preset.

## guitars

**Separate a guitar double from a reamp, rescue a riff or recover a buried solo.**

[Map](moves.md#map) dry and amp channels, stacks and returns. Compare attacks, bends, tuning and endings. Common timing and media may indicate several treatments of one player. Independent timing often gives a real double its width. [Test the sum](moves.md#mono-check) before aligning anything.

Listen across fills for an upper line over a low pattern. If a second sound follows the same player, balance the treatments together. If the high phrase is independent, ride it against the rhythm. Resolve the player's role before collapsing layers or producing notation. Keep a dry DI for tone experiments. Do not assume a distorted print can be turned back into a clean DI.

For a smeared chug, compare a bounded edit, a different amp path if a DI exists, and a [short replay](production.md#replace). Avoid hard panning two identical copies as a substitute for a double.

**Return** a player/source map, protected fills and the [comparison](moves.md#compare) in the dense passage and its release. Confirm that the riff and lead remain distinguishable.

## replace

**Should I repair this part, sample it, rewrite it as MIDI or play it again?**

Identify one phrase with both a typical note and the hardest articulation. [Listen](moves.md#listen) for what makes it recognizable. Check whether it remains audible in other stems when muted.

- Local damage with a good performance → [repair the event](moves.md#edit) or borrow an unspoiled repeated phrase with matching harmony.
- Usable attack, damaged body → [reinforce one component](moves.md#layer) while preserving expression.
- Clear rhythm and pitch, poor timbre → verify [MIDI](moves.md#notes) and audition [a replacement sound](production.md#synth-match).
- Signature sound and clean isolated events → use permitted one-shots or multisamples with tails, tuning and articulation variations.
- Uncertain polyphony, breaths, bends or pick noise carrying the emotion → record a new phrase or prepare a performance guide with count-in, cues and the unresolved gestures.

**Return** the original and one credible alternative in context. [Compare](moves.md#compare) at a boundary and where other stems leak the old part. If none wins, retain the source and identify the remaining problem.

## dynamics

**The song is flat, overcompressed or loses impact at the chorus.**

[Listen](moves.md#listen) from before the transition through the hook. Separate missing attack on individual hits, uneven phrases and missing contrast between sections. Check whether the loss occurs before the mix bus or only after limiting. Listen to the verse immediately after the chorus too.

- If the original mix feels good, keep a control version. Try a single phrase ride or a small reduction in the run-up before boosting the chorus.
- If the arrangement is dense throughout, test a rest, shorter sustain, thinner verse or a delayed backing entrance. With a fixed arrangement, try automation of a supporting part or effect rather than rewriting the section.
- If only hits are dull, inspect the compressor attack and release. [Shape the envelope](moves.md#envelope) or add a controlled attack layer. Check whether added snap emphasizes extraction noise.
- If only a limited stereo print exists, aim for a more convincing contrast. Expansion cannot determine the original lost peaks. Compare against doing nothing before committing.

**Return** a [matched transition](moves.md#compare) with a single listening gain across both sections. Check transient clarity, lead audibility and the intended change in energy. Reject louder variants that simply drive the limiter harder.
