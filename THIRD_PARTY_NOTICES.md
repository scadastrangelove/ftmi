# Third-party notices

Score pages embed these components from the pinned `@coderline/alphatab` 1.9.0 package. Open **? → alphaTab · Bravura · SONiVOX licenses** in the player for the bundled notices.

| Component | Use | Files |
| --- | --- | --- |
| alphaTab | Guitar Pro import, notation and synthesized playback | [MPL 2.0](licenses/alphaTab-MPL-2.0.txt) · [Package and version](package-lock.json) |
| Bravura | Music engraving font | [SIL Open Font License and copyright](licenses/Bravura-OFL.txt) |
| SONiVOX | Sound bank for the score and demo MIDI renders | [Sonic Network notice](licenses/SONiVOX.txt) · [Apache 2.0](licenses/Apache-2.0.txt) |

The JavaScript, font and sound bank are embedded from the installed distribution. The local audio rehearsal page for a single recording omits these score components. The Logic integration installs its own [Python dependencies](integrations/logic-mcp/requirements.lock) in a local virtual environment.

The local kit commands use `fft.js` for spectral analysis, `wav-decoder` and `mpg123-decoder` for audio decoding and `midi-file` for MIDI import and export. These are build-time dependencies. See the [locked versions](package-lock.json) and their installed package notices.

The optional [REAPER integration](integrations/reaper-mcp/README.md) includes a patch for `reaper/mcp_bridge.lua` and `reaper/mcp_snapshot_lib.lua` from [mthines/reaper-mcp 0.121.0](https://github.com/mthines/reaper-mcp/tree/d20df9a937d27e4cc63016f0f1e8347343dd64e6). Copyright (c) 2026 Mads Thines Coello. See the [MIT license](licenses/reaper-mcp-MIT.txt). The server and its dependencies are installed separately.

The example song, recordings, edits, MIDI arrangements, scores, screenshots and video are included for demonstration. No separate license has been granted for the original FTMI code, music or artwork.

The film also includes four CC0 recordings of guitar cables and amplifier feedback. [Film sources](assets/film/README.md) lists the sound authors, links and edits.
