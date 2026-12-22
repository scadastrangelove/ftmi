import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {spawnSync} from 'node:child_process';
import {makeFixture,rate,seconds,tracks} from '../integrations/reaper-mcp/fixture.mjs';
import {verifyMix} from '../integrations/reaper-mcp/compare.mjs';
import {trialConfig} from '../integrations/reaper-mcp/worker.mjs';
import {decodeWave} from '../packages/kit/audio.mjs';

function work(t) {
  const temp=fs.mkdtempSync(path.join(os.tmpdir(),'ftmi-mcp-'));
  t.after(()=>fs.rmSync(temp,{recursive:true,force:true}));
  return path.join(temp,'Song');
}

test('The portable trial has four distinct WAVs, two same-name doubles and eight aligned regions', t=>{
  const dir=work(t);
  const rpp=fs.readFileSync(makeFixture(dir),'utf8');
  assert.equal((rpp.match(/NAME "Guitar"/g)||[]).length,2);
  assert.equal(new Set([...rpp.matchAll(/TRACKID (\S+)/g)].map(m=>m[1])).size,4);
  assert.deepEqual([...rpp.matchAll(/POSITION (\d+)/g)].map(m=>+m[1]),[0,4,0,4,0,4,0,4]);
  assert.equal(fs.existsSync(path.join(dir,'Worker')),false);
  const sources=tracks.map(t=>{
    const clip=decodeWave(fs.readFileSync(path.join(dir,t.source+'.wav')));
    assert.equal(clip.sampleRate,rate);
    assert.equal(clip.channelData.length,1);
    const data=clip.channelData[0];
    assert.equal(data.length,seconds*rate);
    assert(data.some(v=>Math.abs(v)>0.05));
    return data;
  });
  assert(sources[2].some((v,i)=>Math.abs(v-sources[3][i])>0.05));
  assert.throws(()=>makeFixture(dir),/EEXIST/);
});

test('A live trial requires explicit window opt-in before making any files', t=>{
  const folder=work(t);
  const result=spawnSync(process.execPath,['integrations/reaper-mcp/trial.mjs',
    'live','--out',folder,'--install','missing'],{encoding:'utf8'});
  assert.notEqual(result.status,0);
  assert.match(result.stderr,/--allow-windows/);
  assert(!fs.existsSync(folder));
});

test('Only the selected CoreAudio output passes from the normal profile to the test config', ()=>{
  const ini='[other]\ncoreaudiooutdevnew=Wrong\n[REAPER]\r\nlastproject=Private\r\n'+
    'coreaudioindevnew=Mic\r\ncoreaudiooutdevnew=Device 2\r\ncoreaudiobsuse=1\r\n[Recent]\nrecent01=Private';
  assert.equal(trialConfig(ini),'[REAPER]\ncoreaudiooutdevnew=Device 2\ncoreaudiobsuse=0\ncoreaudiosrateuse=0');
  assert.throws(()=>trialConfig('[REAPER]\n[other]\ncoreaudiooutdevnew=Wrong'),/CoreAudio/);
});

test('The PCM check catches one wrong sample in either channel and rejects an inaudible edit', ()=>{
  const clip=()=>({sampleRate:rate,channelData:[0,1].map(()=>new Float32Array(seconds*rate).fill(0.1))});
  const a=clip(),b=clip(),restored=clip();
  assert.throws(()=>verifyMix(a,b,restored),/No meaningful change/);
  b.channelData[0].fill(0.2,4*rate);
  assert.equal(verifyMix(a,b,restored).restoredDifferingSamples,0);
  b.channelData[1][4*rate-1]=0;
  assert.throws(()=>verifyMix(a,b,restored),/verse/);
  b.channelData[1][4*rate-1]=0.1;
  restored.channelData[1][seconds*rate-1]=0;
  assert.throws(()=>verifyMix(a,b,restored),/Restore/);
});

test('Manual connection rejects an existing upstream bridge and leaves it alone',async t=>{
  const {checkResource,serverEnv}=await import('../integrations/reaper-mcp/bridge.mjs');
  const dir=work(t);
  fs.mkdirSync(dir);
  assert.throws(()=>checkResource(dir),/initialized/);
  fs.writeFileSync(path.join(dir,'reaper.ini'),'[REAPER]');
  checkResource(dir);
  const vars=serverEnv(dir);
  assert.equal(vars.REAPER_RESOURCE_PATH,dir);
  assert.equal(vars.REAPER_MCP_TELEMETRY,'0');
  for(const name of ['Scripts/mcp_bridge.lua','Scripts/reaper-mcp/MCP Bridge/mcp_bridge.lua']){
    const existing=path.join(dir,name);
    fs.mkdirSync(path.dirname(existing),{recursive:true});
    fs.writeFileSync(existing,'Keep this copy');
    assert.throws(()=>checkResource(dir),/Existing bridge/);
    assert.equal(fs.readFileSync(existing,'utf8'),'Keep this copy');
    fs.unlinkSync(existing);
  }
});
