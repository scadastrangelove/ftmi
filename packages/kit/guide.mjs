import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import {decodeWave} from './audio.mjs';

const bank=fileURLToPath(new URL('../../node_modules/@coderline/alphatab/dist/soundfont/sonivox.sf2',import.meta.url));

// -n disables the MIDI driver, -i the interactive shell, -F renders to disk.
// Keep the full release tail in the media file. The item ends on the MIDI clock.
export function makeGuide(input,duration){
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'ftmi-guide-'));
  try{
    const target=path.join(dir,'guide.wav');
    const midi=path.join(dir,'band.mid');
    if(Buffer.isBuffer(input))fs.writeFileSync(midi,input);
    else fs.copyFileSync(input,midi);
    const run=spawnSync('fluidsynth',['-ni','-q','-r','48000','-g','0.35','-R','0','-F',target,bank,midi],
      {timeout:Math.max(30000,Math.ceil(duration*1000)),encoding:'utf8'});
    if(run.error?.code==='ENOENT')throw Error('The optional --gm guide requires FluidSynth on PATH. Omit --gm to work without it.');
    if(run.error||run.status!==0)throw Error('FluidSynth failed: '+(run.error?.message??run.stderr));
    const data=fs.readFileSync(target);
    const {sampleRate,channelData}=decodeWave(Buffer.from(data));
    if(sampleRate!==48000||channelData[0].length/sampleRate<duration-.025||
        !channelData.some(c=>c.some(y=>Math.abs(y)>1e-6)))throw Error('Empty or short FluidSynth guide');
    return data;
  }finally{fs.rmSync(dir,{recursive:true,force:true})}
}
