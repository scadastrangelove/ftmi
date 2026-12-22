import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {matchPassages} from '../../skills/daw-workflows/scripts/compare.mjs';
import {decodeWave} from '../../packages/kit/audio.mjs';
import {chorus,seconds,rate} from './fixture.mjs';

export function verifyMix(a,b,restored) {
  const count=rate*seconds;
  for (const clip of [a,b,restored]) {
    assert.equal(clip.sampleRate,rate);
    assert.equal(clip.channelData.length,2);
    for(const channel of clip.channelData) assert.equal(channel.length,count);
  }
  let changed=0,peak=0,delta=0;
  for (let ch=0;ch<2;ch++) {
    for(let i=0;i<count;i++) {
      const x=a.channelData[ch][i], y=b.channelData[ch][i];
      if(x!==restored.channelData[ch][i]) throw Error('Restore changed PCM at frame '+i);
      if(x!==y) {
        if(i<rate*chorus) throw Error('Edit reached the verse at frame '+i);
        changed++;
        delta+= (x-y)**2;
      }
      peak=Math.max(peak,Math.abs(x),Math.abs(y));
    }
  }
  assert(peak>0.001 && peak<1,'Silent, clipped or invalid render');
  assert(delta>0.001,'No meaningful change in the chorus');
  return {frames:count,channels:2,unchangedVerseFrames:chorus*rate,changedChorusSamples:changed,
    restoredDifferingSamples:0,peak};
}

export function compare(root) {
  const file=label=>path.join(root,label+'.wav');
  const clips=['A','B','Restored'].map(x=>decodeWave(fs.readFileSync(file(x))));
  const report=verifyMix(...clips);
  report.matched=matchPassages([file('A'),file('B')],chorus,seconds,chorus,root).matched;
  fs.writeFileSync(path.join(root,'comparison.json'),JSON.stringify(report,null,2)+'\n',{flag:'wx'});
  return report;
}
