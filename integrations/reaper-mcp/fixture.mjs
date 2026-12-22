import fs from 'node:fs';
import path from 'node:path';
import {randomUUID} from 'node:crypto';

export const rate = 48000;
export const seconds = 8;
export const chorus = 4;
export const tracks = [
  {name:'Kick', source:'Kick', gain:1, change:2},
  {name:'Bass', source:'Bass', gain:1, change:-3},
  {name:'Guitar', source:'Guitar-L', gain:0.65, change:0},
  {name:'Guitar', source:'Guitar-R', gain:0.3, change:0}
];

const guid = () => '{'+randomUUID().toUpperCase()+'}';
const sin = cycles => Math.sin(2*Math.PI*cycles);

// Four dry, common-origin mono sources. Both guitars play the same part with
// different timing and tuning. Their identical track names are deliberate.
function sample(i, t) {
  const beat = t % 0.5;
  const root = [55, 65.4064, 49, 41.2034][Math.floor(t) % 4];
  if (i===0) {
    return 0.38 * Math.min(1,beat*900) * Math.exp(-beat*20)
      * sin(54*beat+2.8*(1-Math.exp(-beat*85)));
  }
  if (i===1) {
    return 0.235 * Math.min(1,beat*95,(0.5-beat)*40) * Math.exp(-beat*2)
      * (sin(root*beat)+0.23*sin(2*root*beat)+0.11*sin(3*root*beat));
  }
  const p = beat-(i===2 ? 0.237 : 0.255);
  if (p<=0) return 0;
  const f = root*(i===2 ? 4 : 4.014);
  return 0.14 * Math.min(1,p*750,(0.5-beat)*200) * Math.exp(-p*12)
    * (sin(f*p)+0.6*sin(f*1.5*p)+0.3*sin(f*2*p));
}

function pcm(i) {
  const n = rate*seconds;
  const b = Buffer.alloc(44+2*n);
  b.write('RIFF'); b.writeUInt32LE(b.length-8,4); b.write('WAVEfmt ',8);
  b.writeUInt32LE(16,16); b.writeUInt16LE(1,20); b.writeUInt16LE(1,22);
  b.writeUInt32LE(rate,24); b.writeUInt32LE(rate*2,28); b.writeUInt16LE(2,32);
  b.writeUInt16LE(16,34); b.write('data',36); b.writeUInt32LE(2*n,40);
  for (let k=0;k<n;k++) b.writeInt16LE(Math.round(32767*sample(i,k/rate)),44+2*k);
  return b;
}

export function makeFixture(folder) {
  fs.mkdirSync(folder,{mode:0o700});
  const project = path.join(folder,'Trial.rpp');
  const lines = ['<REAPER_PROJECT 0.1 "FTMI" 0','  TEMPO 120 4 4','  SAMPLERATE 48000 1 0',
    '  RENDER_ADDTOPROJ 0','  RENDER_STEMS 0','  RENDER_RANGE 0 0 8 0 0',
    '  MARKER 1 0 "Verse" 1 0 1 B '+guid()+' 0 1','  MARKER 1 4 "" 1',
    '  MARKER 2 4 "Chorus" 1 0 1 B '+guid()+' 0 1','  MARKER 2 8 "" 1'];
  for (const [i,{name,source,gain}] of tracks.entries()) {
    fs.writeFileSync(path.join(folder,source+'.wav'),pcm(i),{flag:'wx'});
    const id=guid();
    lines.push('  <TRACK '+id,'    TRACKID '+id,'    NAME "'+name+'"',
      '    VOLPAN '+gain+' 0 -1 -1 1','    MUTESOLO 0 0 0','    MAINSEND 1 0');
    for (const start of [0,chorus]) {
      lines.push('    <ITEM','      POSITION '+start,'      LENGTH 4','      LOOP 0',
        '      FADEIN 1 0 0 1 0 0 0','      FADEOUT 1 0 0 1 0 0 0',
        '      IGUID '+guid(),'      NAME "'+source+'"','      SOFFS '+start,
        '      GUID '+guid(),'      <SOURCE WAVE','        FILE "'+source+'.wav"',
        '      >','    >');
    }
    lines.push('  >');
  }
  fs.writeFileSync(project,lines.concat('>','').join('\n'),{flag:'wx'});
  fs.writeFileSync(path.join(folder,'trial.json'),JSON.stringify({
    rate,seconds,tempo:120,chorus,tracks,changeUnit:'dB of item gain in the chorus only'
  },null,2)+'\n',{flag:'wx'});
  return project;
}
