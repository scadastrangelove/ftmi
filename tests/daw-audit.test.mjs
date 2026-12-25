import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {decodeWave} from '../packages/kit/audio.mjs';

const cli = fileURLToPath(new URL('../skills/daw-workflows/scripts/lookup.mjs', import.meta.url));
const py = process.env.FTMI_PYTHON ? [process.env.FTMI_PYTHON] :
  process.platform === 'win32' ? ['python'] : ['python3', 'python3.12'];
const ready = py.some(p => spawnSync(p,['-B','-c','import numpy, scipy']).status===0) &&
  ['ffmpeg','ffprobe'].every(p=>spawnSync(p,['-version']).status===0);
const skip = ready ? false : 'Optional Python audio dependencies or FFmpeg unavailable';
const rate = 48000;

function wav(fn, seconds=3) {
  const size=rate*seconds*4, b=Buffer.alloc(44+size);
  b.write('RIFF'); b.writeUInt32LE(size+36,4); b.write('WAVEfmt ',8);
  b.writeUInt32LE(16,16); b.writeUInt16LE(1,20); b.writeUInt16LE(2,22);
  b.writeUInt32LE(rate,24); b.writeUInt32LE(rate*4,28); b.writeUInt16LE(4,32);
  b.writeUInt16LE(16,34); b.write('data',36); b.writeUInt32LE(size,40);
  for(let i=0;i<size/4;i++){
    const [l,r]=fn(i);
    b.writeInt16LE(l,44+i*4); b.writeInt16LE(r,46+i*4);
  }
  return b;
}

function fixture(t) {
  const base=fs.mkdtempSync(path.join(os.tmpdir(),'ftmi-audit-'));
  t.after(()=>fs.rmSync(base,{recursive:true,force:true}));
  const save=(file,data)=>fs.writeFileSync(path.join(base,file),data);
  const read=file=>fs.readFileSync(path.join(base,'report',file));
  const run=(...args)=>spawnSync(process.execPath,[cli,'audit','--input','.', '--out','report',...args],{cwd:base,encoding:'utf8'});
  return {base,run,save,read};
}

test('Audit checks the original PCM, finds a phase loss, a dropout and an impulse at their source times', {skip}, t=>{
  const {base,save,read,run}=fixture(t);
  const tone=i=>Math.round(2500*Math.cos(2*Math.PI*1000*i/rate));
  const lead=i=>[tone(i), i<rate ? -tone(i) : tone(i)];
  const other=i=>i>=rate && i<rate+480 ? [0,0] : i===2*rate ? [23000,0] : [1000,1000];
  const a=wav(lead);
  save('01 Lead.wav',a); save('02 Extra.wav',wav(other)); save('03 Print.wav',a);
  save('mix.wav',wav(i=>lead(i).map((v,c)=>v+other(i)[c])));
  const args=['--exclude','03 Print.wav','--reference','mix.wav','--title','</script><img src=x>'];
  const r=run(...args);
  assert.equal(r.status,0,r.stderr);
  const d=JSON.parse(read('audit.json'));
  assert.equal(d.tracks.length,2);
  assert.equal(d.reference.comparison.exactPCM,true);
  assert.equal(d.reference.comparison.peakError,0);
  const get=kind=>d.events.find(x=>x.kind===kind);
  assert.equal(get('Impulse').start,2);
  assert.equal(get('Mono loss').start,0);
  assert.equal(get('Zero gap').time,'00:01.000');
  assert.match(get('Sustained tone').evidence,/1000 Hz/);
  const mono=decodeWave(read(get('Mono loss').modes.Mono.file));
  assert.ok(mono.channelData[0].subarray(0,rate).every(s=>s===0));
  assert.match(read('markers.csv').toString(),/00:02.000/);
  assert.ok(!read('audit.html').toString().includes('</script><img'));
  assert.deepEqual(fs.readFileSync(path.join(base,'01 Lead.wav')),a);
  assert.equal(run(...args).status,1);
});

test('Audit finds shared signals, a short stem, near-rail samples and headroom without rendering WAVs', {skip}, t=>{
  const {base,save,read,run}=fixture(t);
  const pair=i=>[i===rate?32767:19000,i===rate?32767:19000];
  save('2 Kick.wav',wav(pair)); save('10 Double.wav',wav(pair,2));
  assert.equal(run('--exclude','typo.wav').status,1);
  assert.ok(!fs.existsSync(path.join(base,'report')));
  const r=run('--no-audio');
  assert.equal(r.status,0,r.stderr);
  const d=JSON.parse(read('audit.json'));
  assert.equal(d.tracks[0].file,'2 Kick.wav');
  for(const name of ['Short source','Shared signal','Full scale','Sum headroom'])
    assert.ok(d.events.some(e=>e.kind===name),name);
  assert.ok(!fs.existsSync(path.join(base,'report/clips')));
  assert.equal(d.sumPeakAt,1);
});

test('A mismatching sum offers reversible mute previews and estimates a reference delay without changing files', {skip}, t=>{
  const {save,read,run}=fixture(t);
  let seed=5;
  const noise=Int16Array.from({length:rate*3},()=>{seed=(seed*16807)%2147483647;return 7000*seed/2147483647-3500});
  save('music.wav',wav(i=>[noise[i],noise[i]]));
  save('extra.wav',wav(i=>i>rate && i<rate*1.6 ? [11000,11000] : [0,0]));
  save('ref.wav',wav(i=>[noise[i-120]||0,noise[i-120]||0]));
  const r=run('--reference','ref.wav');
  assert.equal(r.status,0,r.stderr);
  const d=JSON.parse(read('audit.json'));
  assert.equal(d.reference.comparison.lags[0].samples,-120);
  const point=d.events.find(e=>e.omit?.[0].name==='extra');
  assert.ok(point.modes.REF && point.modes.SUM && point.modes['minus-T01']);
});
