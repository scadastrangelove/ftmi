import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {spawnSync,execFileSync} from 'node:child_process';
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

function loudness(file,start=0) {
  const r=spawnSync('ffmpeg',['-hide_banner','-nostdin','-nostats','-i',file,'-af',
    'atrim=start='+start+',asetpts=PTS-STARTPTS,ebur128=peak=true','-f','null','-'],{encoding:'utf8'});
  if(r.error||r.status)throw Error(r.error?.message||r.stderr);
  const summary=r.stderr.split('Summary:').at(-1);
  const lufs=Number(summary.match(/I:\s+(-?[\d.]+) LUFS/)?.[1]);
  const peak=Number(summary.match(/Peak:\s+(-?[\d.]+) dBFS/)?.[1]);
  assert(Number.isFinite(lufs)&&peak<0,'Invalid loudness or true peak');
  return {lufs,peak};
}

export function compare(root) {
  const file=label=>path.join(root,label+'.wav');
  const clips=['A','B','Restored'].map(x=>decodeWave(fs.readFileSync(file(x))));
  const report=verifyMix(...clips);
  const levels=['A','B'].map(x=>loudness(file(x),chorus));
  const target=Math.min(...levels.map(l=>l.lufs));
  const matched=[];
  for(const [i,name] of ['A','B'].entries()) {
    const gain=target-levels[i].lufs;
    const out=file(name+'-matched');
    execFileSync('ffmpeg',['-nostdin','-loglevel','error','-n','-i',file(name),'-af',
      'atrim=start='+chorus+',asetpts=PTS-STARTPTS,volume='+gain+'dB','-c:a','pcm_s16le',out]);
    const measured=loudness(out);
    assert(Math.abs(measured.lufs-target)<=0.15,'Matched clip outside LUFS tolerance');
    matched.push({name,inputLUFS:levels[i].lufs,trimDB:Number(gain.toFixed(2)),...measured});
  }
  report.matched=matched;
  fs.writeFileSync(path.join(root,'comparison.json'),JSON.stringify(report,null,2)+'\n',{flag:'wx'});
  return report;
}
