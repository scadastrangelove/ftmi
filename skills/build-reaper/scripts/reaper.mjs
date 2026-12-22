#!/usr/bin/env node
import {parseArgs} from 'node:util';
import {doctor,pluginIndexes,renderNewSession} from './quiet.mjs';
import {buildSession} from './project.mjs';

const [command,...args]=process.argv.slice(2);
const str={type:'string'};
try{
  if(!command||command==='--help'){
    console.log('FTMI REAPER\n  doctor [--app /path/to/REAPER.app]\n  build --kit folder --out new-folder [--play 1] [--gm]\n  build [--midi band.mid] [--audio mix.wav ...] [--gm] --out new-folder\n  render --allow-windows <same inputs as build> [--app /path/to/REAPER.app]');
  }else if(command==='doctor'){
    const {values}=parseArgs({args,options:{app:str}});
    console.log(JSON.stringify(doctor(values.app),null,2));
  }else if(command==='build'||command==='render'){
    const render=command==='render';
    const options={kit:str,midi:str,audio:{...str,multiple:true},out:str,play:str,gm:{type:'boolean'},...(render?{app:str,'allow-windows':{type:'boolean'}}:{})};
    const {values}=parseArgs({args,options});
    if(render&&!values['allow-windows'])throw Error('REAPER can display plug-in scans and take focus. Use build for no windows or explicitly request render --allow-windows.');
    const inventory=render?doctor(values.app):null;
    const app=inventory?.selected;
    if(render&&!app)throw Error('No unique eligible macOS app. Run doctor, specify --app, or use build without launching REAPER.');
    const indexes=render?pluginIndexes(inventory.apps.find(x=>x.bundle===app).version):null;
    const job=await buildSession(values,render);
    console.log(job.project);
    if(render)console.log(JSON.stringify(renderNewSession(app,job,indexes),null,2));
    else console.log('File-only build. MIDI starts muted. '+(job.summary.media.length?
      'Playing source: '+job.summary.media.find(m=>!m.muted).name:'Assign instruments for sound.'));
  }else throw Error('Expected doctor, build or render');
}catch(e){
  console.error('FTMI REAPER · '+e.message);
  process.exitCode=1;
}
