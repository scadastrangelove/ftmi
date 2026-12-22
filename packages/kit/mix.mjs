import {rate} from './audio.mjs';

// Each mix is a flat list of aligned recordings. A single trim for all
// requested mixes preserves the balance when switching to a minus-one.
export function planMixes(sources) {
  const inputs = new Map(), mixes = [];
  if (!Array.isArray(sources)) throw Error('List the audio sources first');
  for (const [i, source] of sources.entries()) {
    if (source.mix === undefined) continue;
    if (!Array.isArray(source.mix) || !source.mix.length || typeof source.decision!=='string' || !source.decision.trim())
      throw Error('Give each mix a list of inputs and a musical decision');
    const mix = {file:'mix-'+(i+1)+'.wav', audio:null};
    const names = new Set();
    for (const {source:name, gainDb=0} of source.mix) {
      const input = sources.find(s=>s.name===name);
      if (!input || input.mix !== undefined || names.has(name))
        throw Error('Mix inputs must be unique, named recordings. Check '+name);
      if (!Number.isFinite(gainDb) || gainDb < -120 || gainDb > 24)
        throw Error('Use a gainDb value between -120 and +24');
      names.add(name);
      if (!inputs.has(input)) inputs.set(input, []);
      inputs.get(input).push({mix, gain:10**(gainDb/20)});
    }
    source.file = mix.file;
    source.members = [...names];
    mixes.push(mix);
  }

  function add(input, samples) {
    for (const {mix,gain} of inputs.get(input) ?? []) {
      mix.audio ??= new Float32Array(samples.length);
      if (Math.abs(mix.audio.length-samples.length) > rate*.025)
        throw Error('Mix inputs must have the same duration. Check alignment for '+input.name);
      const n = Math.min(samples.length, mix.audio.length);
      for (let i=0; i<n; i++) mix.audio[i] += samples[i]*gain;
    }
  }

  function finish() {
    let peak = 0;
    for (const {audio} of mixes) {
      let level = 0;
      for (const x of audio) level = Math.max(level, Math.abs(x));
      if (!(level>1/32767)) throw Error('Silent mix. Check the sources, gains and phase.');
      peak = Math.max(peak, level);
    }
    if (peak>.95) for (const {audio} of mixes)
      for (let i=0; i<audio.length; i++) audio[i] *= .95/peak;
    return mixes;
  }
  return {add,finish};
}
