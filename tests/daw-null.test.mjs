import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';

const cli = fileURLToPath(new URL('../skills/daw-workflows/scripts/lookup.mjs', import.meta.url));
const python = process.env.FTMI_PYTHON ? [process.env.FTMI_PYTHON] : ['python3','python3.12','python'];
const skip = python.some(p => spawnSync(p,['-B','-c','import numpy']).status===0) ? false : 'NumPy unavailable';

function pcm(width, channels, change=0, rate=48000, frames=65538) {
  const block = width*channels;
  const buf = Buffer.alloc(44+frames*block);
  buf.write('RIFF');
  buf.writeUInt32LE(buf.length-8,4);
  buf.write('WAVEfmt ',8);
  buf.writeUInt32LE(16,16);
  buf.writeUInt16LE(1,20);
  buf.writeUInt16LE(channels,22);
  buf.writeUInt32LE(rate,24);
  buf.writeUInt32LE(rate*block,28);
  buf.writeUInt16LE(block,32);
  buf.writeUInt16LE(width*8,34);
  buf.write('data',36);
  buf.writeUInt32LE(buf.length-44,40);
  buf.writeIntLE(-1,44,width);
  buf.writeIntLE(change,buf.length-width,width);
  return buf;
}

test('PCM null compares both channels across blocks without shifting or matching gain', {skip}, t => {
  const cwd = fs.mkdtempSync(path.join(os.tmpdir(),'ftmi-null-'));
  t.after(() => fs.rmSync(cwd,{recursive:true,force:true}));
  function run(a,b) {
    fs.writeFileSync(path.join(cwd,'a.wav'),a);
    fs.writeFileSync(path.join(cwd,'b.wav'),b);
    return spawnSync(process.execPath,[cli,'null','a.wav','b.wav'],{cwd,encoding:'utf8'});
  }
  for (const [width,channels] of [[2,1],[3,2],[4,2]]) {
    const a=pcm(width,channels,-1);
    const same=run(a,a);
    assert.equal(same.status,0,same.stderr);
    assert.equal(JSON.parse(same.stdout).identical,true);
    const result=run(a,pcm(width,channels,1));
    assert.equal(result.status,0,result.stderr);
    const diff=JSON.parse(result.stdout);
    assert.equal(diff.identical,false);
    assert.equal(diff.differentSamples,1);
    assert.equal(diff.firstDifferentFrame,65537);
    assert.ok(Math.abs(diff.residualPeakDBFS - 20*Math.log10(2/2**(width*8-1)))<1e-8);
  }
  const a=pcm(3,2);
  for (const b of [pcm(3,1),pcm(3,2,0,44100),pcm(3,2,0,48000,100),a.subarray(0,-1),pcm(3,2).fill(0,44)]) {
    const result=run(a,b);
    assert.equal(result.status,2,result.stderr);
    assert.equal(result.stdout,'');
  }
});
