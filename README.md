<a href="https://youtu.be/lAAwmjvOCDo">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/cover.png">
    <img src="docs/cover.gif" width="100%" alt="FTMI:// Fuck That. Make It. Watch the 69-second film on YouTube.">
  </picture>
</a>

**[▶ Play along](https://scadastrangelove.github.io/ftmi/)**　·　**[Watch on YouTube · 1:09](https://youtu.be/lAAwmjvOCDo)**　·　**[Use your own music](#use-your-own-music)**　·　**[Logic Pro MCP](integrations/logic-mcp/README.md)**

# FTMI for musicians

Take a song from a recording to band practice. Follow the tab, loop a tricky bar, isolate the drums and hear the same riff in another arrangement. The browser demo opens on *Gulyayu* with the artist mix ready to play.

For your own songs, use the [Guitar Pro player](skills/practice-score/SKILL.md), [rehearsal player](skills/rehearsal-pack/SKILL.md), [MIDI take editor](skills/humanize-midi/SKILL.md) or [Logic Pro skill](skills/assist-logic/SKILL.md) with a coding agent.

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

Open this folder in a coding agent that can run local commands. Place a copy of your score or recording in `input/`. Try one of these prompts.

> Read AGENTS.md. Make a portable practice page from input/song.gp5. Start on bass at 75%. Test the loop, then give me a link to the page.

> Make an offline rehearsal player from input/rehearsal.wav. Label the intro at 0:00, verse at 0:12 and chorus at 0:36. Keep the original file untouched.

The [score skill](skills/practice-score/SKILL.md) starts with existing Guitar Pro notation. The [rehearsal skill](skills/rehearsal-pack/SKILL.md) plays one recording. The example's transcription, stem edits and alternate arrangements were prepared separately.

### Build from a terminal

Install Node.js 20 or later. Run these commands from the repository root. Each export needs a new output folder.

```sh
npm ci --ignore-scripts
npm run practice -- score --input examples/gulyayu/scores/original.gp5 --part "Lead Guitar" --speed 0.75 --out output/lead
npm run practice -- rehearsal --input examples/gulyayu/audio/artist-band.mp3 --cues examples/gulyayu/cues.json --bpm 80 --out output/band
```

Open the new `practice.html`. It includes the input media and can move by itself. A large WAV produces a larger HTML file. The accompanying `song.json` and `START_HERE.md` describe the export. For custom audio cues, use [named starts in seconds](examples/gulyayu/cues.json). Without cues the player uses four-bar blocks at a supplied 4/4 tempo or 15-second blocks without a tempo.

## Logic Pro

**[FTMI for Logic Pro](integrations/logic-mcp/README.md)** gives your agent 60 local MCP tools on macOS. Try a question about the open session, compare sounds with Logic closed or make a reversible change on a project copy.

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

From the repository root on a Mac with Python 3.12, Xcode Command Line Tools and Node.js installed, run

```sh
(cd integrations/logic-mcp && ./setup.sh && ./check.sh)
```

Connect the [stdio server](integrations/logic-mcp/README.md#set-up) to your agent. Already connected? [Rebuild and reconnect](integrations/logic-mcp/README.md#upgrade-an-existing-connection) to pick up the new tools.

The [FTMI plugin](plugin.json) includes four skills and a [server entry](mcp.json) for compatible hosts. Choose [assist-logic](skills/assist-logic/SKILL.md) for a session or [humanize-midi](skills/humanize-midi/SKILL.md) for a performance. File edits leave the source intact. Live controls can change the open project.

## Local development

See [builds and checks](docs/testing.md), the [player templates](templates/player) and [third-party notices](THIRD_PARTY_NOTICES.md). Keep your recordings, credentials and DAW sessions outside Git. Only the demo assets are needed to run the player.
