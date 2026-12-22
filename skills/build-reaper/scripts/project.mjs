import fs from 'node:fs';
import path from 'node:path';
import {randomUUID} from 'node:crypto';
import {makeGuide} from '../../../packages/kit/guide.mjs';
import {parseMidi} from 'midi-file';
import {decode,rate} from '../../../packages/kit/audio.mjs';

const guid=()=>'{'+randomUUID().toUpperCase()+'}';
const clean=x=>String(x).replace(/[\x00-\x1f"`]/g,"'").trim();
const name=x=>'"'+clean(x)+'"';
const sec=x=>String(Number(x.toFixed(10)));
const hex=x=>x.toString(16).padStart(2,'0');
const label=s=>Buffer.from(s,'latin1').toString('utf8');
const read=f=>JSON.parse(fs.readFileSync(f,'utf8'));

function midiBytes(e){
  const ch=e.channel;
  switch(e.type){
    case 'noteOn':return [0x90+ch,e.noteNumber,e.velocity];
    case 'noteOff':return [0x80+ch,e.noteNumber,e.velocity];
    case 'noteAftertouch':return [0xa0+ch,e.noteNumber,e.amount];
    case 'controller':return [0xb0+ch,e.controllerType,e.value];
    case 'programChange':return [0xc0+ch,e.programNumber,0];
    case 'channelAftertouch':return [0xd0+ch,e.amount,0];
    case 'pitchBend':return [0xe0+ch,(e.value+8192)&127,(e.value+8192)>>7];
    default:throw Error('Unsupported MIDI event '+e.type+'. Keep the original file and review this track.');
  }
}

// Preserve source PPQ. Use one continuous item per track so a note or
// controller can cross a section marker without getting chopped or reset.
export function sequence(bytes){
  const {header,tracks}=parseMidi(bytes);
  const ppq=header.ticksPerBeat;
  if(!ppq||![0,1].includes(header.format))throw Error('Use a type 0 or 1 MIDI file with a PPQ timebase.');
  const changes=[],markers=[],parts=[];
  let last=0;
  for(const [index,list] of tracks.entries()){
    let tick=0,attacks=0,trackName='';
    const events=[];
    for(const e of list){
      tick+=e.deltaTime;
      if(e.type==='trackName')trackName=clean(label(e.text));
      if(e.type==='marker')markers.push({tick,name:clean(label(e.text))});
      if(e.type==='setTempo'||e.type==='timeSignature')changes.push({...e,tick});
      if(e.meta)continue;
      if(e.type==='noteOn'&&e.velocity)attacks++;
      const message=midiBytes(e);
      if(!message.every((x,j)=>Number.isInteger(x)&&x>=0&&x<=(j?127:239)))throw Error('Invalid MIDI data');
      events.push({tick,message});
    }
    last=Math.max(last,tick);
    if(events.length)parts.push({name:trackName||'Track '+(index+1),attacks,events});
  }
  if(!last||!parts.some(p=>p.attacks))throw Error('No playable MIDI notes');
  const map=[{tick:0,time:0,us:500000,num:4,den:4}];
  const timeAt=(point,tick)=>point.time+(tick-point.tick)*point.us/1e6/ppq;
  for(const e of changes.sort((a,b)=>a.tick-b.tick)){
    const prev=map.at(-1);
    const p={...prev,tick:e.tick,time:timeAt(prev,e.tick)};
    if(e.type==='setTempo')p.us=e.microsecondsPerBeat;
    else {p.num=e.numerator;p.den=e.denominator}
    if(!p.num||!p.den||!p.us)throw Error('Invalid MIDI timing');
    if(p.tick===prev.tick)map.pop();
    map.push(p);
  }
  const time=tick=>timeAt(map.findLast(p=>p.tick<=tick),tick);
  const regions=markers.sort((a,b)=>a.tick-b.tick).map(m=>({name:m.name,start:time(m.tick)}));
  return {parts,ppq,last,map,regions,duration:time(last)};
}

function eventLines(part,seq){
  let tick=0;
  const lines=part.events.map(e=>{
    const delta=e.tick-tick;
    tick=e.tick;
    return 'E '+delta+' '+e.message.map(hex).join(' ');
  });
  const ch=part.events[0].message[0]&15;
  lines.push('E '+(seq.last-tick)+' '+hex(0xb0+ch)+' 7b 00');
  return lines;
}
function makeProject(seq,media,duration,renderDir){
  const first=seq.map[0], bpm=p=>sec(6e7/p.us);
  const lines=['<REAPER_PROJECT 0.1 "FTMI" 0','  RIPPLE 0 0','  AUTOXFADE 0',
    '  RECORD_PATH "Media" ""','  SAMPLERATE 48000 1 0','  RENDER_FILE '+name(renderDir),
    '  RENDER_PATTERN "Practice"','  RENDER_FMT 0 2 48000','  RENDER_STEMS 0',
    '  RENDER_RANGE 0 0 '+sec(duration)+' 0 0','  RENDER_ADDTOPROJ 0',
    '  <RENDER_CFG','    ZXZhdxgAAQ==','  >',
    '  TEMPO '+bpm(first)+' '+first.num+' '+first.den,
    '  <TEMPOENVEX','    ACT 1 -1','    DEFSHAPE 1 -1 -1'];
  for(const [i,p] of seq.map.entries()){
    const prev=seq.map[i-1];
    const meter=prev?.num!==p.num||prev?.den!==p.den;
    if(meter||p.us!==prev.us)lines.push('    PT '+sec(p.time)+' '+bpm(p)+' 1 '+(meter?p.num+p.den*65536:0)+' 0 1');
  }
  lines.push('  >');
  for(const [i,m] of seq.regions.entries()){
    const end=seq.regions[i+1]?.start??duration;
    const region=end>m.start;
    lines.push('  MARKER '+(i+1)+' '+sec(m.start)+' '+name(m.name)+' '+Number(region)+' 0 1 B '+guid()+' 0 1');
    if(region)lines.push('  MARKER '+(i+1)+' '+sec(end)+' "" 1');
  }
  let id=0;
  function track(title,muted,offset,length,source,kind){
    const uid=guid();
    lines.push('  <TRACK '+uid,'    NAME '+name(title),'    TRACKID '+uid,
      '    BEAT '+(kind==='MIDI'?1:0),'    VOLPAN 1 0 -1 -1 1','    MUTESOLO '+Number(muted)+' 0 0',
      '    MIDIOUT -1 -1','    MAINSEND 1 0','    <ITEM','      POSITION 0',
      '      LENGTH '+sec(length),'      LOOP 0','      FADEIN 1 0 0 1 0 0 0','      FADEOUT 1 0 0 1 0 0 0',
      '      IGUID '+guid(),'      IID '+(++id),'      NAME '+name(title),
      '      SOFFS '+sec(offset),'      PLAYRATE 1 1 0 -1 0 0.0025','      GUID '+guid(),
      '      <SOURCE '+kind,...source.map(line=>'        '+line),'      >','    >','  >');
  }
  for(const p of seq.parts){
    track('MIDI / '+p.name,true,0,seq.duration,['HASDATA 1 '+seq.ppq+' QN','POOLEDEVTS '+guid(),
      ...eventLines(p,seq),'CCINTERP 32','CHASE_CC_TAKEOFFS 1','GUID '+guid(),'IGNTEMPO 0 '+bpm(first)+' '+first.num+' '+first.den],'MIDI');
  }
  for(const m of media)track('Audio / '+m.name,m.muted,m.offset,m.length,['FILE '+name(m.file)],m.file.endsWith('.wav')?'WAVE':'MP3');
  return lines.concat('>','').join('\n');
}

function check(project,media,seq){
  const text=fs.readFileSync(project,'utf8');
  const folder=path.dirname(project);
  let depth=0;
  for(const line of text.split('\n')){
    if(line.trimStart().startsWith('<'))depth++;
    if(line.trim()==='>')depth--;
    if(depth<0)throw Error('Invalid RPP chunk');
  }
  const refs=[...text.matchAll(/^ +FILE "([^"]+)"$/gm)].map(m=>m[1]);
  const tracks=text.split('\n  <TRACK ').slice(1);
  if(depth||refs.length!==media.length||tracks.length!==media.length+seq.parts.length)throw Error('RPP structure mismatch');
  for(const [i,f] of refs.entries()){
    if(f!==media[i].file||fs.statSync(path.join(folder,f)).size!==media[i].bytes)throw Error('Missing media '+f);
  }
  for(const [i,part] of seq.parts.entries()){
    const events=[...tracks[i].matchAll(/^ +E (\d+) (.+)$/gm)];
    let tick=0;
    for(const [j,m] of events.entries()){
      tick+=Number(m[1]);
      if(j<part.events.length){
        const e=part.events[j];
        if(e.tick!==tick||m[2]!==e.message.map(hex).join(' '))throw Error('RPP event mismatch');
      }
    }
    if(tick!==seq.last||events.length!==part.events.length+1)throw Error('RPP length mismatch');
  }
}

export async function buildSession(opts,render=false){
  if(!opts.out)throw Error('Use --out <new folder>');
  const dest=path.resolve(opts.out);
  if(fs.existsSync(dest))throw Error('Output already exists. Choose a new folder.');
  if(opts.kit&&(opts.midi||opts.audio))throw Error('Use either --kit or standalone MIDI/audio sources.');
  const draft=opts.kit?read(path.join(opts.kit,'draft.json')):null;
  const mid=opts.kit?path.join(opts.kit,'band.mid'):opts.midi;
  if(!mid&&!opts.audio?.length)throw Error('Supply --kit, --midi or --audio.');
  const seq=mid?sequence(fs.readFileSync(mid)):{parts:[],regions:[],map:[{time:0,num:4,den:4,us:500000}]};
  const offset=draft?.start??0;
  if(!Number.isFinite(offset)||offset<0)throw Error('Invalid source start');
  if(opts.kit&&(!Array.isArray(draft?.sources)||!draft.sources.length))
    throw Error('This kit needs a draft with recording sources.');
  const files=draft?draft.sources.map(s=>({name:clean(s.name),src:path.resolve(opts.kit,s.file)})):
    (opts.audio??[]).map(src=>({src,name:clean(path.parse(src).name)}));
  if(opts.gm&&!mid)throw Error('--gm requires MIDI or a kit.');
  if(opts.gm)files.push({name:'GM guide',data:makeGuide(mid,seq.duration)});
  const play=Number(opts.play??1);
  if((files.length||opts.play!==undefined)&&(!Number.isInteger(play)||play<1||play>files.length))
    throw Error('Select one audible recording with --play 1 through '+files.length);
  if(render&&!files.length)throw Error('Rendering needs an audio guide. Bare MIDI has no instrument.');
  const media=[];
  for(const [i,f] of files.entries()){
    if(f.data){
      media.push({file:'Media/GM.wav',name:f.name,offset:0,length:seq.duration,muted:i+1!==play,bytes:f.data.length});
      continue;
    }
    const audio=await decode(f.src);
    const available=audio.length/rate-offset;
    if(available<=0||(draft&&available+.025<seq.duration))throw Error('Source ends too soon: '+f.name);
    const file='Media/'+String(i+1).padStart(2,'0')+path.extname(f.src).toLowerCase();
    media.push({file,name:f.name,offset,length:draft?Math.min(seq.duration,available):available,
      muted:i+1!==play,bytes:fs.statSync(f.src).size});
  }
  const duration=Math.max(seq.duration??0,...media.map(m=>m.length));
  const project=path.join(dest,'Practice.rpp');
  const text=makeProject(seq,media,duration,'Renders');
  fs.mkdirSync(path.dirname(dest),{recursive:true});
  fs.mkdirSync(dest);
  fs.mkdirSync(path.join(dest,'Media'));
  fs.mkdirSync(path.join(dest,'Renders'));
  for(const [i,m] of media.entries()){
    if(files[i].data)fs.writeFileSync(path.join(dest,m.file),files[i].data,{flag:'wx'});
    else fs.copyFileSync(files[i].src,path.join(dest,m.file),fs.constants.COPYFILE_EXCL);
  }
  fs.writeFileSync(project,text,{flag:'wx'});
  check(project,media,seq);
  const summary={duration,ppq:seq.ppq,tempo:seq.map,regions:seq.regions,
    midi:seq.parts.map(p=>({name:p.name,attacks:p.attacks,muted:true})),media};
  fs.writeFileSync(path.join(dest,'session.json'),JSON.stringify(summary,null,2)+'\n');
  const audible=media.find(m=>!m.muted)?.name;
  fs.writeFileSync(path.join(dest,'START_HERE.md'),[
    '# REAPER practice session','',audible?'Listen to '+audible+' first. Switch references one at a time.':'This is a MIDI-only session. Assign an instrument before playback.',
    seq.parts.length?'MIDI is embedded and muted. Add instruments, mute any recording and unmute the MIDI parts. Program changes can reset your chosen sound.':'This audio-only project uses a 120 BPM placeholder grid.',
    'Keep Media next to Practice.rpp. It contains complete source files, including audio outside edited excerpts. Keep this folder private.',''
  ].join('\n'));
  return {project,summary};
}
