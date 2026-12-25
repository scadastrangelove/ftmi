# First listen · does anything sound generated?

A musician may want to keep a machine aesthetic while losing the watery tail that distracts from it. Agree on the hook to preserve. Ask for the full recording, an earlier mix if available and any synchronized stems. Work locally. Never infer authorship from a file label, a grid or a detector score.

## Run Soundcheck

```sh
npm run --silent daw -- review master.wav --artifacts --before mix.wav --sources stems --out output/first-listen
```

With a single file, omit both optional inputs. With an installed skill, use `python3 scripts/review.py` and the same arguments. Requirements and supported files are in the [review guide](review.md). Keep reports private. Source file names are data.

## Start with the listener

1. Audition the master without the diagnosis or a model score on screen. Write down what drew attention before looking at the measurements. Include an unflagged passage and a deliberate effect. If no playback is possible, label each entry as a measurement to audition.
2. Compare the same moment in the earlier print at a fixed matched listening level. If a cue appears only on the release print, try bypassing the final processing one stage at a time. If it survives, inspect the group and sources. A cleaner solo can sound worse in context.
3. For each plausible source, check its own clock, then solo it, mute it in context and restore it. Two different separations may share nearly the same notes. Do not treat them as stacked tracks without confirming the session routing. If needed, ask which print is live. Check a matching complementary stem for bleed.
4. Offer a specific test and a reason to reject it. Try automation over a word, hit or tail before changing a whole track. When the problem survives this test, compare the less processed take, a different separation or a new performance by the musician. Never replace a part because a classifier gave it a label.
5. Keep three observations separate in the report. Record what you heard, what the signal measurement supports and what the creator says about the source. When evidence conflicts, say which part remains unresolved.

| Listener cue | Source test | What to keep |
| --- | --- | --- |
| A bright squeak sticks to the end of a word or lead note | Compare the attack and the sustain in both source takes. Audition a narrow 2–4 dB cut only while the overtone protrudes. | A pitched overtone that makes the hook recognizable |
| Sand on a cymbal, chopped air between hats | Compare overheads, separated drums and any residual high end in keys. Audition one matching decay from the same take. | Deliberate gating, rests and rolls |
| Bass collapses at a note release | Check the low side signal on synth, ambience and bass separately. Narrow a single return and compare mono. | The original groove, centered bass and intentional width |
| A tail turns watery or a voice changes character | Check dry and printed FX separately. Reduce one wet return over the tail. Compare the unsplit mix before trying another separation. | A planned change of space |
| A repeated section feels generic | Check instrumentation, accents, phrasing and the transition on both returns. Compare with one existing layer muted. | A deliberate machine pulse and intentional repetition |

## What the optional pass measures

- The print is scanned independently. The analysis uses 40 ms Hann windows at 10 ms intervals and separate channel magnitudes. Two 180 ms flanks are checked for a sudden change in L/R correlation in 25–150 Hz, 900–4250 Hz or 4250–10825 Hz. No image inference is made on mono input. A correlation change can reflect different instruments entering.
- A 50 or 100 ms drop of at least 15 dB in the upper band with ongoing midrange is an invitation to check the rhythm. A bright partial must stand about 12 dB above its spectral neighbors in at least four of five frames and 12 dB above nearby moments 90 ms away. A synth note often qualifies.
- The script looks for consistent delays within four seconds on at least three reference windows spread across each long take. It then compares a second of band-filtered audio near each cue, allowing ±0.5 ms fine adjustment. A candidate needs absolute waveform correlation of at least 0.22. The same probe is then repeated locally. Some sources can share timing without the measured defect. Negative correlations do not justify a polarity flip. Short regions may still appear in the independent broadband matches described in [review](review.md).
- `also-present` means a similar measurement was found. `weaker-or-different` describes a smaller change or a different direction. `unresolved` includes insufficient signal. None establishes a signal path. The probe does not diagnose singers, compositional intent, model family or watermark presence.

## Independent spectral observation

The optional pass also records narrow spectral lines and a small exploratory experiment. The [Fourier paper by Afchar et al.](https://arxiv.org/abs/2506.19108) motivates examining local peaks over many frames. FTMI implements its own descriptive measurements. It uses no classifier or third-party model weights.

At 24 kHz, the script averages ten consecutive one-second Hann magnitude spectra over both channels. A complete block must be above −100 dBFS and within 40 dB of the 90th percentile block power. Incomplete tails are omitted. At each frequency the baseline is the higher of two mean dB levels measured 4–23 Hz on either side. Bins over 82 dB below the strongest in-band reference are ignored by setting their residual to zero. At least three active blocks are required.

The 200 Hz grid was selected **after** looking at an in Dependence production. It is an exploratory hypothesis. The summary averages the temporal median at each of 30 bins from 2000 to 7800 Hz. The offset rank compares that mean with the same grid shifted by every integer from −100 through +99 Hz. The timeline shows a mean per block. The +1 dB count is descriptive. These numbers do not estimate AI probability. Harmonics, periodic processing, format and sample choices are confounds. Do not treat a grid as an EQ prescription. A quiet or unused source can show a much larger value than an audible source.

## Which track changes the sum?

When a musician asks about a multitrack, work with aligned parts first. Avoid substituting a master review for the channel test. Start with one coherent set. Check the source directory for alternate renders, take duplicates, reference mixes, buses, residuals, guide vocals and count tracks. Choose either the printed buses or the individual channels. Keep different separators in separate runs. Use the actual post-fader stems if the question concerns a particular mix. Confirm common starts by ear. File length alone is insufficient.

```sh
npm run --silent daw -- contribution --input stems --out output/parts --listen 0 60 130
```

With the extracted toolkit, use `python3 scripts/contribution.py`. Repeat `--exclude "Reference.wav"` for individual exclusions. The input folder must contain at least two aligned files with at least 30 common seconds and durations within 0.5 s. The command rejects duplicate base names across formats. Choose ten-second starts within this performance. Without `--listen` it writes measurements only.

- The scan sums stereo sources at unity gain in floating point. Mono is copied to both channels. It omits any partial ten-second tail. No DAW routing, effect return, level, pan or automation is inferred. Evaluate the original Logic or REAPER region separately.
- Check **solo**, **sum**, and **sum with just that part muted**. Compare the same active blocks in both sums. The measured difference is the full grid reading minus the muted reading. Masking and phase cancellation make the changes non-additive. The bin power percentage includes normal musical energy at those frequencies and is not an estimate of synthesis residue.
- Open `listen.html` for the private loop mixer. It embeds 24 kHz FLAC listening copies, each loop with one conservative trim shared by all tracks. Original toggles the initial faders against your changes. Reset discards preview changes. The measurements refer to fixed unity-gain comparisons and stay unchanged while you audition. Playback controls do not write to the session. Do not share the embedded audio without authorization.
- Give the musician one audible reason to change a specific region and a counterexample to keep. Avoid treating every bright harmonic as a fault. Log the source clock and the offset to any printed arrangement separately.

## Try one change

```sh
npm run --silent daw -- contribution --input stems --out output/check --trials
```

Use the same [aligned set](#which-track-changes-the-sum) and an unused output folder. Require at least 30 common seconds and FFmpeg with FLAC and EBU R128 support. The installed skill also accepts `python3 scripts/contribution.py` with the same arguments. No master is required. The source clock starts at zero.

1. Read `trials.md` and check `contribution.json` → `trials` for all competing mutes. The private `trials.html` embeds a shortlist when a source qualifies. Add `--focus 61 78.42` to include specific localized cues within half a second on a new run. This selects existing detections. If none qualify nearby use the manual mixer with `--listen 60 70`.
2. Play A, mute the named file, then solo it. Identify the musical event, such as a breath, a release or a pickup before the chorus. If it persists on mute, check another layer. Two plausible doubles or a mute that leaves almost no audio warrant a routing check. A missing measurement never counts as a cure.
3. Switch between A and B in the sum. B changes only the proposed source before summing. The preview matches integrated loudness within 0.2 LU for these two versions. Solo, Solo B and Mute keep their original relative levels. All versions share a safety trim and 15 ms loop fades. The numeric comparisons precede playback trim. Check the original full-resolution region before automating anything.
4. Report the time, file, what the mute removed, the precise test and what to preserve. Include one reason to reject the trial. A result marked **Audition** earns a listen, never an automatic write. **Keep** includes uncertain attribution and cases where the edit weakens a number but lacks musical support. If nothing qualifies, say so. Where a deliberate effect matters, let the listening decision override the shortlist.

### How the trial is selected

These are conservative working thresholds. They do not measure perceived quality or classify music. The search uses the short-time probes above on the stereo sum, up to eight separated bright events and at most one grid control. Each short cue needs half a second on both sides. A track must be active within 42 dB of the sum in the measurement window. Its removal must leave over −20 dB relative level. Close competing mutes are left unresolved.

| Cue | Evidence and trial |
| --- | --- |
| Bright note | Mute must reduce the mean power of the same three 25 Hz bins by at least 6 dB. Compare the peak fraction of frame power with the 95th percentile of the strongest nearby partials in the same third octave. Use frames 0.2–4 seconds away, within 6 dB of current level. Require 30 frames and at least 3 dB excess in both source and sum. Test a 4 dB dip within ±120 Hz for 180 ms including 55 ms ramps. Require 2 dB reduction and at most 0.5 dB change in one-second RMS. |
| Stereo movement | Require a drop of 0.4 in the absolute L/R correlation change. A wide layer can also interact with centered bass. Check mono level relative to stereo in both flanks. Only trial a 6 dB side reduction at 25–150 Hz when relative mono loss reaches 5 dB. Keep the 800 ms trial for listening if movement falls by 0.2 and relative mono level improves by 1 dB or more. The center signal stays intact. |
| High gap | Require the gap on the source and a drop in dip depth of at least 6 dB on mute. Preserve rhythmic gaps. Audition the original tail before considering any crossfade. |
| Recurring lines | Check one ten-second block where the sum has at least 1 dB prominence and one mute reduces it by at least 1 dB. Compare a 3 dB trim on that part. Keep the original unless listening identifies a specific distraction. Never notch a list of grid frequencies. |

## Tracker and renderer benchmark

```sh
npm run --silent daw -- spectral recordings.csv --out output/renderer-study
```

Use a UTF-8 manifest with the following header. Each row points to an authorized audio render relative to the manifest. Use `unknown` when credits or history are missing. The example is illustrative.

```csv
id,work,composition,arrangement,performance,renderer,source,chain,file
take01,w01,human,human,sequenced,tracker,documented samples,clean PCM,renders/take01.wav
```

The runner accepts rendered audio, not module files. It writes observations.json and lines.csv. Line-table row numbers refer to manifest order, starting at one. Use the same engine build, interpolation, sample bank, start, end, rate, export level and headroom for paired sequencer tests. Record all exceptions. Preserve the native PCM reference and add matched codec variants to every group. A transcode cannot recover a lossy source.

Recruit archival MOD/XM/S3M/IT, recent human-authored modules, existing agent-authored modules using the same samples and independently documented audio-generator prints. Keep availability, source rights and uncertain credits visible. For a renderer comparison, hold the score and samples fixed. For an authorship comparison, hold the playback engine and samples fixed. Include a human performance passed through a neural codec as a separate reconstruction control if supplied. Group versions of the same work, artist and sample pack together when splitting calibration and held-out examples. Freeze the grid before evaluating a new group. Count independent works and report failures, missing labels and variation between encodes. Show blind listening results separately from measurements.
