import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {spawnSync} from 'node:child_process';
import {buildKit} from '../packages/kit/build.mjs';
import {decode,encodeWave,rate} from '../packages/kit/audio.mjs';
import {review} from '../packages/kit/review.mjs';
import {buildSession} from '../skills/build-reaper/scripts/project.mjs';

const read = f=>JSON.parse(fs.readFileSync(f,'utf8'));
const tone = (hz,sec)=>Math.sin(2*Math.PI*hz*sec);

function fixture(t) {
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'ftmi-passage-'));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  const file=name=>path.join(root,name);
  const a=Float32Array.from({length:rate*5},(_,i)=>{
    const s=i/rate;
    if(s<1||s>=3.5)return 0;
    return s<2.5 ? .6*tone(110,s) : .19*tone(200,s)+.6*tone(600,s);
  });
  fs.writeFileSync(file('guitar.wav'),encodeWave(a));
  fs.writeFileSync(file('second.wav'),encodeWave(a));
  const plan={title:'Room',bpm:120,meter:'4/4',grid:16,start:.5,bars:2,barSeconds:[0,2,4.12567],
    sources:[{name:'Guitar',file:'guitar.wav'},{name:'Second',file:'second.wav'}],
    tracks:[{name:'A',role:'guitar',source:'Guitar',events:[
      {step:4,length:14,notes:[45]},{step:20,length:4,notes:[55]}]}]};
  const input=file('plan.json'), out=file('kit');
  const build=()=>{fs.writeFileSync(input,JSON.stringify(plan));return buildKit({input,out})};
  return {file,out,plan,build};
}

test('Review shows attacks and several simultaneous peaks in raw source seconds',async t=>{
  const {file}=fixture(t);
  const opts={input:file('guitar.wav'),start:'0.3',end:'4.3',out:file('listen')};
  const r=read(await review(opts));
  assert.ok(r.attacks.some(row=>Math.abs(row.source-1)<.035&&row.bandDb.length===4));
  const peaks=r.frames.find(f=>f.source===3).peaks;
  assert.ok(Math.abs(peaks[0].hz-600)<2);
  assert.ok(peaks.some(p=>Math.abs(p.hz-200)<2));
  assert.deepEqual(r.frames[0].peaks,[]);
  assert.equal((await decode(file('listen/source.wav'))).length,rate*4);
  await assert.rejects(review(opts),/already exists/);
  const out=file('bad');
  await assert.rejects(review({...opts,out,end:6}),/past/);
  await assert.rejects(review({...opts,out,end:80}),/60 seconds/);
  await assert.rejects(review({...opts,out,gm:true}),/kit folder/);
  assert.ok(!fs.existsSync(out));
});

test('Kit review keeps bar, source and player clocks distinct, including held notes and stale MIDI',async t=>{
  const {file,out,build}=fixture(t);
  await build();
  const opts={input:out,part:'A',from:'2',out:file('review')};
  const r=read(await review(opts));
  assert.equal(r.start,2.5);
  assert.equal(r.playerStart,2);
  assert.equal(r.frames[0].bar,2);
  assert.deepEqual(r.written.map(e=>[e.bar,e.player,e.pitches[0]]),[[1,.5,'A2'],[2,2.5314,'G3']]);
  assert.match(fs.readFileSync(file('kit/START_HERE.md'),'utf8'),/player 0.000 s · source 0.500 s/);
  const bad={...opts,out:file('bad')};
  await assert.rejects(review({...bad,part:'B'}),/Choose --part/);
  await assert.rejects(review({...bad,through:3}),/inclusive/);
  await assert.rejects(review({...bad,source:'Unknown'}),/Choose --source/);
  fs.writeFileSync(file('kit/part-1.mid'),'changed');
  await assert.rejects(review(bad),/Rebuild/);
  assert.ok(!fs.existsSync(bad.out));
});

test('Optional GM comparison places an excerpt of the written line after the recording and gap',async t=>{
  if(spawnSync('fluidsynth',['--version']).error?.code==='ENOENT') return t.skip('No FluidSynth');
  const {file,out,build}=fixture(t);
  await build();
  const r=read(await review({input:out,from:1,through:2,part:'A',gm:true,out:file('ab')}));
  const comparison=await decode(file('ab/compare.wav'));
  const start=Math.round(r.compare.score*rate);
  assert.ok(Math.abs(start-4.62567*rate)<2);
  assert.ok(comparison.subarray(start-rate/2,start).every(x=>x===0));
  assert.ok(comparison.subarray(start).some(x=>Math.abs(x)>.01));
});

test('Derived recordings share headroom and preserve source identity, order, export and rebuild',async t=>{
  const {file,out,plan,build}=fixture(t);
  plan.sources.unshift({name:'Together',mix:[{source:'Guitar'},{source:'Second'}],decision:'Compare with one player.'});
  plan.sources.push({name:'Guide',mix:[{source:'Guitar',gainDb:-6.0206}],decision:'Solo at half gain.'});
  await build();
  const d=read(file('kit/draft.json'));
  assert.deepEqual(d.sources[0].members,['Guitar','Second']);
  assert.deepEqual(d.sources.map(x=>x.name),['Together','Guitar','Second','Guide']);
  const mixed=await decode(file('kit/mix-1.wav')), half=await decode(file('kit/mix-4.wav'));
  assert.equal(mixed.length,5*rate);
  const peak=x=>x.reduce((m,v)=>Math.max(m,Math.abs(v)),0);
  assert.ok(Math.abs(peak(mixed)-.95)<.0001);
  assert.ok(Math.abs(peak(mixed)/peak(half)-4)<.001);
  const r=read(await review({input:out,part:'A',source:'Guide',from:1,out:file('solo')}));
  assert.equal(r.recording,'Guide');
  const session=await buildSession({kit:out,out:file('project')});
  assert.equal(session.summary.media[0].offset,plan.start);
  assert.equal(session.summary.media[0].name,'Together');
  fs.unlinkSync(file('kit/mix-1.wav'));
  await buildKit({input:file('kit/draft.json'),out:file('rebuilt')});
  assert.deepEqual(await decode(file('rebuilt/mix-1.wav')),mixed);
});

test('Mix rejects ambiguous, duplicate, nested and unaligned sources before writing files',async t=>{
  const {file,out,plan,build}=fixture(t);
  const m={name:'Minus',mix:[{source:'Guitar'}]};
  plan.sources.push(m);
  await assert.rejects(build(),/decision/);
  m.decision='Rehearsal only';
  m.mix.push({source:'Guitar'});
  await assert.rejects(build(),/unique/);
  m.mix[1].source='Minus';
  await assert.rejects(build(),/unique/);
  m.mix[1].source='Second';
  fs.writeFileSync(file('second.wav'),encodeWave(new Float32Array(rate*6)));
  await assert.rejects(build(),/alignment/);
  assert.ok(!fs.existsSync(out));
});
