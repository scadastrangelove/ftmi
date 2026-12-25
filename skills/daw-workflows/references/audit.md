# Timecoded multitrack audit

Use this when the musician wants a listening queue for an existing multitrack. Work locally on one set of files exported from the same start. The audit makes no edits, plays nothing automatically and does not open a DAW.

## Run

For a separated mix add `--stem-qc` to include [reference checks, pair matrices and matched returns](stem-qc.md). Reference playback in this mode depends on alignment. Run each split separately.

Use Node 20+, FFmpeg and FFprobe on PATH and Python 3.10+ with NumPy and SciPy. A separate environment can be set up from the repository root on macOS or Linux.

```sh
python3 -m venv .private/audit
.private/audit/bin/python -m pip install numpy scipy
export FTMI_PYTHON="$PWD/.private/audit/bin/python"
npm run --silent daw -- audit --input input/stems --reference input/mix.wav --out output/song-audit
```

With a standalone skill run `node scripts/lookup.mjs audit` with the same options. The launcher tries Python on PATH and then Python 3.12. Set `FTMI_PYTHON` to choose another interpreter.

- Place at least two mono or stereo WAV, AIFF, FLAC or MP3 files in one directory. Subfolders are ignored. Use a fresh output directory. The first naturally sorted source sets the analysis rate. Other files are resampled in the temporary workspace and source rates appear in the report. An exact PCM result describes the decoded samples at this rate.
- Use `--reference` for one aligned full mix. The tool excludes that file from the sum. Repeat `--exclude "exact filename.wav"` for alternative prints, test signals and duplicate versions. Leave a reconstruction residual in the sum only when it belongs there. To assess the separator alone, exclude all additional layers.
- For a DAW project, export the intended group from a shared origin first. The tool cannot infer pan, automation, sends, trim, tempo or routing. A unity sum adds mono equally to both channels. A sum above 0 dBFS means that gain staging matters before a fixed-point bounce.
- Optional `--title` and `--credit` set the heading and recording credit. Use `--no-audio` to omit the listening copies. Keep the output private. Temporary float audio requires four bytes per sample per channel. Process unrelated sessions separately.

## Check the result

Open `audit.html` beside its `clips` folder. Choose a cue, use Space to play and the arrow keys to step between cues. The orange mark locates the measurement within a loop. Switch sources at the same playback position. A shared gain for each loop preserves relative levels. Compare different cues at similar playback loudness before judging balance. The clips are 16-bit listening copies. Check suspected clipping in the originals.

Read `notes.txt` chronologically or use `markers.csv` for marker exchange. Times are minutes, seconds and milliseconds from the start of the files. `audit.json` contains seconds, track IDs, activity spans, comparison values and clip paths. Report exact positions and names from the data. Use the timestamps to guide listening. Without audition, describe the measurements and leave the diagnosis open.

| Cue | Measurement and interpretation |
| --- | --- |
| Full scale, headroom | Sample magnitudes within 1/32768 of full scale or above it. The cue picks the longest run or an over-range peak. The sum also reports signed contributions on the peak channel. These are sample peaks, independent of true peak and limiter behavior. |
| Silence, zero gap, impulse | Very quiet sources, abrupt digital zero runs of 4–300 ms, or an exceptional one-sample jump. Check [the edit](repair.md#clicks) and other mics before treating an attack. |
| Mono loss, shared signal | At least 200 ms with a mono power loss above 6 dB against average channel power, or two nearly identical or inverted downsampled mono waveforms. Check [fold-down and doubles](session.md#mono). |
| Low cancellation, shared low end | A 100 ms average in 40–120 Hz. Cancellation compares the power of the pair with the sum of separate powers. Unrelated sources need at least three consecutive windows. Overlap uses likely drum and bass names. Check [the groove](rhythm.md#kick-bass) across multiple notes. |
| Tone, bright burst | A sustained narrow peak or unusually high 5–10 kHz share on a likely vocal track. Notes, breaths and cymbal spill can also trigger these. FFT bins are 10 Hz apart. |
| Reference mismatch | Compare 400 ms windows after one global RMS trim. The displayed raw level difference precedes that trim. On excess-level windows the audit can preview removing one source at a time and report the change in raw error. A mute test only identifies a contributor. |
| Residual layer | For a likely residual or difference track, listen to the loudest 400 ms with the layer, without it and in solo. Exact reconstruction says nothing about isolation quality. |

The three alignment checks look for matching waveforms within ±100 ms near the beginning, middle and end. Positive lag means the sum trails the reference. A question mark indicates weak correlation. Timing is never corrected automatically. Check [additional landmarks](session.md#align) before shifting anything.

Each detector selects representative passages. Priority orders the queue by type of check. It does not measure subjective severity. Include a confirmed finding, an uncertain candidate and a recommended next listening step when the evidence supports them. Leave a clean passage alone.
