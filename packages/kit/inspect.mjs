import fs from 'node:fs';
import path from 'node:path';
import {parseMidi} from 'midi-file';
import {decode} from './audio.mjs';
import {inspectAudio} from './analyze.mjs';
import {parseScore} from '../player/builder.mjs';

export function midiInfo(data){
  const {header,tracks}=parseMidi(data);
  return {ppq:header.ticksPerBeat,tempoChanges:tracks.flat().filter(e=>e.type==='setTempo').length,
    tracks:tracks.map((events,index)=>{
      let tick=0;
      const attacks=[];
      for(const e of events){
        tick+=e.deltaTime;
        if(e.type==='noteOn'&&e.velocity)attacks.push({pitch:e.noteNumber,tick});
      }
      const pitches=attacks.map(a=>a.pitch);
      return {index,name:events.find(e=>e.type==='trackName')?.text,attacks:attacks.length,
        ...(attacks.length?{firstTick:attacks[0].tick,lastAttack:attacks.at(-1).tick,
          range:[pitches.reduce((a,b)=>Math.min(a,b)),pitches.reduce((a,b)=>Math.max(a,b))]}:{})};
    })};
}

export async function inspect(input){
  if(!input)throw Error('Specify a recording, folder, MIDI, score or .logicx package');
  const bundle=/\.logicx[/\\]?$/i.test(input);
  const base=bundle?path.join(input,'Media','Audio Files'):input;
  const dir=fs.statSync(base).isDirectory();
  const names=dir?fs.readdirSync(base,{withFileTypes:true}).filter(f=>f.isFile()&&!f.name.startsWith('.')).map(f=>f.name).sort():[path.basename(input)];
  const files=[];
  for(const name of names){
    const file=dir?path.join(base,name):input;
    const info={name};
    try {
      if(/\.(wav|mp3)$/i.test(name))Object.assign(info,inspectAudio(await decode(file)));
      else if(/\.midi?$/i.test(name))Object.assign(info,midiInfo(fs.readFileSync(file)));
      else if(/\.gp5?$/i.test(name)){
        const {bpm,bars,tracks}=parseScore(file);
        Object.assign(info,{bpm,bars:bars.length,tracks});
      }else info.unexamined=true;
    } catch(e){info.error=e.message}
    files.push(info);
  }
  return {scope:bundle?'Raw Logic media only. Verify regions, edits, rendered processing, MIDI and routing separately.':'Selected file or top-level files only.',
    review:'Check the actual project timeline and each musical line before grouping tracks. Pulse candidates and activity spans are estimates.',files};
}
