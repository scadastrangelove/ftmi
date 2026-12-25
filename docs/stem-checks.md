# Soundcheck · Pre-mix stem checks

Run the [local workflow](../skills/daw-workflows/references/stem-qc.md) and open `audit.html` beside its clips. The [signal tests](../tests/daw-stem-qc.test.mjs) use deterministic noise, offsets, gain changes, copies, inversion and sparse returns. This separate listening pilot uses private recordings. It is an engineering check of the procedure. No recordings, paths, artist names or derived clips are distributed here.

## Six export sets

60 channels, 305 within-set pairs and five frequency bands. The first three rows use the same song, duration and reference. The other sets have no verified original on the stem clock. Only the first three permit direct reconstruction comparisons. A shared pair reached signed stereo r ≥ 0.80 in the same band in at least two active windows. The bands, gates and review limits are [documented here](../skills/daw-workflows/references/stem-qc.md#stem-overlap).

| Set | Tracks | Repeated shared pairs | Raw error | Error after RMS trim | Comparable parts on one return |
| --- | ---: | ---: | ---: | ---: | --- |
| A · Suno split | 11 | 28 / 55 | −5.74 dB | −8.00 dB | No match |
| A · Demucs split | 6 | 1 / 15 | −19.63 dB | −19.79 dB | No match |
| A · hybrid with technical remainder | 10 | 7 / 45 | Exact | Exact | No match |
| B · six-part split | 6 | 0 / 15 | — | — | 3 / 6 |
| C · eleven-part split | 11 | 14 / 55 | — | — | 3 / 11 |
| D · drum session | 16 | 0 / 120 | — | — | 4 / 16 |

Error is residual RMS relative to reference RMS. All three A sums had zero measured lag at 31.027, 93.080 and 155.133 seconds. The common RMS trims were −2.00, +0.22 and 0 dB. The hybrid includes a technical difference return by design. Its exact sample match and seven shared pairs illustrate why subtraction and isolation answer different questions. No pair met the repeated cancellation gate in these six sets. Inverted signal fixtures exercise that path. An individual channel can still lose level on mono fold-down.

## Listening decisions

- **A, 00:42–00:44.** The same low hit was audible on Drums and Percussion. Their 30–90 Hz correlation reached +0.992. The pair met the gate in 29 of 47 active windows. Over this passage the reference measured −23.08 dBFS RMS in that band and the unity sum measured −19.44. Muting Percussion brought the sum to −22.77 and lowered the in-band residual by 8.13 dB. The full-band error fell by only 1.9 dB. Try a short ride on the redundant low layer and reject it if the upper attack disappears. Avoid muting the whole track.
- **A, 01:12.4.** The six-part split leaves a distinct ringing sound in the residual, despite its smaller overall error. Check for an intentional signal before deciding what to retain.
- **B, 02:08.300 and 02:27.450.** The initial ranking chose an almost silent effects layer. Only about 8% and 6% of the passages were active. The revised check skips it. The comparable drum passage gained 1.33 dB of crest factor and 1.14 dB of high-band share. This does not establish deterioration.
- **C, 01:04.** The lead and backing tracks share a vocal line. Listen for intended support or ambience before deciding a double is redundant.
- **D.** Four sources support a repeated passage. A multichannel drum recording provides a useful comparison for ordinary timing and layering. Low zero-lag similarity cannot rule out delayed microphone bleed.

## Scope

The sets have different arrangements, track counts, export histories and separation modes. The sample is too small to rank tools, estimate defect rates or identify a model version. Only selected cues were auditioned. The repeated-passage check does not evaluate the whole ending. No source was changed. A repair needs its own [Soundfix comparison](../skills/daw-workflows/references/production.md#soundfix).
