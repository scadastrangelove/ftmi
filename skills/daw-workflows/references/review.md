# What should I change in this track?

Use this for a stereo or mono print. A supplied premaster lets the agent isolate changes introduced between prints. Optional sources suggest where to listen in a DAW. All processing is local, with FFmpeg, FFprobe, Python 3.10+, NumPy and SciPy. See [the audit setup](audit.md) for environment options. It uses no classifier, DAW, online service or model weights.

For a fresh-ear review of possible AI or separation artifacts, follow [First listen](first-listen.md). Add `--artifacts` to separate listening cues, source checks and recurring spectral measurements.

## Run

```sh
npm run --silent daw -- review master.wav --out output/song-check
npm run --silent daw -- review master.wav --before mix.wav --sources stems --inspect 60 72 --out output/second-pass
```

From an installed skill use `node scripts/lookup.mjs review` with the same arguments. Use a fresh destination every time. Open `review.md` for listening notes or read `review.json` for structured data. Neither file includes audio. Keep filenames and reports private.

- Use the actual print. The review accepts WAV, AIFF, FLAC, MP3, Ogg and M4A, at standard music rates and at least three seconds long.
- Use `--before` only for an earlier mix of the same performance and edit. The script looks for a consistent delay within two seconds at nine points. At least three matches and 75% of qualifying windows must agree to within 2 ms. A duration difference over two seconds or unreliable alignment falls back to the print alone. Check landmarks if there were cuts or time stretching.
- For `--sources`, point to a folder of possible WAV, AIFF, FLAC or MP3 parts. The script reads only that directory. It compares 4–12 seconds against each file using normalized correlation at 4 kHz in mono. The output shows up to three candidates with absolute correlation of at least 0.35 and the position in each source. A sustained tone, shared bleed or two processing variants can give several matches. A negative value on a periodic sound does not justify flipping polarity. Check the actual routing and region in the DAW.
- Repeat `--inspect START END` for questions about specific ranges in seconds. These appear separately from automatic findings. The time axis follows the final print.
- Use [the multitrack audit](audit.md) to check a common-origin stem sum. Use [the mastering workflow](session.md#mastering) for true peaks, loudness and delivery specs.

## Turn measurements into listening decisions

1. Preserve the hook, intentional repeats, distortion and sound design. Mark the intended change in energy before judging a chorus or break. Start with one technically supported issue and one musical comparison.
2. Listen to the identified passage and a few seconds on both sides. A/B the same performance at matched loudness. If only measurements are available, say so. If a change first appears between prints, test the processing chain before touching the parts.
3. For each finding, give a time range, evidence, candidate source, a reversible audition and a reason to keep the original. Never promise that a revised mix will pass a commercial detector. Release eligibility depends on the platform and actual sources.
4. Escalate from a level, EQ or width change to editing or replaying a part only when the passage still fails in context. A repeating figure can be the best part of the arrangement.

## How to read the cues

These are FTMI listening heuristics. The numerical gates are engineering choices for a short review queue. They have not been calibrated to a genre, generator, streaming service or distribution policy. Most checks report one strong example. Silence or an empty list cannot certify a file.

| Cue | Evidence and limits | First comparison |
| --- | --- | --- |
| Ceiling | Longest run of at least four same-sign samples within one 16-bit step of full scale or above it at the decoded rate. Float overshoot and lossy reconstruction can trigger it. | Compare the waveform and the previous bounce before calling it clipping. |
| Mono | Worst active three seconds below −6 dB in a mono fold, full range and 25–120 Hz separately. Half-second steps, RMS against average channel power. | Check the low end and the width stage. Keep intentional wide effects if the important part survives. |
| Contrast | Largest 12-second combined drop in sample crest factor and 50 ms RMS level spread (90th minus 10th percentile). Gates of 3 and 1.5 dB respectively. | Check if attacks and spaces still read at matched loudness. A section change can affect both. |
| Third partial | A strong shared tone at 120–2500 Hz in three or more overlapping half-second frames. Energy close to triple its frequency rises at least 10 dB relative to it, reaching −30 dB or higher. | Check for a change in rasp. Compare individual nonlinear stages. Another instrument can occupy this band. |
| Form | Up to five large changes in average band levels across adjacent four-second windows. The strongest active pair of eight-second phrases with similar changing band envelopes is reported above 0.78. | Compare both returns. Look for an existing change in weight, articulation or texture before suggesting a fill. |

The analysis works at 24 kHz after checking the original sample ceiling. The form pass uses seven bands between 30 Hz and 11 kHz, with 100 ms windows and 50 ms steps. It traces correlations along time offsets after subtracting a local average in each band. This finds returns at similar speeds and can miss displaced, swung or transposed variations. It does not identify chords, song sections by name or the performer. Cost grows quadratically with duration. Use song-length material.

## Research behind the choices

- Müller’s [self-similarity](https://www.audiolabs-erlangen.de/resources/MIR/FMP/C4/C4S2_SSM.html) and [novelty](https://www.audiolabs-erlangen.de/resources/MIR/FMP/C4/C4S4_NoveltySegmentation.html) material motivates comparing returns and changes separately. FTMI uses simplified band features.
- [Data-Driven Analysis of Form and Harmonic Structure in AI-Generated Popular Music](https://zenodo.org/records/21842173) compares more than 60,000 tracks. Its findings on simpler repetition in the studied Suno collection concern versions through 3.5. Applying corpus trends to one piece is unreliable.
- [The Perception of Hyper-Compression by Mastering Engineers](https://aes.org/publications/elibrary-page/?id=19176) connects audibility with crest factor and illustrates the need for listening tests.
- [A Fourier Explanation of AI-music Artifacts](https://arxiv.org/abs/2506.19108) describes spectral patterns associated with particular generative architectures. This tool does not score those patterns. The third-partial check compares an audible candidate across prints and has a different purpose.
