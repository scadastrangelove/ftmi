# REAPER MCP trial for FTMI

> Find the kick and bass. Try a stronger kick in the chorus. Give me two level-matched clips, then put the mix back.

Use the [portable builder](../../skills/build-reaper/SKILL.md) for your song if you only need a project or a quiet desktop. This optional macOS integration uses [mthines/reaper-mcp 0.121.0](https://github.com/mthines/reaper-mcp/tree/d20df9a937d27e4cc63016f0f1e8347343dd64e6). The live trial runs against a new eight-second session with generated sources. It never accepts a path to an existing song. The separate manual connection below lets an agent work in an open session.

## Make the fixture without opening a DAW

Run from the FTMI root with Node 20+ and the usual FTMI dependencies installed. Use fresh output directories.

```sh
mkdir -p output
node integrations/reaper-mcp/trial.mjs fixture --out output/first-mix
```

Open `Trial.rpp` with its four WAVs. The tempo is 120 BPM. The chorus starts at bar 3 (4 seconds). The two Guitar tracks have different takes and initial levels. Their identical names are intentional. The mix plan is in `trial.json`.

## Run the MCP comparison

Use an initialized REAPER installation on macOS and FFmpeg with the ebur128 filter. The pinned server stays in a private local folder. The integration uses a 54-tool profile covering the project, tracks, media, markers and snapshots. This profile includes writes. The trial disables server telemetry and update checks. No cloud account, Python sidecar, web interface or model is required.

```sh
npm run --silent reaper -- doctor
npm install --prefix .private/reaper121 --save-exact --ignore-scripts --no-audit --no-fund --omit=optional @mthines/reaper-mcp@0.121.0 @modelcontextprotocol/sdk@1.32.3
node integrations/reaper-mcp/trial.mjs live --allow-windows --install .private/reaper121 --out output/first-live
```

**REAPER can take focus.** This happened with both the hidden launch flags and warm plug-in indexes. The trial copies the indexes and the configured CoreAudio output name into a fresh profile. REAPER may prompt about devices, plug-ins or evaluation. On timeout, check the reported profile and the job's process before starting another trial. Leave other instances alone. The worker saves and exits only its own single stopped test project. A normal exit removes the temporary profile. Keep the output directory private.

| Check | Evidence |
| --- | --- |
| Identify sources | `get_project_info`, `list_regions`, `list_tracks` and `list_media_items` must match the generated project. |
| Try an edit | Save a scoped full-chunk snapshot. Change only the chorus items by +2 dB on Kick and −3 dB on Bass. Read all four tracks again. |
| Compare | Render A and B in REAPER. Confirm the verse is identical and the chorus differs. Trim the louder comparison clip to the quieter clip and measure both again within 0.15 LU of the target. Listen to `A-matched.wav` and `B-matched.wav`. |
| Restore | Recall the snapshot, check status, track count, warnings and items. Compare every PCM sample in `Restored.wav` with A. Headers and timestamps can differ. |
| Test a stale snapshot | Save a parameter snapshot of one guitar. Swap the two. Expect refusal before a write. Restore the original order and check both takes and faders. |

`worker.json` records focus samples and the reorder result. `comparison.json` records measured levels and sample checks. `calls.jsonl` is a private log with absolute paths. Add `--with-open-session` to hold a second disposable instance open and compare its project, tracks, items and snapshot list before and after the test. This adds a second launch. Focus samples identify the application. They cannot distinguish its instances.

For upstream regression work, `--upstream` runs the original Lua on the same disposable fixture. On 0.121.0 the other guitar changed from 0.30 to 0.65 linear gain after the reorder. The trial checks Undo, restores the order and returns status 2 when it reproduces that bug. The [local patch](snapshot-guard.patch) checks saved track GUIDs and send destinations before the first write. Full chunks also check the original layout because a receive can reference another track. Old snapshots lack the identity data. Avoid restoring them after structural edits. A successful response alone does not establish a correct recall.

## Connect an existing REAPER session deliberately

Skip this section for the trial. Use a copy of the session first. If another bridge is installed or running, keep it separate. The setup command below stages files in an unused directory and prints the two paths. It leaves REAPER, the action list and client configuration alone.

```sh
node integrations/reaper-mcp/prepare.mjs --install .private/reaper121 --out .private/reaper121/bridge
```

1. Check **Options → Show REAPER resource path**. The default is the user's macOS REAPER folder. For another installation pass the correct directory via `--resource`. Avoid running two bridges against the same directory.
2. With the musician's agreement, use **Actions → Show action list → New action → Load ReaScript** and select the prepared `mcp_bridge.lua`. Run it once in the intended instance. This registers actions in REAPER and starts a local file bridge. Keep the folder and its sibling libraries in place. The trial's `startup.lua` belongs exclusively to the disposable worker.
3. Add the generated `ftmi-reaper` stdio entry from `mcp.example.json` to the chosen MCP client and reconnect. Keep existing entries. This file contains local paths. The server may report that a separately loaded bridge is missing until it sees a heartbeat. Confirm the running action and resource path before considering any setup changes.
4. Start with `get_project_info`. Match the exact project path, transport and expected track count. Read regions and media items. Use take names, times and audio to disambiguate doubles. Stop on a changed tab, recording, unconfirmed target or ambiguous routing. An active bridge follows the selected project tab.
5. For a requested edit, use a unique snapshot name and explicit `trackIndices`. Set `fullChunk=true` to include items, envelopes and complete inserts. A recall can replace intervening edits. Check the captured count and snapshot path. Record render settings separately. Render to fresh files and check both the intended move and an unaffected passage. Recheck the project before recall. After a timeout, inspect state before retrying.
6. Stop the deferred action in REAPER when finished and disconnect the client. Remove the action entries if desired. This setup adds no startup script to the normal profile. The optional connection exposes only the selected categories. Extra analyzers, sidecars and JSFX require separate setup.

## Use the same passage in Logic

Create an embedded AAF from either trial directory with Python 3.12 and pyaaf2. The helper reopens the file and checks all four embedded sources and both clip boundaries on each track.

```sh
python3.12 -m pip install --target .private/reaper121/python pyaaf2==1.7.1
PYTHONPATH=.private/reaper121/python python3.12 -B integrations/reaper-mcp/logic_fixture.py output/first-mix
```

Use [the Logic workflow](../../skills/assist-logic/SKILL.md). Record the original `logic_session`, selection and transport before switching projects. AAF import, the Region inspector and Bounce use Logic's interface and can bring it forward.

1. Open `Trial.aaf` in a separate disposable Logic project at 48 kHz and 120 BPM. Save the project. Verify its path, four mono tracks, eight regions, unity faders and pan law. The guitars have unique source names and their starting trims are printed.
2. With playback stopped and automation writing off, save a `logic_mix_snapshot` for Kick and Bass. Try +2 and −3 dB on their faders with `logic_fader_ride`. Read back the displayed dB values. Restore and require an empty snapshot diff before bouncing. The snapshot covers visible faders, pans, mute and solo. Region gain and automation are outside its scope.
3. Use a fresh folder for the three bounces. Select all eight regions for the range from bar 1 to bar 5. Bounce `A.wav` as interleaved stereo PCM, 48 kHz, 24-bit, offline, with normalization, dithering and audio tail off.
4. In the Region inspector select only Kick at bars 3–5. Verify the selection and set Gain to +2 dB. Repeat for Bass at bars 3–5 with −3 dB. Verify the faders still read 0 dB. Keep a separate editable copy if desired. Reselect all eight regions and bounce `B.wav`.
5. Reset the two region gains to their original values, read both back and bounce `Restored.wav` over the same range. Close only the disposable project. Check the original project's path, selection and transport again.

Run the same PCM checks as REAPER with the directory containing the three WAVs. The comparison writes new files. Listen to the matched clips. `logic_rank_sounds` can also score their envelopes without touching the open project.

```sh
node --input-type=module -e "import {compare} from './integrations/reaper-mcp/compare.mjs'; console.log(compare(process.argv[1]))" output/logic-bounces
```

## What was verified

On macOS with REAPER 7.86 the stock server reproduced the wrong-track restore. The patched bridge refused it, kept the second session unchanged and recovered all 384,000 stereo frames. The persistent manual connection was tested for offline tool discovery only.

Logic Pro X 10.6.2 imported the same fixture. The local MCP restored both faders with an empty diff. We used macOS Accessibility for AAF import, region gain and three native bounces. The first 192,000 stereo frames stayed identical across A and B. The recovered bounce matched all 384,000 frames of A. Both DAWs produced matched chorus clips at −18.9 LUFS. The Logic and REAPER mixes differed by about −101 dBFS RMS across DAWs. The AAF contains rounded 16-bit guitar trims. Check exact recovery against each DAW's own baseline.

The two patched Lua files come from the pinned upstream revision under the [MIT license](../../licenses/reaper-mcp-MIT.txt). The disposable trial and manual staging both check the patched files before use. Keep the notice and re-run the baseline and protected trials before upgrading.
