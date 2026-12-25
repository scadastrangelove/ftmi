<a href="https://youtu.be/lAAwmjvOCDo">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/cover.png">
    <img src="docs/cover.gif" width="100%" alt="FTMI:// Fuck That. Make It. Watch the 69-second film on YouTube.">
  </picture>
</a>

**[▶ Play along](https://scadastrangelove.github.io/ftmi/)**　·　**[Workflow roadmap](https://scadastrangelove.github.io/ftmi/roadmap.html)**　·　**[Watch on YouTube · 1:09](https://youtu.be/lAAwmjvOCDo)**　·　**[Build a rehearsal kit](#build-a-rehearsal-kit)**　·　**[REAPER](#reaper)**　·　**[Logic Pro MCP](integrations/logic-mcp/README.md)**

# FTMI for musicians

Take a song from a recording to band practice. Follow the tab, loop a tricky bar, isolate the drums and hear the same riff in another arrangement. The browser demo opens on *Gulyayu* with the artist mix ready to play.

For your own songs, use the [Guitar Pro player](skills/practice-score/SKILL.md), [band rehearsal kit](skills/rehearsal-pack/SKILL.md), [REAPER project builder](skills/build-reaper/SKILL.md), [MIDI take editor](skills/humanize-midi/SKILL.md) or [Logic Pro skill](skills/assist-logic/SKILL.md) with a coding agent.

## F██K THE MUSIC INDUSTRY

Music was never supposed to come with a list of things you can't do.

Wrong format. Wrong software. Wrong subscription. Wrong genre.

Fuck that.

Take it apart. Learn it. Play it. Change it. Make it yours.

**FTMI — Fuck That. Make It.**

## Five questions from the rehearsal room

Follow *Gulyayu* from a Suno recording to the rehearsal room. The same riff runs through six mixes, two playable scores and four MIDI arrangements. The film also shows *Krichi* in REAPER.

| In the film | Try it |
| --- | --- |
| **No tabs?** | [Follow the lead guitar over the Suno edit](https://scadastrangelove.github.io/ftmi/#backing=suno) or bring your own [Guitar Pro score](skills/practice-score/SKILL.md). |
| **Rehearsal tonight?** | [Loop the hard part](https://scadastrangelove.github.io/ftmi/#mode=rehearsal), slow it down and take the [band notes](examples/gulyayu/rehearsal.md) with you. |
| **Wrong genre?** | Compare Heavy, Heavy Haze and Progressive over the same bars. Open the [editable arrangements](examples/gulyayu/midi) to try your own ideas. |
| **A hundred stems. No session?** | See how [three source parts](#inside-gulyayu) became a four-part arrangement. Open the band MIDI or import the individual parts into your DAW. |
| **Your DAW won't talk to your agent?** | Connect the [Logic Pro MCP bridge](integrations/logic-mcp/README.md) and ask about your project. |

## Get started

[Open the player](https://scadastrangelove.github.io/ftmi/) and press **Space**. Switch between Score and Rehearsal while the song plays. Press **Z** for [FTMI Live](#ftmi-live).

For offline practice, [download the ZIP](https://github.com/scadastrangelove/ftmi/archive/refs/heads/main.zip), extract it and open `index.html` in a recent desktop Chrome browser. Keep the adjacent `examples` folder in place. The offline score starts with the synthesizer. Choose **Backing → Artist mix** to hear the recording.

[![Gulyayu in the Steel skin, with the artist mix selected at Riff I](docs/steel.jpg)](https://scadastrangelove.github.io/ftmi/#mode=rehearsal&skin=steel)

## Try one riff

1. Choose **Rehearsal → Riff I** at 1:00. Press **Loop** and **Play**.
2. Press **1**, **2** and **3** to compare the edited Suno stems, the MIDI render and the artist's mix. Click a name to keep your place. Click a waveform to seek.
3. Switch to **Score → Original → Lead Guitar**. Choose **75%**. The tab follows the same recording. Click a note to jump back.
4. Choose **Progressive → Drums** and press **6** for the rearranged mix. Choose **Drums** under **Backing** to isolate the fill.
5. Open **Files** for editable MIDI, Guitar Pro scores, listening copies and the rehearsal sheet.

**Space** toggles playback. **← / →** move between sections. **L** loops the section. With a recording, press **I** and **O** to set a shorter loop and **Reset** to clear it. **?** opens the guide.

## Play along with a recording

Open the score with [Artist mix](https://scadastrangelove.github.io/ftmi/#backing=artist) or [Suno edit](https://scadastrangelove.github.io/ftmi/#backing=suno). In **Score**, choose a written part and select **Backing** independently. Press **1–6** for a full mix or **0** for the score synthesizer and its **Solo** button. When a recording has isolated parts, the second menu lets you listen to one of them while reading any written part.

The six recordings share a 60-bar timeline. Selecting a take from Score leaves the written arrangement in place so you can compare interpretations. Rehearsal and Score share playback, speed and custom In/Out points. Returning to the synthesizer clears custom time marks. Some recorded notes and fills differ from the transcription.

[![Lead guitar tab following Artist mix](docs/backing.jpg)](https://scadastrangelove.github.io/ftmi/#backing=artist)

## Pick a skin

Change **Skin** while playing. The section, part, loop and playback position stay in place. The player remembers your choice when local storage is available.

| Skin | Preview | Best place to try it |
| --- | --- | --- |
| [Steel](https://scadastrangelove.github.io/ftmi/#mode=rehearsal&skin=steel) | [Green waveforms and a navy playlist](docs/steel.jpg) | Compare takes |
| [Noir](https://scadastrangelove.github.io/ftmi/#skin=noir) | [Light notes on a dark staff](docs/noir.jpg) | Read the lead line |
| [Tracker](https://scadastrangelove.github.io/ftmi/#mode=rehearsal&skin=tracker) | [Yellow displays on slate](docs/tracker.jpg) | Follow the drum accents |
| [Paper](https://scadastrangelove.github.io/ftmi/#skin=paper) | [Light score and roomier controls](docs/paper.jpg) | Practice at a music stand |

Steel, Noir and Tracker adapt the earlier FTMI listening and skin mockups. The demo's analyzer shows 24 frequency bands measured from the selected listening copy. White on the waveform marks the practice range in these three skins.

Click the [FTMI mark](assets/brand/mark/FTMI-mark.svg) or press **F** to trigger a Flip. The five columns follow the demo recording and snap into the logo every two bars. The header rests when paused or when your device requests reduced motion. The header and tab icons travel with a standalone export.

## FTMI Live

[Start with the artist mix](https://scadastrangelove.github.io/ftmi/#backing=artist). Press **Play**, then **Z** or click **Live** in the header. The visualizer follows the current recording, isolated stem or synthesized score. The loop, speed and playhead stay in place.

[![FTMI Live with the artist mix in the rehearsal player](docs/live.jpg)](https://scadastrangelove.github.io/ftmi/#mode=rehearsal&skin=tracker)

- Use **Logo** for the full wordmark or **Icon** for the five LED columns. Press **F** to flip the mark, or choose an interval with **Auto Flip**.
- Press **1–6** to compare recordings. In Score, **0** returns to the synthesizer. **Space**, **L** and the section arrows still work.
- Move the pointer or tap to reveal the controls. Press **Z** or **Esc** to return. When a browser blocks native full screen, Live fills the player window.

[Open the standalone visualizer](https://scadastrangelove.github.io/ftmi/docs/FTMI-live.html). Press **Space** to hear *Override* at 128 BPM, or drop your own audio file onto the page. Press **F** to flip the mark, **Z** for full screen or choose **Auto Flip** for a regular interval. The page analyzes audio locally and estimates the beat for imported tracks. The file works offline on its own.

## Inside Gulyayu

The 80 BPM edit runs for three minutes. Each of its 15 sections lasts four bars. All six listening copies follow that edit.

| Key | Take | What you hear |
| --- | --- | --- |
| 1 | Suno edit | Drums, bass and a combined guitar stem, cut to the band's form |
| 2 | MIDI | The transcription played back as four instruments |
| 3 | Artist mix | A separately mixed stereo bounce of the MIDI arrangement |
| 4 | Heavy | Drop C rhythm guitar and bass with stronger accents |
| 5 | Heavy Haze | A more open verse arrangement |
| 6 | Progressive | Displaced accents and new drum fills from revision 4 |

The [raw Suno MIDI](examples/gulyayu/midi/suno-draft.mid) follows the longer source. For the edit, start with one of the four [MIDI folders](examples/gulyayu/midi). Each contains a band file and four individual parts. [Original and Progressive](examples/gulyayu/scores) also have GP and GP5 scores. The guitar split is an interpretation of a shared stem. The standalone GP player uses a synthesizer. In the demo, choose **Backing → Artist mix** for the artist’s actual sound.

## Use your own music

Open the extracted FTMI folder in a coding agent that can run local commands. Put copies of your recordings or score in `input/`. Start with the job you want the agent to do.

### Build a rehearsal kit

> Read AGENTS.md and use rehearsal-pack. Get these stems ready for band practice. Ask about our lineup and tuning when it affects the parts. Give us playable tabs, Guitar Pro, MIDI and an offline player. Include a backing track without guitars.

Open `practice.html` and try a difficult change at **75%**. Choose **Solo** to hear the written line, switch **Backing** to the original stem, then take the part yourself over the rhythm section. The page carries the music with it. Keep the recordings and `draft.json` if you want to revise the arrangement.

| When you hear… | What to ask the agent |
| --- | --- |
| The riff continues under a high phrase | Find the handoff, write the upper phrase and mark where the guitarist returns to rhythm. |
| Two tracks with the same attacks | Check whether they are two players or one take through different amps before writing two parts. |
| A note that sounds an octave too high | [Review the passage](docs/rehearsal-kit.md#check-a-passage) and compare the underlying pitch with its overtones. |
| A part you want to play yourself | [Make a backing track](docs/rehearsal-kit.md#make-a-backing-track) from the remaining aligned stems. |

The [rehearsal skill](skills/rehearsal-pack/SKILL.md) guides the musical decisions. The [kit builder](docs/rehearsal-kit.md) estimates one pitch at a time per line and suggests basic drum hits from aligned WAV or MP3 recordings. Check repeated notes, chords, octave changes, bends and fills by ear. The finished demo includes manual transcription, edits and arrangements.

### Already have a score or just need a loop?

> Read AGENTS.md. Make a portable practice page from input/song.gp5. Start on bass at 75%. Test the loop, then give me a link to the page.

> Make an offline rehearsal player from input/rehearsal.wav. Label the intro at 0:00, verse at 0:12 and chorus at 0:36. Keep the original file untouched.

### Build from a terminal

Install Node.js 20 or later. Run these commands from the repository root. Each export needs a new output folder.

```sh
npm ci --ignore-scripts
npm run --silent practice -- inspect --input examples/gulyayu/audio/suno-guitar.mp3
npm run practice -- kit --input examples/gulyayu/kit.json --out output/opening
npm run practice -- score --input examples/gulyayu/scores/original.gp5 --part "Lead Guitar" --speed 0.75 --out output/lead
npm run practice -- rehearsal --input examples/gulyayu/audio/artist-band.mp3 --cues examples/gulyayu/cues.json --bpm 80 --out output/band
```

Each folder contains a standalone `practice.html`. Try the four skins in the header.

- **kit** builds the first eight bars of *Gulyayu* from audio in this example. Compare **Score synth** with **Backing → Guitars**. Choose **Minus guitars** for bass and drums alone. Open **Files** for GP and MIDI. The folder also includes `tabs.txt`, `START_HERE.md` and an editable `draft.json`. [Build a kit for your own band](docs/rehearsal-kit.md).
- **score** plays the written parts with a synthesizer.
- **rehearsal** embeds one recording. A large WAV produces a larger HTML file. For custom audio cues, use [named starts in seconds](examples/gulyayu/cues.json). Without cues the player uses four-bar blocks at a supplied 4/4 tempo or 15-second blocks without a tempo.

### Check the first two bars

```sh
npm run practice -- review --input output/opening --part "Upper guitar" --from 1 --through 2 --out output/check
```

Listen to `source.wav`. The [review report](docs/rehearsal-kit.md#check-a-passage) puts the written notes, attack times and spectral peaks on the same timeline. Add `--gm` with FluidSynth installed for `compare.wav`, which plays the source followed by the written part. [Test a kit offline](docs/testing.md#rehearsal-kit-acceptance) before sending it to the band. The HTML embeds private recordings.

## Explore the workflow roadmap

[Browse the roadmap](https://scadastrangelove.github.io/ftmi/roadmap.html) or open `roadmap.html` offline. Start with [mix prep](https://scadastrangelove.github.io/ftmi/roadmap.html#prepare), choose a step such as **Trace the signal path** and see where else it applies. Copy the prompt into an agent working in this repository. Open **Status guide** to see how demand, tests, priorities and examples are assessed.

Agents can [read the catalog](roadmap.json) or expand one task with `npm run --silent roadmap -- show prepare --json`. [Using and updating the roadmap](docs/roadmap.md) covers search, private examples and evidence.

## Work on a mix

> My kick sounds fine on its own. In the chorus it disappears under the bass. Find the cause, then give me a short comparison. I want to keep the bass slides.

The [DAW workflows](skills/daw-workflows/SKILL.md) give an agent a local set of listening tests, possible edits and ways to check the result. Start with a song, a session or a folder of stems. Use your existing DAW. A Suno export is one example of a separated mix.

| What the musician asks | Where to start |
| --- | --- |
| Sort these tracks, build a rough balance and give me stems that line up | [Session and delivery](skills/daw-workflows/references/session.md) |
| Find mouth clicks, ringing notes and harsh consonants without dulling the vocal | [Repair](skills/daw-workflows/references/repair.md) |
| Use the real kick to trigger a sample or leave room for the bass | [Rhythm](skills/daw-workflows/references/rhythm.md) |
| Rescue a separated mix, find a similar synth or decide what to replay | [Production](skills/daw-workflows/references/production.md) |

An agent can read the Markdown directly. To look up a workflow offline, use Node 20 or later from the repository root. The lookup prints instructions and shared checks. It never opens a DAW or edits audio.

```sh
npm run --silent daw -- list
npm run --silent daw -- find "metallic cymbals"
npm run --silent daw -- show kick-bass --style hip-hop
npm run --silent daw -- show rebuild bass-body --style rock-metal
```

### Find the places to audition

> Check the multitrack against the released mix. Give me timecodes and short loops where the low end cancels, the vocal gets sharp or a part disappears.

The [local audio audit](skills/daw-workflows/references/audit.md) scans a folder of common-start stems. It needs FFmpeg, FFprobe, Python 3, NumPy and SciPy. Leave out `--reference` for raw session tracks without a mix.

```sh
npm run --silent daw -- audit --input input/stems --reference input/mix.wav --out output/audit
```

Open `output/audit/audit.html` with its `clips` folder. Choose a timestamp to loop the point in context. Switch between a source, the pair, mono or the sum where relevant. Check the original before editing. The audit never launches a DAW or changes source files.

### FTMI Soundcheck

> Did the split double my kick, lose a note or change the sound of the chorus? Let me compare the original, both tracks and each mute before we mix.

Run [Soundcheck for stems](skills/daw-workflows/references/stem-qc.md) on one export at a time. Open `audit.html` to compare five frequency bands, listen to the difference where clocks agree and check repeated phrases. [What we found in six sets](docs/stem-checks.md)

```sh
npm run --silent daw -- audit --stem-qc --input input/stems --reference input/original.wav --out output/stem-check
```

> Does any part sound generated? Let me hear the moment, trace it to the session and suggest one change worth trying. Keep the deliberate glitches.

Run a [first listen](skills/daw-workflows/references/first-listen.md) with the master alone or add an earlier mix and a folder of sources. The report separates audible candidates from exploratory spectral measurements. It includes a comparison at each matching source time. Attribution and musical decisions still need listening.

```sh
npm run --silent daw -- review master.wav --artifacts --before mix.wav --sources stems --out output/first-listen
```

**Start from stems** with one synchronized export per part. Soundcheck looks for short changes in their sum, mutes each part in turn and tests a small edit on the likely source. Open the private `trials.html` when a part is localized. Switch between the sum, mute, solo and any level-matched trial. A bright accent can be exactly what makes a phrase work.

```sh
npm run --silent daw -- contribution --input input/stems --out output/parts --trials
```

Check [the listening guide](skills/daw-workflows/references/first-listen.md#try-one-change) for the thresholds and limits. Add `--listen 0 30` for a separate ten-second stem mixer at each requested start. These local previews sum files at unity gain and leave the session untouched.

### Hear the difference at the same loudness

With FFmpeg installed, compare the Suno edit and the artist's MIDI mix as the band comes in at 12 seconds.

```sh
npm run --silent daw -- compare examples/gulyayu/audio/suno-band.mp3 examples/gulyayu/audio/artist-band.mp3 --start 9 --end 17 --out output/band-in
```

Listen to `A-matched.wav` and `B-matched.wav` in the new folder. One fixed trim per clip preserves the dynamics. The original files stay untouched. Substitute two of your own renders. If the second has extra preroll, use [a separate start time](skills/daw-workflows/references/tools.md#compare-two-renders).

## REAPER

> Give the band an editable REAPER project too. Keep the original mix audible and the MIDI parts muted. Leave my desktop alone.

Use the [REAPER skill](skills/build-reaper/SKILL.md) after the kit example above. This step works without REAPER installed.

```sh
npm run reaper -- build --kit output/opening --out output/opening-reaper
```

Open `Practice.rpp` when you're ready to play. Keep the whole folder together. **Media includes complete source files**, even for an excerpt. Switch between references with the track mutes. Assign instruments to the embedded MIDI for editing by ear. Add `--gm` at build time for a separate listening WAV if FluidSynth is installed.

Already in REAPER? The skill includes optional Lua actions for inspecting the open project and adding Apple GM instruments to selected MIDI tracks. The experimental macOS native render requires explicit opt-in because plug-in scans can show windows.

Want your agent to try a mix and put it back? The optional [REAPER MCP trial](integrations/reaper-mcp/README.md) makes four synthetic tracks, tests a chorus edit, renders a matched A/B and checks the restored samples. It also tests what happens when two identically named guitar takes trade places.

## Logic Pro

Working from a saved `.logicx` package? [Check the session metadata and audio files](docs/rehearsal-kit.md#optional-logic-checks) without opening Logic. On supported saves, [inspect the arrangement](integrations/logic-mcp/SAVED.md) to trace a double through a track stack, follow tempo changes or read the original MIDI notes. An optional FFmpeg step prepares AIFF takes for listening. Check edits, vocal comping and plug-in processing against a bounce before using the raw files as the final mix.

**[FTMI for Logic Pro](integrations/logic-mcp/README.md)** gives your agent 87 MCP tools on macOS. The optional Logic 10.6.2 bridge adds five more. [Build a master in Logic](integrations/logic-mcp/MASTERING.md), automate individual insert parameters and compare level-matched bounces in a project alternative. Work on this Mac, inspect a saved project with Logic closed or connect to a second Mac running Logic on the same network.

> On my studio Mac, duplicate the drum track, quantize the copy to sixteenths and tell me how many notes moved. Leave the original alone.

On Logic 11 the agent can [run a sequence of edits](integrations/logic-mcp/OPERATIONS.md), compare MIDI notes, change the mix and take the sequence back. It can also answer a dialog raised during the connection. Reading live notes temporarily converts MIDI regions to patterns and uses the Redo history. For a read-only request, use the saved arrangement.

> Play bars 9 through 12 three times. How much does the vocal compressor take off? Show the peak and the variation between passes. Leave the mix alone.

The [network mixing guide](integrations/logic-mcp/MIXING.md) covers plug-ins, sends, buses and stacks. For a repeatable comparison, [measure the same bars](integrations/logic-mcp/MIXING.md#levels) before and after a change. The readings come from Logic’s meters. Use rendered audio for a LUFS comparison.

**How far can Remote go?** FTMI sends Logic a key command by its internal number. You can create a track, nudge selected regions or change region gain without assigning keyboard shortcuts. Logic 11.1.2 advertised 2,003 distinct commands in our test. Many depend on the focused editor and selection. Only a small subset has been tested. [See the coverage and limits](integrations/logic-mcp/README.md#what-remote-can-control).

> Which tracks have a compressor? Show me the instruments installed on this Mac and flag the tracks you haven't seen. Leave my windows and selection alone.

> Play the same bass line through four installed patches. Compare each take with my bass stem and keep the closest two as WAVs.

> On the selected bass track, use Mackie Control to list the first three pages of Compressor. You can briefly open its editor. Tell me the threshold and ratio without moving any knobs.

| Goal | Start here |
| --- | --- |
| Render the bass through local sampler patches and compare with a stem | [Match a sound](integrations/logic-mcp/READBACK.md) |
| Check pitches, timing, dynamics and controllers against the original MIDI | [Verify a region](integrations/logic-mcp/READBACK.md#verify-a-midi-region-against-a-file) |
| Move a fader, pan a track or turn a plug-in knob with Mackie Control | [Connect Mackie](integrations/logic-mcp/MACKIE.md) · [See the Gulyayu checks](integrations/logic-mcp/MACKIE.md#what-was-checked) |
| Create tracks, import MIDI, write volume automation and compare mixes | [Studio tools](integrations/logic-mcp/STUDIO.md) |
| Map installed Audio Units, saved tracks and live inserts | [Explore the inventory](integrations/logic-mcp/INVENTORY.md) |
| Find an EQ band or a synth parameter and check its value after a move | [Use LogicPad](integrations/logic-mcp/INVENTORY.md#explore-the-current-plug-in) |
| Select notes in the Piano Roll or create a separate MIDI take | [Edit MIDI](integrations/logic-mcp/MIDI.md) |
| Listen to both versions and keep the WAVs | [Capture an A/B](integrations/logic-mcp/MIDI.md#record-an-ab) |
| Find a Logic session on the network, preview a command or edit a Step Sequencer pattern | [Connect over the network](integrations/logic-mcp/NETWORK.md) |
| Duplicate a part, check the notes, adjust faders and take the changes back on Logic 11 | [Verified operations](integrations/logic-mcp/OPERATIONS.md) |
| Work in Logic 10.6.2 without it taking the focus | [Use the bridge](integrations/logic-mcp/BRIDGE.md) |

From the repository root on a Mac with Python 3.12, Xcode Command Line Tools and Node.js installed, run

```sh
(cd integrations/logic-mcp && ./setup.sh && ./check.sh)
```

Connect the [stdio server](integrations/logic-mcp/README.md#set-up) to your agent. Already connected? [Rebuild and reconnect](integrations/logic-mcp/README.md#upgrade-an-existing-connection) to pick up the new tools.

The [FTMI plugin](plugin.json) includes six skills and a [server entry](mcp.json) for compatible hosts. Choose [daw-workflows](skills/daw-workflows/SKILL.md) for a production task, [assist-logic](skills/assist-logic/SKILL.md) for Logic controls or [humanize-midi](skills/humanize-midi/SKILL.md) for a performance. File edits leave the source intact. Live controls can change the open project.

## Local development

See [builds and checks](docs/testing.md), the [player templates](templates/player) and [third-party notices](THIRD_PARTY_NOTICES.md). Keep your recordings, credentials and DAW sessions outside Git. Only the demo assets are needed to run the player.
