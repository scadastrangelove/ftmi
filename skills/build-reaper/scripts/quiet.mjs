import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {spawnSync} from 'node:child_process';
import {decodeWave} from '../../../packages/kit/audio.mjs';

// Query the installed app without starting it. Some older builds recognize
// individual strings but do not advertise the complete set of switches.
export function doctor(app=process.env.FTMI_REAPER_APP){
  const mac=process.platform==='darwin';
  if(app&&!mac)throw Error('Native render automation requires a macOS app bundle.');
  const candidates=app?[path.resolve(app)]:mac?['/Applications',path.join(os.homedir(),'Applications')]
    .flatMap(folder=>fs.existsSync(folder)?fs.readdirSync(folder)
      .filter(f=>/^REAPER.*\.app$/i.test(f)).map(f=>path.join(folder,f)):[]):[];
  const apps=candidates.map(bundle=>{
    try{
      const info=spawnSync('/usr/bin/plutil',['-convert','json','-o','-',path.join(bundle,'Contents/Info.plist')],{encoding:'utf8'});
      const meta=JSON.parse(info.stdout);
      if(meta.CFBundleIdentifier!=='com.cockos.reaper')throw Error('Not a REAPER app bundle');
      const exe=path.join(bundle,'Contents/MacOS/REAPER');
      fs.accessSync(exe,fs.constants.X_OK);
      const binary=fs.readFileSync(exe);
      const missing=['  -cfgfile ','  -newinst ','  -noactivate ','  -nosplash ','  -renderproject ']
        .filter(f=>!binary.includes(f)).map(f=>f.trim());
      const version=meta.CFBundleShortVersionString;
      const appInfo={bundle,version,missing,eligible:!missing.length};
      if(appInfo.eligible){
        try{appInfo.indexCount=pluginIndexes(version).length}
        catch(e){appInfo.eligible=false;appInfo.error=e.message}
      }
      return appInfo;
    }catch(e){return {bundle,eligible:false,error:e.message}}
  });
  const eligible=apps.filter(a=>a.eligible);
  return {platform:process.platform,fileOnlyAvailable:true,nativeRenderMayShowWindows:true,apps,selected:eligible.length===1?eligible[0].bundle:null};
}

export function launchArgs(bundle,project,config){
  return ['-n','-g','-j','-W','-a',bundle,'--args','-newinst','-nosplash','-noactivate',
    '-cfgfile',config,'-renderproject',project];
}

export function verifyRender(file,duration){
  const {sampleRate,channelData}=decodeWave(fs.readFileSync(file));
  const frames=channelData[0]?.length;
  if(sampleRate!==48000||channelData.length!==2||!frames||Math.abs(frames/sampleRate-duration)>.025)
    throw Error('Unexpected render duration or format');
  let peak=0,sum=0;
  for(const x of channelData)for(const y of x){
    peak=Math.max(peak,Math.abs(y));
    sum+=y*y;
  }
  if(!(peak>1e-6&&Number.isFinite(sum)))throw Error('Silent or invalid render. Check the selected audio source.');
  return {sampleRate,frames,channels:2,duration:frames/sampleRate,peak,rms:Math.sqrt(sum/frames/2)};
}

// A cold profile can trigger a frontmost VST scan even with open -g -j.
// Copy only plug-in indexes. Never copy credentials, actions, user settings
// or extensions. The app can still request a scan if installed plug-ins changed.
export function pluginIndexes(version,resources=path.join(os.homedir(),'Library/Application Support/REAPER')){
  const revision=path.join(resources,'reaper-install-rev.txt');
  const installed=fs.existsSync(revision)?fs.readFileSync(revision,'utf8').replaceAll('\0','').trim():'';
  if(!installed||!(version===installed||version.startsWith(installed+'.')||version.startsWith(installed+'_')))
    throw Error('No matching initialized REAPER resource folder. Use build without launching REAPER.');
  const indexes=fs.readdirSync(resources,{withFileTypes:true}).filter(f=>f.isFile()&&
    /^reaper-(?:(?:auplugins|vstplugins|vstshells)(?:_[a-z0-9]+)?(?:-bc)?|jsfx|fxtags)\.ini$/i.test(f.name))
    .map(f=>path.join(resources,f.name)).filter(f=>fs.statSync(f).size>0);
  if(!indexes.some(f=>path.basename(f).startsWith('reaper-vstplugins')))
    throw Error('No warm VST index. Use build to avoid a plug-in scan.');
  return indexes;
}

// Called only with a newly constructed session. No user RPP, project tab,
// startup script, bridge or current REAPER profile is used for this job.
export function renderNewSession(bundle,{project,summary},indexes){
  const root=path.dirname(project);
  const target=path.join(root,'Renders','Practice.wav');
  const log=path.join(root,'render.log');
  const receipt=path.join(root,'render.json');
  if(fs.existsSync(target)||fs.existsSync(receipt))throw Error('Use an unused render folder.');
  const profile=fs.mkdtempSync(path.join(os.tmpdir(),'ftmi-render-'));
  for(const index of indexes)fs.copyFileSync(index,path.join(profile,path.basename(index)),fs.constants.COPYFILE_EXCL);
  const config=path.join(profile,'reaper.ini');
  fs.writeFileSync(config,'[REAPER]\n',{flag:'wx'});
  const args=launchArgs(bundle,project,config);
  const fd=fs.openSync(log,'wx');
  let result;
  try{
    result=spawnSync('/usr/bin/open',args,{stdio:['ignore',fd,fd],timeout:Math.max(90000,Math.ceil(summary.duration*2000))});
  }finally{fs.closeSync(fd)}
  if(result.error||result.status!==0){
    throw Error('REAPER launch or wait failed. Inspect the new worker before retrying. Keep existing sessions open. '+
      (result.error?.message??'Exit '+result.status)+' · '+log+' · '+profile);
  }
  fs.rmSync(profile,{recursive:true,force:true});
  if(!fs.existsSync(target))throw Error('No WAV at '+target+'. Check the worker and output folder before retrying.');
  const audio=verifyRender(target,summary.duration);
  const report={app:bundle,project:'Practice.rpp',source:summary.media.find(m=>!m.muted).name,
    file:'Renders/Practice.wav',...audio};
  fs.writeFileSync(receipt,JSON.stringify(report,null,2)+'\n',{flag:'wx'});
  return report;
}
