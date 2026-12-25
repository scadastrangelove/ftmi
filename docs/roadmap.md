# How to use the workflow roadmap

Open [the interactive roadmap](https://scadastrangelove.github.io/ftmi/roadmap.html) or open `roadmap.html` in a checkout. Pick a workflow to see the musician’s request, its steps, verification scope and links. **Copy prompt** prepares a request for an agent in the FTMI repository. The page itself never launches an app, uploads music or executes a task.

Select any step to see the other workflows using it. **Skills** lists these reusable operations by reach. The six installable agent skills in [AGENTS.md](../AGENTS.md) cover broader jobs. A workflow's `owner` names its first agent skill. The individual steps can span multiple tools.

## How to read the map

- **Estimated demand** is an editorial estimate based on recurring musician requests and how early a task unlocks other work. There is no usage tracking. The position in the workflow array determines the rank. Skill usage counts distinct workflows in this catalog.
- **Not built** means the complete FTMI route is missing. **Should work** means a procedure exists and the complete outcome still needs checking. **Tested** links to a check, scoped trial or worked session. Check what it actually covered, including manual steps, operating system and version. A fixture test cannot certify a live installation.
- **Priority** is a separate choice of what to implement or verify next. A tested step can still need better coverage. **Has example** means there is a linked example input, demonstration or result. An example alone never promotes a status.
- A workflow and its skills are assessed separately. A session may have succeeded with a manual step. A conditional check like a three-point drift test may need its own trial. The order of skills is a reading order. Use the guide to decide which steps apply.

## Agent access

Use [roadmap.json](../roadmap.json) directly, or run the following from the repository root with Node 20+. All queries are local and read-only.

```sh
npm run --silent roadmap -- list --priority
npm run --silent roadmap -- skills --status missing --json
npm run --silent roadmap -- find "kick bass"
npm run --silent roadmap -- find logic_compressor --json
npm run --silent roadmap -- show prepare --json
npm run --silent roadmap -- show route --json
npm run --silent roadmap -- list --category Rehearsal --example
```

A workflow expands to ordered skill records. A skill expands to its dependent workflows. Both include the agent prompt. Where available, the optional `tools` list names relevant MCP operations. Confirm that the connected server exposes them. Use the returned `guide`, `proof` and `example` paths relative to the repository root. Read the actual instructions before making edits. Existing DAW cases retain their lookup IDs, for example `npm run --silent daw -- show prepare`. Style notes are available through that lookup.

## Contributing

Edit only the catalog for a data change. Keep stable lowercase IDs across workflows and skills. Every workflow needs an owner skill, a request, ordered step IDs and a scoped note. Include a guide for a documented procedure and a proof path for a tested entry. Report remaining limitations, including any external helper. Keep links relative and public. Update the linked DAW recipe when changing its operating procedure.

```sh
npm run roadmap -- build
npm test
```

Commit the regenerated `roadmap.html` with the catalog. The template is in `templates/roadmap.html`, with shared search and navigation logic under `packages/roadmap`. The Pages builder regenerates the public copy and includes the public JSON. A hash such as `#prepare` or `#route` opens that entry directly.

## Private examples

To link local files, create an ignored `output/roadmap-links.json` keyed by workflow or skill ID. For example, after building an audit in `output/audit` use the following mapping.

```json
{"audit":{"My listening queue":"output/audit/audit.html"}}
```

Run `npm run roadmap -- build --local` and open `output/roadmap.html`. Use `--local` with a query if the agent should see these examples. The normal build and Pages never read this file. Keep the local page and its linked material private.

## Logic Remote checks

The catalog includes results from development builds. A card marked **Development build** can describe a tool ahead of the published package. Check the connected MCP tool list first. An installed server can predate these operations. The linked [Remote guide](../integrations/logic-mcp/NETWORK.md) covers pairing and command feedback. Check the version and confirm the target by its current track UUID. Use a project copy for a trial and record the original state before a change.

| Task | Tools to check | Verify |
| --- | --- | --- |
| Measure the same bars | [`logic_remote_measure`](../integrations/logic-mcp/MIXING.md#levels) | From stopped, preview `bar=9, to_bar=13, times=3` for three passes over bars 9–12. Playback is audible on the connected Mac. Check `verified`, silent tracks and run spread. |
| Group adjacent tracks | `logic_remote_stack`, `logic_remote_routing` | Confirm Tracks focus, the new parent, every child output and unaffected neighbors. Compare the dry renders if available. |
| Read and adjust an insert | `logic_remote_plugin_inventory`, `logic_remote_plugin_set` | Confirm the plug-in, slot, parameter, units and resolution. Preview one move and read it again. Restore the initial value explicitly if needed. |
| Try a preset | `logic_remote_plugin_insert`, `logic_remote_plugin_preset` | Confirm format and target. List the exact preset path. Compare the settings and audition a matched passage. Verify restore before expanding the trial. |
| Share a reverb | `logic_remote_sends`, `logic_remote_routing` | Check send mode, level, bus and receiving aux. Confirm one dry path and one wet return. Record the original levels separately. |

The [live mixing report](mix-checks.md#logic-remote) covers seven mixer actions and recovery on Logic 11.1.2. The [meter tests](../integrations/logic-mcp/MIXING.md#what-was-checked) cover repeated passes and compressor gain reduction. Network checks on Logic 10.6.2 cover reading and changing plug-in parameters. The [local mastering test](../integrations/logic-mcp/MASTERING.md#what-was-checked) covers native automation, alternatives, a stereo bounce and a matched comparison. The shared-reverb and preset workflows also require a listening comparison. A native project bounce includes file destination and output validation beyond the remote command.

### Parameter preview

On a build with `logic_remote_plugin_inventory` and `logic_remote_plugin_set`, confirm the track UUID, slot, plugin name and units. For a Compressor in the first effect slot, replace the placeholder with the UUID from that session and preview the request.

```json
{"track":"<track UUID>","slot":0,"plugin":"Compressor","changes":[{"name":"Threshold","value":-23}],"apply":false}
```

Check the proposed value and keep the original position for recovery. A preview makes no audible change.

## Timecoded audit

For separated stems use [Soundcheck before mixing](../skills/daw-workflows/references/stem-qc.md) with `audit --stem-qc`. The roadmap tracks sync, residual, overlap, cancellation and returns independently. Source attribution and instrument review need listening. Tracker event matching and voice consistency are open work. See the [six-set pilot](stem-checks.md).

Use one aligned set of stems. Keep reference mixes, alternate separations and technical difference tracks out of the main sum. Check the duration and sample rate of each file. Locate potential clipping, dropouts, transient spikes, shared signals and mono losses.

Make a short listening queue with a timecode, source name, measurement and listening question for each event. Compare the source, interacting pair and full mix across the same range. A large pairwise loss may be inaudible in the mix. Keep the report and clips local.

## Compare dry renders

Use two deterministic renders with identical start, length, sample rate, bit depth and channel count. Disable normalization and dither. In a fresh session, invert one print and sum both at unity. For an exact test compare corresponding decoded PCM samples before any volume matching. If any sample differs, check the first difference for an offset, additional dry path, gain change or time-varying processing.

## Check a channel strip

Check the track header and the mixer strip together. An imported track named Kick In may still use the strip Audio 1. Confirm the child's output bus, the receiving aux input and its final destination. Note any separate sends. Check the slot, format and insert order again after editing. Verify the actual gain and blend on the reopened effect and preserve a separate copy of the session.
