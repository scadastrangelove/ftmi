# Soundcheck for separated stems

Run this pre-mix check when a musician supplies a split, including Suno, Demucs or a set exported from a tracker. Start with one performance and one coherent set. Deliver a listening queue and a decision about each suspect passage. Edits belong to [Soundfix](production.md#soundfix). Mastering stays separate.

```sh
npm run --silent daw -- audit --stem-qc --input input/stems --reference input/original.wav --out output/stem-check
```

Use the [audit setup](audit.md). Keep alternates, full mixes, click tracks and difference returns outside the input folder or repeat `--exclude "exact name.wav"`. Include a remainder only for an explicitly labelled reconstruction control. Compare separate runs for alternate splits. Verify the exported mode, tempo lock and relative gains if known. A part name is a clue. Ask the musician about unresolved takes, buses or printed effects before treating them as one player.

Open `audit.html` beside `clips/`. Expand **Pair matrix and repeat measurements**. Choose a source, metric or saved cue. Listen in the full mix first, then solo, pair, mute and reference where available. Switch between the two matched-return cues at the same offset. A shared monitor trim within each clip prevents sample overload. It does not loudness-match different cues. `--no-audio` keeps the tables and omits the private WAVs. `audit.json` contains all measurements. `markers.csv` and `notes.txt` carry the listening queue.

## stem-sync

Check the sum against the reference at one sixth, halfway and five sixths of the common duration. The audit searches up to ±100 ms in the mono waveform. A peak with absolute similarity ≤ 0.5 has unknown lag. Positive samples mean the sum is late. Withhold difference playback for missing or silent references, rate or length mismatches, uncertain matches, inverted polarity, a fixed delay or varying offsets. Inspect `reference.comparison.lags`. A shared tempo drift can give three perfect matches. Three good points also cannot rule out local edits or one late track. Check pickups, a transition, the final attack and one extra landmark in the DAW. Map tempo before moving audio. Keep related tracks together.

## stem-residual

Compute original minus unity sum over the common decoded range. Report the raw RMS error relative to original RMS and, separately, the error after one global RMS trim of the sum. Listen to the **raw** residual only when aligned. A mono file feeds both channels. The comparison assumes no pan law, inserts, sends or bus processing. Only the aligned or identical state enables a residual loop. The raw sample comparison in JSON is diagnostic when this gate fails. FLAC or WAV from a common export is preferable to a lossy copy. Use the existing [two-print null test](tools.md#check-a-routing-change) for routing.

| What survives subtraction | Next check |
| --- | --- |
| The whole arrangement | Check level, edit, source generation, latency and mix-bus processing first |
| One word, note or hit | Check Other, technical returns and the same instant in the original and another split. Either an extra or a missing part can leave a residual |
| A bright tail or diffuse wash | Compare stereo, mono and ambience returns. Check the original decay |
| Silence | Mute an instrument and solo the remainder. A perfect sum can conceal a duplicate or cancellation |

## stem-overlap

Every unordered pair gets five bands from 30 to 90, 90 to 300, 300 to 2,000, 2,000 to 6,000 and 6,000 to 11,000 Hz. Inspect up to two seconds at a time, skipping incomplete windows under one second. Include a band when both powers exceed −60 dBFS and each exceeds its own track RMS minus 28 dB. Compute signed, zero-lag stereo waveform correlation from 100 ms Hann-windowed spectra. Save envelope correlation separately at the strongest match. A shared beat alone is weak evidence.

The matrix counts windows with r ≥ 0.80. Two such windows in one band qualify for review. The queue retains up to five pairs by count and the peak example in each winning band. Compare the same attack, tail or word. Check dynamics, intentional layers, room microphones and side returns. A split can hide a delayed, shifted or heavily filtered copy. Counts describe the chosen material and heuristic thresholds. They do not estimate spill percentage.

For a supported, non-identical reference, `bandTest` measures the saved interval again with a forward-backward order-4 Butterworth bandpass and up to one second of surrounding context. Read the original, sum and each muted sum in dBFS RMS. Negative `errorChangeDB` means a quieter in-band error after that mute. `muteDeltaDB` covers the full spectrum. Check the rest of the part before sending a local move to Soundfix.

## stem-phase

For the same windows compare power of the pair with the sum of the two individual powers. Repeated losses of at least 4 dB trigger a separate queue of up to five pairs. The ordinary mono test checks each stereo source for sustained fold-down loss. Distinguish cancellation between tracks from a wide source that folds poorly on its own. Listen to several notes or hits in stereo and mono. Test polarity or timing only on a copy and keep the original if another section gets weaker.

## stem-returns

Search the summed audio for **one** matching eight-second passage using the existing [review](review.md) band-envelope search (r ≥ 0.78). Recheck each source on those times. Skip incomplete or quiet passages, sources active for less than a quarter of either passage and dissimilar contours (r < 0.65). Activity uses 100 ms windows above −70 dBFS and within 30 dB of that excerpt’s strongest window. Compare RMS, crest, centroid, 85% rolloff, high-band share and mono change at 24 kHz. Prioritize a contrast in crest or appreciable high-frequency content. The queue includes both passages for one source. The table retains every source.

A repeat can occur anywhere. A change in level or brightness can come from orchestration, register or a fill. Verify that both parts serve the same purpose. If no comparable passage exists, mark deterioration unassessed. Do not compare an intro with a dense outro by default.

## stem-cause

Record the **earliest available stage** with the symptom and the remaining uncertainty.

**Parallel paths.** A copied bass region may feed a distorted parallel channel, while a second split carries most of the sub. Compare source offsets, active regions, inserts, sends, routing and faders. Make a fresh baseline and one mute print per path through the same buses. Restore the exact previous state between prints. Measure absolute band RMS and broadband RMS separately. A band can gain share simply because the rest got quieter. Listen for grit, attack and pitch in the full arrangement before choosing which fader to ride. Keep the processing and source versions in the log so an older mute cannot silently become the control for a different mix.

| Candidate | Discriminating check | First decision |
| --- | --- | --- |
| Source or generation | Already audible in the original and repeated across exports | Check intent, source take, lyric and arrangement. An original alone cannot establish how it was made |
| Separation or export | New in one split, absent at the same time in another, or exposed by removing a complementary layer | Compare an alternate split, keep a verified region, or test a short ride on the redundant layer |
| Mix or routing | Appears only through a bus, summed duplicate, wet path, plug-in or automation move | Bypass that path on a copy. Check gain, polarity, latency, triggers and mono playback |
| Unresolved | No aligned reference, ambiguous doubling or two plausible causes | Ask about the intended parts or request the matching export. Preserve the performance |

**Handoff** — time on the stem clock, file or pair, observed value, audible symptom, mute result, tentative cause, detail to preserve, one reversible edit and a rejection condition. Choose keep, review, repair candidate or alternate-take candidate. Only proceed with [Neurofix](production.md#soundfix) for a requested repair of a generated or separated passage. Check a loudness-matched A/B with neighboring bars. Leave stylistic artifacts intact when the musician wants them.

## stem-texture

Use the audit for DC (per-channel signed means in `tracks[].dc`), sample peaks, brief digital gaps, transient outliers, sustained tones and mono loss. Listen at edits, phrase ends and level jumps. A full-scale sample alone does not demonstrate damage. These checks do not measure true peak. Check any DC over a sufficiently long section before filtering. The [spectral pilot](first-listen.md) can locate unusual periodic lines. Review bandwidth edges, holes, mirrored partials, discontinuous phase or modulated noise by ear and against other renders before doing anything.

| Part | Compare and protect | First reversible trial after confirmation |
| --- | --- | --- |
| Lead and backing vocals | Metallic vowels, watery tails, 5–12 kHz consonants, doubles, missing syllables, unnatural vibrato, abrupt breath cuts and printed echoes. Check the lyric and another take | Ride the competing double or return for one word. Try narrow dynamic EQ or a de-esser only while the edge persists. Reject a lisp or a shortened breath |
| Drums and percussion | Blurred kick or snare, flams, missing ghosts, changing snare tone, duplicate hats, gritty cymbal tails and awkward fills. Check kick in bass and cymbals against sibilants | Compare one redundant hit muted. If needed, audition an existing isolated hit from the performance while preserving attack time and dynamics. Check rolls and cymbal decay |
| Bass | Compare equal notes for level, fundamental, slides, sub-rumble, width and loss against kick. Listen to mono lows and upper attack | Try a local gain ride, narrower low return or a supplied alternate. Reject lost slides, weight or articulation |
| Guitar | Compare pick attack, liquid distortion, pitch, phantom notes, impossible stretches, stereo copies, changing string noise and clipped sustain | Mute the suspected copy or comp a clean existing phrase. Preserve bends, string movement and intentional feedback |
| Keys, synths and strings | Compare long-note tremble, pedal releases, drifting pan, changing envelopes, morphing timbre and repeated chord layers | Check the dry release and return separately. Ride the offending layer or use a clean alternate without cutting the pedal tail |

## stem-events

**Planned.** Align tracker rows, order list, tempo changes, instrument IDs, note velocities and releases to the exported audio. Compare added, missing or altered attacks, ghost notes, extra tails, lost bars and repeated patterns against the recorded source. Confirm transposition, swing and human timing first. Today use manual landmarks, an existing event list and the original recording. A difference signal cannot determine which notes were intended.

## stem-pitch

**Planned.** Check F0 and vibrato on voiced frames of like-for-like phrases. Compare timbre or singer embeddings only after separating leads, doubles, harmonies, register changes and falsetto. Keep identity and musical plausibility decisions with the musician. Automated singer identity, pitch correction, harmonic-to-noise tracking, audio tagging, delayed-copy search and spread of defects across model versions remain unverified.

## Evidence and limits

Suno describes regenerating parts in its updated separation process and retaining Auto Split. It also documents several split modes. [Engineering overview](https://suno.com/blog/stem-separation-updates) · [Modes](https://help.suno.com/en/articles/13925185)

Suno reports reduced bleed in its December update and describes tempo drift in its support material. [Release notes](https://suno.com/release-notes/v6-1-based-on-your-feedback) · [Tempo drift](https://help.suno.com/en/articles/8363457)

These sources describe product behavior and vendor claims. They cannot establish the model behind an old file, the prevalence of a defect, or a cause for any individual cue. The numerical gates above are FTMI listening heuristics.
