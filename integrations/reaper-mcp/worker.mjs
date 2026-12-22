import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {spawn,execFileSync} from 'node:child_process';
import {setTimeout as delay} from 'node:timers/promises';
import {doctor,pluginIndexes} from '../../skills/build-reaper/scripts/quiet.mjs';

import {version,serverPath,stageBridge,serverEnv} from './bridge.mjs';

const join=path.join;

// A blank config may ask to select an audio device before running startup Lua.
// Carry only the output name. Never request a sample rate, buffer change or input.
export function trialConfig(text) {
  const section=text.split(/^\[/m).find(x=>/^REAPER\]\s*$/m.test(x.split('\n')[0]));
  const device=section?.match(/^coreaudiooutdevnew=([^\r\n\0]{1,512})$/m)?.[1];
  if(!device?.trim()) throw Error('No initialized CoreAudio output. Use fixture mode.');
  return ['[REAPER]','coreaudiooutdevnew='+device,'coreaudiobsuse=0','coreaudiosrateuse=0'].join('\n');
}

export async function worker(project,install,upstream,task) {
  const root=path.dirname(project);
  const pkg=serverPath(install);
  const sdk=join(install,'node_modules/@modelcontextprotocol/sdk/dist/esm/client');
  const {Client}=await import(pathToFileURL(join(sdk,'index.js')));
  const {StdioClientTransport}=await import(pathToFileURL(join(sdk,'stdio.js')));
  const inventory=doctor();
  const app=inventory.apps.find(x=>x.bundle===inventory.selected);
  if (!app) throw Error('Run npm run reaper -- doctor and set FTMI_REAPER_APP to one eligible macOS app.');
  const profile=join(root,'Worker');
  const scripts=join(profile,'Scripts');
  fs.mkdirSync(profile,{mode:0o700});
  const write=(file,value)=>fs.writeFileSync(join(profile,file),value+'\n',{flag:'wx'});
  write('expected.txt',project);
  const indexes=pluginIndexes(app.version);
  const resources=path.dirname(indexes[0]);
  write('reaper.ini',trialConfig(fs.readFileSync(join(resources,'reaper.ini'),'utf8')));
  for (const f of indexes) fs.copyFileSync(f,join(profile,path.basename(f)));
  stageBridge(pkg,scripts,upstream);
  fs.copyFileSync(new URL('./startup.lua',import.meta.url),join(scripts,'__startup.lua'));
  write('Scripts/mcp_bridge_version.txt',version);
  const log=fs.openSync(join(root,'worker.log'),'wx');
  const client=new Client({name:'ftmi-trial',version:'1.0'});
  const transport=new StdioClientTransport({command:process.execPath,args:[join(pkg,'main.js'),'serve'],
    cwd:root,stderr:'pipe',env:{HOME:profile,PATH:process.env.PATH,...serverEnv(profile)}});
  transport.stderr.on('data',chunk=>fs.writeSync(log,chunk));
  function sampleFront() {
    try {
      const id=execFileSync('/usr/bin/lsappinfo',['front'],{encoding:'utf8'}).trim();
      const info=execFileSync('/usr/bin/lsappinfo',['info','-only','bundleID',id],{encoding:'utf8'});
      if (/com\.cockos\.reaper/i.test(info)) state.reaperFrontSamples++;
      state.focusSamples++;
    } catch { state.focusErrors++; }
  }
  const job=spawn('/usr/bin/open',['-n','-g','-j','-W','-a',app.bundle,'--args',
    '-newinst','-nosplash','-noactivate','-cfgfile',join(profile,'reaper.ini'),project],
    {stdio:['ignore',log,log]});
  job.unref();
  const heartbeat=join(scripts,'mcp_bridge_data/heartbeat.json');
  const state={version,app:app.version,bridge:upstream?'upstream':'snapshot-guard',focusSamples:0,reaperFrontSamples:0,focusErrors:0};
  const timer=setInterval(sampleFront,500);
  try {
    const until=Date.now()+35000;
    while (!fs.existsSync(heartbeat)) {
      if (Date.now()>until||job.exitCode!==null) throw Error('No isolated bridge heartbeat. Inspect '+profile);
      await delay(150);
    }
    await client.connect(transport);
    const names=(await client.listTools()).tools.map(t=>t.name);
    state.tools=names.length;
    for(const name of ['get_project_info','list_tracks','list_media_items','list_regions','set_media_items_properties',
        'set_render_settings','render_project','snapshot_save','snapshot_restore','move_track','undo_project'])
      if(!names.includes(name)) throw Error('Missing required MCP tool '+name);
    const call=async(name,args={})=>{
      const r=await client.callTool({name,arguments:args});
      const plain=r.content[0]?.text||'';
      let data;
      try {data=JSON.parse(plain)} catch {data=plain}
      fs.appendFileSync(join(root,'calls.jsonl'),JSON.stringify({name,args,data,error:!!r.isError})+'\n');
      if (r.isError) throw Error(name+' '+plain);
      return data;
    };
    await task(call,state);
  } finally {
    clearInterval(timer);
    await client.close().catch(()=>{});
    write('finish.txt',project);
    for(let i=0;i<50 && job.exitCode===null;i++) await delay(100);
    state.workerExited=job.exitCode===0;
    fs.writeFileSync(join(root,'worker.json'),JSON.stringify(state,null,2)+'\n');
    if (state.workerExited && fs.readFileSync(join(profile,'expected.txt'),'utf8').trim()===project)
      fs.rmSync(profile,{recursive:true});
    else console.warn('Check the isolated process for '+profile);
  }
  return state;
}
