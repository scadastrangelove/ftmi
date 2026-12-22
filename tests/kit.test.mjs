import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {parseMidi} from 'midi-file';
import {arrange,clock,guitarPro} from '../packages/kit/score.mjs';
import {buildKit} from '../packages/kit/build.mjs';
import {inspectAudio} from '../packages/kit/analyze.mjs';
import {inspect} from '../packages/kit/inspect.mjs';
import {rate,preview} from '../packages/kit/audio.mjs';
import {parseScore} from '../packages/player/builder.mjs';

function fixture(t){
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'ftmi-band-'));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  // A low ostinato with a new, louder high line halfway through.
  const pcm=Float32Array.from({length:rate*5},(_,i)=>{
    const x=i/rate,tone=hz=>Math.sin(2*Math.PI*x*hz);
    return .2*tone(110)+(x<2?0:.5*tone(x<3?440:523.25));
  });
  fs.writeFileSync(path.join(root,'wet.wav'),Buffer.from(preview(pcm,pcm.length).url.split(',')[1],'base64'));
  const d={title:'Band',bars:2,bpm:120,barSeconds:[0,2,4.5],grid:16,meter:'4/4',start:0,
    sections:[{bar:1,name:'Low'},{bar:2,name:'Answer',hint:'</script><script>unexpected()</script>'}],
    sources:[{name:'Print',file:'wet.wav',members:['Dry','Amp']}],
    tracks:[{name:'Guitar',role:'guitar',source:'Print',range:[40,55]}]};
  const input=path.join(root,'plan.json'),out=path.join(root,'kit');
  const build=()=>{fs.writeFileSync(input,JSON.stringify(d));return buildKit({input,out})};
  return {d,build,root,out};
}
test('An ambiguous group needs a decision. A changed register is flagged before merging parts',async t=>{
  const {d,build,out,root}=fixture(t);
  await assert.rejects(build(),/decision/);
  assert.ok(!fs.existsSync(out));
  d.sources[0].decision='One guitarist, check the answer';
  const page=await build();
  const draft=JSON.parse(fs.readFileSync(path.join(out,'draft.json')));
  assert.ok(draft.tracks[0].upperRegisterChecks.includes(2));
  assert.equal(draft.tracks[0].events[0].notes[0],45);
  assert.equal(fs.readFileSync(page,'utf8').includes(d.sections[1].hint),false);
  assert.equal((await inspect(path.join(root,'wet.wav'))).files[0].duration,5);
  await assert.rejects(build(),/already exists/);
});

test('Switch registers in one part. Variable downbeats, edits and exported pitches survive rebuilding',async t=>{
  const {d,build,out,root}=fixture(t);
  d.sources[0].decision='One player switches registers';
  d.tracks[0].passages=[{bar:2,through:2,range:[60,82]}];
  await build();
  const input=path.join(out,'draft.json');
  const draft=JSON.parse(fs.readFileSync(input));
  const pitches=draft.tracks[0].events.map(e=>e.notes[0]);
  assert.deepEqual([...new Set(pitches)],[45,69,72]);
  const score=parseScore(path.join(out,'band.gp'));
  assert.equal(score.bars.length,2);
  assert.deepEqual(score.tracks[0].tuning,[40,45,50,55,59,64]);
  const {tracks}=parseMidi(fs.readFileSync(path.join(out,'band.mid')));
  assert.deepEqual(tracks[0].filter(e=>e.type==='setTempo').map(e=>e.microsecondsPerBeat),[500000,625000]);
  assert.deepEqual(tracks[1].filter(e=>e.type==='noteOn').map(e=>e.noteNumber),pitches);
  assert.deepEqual(parseMidi(fs.readFileSync(path.join(out,'part-1.mid'))).tracks[1],tracks[1]);
  draft.tracks[0].events[0].notes=[47];
  fs.writeFileSync(input,JSON.stringify(draft));
  const revision=path.join(root,'revised');
  await buildKit({input,out:revision});
  const info=await inspect(path.join(revision,'band.mid'));
  assert.deepEqual(info.files[0].tracks[1].range,[47,72]);
  assert.match(fs.readFileSync(path.join(revision,'tabs.txt'),'utf8'),/Bar 2 · 2.000 s/);
});

test('Chords, cross-bar ties, nonstandard tuning and percussion pass GP readback',t=>{
  const {d}=fixture(t);
  d.meter='6/8';
  d.tracks=[{role:'guitar',name:'Drop C',tuning:[36,43,48,53,57,62],events:[
    {step:0,length:3,notes:[36,43,48],strings:[6,5,4]},{step:10,length:6,notes:[67]}]},
    {role:'drums',name:'Drums',tuning:[],events:[{step:3,length:1,notes:[36,42]},{step:14,length:1,notes:[38]}]}];
  const bytes=guitarPro(d,arrange(d));
  const score=parseScore('test.gp',Buffer.from(bytes));
  assert.equal(score.bars[0].meter,'6/8');
  assert.equal(score.tracks[1].drums,true);
  d.tracks[0].events[0].strings=[6,6,4];
  assert.throws(()=>arrange(d),/fingering/);
  delete d.tracks[0].events[0].strings;
  d.tracks[0].events[1].step=2;
  assert.throws(()=>arrange(d),/overlap/);
  d.barSeconds=[0,2,1];
  assert.throws(()=>clock(d),/order/);
});
test('Reject source drift beyond the available media before making output',async t=>{
  const {d,build,out}=fixture(t);
  d.sources[0].decision='One part';
  d.start=1;
  await assert.rejects(build(),/ends before/);
  assert.ok(!fs.existsSync(out));
});
test('The bundled MP3 excerpt recovers the first lead contour and delayed drums without a DAW',async t=>{
  const {out}=fixture(t);
  await buildKit({input:'examples/gulyayu/kit.json',out});
  const {tracks}=JSON.parse(fs.readFileSync(path.join(out,'draft.json')));
  const firstBar=Array.from({length:16},(_,i)=>tracks[0].events.find(e=>e.step<=i&&i<e.step+e.length)?.notes[0]);
  assert.deepEqual(firstBar,[64,64,67,67,66,66,67,62,64,64,67,67,66,66,62,62]);
  assert.equal(tracks[2].events[0].step,64);
});

test('The inventory finds a short high answer without a tempo or an instrument name',()=>{
  const pcm=Float32Array.from({length:rate*18},(_,i)=>{
    const x=i/rate,tone=hz=>Math.sin(2*Math.PI*x*hz);
    const melody=[440,523.25,587.33,659.26][Math.floor(x*2)%4];
    return .25*tone(110)+(x>=7&&x<11?.55*tone(melody):0);
  });
  const result=inspectAudio(pcm);
  assert.deepEqual(result.upperRegisterWindows[0],[7,11]);
  assert.deepEqual(inspectAudio(new Float32Array(rate)).upperRegisterWindows,[]);
});
