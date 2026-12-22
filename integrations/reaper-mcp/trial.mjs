import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {parseArgs} from 'node:util';
import {execFileSync} from 'node:child_process';
import {makeFixture,tracks,rate,chorus,seconds} from './fixture.mjs';
import {worker} from './worker.mjs';
import {compare} from './compare.mjs';

const {values:flags,positionals}=parseArgs({allowPositionals:true,options:{
  out:{type:'string'},install:{type:'string'},upstream:{type:'boolean'},'with-open-session':{type:'boolean'},'allow-windows':{type:'boolean'}
}});
const live=positionals[0]==='live';
if (positionals.length!==1||(!live&&positionals[0]!=='fixture')||!flags.out||
    (live&&(!flags['allow-windows']||!flags.install)))
  throw Error('Use fixture --out NEW_FOLDER or live --allow-windows --install PRIVATE_PREFIX --out NEW_FOLDER [--upstream] [--with-open-session]');
if(live) execFileSync('ffmpeg',['-version'],{stdio:'ignore'});
const project=fs.realpathSync(makeFixture(path.resolve(flags.out)));
const root=path.dirname(project);
console.log(project);
if (!live) process.exit(0);

async function exercise(call,report) {
  async function check() {
    const p=await call('get_project_info');
    assert.equal(p.name,project);
    assert.equal(p.trackCount,tracks.length);
    assert.equal(p.isPlaying,false);
    assert.equal(p.isRecording,false);
    assert.equal(p.tempo,120);
  }
  async function write(name,args) {
    await check();
    return call(name,args);
  }
  async function inventory() {
    await check();
    const rows=await call('list_tracks');
    const result=[];
    for (const t of rows) {
      const {items}=await call('list_media_items',{trackIndex:t.index});
      result.push({index:t.index,name:t.name,gain:t.volumeRaw,pan:t.pan,mute:t.mute,solo:t.solo,
        items:items.map(x=>[x.name,x.position,x.length,x.totalGainDb,x.muted])});
    }
    return result;
  }
  async function render(filePattern) {
    await write('set_render_settings',{outputDirectory:root,filePattern,source:'master',format:'wav',
      bounds:'custom',startTime:0,endTime:seconds,sampleRate:rate,channels:2,bitDepth:'24',
      normalize:'off',dither:false,noiseShaping:false,limit:false,secondaryFormat:'none'});
    await write('render_project',{overwrite:false,analyze:false});
    assert(fs.statSync(path.join(root,filePattern+'.wav')).size>=rate*seconds*6);
  }
  const original=await inventory();
  for(const [i,t] of tracks.entries()){
    const row=original[i];
    assert.equal(row.name,t.name);
    assert(Math.abs(row.gain-t.gain)<0.00001);
    assert.deepEqual(row.items,[[t.source,0,chorus,0,false],[t.source,chorus,seconds-chorus,0,false]]);
  }
  report.original=original;
  const regions=(await call('list_regions')).regions;
  assert(regions.some(x=>x.name==='Chorus'&&x.start===chorus&&x.end===seconds));
  const indices=original.filter(t=>['Kick','Bass'].includes(t.name)).map(t=>t.index);
  await render('A');
  const save=await write('snapshot_save',{name:'Before',trackIndices:indices,fullChunk:true});
  assert.equal(save.tracksCaptured,2);
  assert.equal(save.fullChunk,true);
  const items=indices.map(trackIndex=>({trackIndex,itemIndex:1,volume:tracks[trackIndex].change}));
  const expected=structuredClone(original);
  for (const i of indices) expected[i].items[1][3]=tracks[i].change;
  try {
    await write('set_media_items_properties',{items});
    assert.deepEqual(await inventory(),expected);
    await render('B');
  } finally {
    const restored=await write('snapshot_restore',{name:'Before'});
    assert.equal(restored.tracksRestored,2);
    assert(!restored.warnings?.length);
    assert.deepEqual(await inventory(),original);
  }
  await render('Restored');
  report.mixRestored=true;
  // Parameter snapshots only. A stale full chunk could replace unrelated media.
  const saveDouble=await write('snapshot_save',{name:'Double',trackIndices:[2],fullChunk:false});
  assert.equal(saveDouble.tracksCaptured,1);
  assert.equal(saveDouble.fullChunk,false);
  await write('move_track',{track:2,toIndex:3});
  const moved=await inventory();
  assert.equal(moved[2].items[0][0],'Guitar-R');
  assert.equal(moved[3].items[0][0],'Guitar-L');
  let refused=false;
  try { await write('snapshot_restore',{name:'Double'}) }
  catch(e) {
    if(!/track.*(guid|identit|order|moved)/i.test(e.message))throw e;
    refused=true;
  }
  const after=await inventory();
  const wrongTrack=after[2].gain!==moved[2].gain;
  report.reorder={refused,wrongTrack,before:moved[2].gain,after:after[2].gain};
  if(wrongTrack) {
    await write('undo_project');
    assert.deepEqual(await inventory(),moved);
  } else assert.deepEqual(after,moved);
  await write('move_track',{track:3,toIndex:2});
  assert.deepEqual(await inventory(),original);
  report.orderRestored=true;
}

const install=path.resolve(flags.install);
const run=()=>worker(project,install,flags.upstream,exercise);
let result;
if (flags['with-open-session']) {
  const other=makeFixture(path.join(root,'Other'));
  const checkOther=async(call,state)=>{
    async function read() {
      const session=await call('get_project_info');
      assert.equal(session.name,other);
      const rows=await call('list_tracks');
      const items=[];
      for(const row of rows)items.push(await call('list_media_items',{trackIndex:row.index}));
      return {session,rows,items,snapshots:await call('snapshot_list')};
    }
    const before=await read();
    result=await run();
    assert.deepEqual(await read(),before);
    state.otherSessionUnchanged=true;
  };
  const outside=await worker(other,install,false,checkOther);
  assert(outside.workerExited&&outside.otherSessionUnchanged);
  console.log('Second session unchanged');
} else {
  result=await run();
}
const comparison=compare(root);
console.log({worker:result,comparison});
if(!flags.upstream)assert(result.reorder.refused,'Expected the guard to reject the stale track');
assert(result.workerExited,'Inspect the isolated worker before another trial');
if (result.reorder.wrongTrack) {
  console.error('Snapshot changed the other guitar. Undo and order restoration verified. Do not recall after a reorder.');
  process.exitCode=2;
}
