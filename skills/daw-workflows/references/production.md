# Arrangement, sound and reconstruction

## soundcheck

**Soundcheck a multitrack or finished track for artificial sound, stem QC, metallic notes, repeated phrases and changes after mastering.**

For pre-mix stem quality control, run `npm run --silent daw -- audit --stem-qc --input input/stems --reference input/original.wav --out output/stem-check`. Follow [the stem checklist](stem-qc.md) for reconstruction, bleed, sync, cancellation and repeated phrases. Omit the reference when unavailable. Separate source, split, routing and unresolved causes before handing a timestamp to Soundfix.

For synchronized parts, [map the active sources](moves.md#map) and [check timing](moves.md#clock) first. Run `npm run --silent daw -- contribution --input stems --out output/check --trials` and follow the [first-listen guide](first-listen.md). [Listen](moves.md#listen) to the sum, each relevant mute and the trial. Check the [mono fold](moves.md#mono-check) on a width change. Explain which part of the performance to protect and one reason to reject the edit.

Use the [local review script](review.md) with the final print and optionally an earlier mix or source renders. Compare the strongest cue and an intentional repeat. Return the timestamp, what you measured, what you heard and the smallest change worth trying. A musical loop or a matching stem does not establish a defect. If the change only appears after mastering, check the last processing stage before recommending a new performance. Keep the artist’s deliberate machine sound. Separate audible issues from provenance and distribution questions.

Use [matched playback](moves.md#compare) to audition a change. Keep either version when the evidence is inconclusive and state what remains uncertain.

## soundfix

**FTMI Soundfix · Repair a flagged passage in the multitrack. Use Neurofix for AI-generated audio and separation artifacts.**

For a split, use the [stem checklist](stem-qc.md) to identify what the original already contains. Confirm the audible issue on a mute or alternate before processing a whole instrument.

Start from an existing Soundcheck cue or a musician's timestamp. Take the audible problem, the affected track or group, the source clock and the detail to preserve. Clarify only missing information that changes the edit. For a live recording use the relevant [repair](repair.md#clicks), [vocal](repair.md#vocal) or [rhythm](rhythm.md#kick-bass) recipe. For generated audio use the Neurofix table below. If a whole stem set needs sorting first, use [rebuild](production.md#rebuild).

1. Confirm the [active take and returns](moves.md#map) and [translate the time](moves.md#clock) into the arrangement. Save an editable alternative. Leave the master path identical for A and B. [Listen](moves.md#listen) before and after the cue, with the full mix as the reference. If a fault appears only after splitting, try the intact group or a different separation first.
2. Choose one intervention. Prefer a local [edit](moves.md#edit), [band adjustment](moves.md#band) or [gain ride](moves.md#envelope). When the source cannot carry the phrase, compare an alternate take or a [layer](moves.md#layer) covering just the damaged component. Use the existing [performance](moves.md#notes) for rhythm or pitch. If the material is missing, mark the passage for the musician.
3. [Compare at matched loudness](moves.md#compare) in the mix, through both transitions and in [mono](moves.md#mono-check). Check a neighboring clean phrase for collateral damage. Repeat only the relevant Soundcheck measurement. Revert when the cost to the hook outweighs the fix. Keep a note of the decision.
4. Return the editable alternative, a short A/B and a change log with track, time, symptom, action, result and undo path. Mark each item **kept**, **reverted** or **needs another take**. If the available tools only support a preview, label it accordingly. Mastering is a separate request.

**Check the export boundary.** If the end sounds chopped, compare the last audible region and return against the actual printed frame count. Check the right locator on the tempo map. Listen to a longer native print of the existing material, then decide whether the stop is intentional. Compare tone on a common time span and keep the extra ending available for a separate listen. Check the final decay again after importing a comparison into the DAW.

### Neurofix

Choose by ear and by source. Start with faults that break the performance in the full mix. Only change musical repetition or expression when the musician wants that change. A classifier label or a recurring frequency grid alone is insufficient reason to edit.

| What draws attention | Check in the multitrack | First edit to audition | Revert when |
| --- | --- | --- | --- |
| A second voice, snare or chord leaks into another stem | Mute the main part, check complementary stems and compare the unsplit mix | Use the cleaner group for the overlap or ride down just the leak in the residual stem | The shared ambience drops out or a syllable disappears |
| A metallic whistle follows one note | Compare the attack and sustain of both layers against a neighboring pitch | [Automate a bell](repair.md#resonance) on the offending partial between two neutral anchors. Try 1–3 dB first | The melody loses its edge or a different pitch becomes dull |
| Watery decay, flutter or a room that changes mid-note | Compare the dry track, printed ambience and wet return separately | [Ride the return](repair.md#space) over the decay or crossfade to a clean alternate of the same phrase | The sustained note shortens or the room audibly shuts |
| Hats turn to sand, cymbals stutter or hiss alternates between stems | Check the same hit in drums, residual and original. Distinguish gaps between hits from holes inside a decay | [Keep the attack](rhythm.md#cymbals) and comp the matching decay from an available cleaner take | A deliberate gate or subdivision disappears |
| Kick or snare sounds doubled, smeared or weak | Compare the leading edge against the groove, residuals and any layered samples | Remove a duplicate attack or [reinforce confirmed hits](rhythm.md#drum-split) from the supplied performance. Keep ghost notes and rolls | A flam appears, fills flatten or the groove moves |
| Bass turns hollow, moves sideways or loses a note | Listen to the low band in mono and mute bass, synth and FX separately | Narrow only the offending low return. If the bass itself is damaged, compare a [clean low layer](rhythm.md#bass-body) with the original upper texture | Weight falls on other notes or the attack doubles |
| A voice changes identity, a vowel smears or an extra consonant appears | Check doubles, backing vocals and bleed against the lyric and another take | [Comp the word](session.md#comp) with its breath or trim a doubled consonant. Flag unavailable words for a retake | Diction, breath or the identity of the singer changes |
| A guitar, key or synth changes timbre or bends off pitch mid-phrase | Compare the actual notes, bends and sustain against the other pass | [Replace only the unstable phrase](production.md#replace) with an existing take or verified MIDI and a matching patch | The intended slide, articulation or voicing disappears |
| A join clicks, cuts off a pickup or changes space | Check tempo changes, reverb tails and alignment on either side of the edit | Move the splice and crossfade linked tracks together with the original tail intact | The downbeat shifts or the pickup repeats |
| Everything ducks at once, or the chorus never lifts | Check existing bus compression, trigger bleed and the balance of returning sections | Fix a false trigger or [ride the group](production.md#dynamics) for one phrase. Compare the next downbeat | Deliberate pumping disappears or only loudness improves |
| Every return feels identical | Compare phrase endings, accents, layer entries and rests against the intended style | Try one existing layer muted on the return or restore dynamics from the supplied take | The deliberate machine pulse or hook weakens |

**Example.** A lead squeaks on one sustained note. In the full mix, one layer carries the attack and the other carries the whistle. Keep the attack. Try a short gain curve on the second layer, with neutral points outside the note. Compare the syllable or note before and after it. If the bell follows the wrong pitch on the return, leave the return untouched.

## rebuild

**Bring a separated multitrack back to life, including Suno, Demucs, remixes and archival material.**

Start with [Soundcheck for stems](stem-qc.md) on each separate export. Keep the comparison on the same timeline before combining takes.

Establish the goal. Is the musician keeping a production they love, rescuing one part, making a playable arrangement or rebuilding a mix? Mark the irreducible hook. Ask only if that choice would change the work. For a live multitrack with independent microphones, start with [session prep](session.md#prepare).

1. **Reconstruct the starting point.** Keep the approved stereo mix as a switchable reference outside the stem sum. [Map](moves.md#map) full mixes, submixes, complementary splits, isolated parts, alternate separations and extracted MIDI. [Align](moves.md#clock) the same edit, including tempo drift. Compare one complete stem set at its intended gains with the mix. Preserve common origin and relative levels. Do not normalize individual stems or play the full mix under its own parts by default.
2. **Locate the fault.** [Listen](moves.md#listen) to an exposed decay, a crowded hook and a transition. Does the artifact exist in the source mix, appear only after splitting, or arise when processing or summing? Mute the suspected channel and listen for the missing part still present in other stems. A difference signal can contain mastering or ambience as well as separation residue.
3. **Choose by passage.** If the full mix already works, try [section dynamics](production.md#dynamics) or keep it intact. If a single source is broken, compare a broader group, an alternative separation and a local repair. Test a new separation together with its matching complement before mixing outputs from different methods. Check for holes and duplicate remnants on neighboring tracks. Crossfade at a musical boundary and confirm [mono](moves.md#mono-check).
4. **Escalate only where it helps.** Stable beat, damaged kit → [trigger or split](rhythm.md#drum-split). Swirling cymbals → [keep room and rebuild selected hits](rhythm.md#cymbals). Unsteady fundamental → [try a MIDI body](rhythm.md#bass-body). Strong vocal with noisy edges → [local repair](repair.md#clicks). Weak instrumental → [replace a phrase](production.md#replace). Stop when a small fix wins in the full arrangement.
5. [Compare](moves.md#compare) the original mix, best coherent stem sum and revised passage. Confirm that the hook, bass weight, consonants, groove and decay survive. Only extend a successful approach to similar passages. Keep an untouched fallback for every exception.

**Return** a per-part decision sheet with section, source, audible fault, chosen action, uncertainty and audition point. Actions can be keep, repair, alternate split, reinforce, replace or replay. Include a reversible listening comparison when requested and feasible. If only the stereo file is available, state the limits of isolated edits.

**Rebuilding a rhythm section.** Pick the split with the clearest pitches for the bass notes. Check a sustained note and a run of short notes in the rendered instrument. Keep the attack from another path only where it adds character. Listen for two competing fundamentals in mono. For drums, keep fast retriggers and quiet strokes on their original clock. Deliver the hit map as MIDI. When a separate kit plays those same hits, mute it during the sample mix. Measure the bass, drum attack and top end again after matching full-song playback levels. Compare an exposed intro separately from the busiest return.

**Before cleaning a stem.** Confirm there is a vocal performance before applying de-reverb or de-essing. A channel name can describe an old preset. For a metallic peak compare the actual source layers with the pitch and its harmonics. If a partial only jumps out on two notes, try a short automated bell on one layer and preserve the surrounding melody. Document the audible result separately from any platform classification.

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
