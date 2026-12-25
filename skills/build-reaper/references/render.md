# Experimental native render on macOS

Use only when the user requests a native render and accepts possible windows. With a quiet-desktop request, stay on the file path. `npm run --silent reaper -- doctor` checks app metadata, switch strings and available plug-in indexes without starting the app. Verify the candidate before launch. Resolve multiple eligible installs with `--app /path/to/REAPER.app` or `FTMI_REAPER_APP`. Avoid guessing by bundle ID.

```sh
npm run reaper -- render --allow-windows --kit output/opening --play 1 --out output/native
```

This renders one audio reference in a newly built project. It cannot bounce the user's open mix. The launcher checks for matching cached plug-in indexes and copies only those indexes to a temporary profile. It uses `open -n -g -j -W` with `-newinst -nosplash -noactivate -cfgfile ... -renderproject ...`. These are best-effort hints. `-nosplash` hides the splash and `-noactivate` concerns existing instances. A cold profile displayed a **Scanning VST plugins** window in a local test. Changed plug-ins and dialogs can still take focus.

Check `render.log` and `render.json`. A verified output needs a readable 48 kHz stereo WAV, expected duration and nonzero signal. On a scan, missing cache, modal or timeout stop automation. Inspect only the job's process and paths. A timeout ends the wait and can leave the worker running. Never retry in a loop, kill REAPER by name, edit the normal profile, use `-nonewinst` to inject a job or send a global quit. Deliver the file-only project when native rendering is unavailable.
