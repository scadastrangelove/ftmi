#!/usr/bin/env node
import {parseArgs} from 'node:util';
import {build} from './builder.mjs';

const [mode,...args]=process.argv.slice(2);
if (!mode || mode==='--help') {
  console.log('FTMI\n  demo\n  inspect --input folder-or-file\n  review --input stem.wav --start 10 --end 18 --out folder\n  review --input kit-folder --part Bass --from 1 --through 4 [--source Band] [--gm] --out folder\n  kit --input plan.json --out folder\n  score --input song.gp --out folder [--part Bass] [--speed 0.75]\n  rehearsal --input mix.wav --out folder [--cues sections.json] [--bpm 80] [--speed 0.75]');
} else {
  try {
    const commands={
      demo:[],inspect:['input'],kit:['input','out'],
      review:['input','out','part','source','start','end','from','through','gm'],
      score:['input','out','speed','part'],rehearsal:['input','out','speed','bpm','cues']
    };
    if(!Object.hasOwn(commands,mode))throw Error('Unknown command. Run practice --help.');
    const options=Object.fromEntries(commands[mode].map(k=>[k,{type:k==='gm'?'boolean':'string'}]));
    const {values}=parseArgs({args,options});
    if(mode==='inspect'){
      const {inspect}=await import('../kit/inspect.mjs');
      console.log(JSON.stringify(await inspect(values.input),null,2));
    }else if(mode==='review'){
      const {review}=await import('../kit/review.mjs');
      console.log(await review(values));
    }else if(mode==='kit'){
      const {buildKit}=await import('../kit/build.mjs');
      console.log(await buildKit(values));
    }else console.log(build(mode,values));
  } catch (e) {
    console.error('FTMI · '+e.message);
    process.exitCode=1;
  }
}
