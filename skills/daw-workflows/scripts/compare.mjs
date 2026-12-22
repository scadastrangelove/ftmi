// Fixed-gain listening copies. Keep the two source renders and their dynamics intact.
import fs from 'node:fs';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {parseArgs} from 'node:util';

const rate = 48000;
const names = ['A', 'B'];

function ffmpeg(...args) {
  const r = spawnSync('ffmpeg', ['-nostdin', '-hide_banner', '-nostats', '-n', ...args], {encoding:'utf8'});
  if (r.error?.code === 'ENOENT') throw Error('Install FFmpeg with the ebur128 filter to compare audio.');
  if (r.error) throw r.error;
  if (r.status !== 0) throw Error(r.stderr.trim().slice(-800) || 'FFmpeg could not process the excerpt.');
  return r.stderr;
}

function measure(input) {
  const log = ffmpeg(...input, '-af', 'ebur128=peak=true:framelog=verbose', '-f', 'null', '-');
  const summary = log.split('Summary:').at(-1);
  const lufs = Number(summary.match(/I:\s+(-?[\d.]+) LUFS/)?.[1]);
  const peak = Number(summary.match(/Peak:\s+(-?[\d.]+) dBFS/)?.[1]);
  if (!Number.isFinite(peak) || !Number.isFinite(lufs) || lufs <= -70)
    throw Error('No measurable loudness. Choose a longer, audible passage and check FFmpeg ebur128 support.');
  return {lufs, peak};
}

function sample(time) {
  const index = Math.round(time * rate);
  if (!Number.isFinite(time) || time < 0 || !Number.isSafeInteger(index)) throw Error('Use nonnegative times in seconds.');
  return index;
}

export function matchPassages(files, start, end, bStart, out) {
  const starts = [sample(start), sample(bStart)];
  const frames = sample(end) - starts[0];
  if (frames < 0.4 * rate) throw Error('Select at least 0.4 seconds of audio.');
  const work = fs.mkdtempSync(path.join(out, '.ab-'));
  try {
    const sources = files.map((file, i) => {
      const raw = path.join(work, names[i] + '.pcm');
      const filter = 'aresample=' + rate + ',atrim=start_sample=' + starts[i] + ':end_sample=' + (starts[i] + frames);
      ffmpeg('-protocol_whitelist', 'file', '-i', path.resolve(file), '-map', '0:a:0', '-af', filter,
        '-ac', '2', '-f', 'f32le', raw);
      if (fs.statSync(raw).size !== frames * 2 * 4) throw Error(names[i] + ' does not cover the whole requested range.');
      const input = ['-f', 'f32le', '-ar', String(rate), '-ac', '2', '-i', raw];
      return {input, ...measure(input)};
    });
    // Equal loudness without boosting either clip. Allow for intersample peaks.
    const target = Math.min(...sources.map(s => s.lufs - Math.max(0, s.peak + 1)));
    const matched = sources.map(({input, lufs}, i) => {
      const name = names[i], trimDB = Number((target - lufs).toFixed(2));
      const dest = path.join(work, name + '-matched.wav');
      ffmpeg(...input, '-af', 'volume=' + trimDB + 'dB', '-c:a', 'pcm_s16le', dest);
      const measured = measure(['-i', dest]);
      if (Math.abs(measured.lufs - target) > 0.15 || measured.peak >= 0)
        throw Error('Check the passage. Output loudness or true peak is outside tolerance.');
      return {name, inputLUFS:lufs, trimDB, ...measured};
    });
    if (Math.abs(matched[0].lufs - matched[1].lufs) > 0.2) throw Error('The rendered clips differ by more than 0.2 LU.');
    for (const name of names) {
      const file = name + '-matched.wav';
      fs.copyFileSync(path.join(work, file), path.join(out, file), fs.constants.COPYFILE_EXCL);
    }
    return {sampleRate:rate, frames, startSamples:starts, matched};
  } finally {
    fs.rmSync(work, {recursive:true, force:true});
  }
}

export function compareCommand(args) {
  const {values, positionals} = parseArgs({args, allowPositionals:true, options:{
    start:{type:'string', default:'0'}, end:{type:'string'}, 'b-start':{type:'string'}, out:{type:'string'}
  }});
  if (positionals.length !== 2 || !values.end || !values.out)
    throw Error('Use compare A.wav B.wav --start 4 --end 8 [--b-start 9] --out output/chorus');
  for (const file of positionals) {
    if (!fs.statSync(file).isFile() || !/\.(wav|aiff?|mp3|flac)$/i.test(file))
      throw Error('Choose two local WAV, AIFF, MP3 or FLAC files.');
  }
  const out = path.resolve(values.out);
  fs.mkdirSync(path.dirname(out), {recursive:true});
  fs.mkdirSync(out, {mode:0o700});
  try {
    const report = matchPassages(positionals, Number(values.start), Number(values.end), Number(values['b-start'] ?? values.start), out);
    report.sources = positionals.map(file => path.basename(file));
    fs.writeFileSync(path.join(out, 'comparison.json'), JSON.stringify(report,null,2) + '\n', {flag:'wx'});
    return report.matched.map(x => x.name + '-matched.wav  ' + x.lufs + ' LUFS  ' + x.peak + ' dBTP').join('\n') + '\n' + out;
  } catch (error) {
    try { fs.rmdirSync(out); } catch { /* Leave any completed output in place. */ }
    throw error;
  }
}
