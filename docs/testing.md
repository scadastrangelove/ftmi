# Building and checking FTMI

The checked-in [player](../index.html) is generated. Edit [the template](../templates/player), [builder](../packages/player) or [song data](../examples/gulyayu/song.json), then rebuild it.

```sh
npm ci --ignore-scripts
npm run build
npm test
```

The tests compare GP and GP5 bar maps, tuning and cue boundaries. They verify the demo assets, generated page, standalone export, cue escaping and refusal to overwrite existing output. Node 20 or later is required.

## REAPER checks

`npm test` checks session files, MIDI timing and messages, recording offsets, guide selection, render validation and the launch guard. The action tests use a mock REAPER API when Lua 5.3+ is available. Tests never launch a DAW. For a file-only smoke test run these commands with FluidSynth on PATH. Omit `--gm` to test without it.

```sh
npm run reaper -- build --midi examples/gulyayu/midi/original/band.mid --audio examples/gulyayu/audio/artist-band.mp3 --gm --out output/reaper-test
```

Expect 180 seconds, 15 regions and 3,832 note attacks across four muted MIDI parts. The artist mix starts audible. Move the folder and check relative references. For a separate, intentional live check, use [the REAPER skill](../skills/build-reaper/SKILL.md) to compare an inventory with `session.json`. Record any scan or focus change. A valid project file and a FluidSynth WAV do not establish native playback.

## Browser checks

Use a Python 3.12 environment with Playwright and an installed Chrome browser. The browser check uses a fresh muted headless profile with networking disabled. It exercises desktop and narrow screens, skin changes during playback, score and recording transport, six backing choices, cursor alignment against the media clock, shared loops, stem selection, note and waveform seeking, file links and moved exports.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install playwright numpy
.venv/bin/python tests/browser.py
```

For a manual listening check, loop Riff I and switch 1 → 2 → 3, then compare the accents in 4 → 5 → 6. The switch preserves the song position. Loading and seeking compressed media can create a small gap. A musical section is the reference for comparison. Browser loops are not sample-accurate edits.

The standalone score uses written bars and falls back to four-bar groups when markers are absent. Review repeated sections, pickups, alternate endings and tempo changes before relying on loops in an imported score. Audio-only exports use a local waveform preview when browser decoding is available for files up to 30 minutes. Native playback remains independent.

## Demo provenance

- The source recording has separate drum, bass and guitar stems. The demo follows the 60-bar Logic edit with two 12-second cuts, a source offset and a brief drum mute. The bass has its own second edit point.
- The raw Suno MIDI remains on its original timeline. Four manually prepared arrangements supply band, rhythm guitar, lead guitar, bass and drum MIDI. Original and Progressive v4 also supply notation.
- The artist mix comes from a 180-second stereo WAV. The example uses a level-adjusted MP3. The original WAV and three source stems stay outside Git.
- The MIDI listening copies use FluidSynth with the SONiVOX bank. The browser uses alphaTab's own synthesizer for scores. Expression and timbre can differ.
- The listening copies target approximately −17 LUFS before limiting and encoding. Isolated instruments are leveled for listening. Adding them together will not reproduce the band mix.

## Optional media rebuild

Use FFmpeg and FluidSynth with the npm dependencies already installed. These commands create new renders in an unused directory.

```sh
.venv/bin/python tools/render_demo.py --out output/renders
```

To also render Suno and artist copies, add `--originals .private`. That optional folder needs `artist-mix.wav`, `suno/2 Drums.wav`, `suno/3 Bass.wav` and `suno/4 Guitar.wav`. Keep the original sample rates and file lengths. The checked-in MP3s are sufficient to build and use the player.

After auditioning replacements, put the chosen MP3s in `examples/gulyayu/audio/`. The following commands regenerate the waveform and spectrum data and rebuild the player. The analyzer uses 24 bands measured ten times per second from the selected MP3.

```sh
.venv/bin/python tools/peaks.py
npm run build
npm test
```

## Roadmap checks

After rebuilding the [workflow roadmap](roadmap.md), run `python3 tests/roadmap_browser.py` with Playwright and Chrome available. The test opens the offline page at three widths, checks filters, linked steps, history, status guidance and prompt copying with a mock clipboard. The Node suite also checks the generated files, evidence links, shared workflow IDs and the public export.

## GitHub Pages

[Open the hosted demo](https://scadastrangelove.github.io/ftmi/). A push to `main` runs the [Pages workflow](../.github/workflows/pages.yml). It checks the generated offline player, packages the hosted demo, its referenced media, a preview image, standalone Live and the [public roadmap](roadmap.md), then deploys the result. GitHub Pages must use GitHub Actions as its source.

Run the following from the project root after installing the Node dependencies. Choose a new destination for each preview.

```sh
npm run pages -- output/preview/ftmi
python3 -m http.server 8080 --bind 127.0.0.1 --directory output/preview
```

Open [the local preview](http://127.0.0.1:8080/ftmi/). The hosted build selects Artist mix on first load. The offline page retains score synthesis. Use `#backing=suno`, `#backing=artist` or `#backing=synth` to choose a starting track. Test the Files downloads, Live and the standalone visualizer under the project prefix.

## Rebuild the film

[The 69-second film](FTMI-Gulyayu.mp4) is 1920 × 1080 at 24 frames per second. At 80 BPM each beat lasts 18 frames. [The editor](../tools/walkthrough.py) cuts the music on this grid. [The motion graphics](../tools/film.js) use five frequency bands measured from the finished soundtrack and the paths of the [supplied logo](../assets/brand/logo/FTMI.svg).

| Start | Picture and sound |
| --- | --- |
| 0:00 | The lead tab follows the Suno edit. |
| 0:09 | The artist mix plays bar 24 twice. The second pass follows the drums. |
| 0:18 | The same bar plays in Original, Heavy and Progressive. |
| 0:27 | Heavy Haze leads into three source waveforms, then four MIDI parts. |
| 0:36 | The artist mix returns for the agent question. |
| 0:39 | The camera moves across two WAV tracks and eleven MIDI parts in *Krichi* in REAPER. |
| 0:42 | The *Gulyayu* session in Logic Pro appears with a saved MCP answer. |
| 0:45 | Reversed jack noise cuts off the riff. Low and high amp feedback rise under “They say you can’t do that”. |
| 0:51 | The artist mix returns at 2:42 in the song and plays through its final 18 seconds. |
| 0:57 | The address, QR and five features stay on screen until 1:09. |

The notation and comparison shots are frame-accurate captures of the local player with larger staves and fewer controls for legibility. The multitrack graphic uses measured audio and MIDI note events. The agent shot presents the [saved project measurements](../examples/gulyayu/logic.json) from `logic_project` in a designed graphic. No active Logic session is required to reproduce the film.

[The source list](../assets/film/README.md) documents the two screenshots and four CC0 sound recordings. The QR encodes [the repository address](https://github.com/scadastrangelove/ftmi).

The integrated Live view follows the same transport as Score and Rehearsal. It interpolates 24 precomputed bands from local demo recordings to avoid cross-origin audio restrictions on file URLs. A parallel analyser taps the score synth's ScriptProcessorNode in the pinned alphaTab release. Test this connection after any alphaTab upgrade. Single-file rehearsal exports use five energy envelopes measured from decoded audio. Long files without a waveform need a browser that supports media element capture for reactive levels. Auto Flip needs a score or tempo. Reduced motion keeps the mark still.

The browser suite checks the integrated view with both playback engines, mobile and desktop layouts, a custom audio export and a portable score. It also checks [standalone Live](FTMI-live.html) with its own 128 BPM demo and the artist mix.

```sh
.venv/bin/python -m pip install mido==1.3.3 qrcode==8.3.1
.venv/bin/python tools/walkthrough.py output/frames --preview
.venv/bin/python tools/walkthrough.py output/film.mp4
.venv/bin/python tools/cover.py output/cover
```

The [README loop](cover.gif) follows seconds 36–42 of the soundtrack at 24 fps. Copy `cover.gif` and `cover.png` from the generated folder to `docs/` after review. The PNG is the reduced-motion version.

Choose unused destinations. All renders need the browser setup above, the built player and FFmpeg. Preview generates stills and an MP3. The final encode uses H.264 and stereo AAC. The film uses the local Arial Black and Menlo fonts on macOS. Installed substitutes can change text spacing. Review the preview before rendering on a new machine.

See [Logic MCP](../integrations/logic-mcp/README.md) for the separate macOS checks.

## Rehearsal kit acceptance

`npm test` builds an excerpt from the bundled stems and checks its first guitar contour and drum entry. A generated fixture covers the case where a high answer competes with a low riff. The tests also exercise group decisions, MIDI and GP readback, changing bar durations, forced fingerings, edited drafts and refusal to overwrite files. The browser suite opens a detached kit, compares source and synth, changes all four skins while looping and checks file links on desktop and phone layouts.

To check an individual kit, run this from the root with the browser dependencies above. Use only a locally built FTMI page. Add `--browser chromium` if using the Chromium bundled with Playwright instead of Chrome.

```sh
.venv/bin/python skills/rehearsal-pack/scripts/check_player.py output/opening
```

The checker opens a separate copy of the HTML offline at widths 1280 and 390. It checks part and recording names, 75% playback, looping, skin changes, section positions, Live, returning from recordings to the synth, and every GP/MIDI download against the exported files. Check In/Out manually on the selected passage. In a separate listening pass, use [review](rehearsal-kit.md#check-a-passage) to compare a moving upper voice, repeated attacks and the return to rhythm. The optional FluidSynth test runs when the binary is present.

For a fresh-agent test, work in a clean checkout with no previous chat history, generated output or reference transcription. Give the agent a project or a folder of original stems and a plain request such as “Prepare this song for band rehearsal, including guitar tabs.” Keep the intended lineup and reference passages separate from that request.

1. Before answering any questions, record which material the agent actually inspected. Did it distinguish raw clips, processed returns, project edits and MIDI? Did it find a short high phrase independently of the track name?
2. For an ambiguous song, check whether it identifies the competing parts with a timestamp and asks what one player should do. Supply the musician's answer. A hint from the tester counts as assisted discovery.
3. Review the riff before the change, the entire solo and the return. Check missing attacks, fingerings and alignment against the source. Separately verify **Score**, **Rehearsal**, the four skins, playback after moving the HTML and the downloaded notes.
4. Save the initial question, reply, evidence and verdict in private output. Log any manual correction or untested behavior. Report a partial pass if the UI works but the musical handoff is missing.

Do not commit the session, private acceptance notes or test exports. The public fixture covers the behavior without distributing a band's project.
