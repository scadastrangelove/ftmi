# Session and delivery

## prepare

**Mix prep. Organize a multitrack into groups and give me a starting balance.**

1. [Map the sources](moves.md#map) and [check the clock](moves.md#clock). Find the intended edit, reference and any missing media. A stereo bounce on a track named “Mix” can silently double the song.
2. Propose families by what moves together in the arrangement. A common starting layout is reference, drums, bass, guitars, keys, lead, backing vocals, effects and returns. Keep alternate takes, DI/amp pairs, printed effects and triggers distinguishable. Use existing names and stable IDs in the map.
3. For organization alone, use visual groups or a proposed layout. When submix control is requested, [trace the routing](moves.md#route) before and after each bus. Check whether moving a source changes reverb level or a sidechain. Keep the reference on a comparable monitor path outside the export.
4. Audition the original routing against the organized copy at unchanged levels. An unexplained tonal or level change means stop and find the altered path. Then [build a balance](session.md#balance) if requested.

**Return** a source-to-group map, uncertain assignments, a routing check and the saved copy or proposed changes. Separate “needs musician input” from “missing media.”

## align

**The stems drift out of time or the MIDI starts a bar late.**

[Measure landmarks](moves.md#clock) before setting a project tempo. Check export start, pickup, sample-rate interpretation, timebase and automatic stretch on import. Match at the same musical events, including one after a tempo change.

- Fixed offset across the song → try a single group shift on a copy. Move associated mics and dry/wet pairs together.
- Growing error → compare durations against the original. Check wrong rate interpretation before resampling. For a live performance map the grid to the music unless a fixed tempo was requested.
- Sudden jump → look for an alternate edit, inserted bar or missing splice. Correct the affected section while keeping earlier anchors fixed.
- Small differences that reverse with the groove → [inspect timing](rhythm.md#groove) before moving anything.

**Return** measured before/after offsets and the chosen time map. Check an untouched fourth event. If sources belong to different takes, describe the mismatch instead of forcing a global stretch.

## balance

**Build a rough static mix with level, pan and basic EQ.**

Choose a focal element and [listen](moves.md#listen) to both a dense and sparse section. Keep intentional bus coloration audible. Check whether the reference was mastered more loudly. Leave output headroom without changing how hard a deliberate effect is driven.

1. Establish the anchor, then add its rhythmic and harmonic support. Bring in supporting parts until they contribute. For a singer-led song, listen to the lyric early. For a groove-led song, check kick and bass first.
2. Pan for separation, checking [mono](moves.md#mono-check). Preserve true stereo pairs. If a part needs constant gain to be heard, check [masking](repair.md#masking). If only a few words vanish, [ride the phrase](repair.md#vocal).
3. Listen for low buildup and harshness at matched level. [Test a band](moves.md#band) only where the complaint survives fader and pan changes. Check whether removing lows also removes the player's body or the room. Skip processing on tracks already working.
4. [Compare](moves.md#compare) the first pass against the starting mix, then check an unworked section.

**Return** a rough bounce or fader plan, the audible reason for each corrective move and the next issue in priority order. Leave final loudness processing for a separate request.

## bus-processing

**Process channels and buses, check summing and compare against a first mix.**

1. Keep the musician's approved balance as A. Duplicate the saved project for B. Record the start, end, rate, faders, pans, region gain and active automation. If A includes outboard gear, random effects or live instruments, print it twice to establish how repeatable it is.
2. Before inserting processors, [trace the routing](moves.md#route). Group parts that should share a fader or detector. Check each child output against the receiving bus input, then follow the bus to the intended destination. Preserve existing sidechains and parallel paths. Check the original faders again after grouping.
3. Print the routed version at the same clock, bit depth, pan law and output level. For deterministic PCM use [the null check](../../../docs/roadmap.md#compare-dry-renders) before any loudness matching. An exact null proves the new routing preserved this render. A difference needs investigation. Check for duplicate dry paths, muted tracks, offsets, gain, dither and time-varying processing. Stop here if the difference is unexplained.
4. [Listen](moves.md#listen) to a sparse verse, the band entrance and a dense phrase. Treat individual problems on their own strips. A low keyboard part can mask the bass only when the arrangement fills out. [Test a band](moves.md#band) and check the quiet opening again. Leave useful drum bleed and natural arrivals intact.
5. Add shared dynamics only when the parts should move together. Check the [detector](moves.md#detector), audible attack and recovery, Auto Gain, output trim and wet mix. If the kick pulls down the cymbals, back off the drum compressor or change what triggers it. Check the interaction between lead and harmony compressors. For space on a serial insert preserve the direct sound. A fully wet return belongs on a parallel path with an independent dry feed.
6. Reopen changed processors and read their actual units. Check for disabled bands, quantized times, bypass, changed formats and unexpected auto compensation. Print B including the decay. [Compare](moves.md#compare) several short pairs at matched loudness and the full song at a fixed listening level. [Check mono](moves.md#mono-check) and at least one untreated passage.

**Return** both project paths, the routing check, a channel and bus map with actual settings, matched excerpts with timecodes and one musical trade-off to listen for. Keep the final prints separate from the matched copies.

## mono

**Check phase cancellation when the mix gets thin in mono after layering.**

[Check mono](moves.md#mono-check) on the full mix and the suspect family. [Trace parallel paths](moves.md#route). If one source disappears by itself, inspect its stereo treatment. If the problem starts when another channel joins, inspect the mic pair, doubled print, sample or delayed return.

On related signals try bypassing the extra path, testing polarity and correcting a measured delay separately. Keep natural room arrivals and independent performances intact. If the sound swirls even on one isolated channel, investigate [separation damage](production.md#rebuild) or modulation. A global flip cannot repair changing artifacts.

**Return** the responsible pair or path, the reversible change and [comparison](moves.md#compare) in both stereo and mono. If the trade-off is intentional width, let the musician choose.

## deliver

**Print instrumentals, backing tracks, stems or a mix for another DAW.**

Specify what must reconstruct the approved mix and what should remain editable. [Map](moves.md#map) and [trace](moves.md#route) groups, sends, keys and side effects before soloing anything. Decide whether effects live in a stem or a separate return. A vocal-minus version may still have vocal delay throws. Muting the vocal may also remove a compressor key.

Print the approved reference first. Use a common origin, length, rate and sufficient tails. Preserve shared sidechains where intended. Avoid printing the same shared return into every stem. Include dry alternatives only where useful. Export MIDI with tempo and pickup information for editable parts.

[Reimport](moves.md#print) and audition the recombined result against the reference. If source and route are deterministic, inspect the aligned polarity-inverted difference. Separate passes through nonlinear processing or time-varying effects need not cancel. Listen to the actual differences.

**Return** named files, a reconstruction note, intentional omissions and checks on the intro, densest section and last decay.

## comp

**Build one vocal or band performance from several takes.**

[Map](moves.md#map) takes, linked mics, pickups and alternate lyrics. Retain the original playlists. Start with the take that carries the emotional arc. Mark the exact phrases that interrupt it. Compare each alternative in the sentence or groove, including the breath and the next attack.

For a vocal, prefer intact words or connected phrases with matching vowel, tone and distance. For a live band or multi-mic drums, audition all linked channels from the same take together. Make linked cuts unless an isolated overdub is truly independent. [Crossfade](moves.md#edit) where the sound supports it. Check spill, doubled syllables, sustain, ambience and [mono](moves.md#mono-check) across joins.

**Return** an editable comp and a take sheet with bar or time, source take and reason. [Compare](moves.md#compare) an uninterrupted pass with the comp. Restore a less perfect phrase if the assembled performance sounds less convincing.

## reference

**Compare my mix with a reference and tell me what to fix first.**

Choose corresponding musical passages, such as a sparse verse and a full chorus. If the productions differ radically, pick the one trait to borrow. [Route](moves.md#route) the reference outside the mix processing while keeping monitoring identical. [Match perceived level](moves.md#compare) before judging tone. Keep the reference out of exports.

Check focal element, kick-to-bass balance, section contrast, stereo width, attack and tail. A spectral difference can come from orchestration, key, register or mastering. Reproduce the suspected fault at two listening levels. When possible, test the cause in the session with one move. Follow [masking](repair.md#masking), [depth](repair.md#space) or [dynamics](production.md#dynamics) based on what changed.

**Return** time pairs, the most consequential audible differences and a ranked next move for each. State which traits should stay different. Avoid matching an isolated stem to a full-mix curve.

## mastering

**Check a finished mix for release, loudness and translation.**

Get the actual destination requirements and the best available mix. If unspecified, report the measured starting point and compare a conservative listening copy. Preserve the supplied master. [Check a reference](session.md#reference), [mono](moves.md#mono-check), the quietest reveal, the densest section and the largest transient.

Measure whole-program integrated loudness and true peak with a suitable meter when available. Label sample peaks separately. Inspect transitions, silence, clicks, distortion and low-end translation. If the defect is in one instrument, request or make a mix revision before heavy processing. If the mix holds up, audition the smallest tonal or level change and check the loudest hits for distortion or pumping. [Compare](moves.md#compare) at matched level, then listen at intended delivery level.

**Return** the approved version, measured values with units and scope, unresolved trade-offs and [export checks](moves.md#print) for the actual files. If data compression matters, audition a decoded copy separately. A playback normalization setting does not prescribe the loudness of a master.
