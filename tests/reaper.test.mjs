import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {spawnSync} from 'node:child_process';
import {writeMidi} from 'midi-file';
import {preview,rate} from '../packages/kit/audio.mjs';
import {buildSession,sequence} from '../skills/build-reaper/scripts/project.mjs';
import {launchArgs,pluginIndexes,verifyRender} from '../skills/build-reaper/scripts/quiet.mjs';

function work(t){
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'ftmi-rpp-'));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  return root;
}
const demo='examples/gulyayu/midi/original/band.mid';
function smf(){
  return Buffer.from(writeMidi({header:{format:1,ticksPerBeat:480},tracks:[
    [{deltaTime:0,type:'setTempo',microsecondsPerBeat:500000},
     {deltaTime:480,type:'setTempo',microsecondsPerBeat:750000},
     {deltaTime:0,type:'timeSignature',numerator:3,denominator:4,metronome:24,thirtyseconds:8},
     {deltaTime:0,type:'marker',text:'Turn'},
     {deltaTime:480,type:'endOfTrack'}],
    [{deltaTime:0,type:'trackName',text:'Guitar"\n  <TRACK'},
     {deltaTime:0,type:'programChange',channel:2,programNumber:28},
     {deltaTime:12,type:'noteOn',channel:2,noteNumber:60,velocity:95},
     {deltaTime:18,type:'controller',channel:2,controllerType:1,value:20},
     {deltaTime:450,type:'pitchBend',channel:2,value:2048},
     {deltaTime:360,type:'noteOff',channel:2,noteNumber:60,velocity:16},
     {deltaTime:0,type:'endOfTrack'}]
  ]}));
}

test('Full Gulyayu MIDI stays editable, on the original clock and silent until instruments are chosen',async t=>{
  const out=path.join(work(t),'band');
  const {summary,project}=await buildSession({midi:demo,out});
  assert.equal(summary.duration,180);
  assert.equal(summary.ppq,960);
  assert.equal(summary.regions.length,15);
  assert.deepEqual(summary.midi.map(p=>p.attacks),[891,1336,1071,534]);
  const rpp=fs.readFileSync(project,'utf8');
  assert.equal(rpp.match(/MUTESOLO 1 0 0/g).length,4);
  assert.doesNotMatch(rpp,/MUTESOLO 0|<FXCHAIN|FILE "\//);
  await assert.rejects(buildSession({midi:demo,out}),/already exists/);
  await assert.rejects(buildSession({midi:demo,out:out+'2'},true),/no instrument/);
  assert.ok(!fs.existsSync(out+'2'));
});

test('Kit and recording travel together. Crossing a tempo and meter change preserves messages and excerpt offset',async t=>{
  const root=work(t), out=path.join(root,'first');
  const wav=Buffer.from(preview([.5],rate*2).url.split(',')[1],'base64');
  const draft={start:.75,sources:[{name:'Mix',file:'mix.wav'},{name:'Stem',file:'stem.WAV'}]};
  fs.writeFileSync(path.join(root,'draft.json'),JSON.stringify(draft));
  fs.writeFileSync(path.join(root,'band.mid'),smf());
  for(const s of draft.sources)fs.writeFileSync(path.join(root,s.file),wav);
  const {summary}=await buildSession({out,kit:root,play:'2'});
  assert.equal(summary.duration,1.25);
  assert.deepEqual(summary.regions,[{name:'Turn',start:.5}]);
  assert.deepEqual(summary.media.map(m=>[m.offset,m.length,m.muted]),[[.75,1.25,true],[.75,1.25,false]]);
  const moved=path.join(root,'moved');
  fs.renameSync(out,moved);
  for(const s of draft.sources)fs.unlinkSync(path.join(root,s.file));
  for(const m of summary.media)assert.deepEqual(fs.readFileSync(path.join(moved,m.file)),wav);
  const rpp=fs.readFileSync(path.join(moved,'Practice.rpp'),'utf8');
  assert.equal(rpp.match(/\n  <TRACK/g).length,3);
  assert.equal(rpp.match(/MUTESOLO 0/g).length,1);
  assert.ok(!rpp.includes(root));
  assert.match(rpp,/PT 0\.5 80 1 262147/);
  assert.match(rpp,/SOFFS 0\.75/);
  assert.deepEqual(rpp.split('\n').map(s=>s.trim()).filter(s=>s.startsWith('E ')),[
    'E 0 c2 1c 00','E 12 92 3c 5f','E 18 b2 01 14','E 450 e2 00 50','E 360 82 3c 10','E 120 b2 7b 00'
  ]);
  await assert.rejects(buildSession({out,kit:root}),/ENOENT/);
  await assert.rejects(buildSession({out,kit:root,play:4}),/one audible/);
  assert.ok(!fs.existsSync(out));
  assert.throws(()=>sequence(Buffer.from(writeMidi({header:{format:0,ticksPerBeat:480},tracks:[
    [{deltaTime:0,type:'sysEx',data:[1,2,3]}]]}))),/Unsupported MIDI event/);
});

test('Render refuses to start without opt-in. Command line requests a separate worker',t=>{
  const root=work(t);
  const run=spawnSync(process.execPath,['skills/build-reaper/scripts/reaper.mjs','render','--out',path.join(root,'job'),
    '--app',path.join(root,'nonexistent.app'),'--midi',demo],{encoding:'utf8'});
  assert.equal(run.status,1);
  assert.match(run.stderr,/--allow-windows/);
  assert.deepEqual(fs.readdirSync(root),[]);
  assert.deepEqual(launchArgs('DAW.app','My session.rpp','job.ini'),
    ['-n','-g','-j','-W','-a','DAW.app','--args','-newinst','-nosplash','-noactivate',
      '-cfgfile','job.ini','-renderproject','My session.rpp']);
});

test('No cold or incompatible resource folder. Index copy excludes scripts and user preferences',t=>{
  const dir=work(t);
  const write=(f,s='data')=>fs.writeFileSync(path.join(dir,f),s);
  const get=()=>pluginIndexes('7.86.0_build',dir).map(f=>path.basename(f)).sort();
  assert.throws(get,/matching/);
  write('reaper-install-rev.txt','7.86\0');
  write('reaper.ini'); write('reaper-license.rk'); write('__startup.lua');
  write('reaper-auplugins64.ini');
  write('reaper-vstplugins_arm64.ini','');
  assert.throws(get,/warm VST/);
  write('reaper-vstplugins_arm64.ini');
  assert.deepEqual(get(),['reaper-vstplugins_arm64.ini']);
  write('reaper-install-rev.txt','7.8');
  assert.throws(get,/matching/);
});

test('A render receipt requires valid stereo audio, including extensible WAV, duration and signal',t=>{
  const file=path.join(work(t),'print.wav');
  const data=Buffer.alloc(68+4800*4);
  data.write('RIFF'); data.writeUInt32LE(data.length-8,4);
  data.write('WAVEfmt ',8); data.writeUInt32LE(40,16);
  data.writeUInt16LE(0xfffe,20); data.writeUInt16LE(2,22);
  data.writeUInt32LE(48000,24); data.writeUInt32LE(48000*4,28);
  data.writeUInt16LE(4,32); data.writeUInt16LE(16,34);
  data.writeUInt16LE(22,36); data.writeUInt16LE(16,38); data.writeUInt32LE(3,40);
  Buffer.from('0100000000001000800000aa00389b71','hex').copy(data,44);
  data.write('data',60); data.writeUInt32LE(data.length-68,64);
  fs.writeFileSync(file,data);
  assert.throws(()=>verifyRender(file,.1),/Silent/);
  data.writeInt16LE(12345,70);
  fs.writeFileSync(file,data);
  assert.equal(verifyRender(file,.1).frames,4800);
  assert.throws(()=>verifyRender(file,.5),/duration/);
  fs.writeFileSync(file,data.subarray(0,data.length-2));
  assert.throws(()=>verifyRender(file,.1),/Truncated/);
});

test('Lua actions use only the mock project and restore refresh and undo on failure',t=>{
  const version=spawnSync('lua',['-e','print(_VERSION)'],{encoding:'utf8'});
  if(!/Lua 5\.[3-9]/.test(version.stdout))return t.skip('Lua 5.3+ unavailable');
  const dir=work(t);
  fs.mkdirSync(path.join(dir,'FTMI'));
  const r=spawnSync('lua',['tests/reaper-actions.lua',dir],{encoding:'utf8'});
  assert.equal(r.status,0,r.stderr);
  const [inventory]=fs.readdirSync(path.join(dir,'FTMI'));
  assert.match(inventory,/\.tsv$/);
  const rows=fs.readFileSync(path.join(dir,'FTMI',inventory),'utf8');
  assert.match(rows,/note\t1\t1\t0.0\t1.0\t3\t60\t95\tfalse/);
  assert.match(rows,/audio\t2\t1\tband.wav/);
  assert.doesNotMatch(rows,/private|\tGuitar\n/);
  assert.match(rows,/complete\n$/);
});
