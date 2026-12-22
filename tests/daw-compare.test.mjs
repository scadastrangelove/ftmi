import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {encodeWave, decodeWave, rate} from '../packages/kit/audio.mjs';

const cli = fileURLToPath(new URL('../skills/daw-workflows/scripts/lookup.mjs', import.meta.url));
const skip = spawnSync('ffmpeg', ['-version']).status === 0 ? false : 'Optional FFmpeg is unavailable';
function fixture(t) {
  const cwd = fs.mkdtempSync(path.join(os.tmpdir(), 'ftmi-ab-'));
  t.after(() => fs.rmSync(cwd, {recursive:true, force:true}));
  // A starts at 1 s. B has two seconds of preroll and is 6 dB louder.
  for (const [file, delay, level] of [['one mix.wav', 1, 0.2], ['two.wav', 2, 0.4]]) {
    const samples = new Float32Array(rate * (delay+2));
    for (let i=0; i<rate*2; i++) {
      samples[i + delay*rate] = level * (i<rate ? 0.25 : 1) * Math.sin(2*Math.PI*440*i/rate);
    }
    fs.writeFileSync(path.join(cwd,file), encodeWave(samples));
  }
  const run = (...args) => spawnSync(process.execPath,[cli, 'compare', 'one mix.wav', 'two.wav', ...args, '--out','out'],{cwd,encoding:'utf8'});
  return {cwd, run, out:path.join(cwd, 'out')};
}

test('Invalid compare ranges leave no files and existing folders survive', t => {
  const {run,out} = fixture(t);
  for (const end of ['0.1','-1','Infinity','NaN','0.9']) {
    assert.equal(run('--start','1','--end',end).status,1);
    assert.ok(!fs.existsSync(out));
  }
  fs.mkdirSync(out);
  const old = path.join(out, 'A-matched.wav');
  fs.writeFileSync(old, 'keep');
  assert.equal(run('--end','2').status,1);
  assert.equal(fs.readFileSync(old, 'utf8'),'keep');
});

test('Compare aligns independent starts, preserves changes in dynamics and trims only the louder take', {skip}, t => {
  const {run,out,cwd} = fixture(t);
  const sources = () => ['one mix.wav','two.wav'].map(f => fs.readFileSync(path.join(cwd,f)));
  const before = sources();
  const result = run('--start','1','--end','3','--b-start','2');
  assert.equal(result.status,0,result.stderr);
  assert.deepEqual(sources(),before);
  const report = JSON.parse(fs.readFileSync(path.join(out,'comparison.json')));
  assert.deepEqual(report.startSamples,[48000,96000]);
  assert.equal(report.frames,96000);
  const [a,b] = report.matched;
  assert.equal(a.trimDB,0);
  assert.ok(Math.abs(b.trimDB+6.02)<0.15);
  assert.ok(Math.abs(a.lufs-b.lufs)<=0.2 && a.peak<0 && b.peak<0);
  const clips = ['A','B'].map(n => decodeWave(fs.readFileSync(path.join(out,n+'-matched.wav'))));
  for (const clip of clips) {
    assert.equal(clip.sampleRate,48000);
    assert.equal(clip.channelData.length,2);
    const x=clip.channelData[0];
    assert.equal(x.length,report.frames);
    assert.ok(Math.abs(x[60030]/x[12030]-4)<0.1);
  }
  const [x,y] = clips.map(c=>c.channelData[0]);
  assert.ok(x.every((sample,i)=>Math.abs(sample-y[i])<0.003));
});

test('An inaudible or truncated passage cannot produce an A/B', {skip}, t => {
  const {run,out} = fixture(t);
  for (const [end, reason] of [['0.8', /measurable/], ['4', /whole requested range/]]) {
    const result = run('--end',end);
    assert.equal(result.status,1);
    assert.match(result.stderr,reason);
    assert.ok(!fs.existsSync(out));
  }
});
