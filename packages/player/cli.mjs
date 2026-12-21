#!/usr/bin/env node
import {parseArgs} from 'node:util';
import {build} from './builder.mjs';

const [mode,...args]=process.argv.slice(2);
if (!mode || mode==='--help') {
  console.log('FTMI\n  demo\n  score --input song.gp --out folder [--part Bass] [--speed 0.75]\n  rehearsal --input mix.wav --out folder [--cues sections.json] [--bpm 80] [--speed 0.75]');
} else {
  try {
    const keys=['input','out','speed',...(mode==='score'?['part']:['bpm','cues'])];
    const {values}=parseArgs({args,options:mode==='demo'?{}:Object.fromEntries(keys.map(k=>[k,{type:'string'}]))});
    console.log(build(mode,values));
  } catch (e) {
    console.error('FTMI · '+e.message);
    process.exitCode=1;
  }
}
