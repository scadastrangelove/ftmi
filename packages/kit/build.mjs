import fs from 'node:fs';
import path from 'node:path';
import {parseScore,html} from '../player/builder.mjs';
import {planMixes} from './mix.mjs';
import {decode,encodeWave,preview,rate} from './audio.mjs';
import {transcribe} from './analyze.mjs';
import {roles,timing,clock,arrange,guitarPro,midi,pitch} from './score.mjs';

const json=data=>JSON.stringify(data,null,2)+'\n';
const string=x=>typeof x==='string'&&x.trim();
const clean=s=>String(s).replace(/[\r\n]/g,' ').replace(/[<>&]/g,x=>({'<':'&lt;','>':'&gt;','&':'&amp;'})[x]);
function sheet(draft,tracks,times){
  const {steps}=timing(draft);
  const rows=['# '+clean(draft.title)+' · Rehearsal draft','',
    'Open practice.html. In Score, loop a passage at 75%. Compare Solo on the synth with the recording under Backing. Choose Rehearsal for waveforms. The player embeds private mono listening copies. Keep the masters.',
    '',draft.meter+' · '+(draft.barSeconds?'Variable tempo':draft.bpm+' BPM')+' · 1/'+draft.grid+' grid · '+draft.bars+' bars',
    '','## Map',''];
  for(const s of draft.sections)rows.push('- Bar '+s.bar+' · player '+times[s.bar-1].toFixed(3)+' s · source '+(draft.start+times[s.bar-1]).toFixed(3)+' s · '+clean(s.name)+(s.hint?' · '+clean(s.hint):''));
  rows.push('','## Listening copies','');
  for(const s of draft.sources)rows.push('- '+clean(s.name)+' · '+clean(s.members?.join(' + ')||path.basename(s.file))+(s.decision?' · '+clean(s.decision):''));
  rows.push('','## Parts to check','');
  for(const t of tracks){
    rows.push('### '+clean(t.name),'',clean(t.source)+' · '+t.events.length+' attacks · '+(t.tuning.map(pitch).join(' ')||'GM percussion'),'');
    const review=[...new Set(t.events.filter(e=>e.review).map(e=>1+Math.floor(e.step/steps)))];
    if(t.upperRegisterChecks?.length)rows.push('Listen above the low line in bars '+t.upperRegisterChecks.join(', ')+'. Check for a solo, doubling or overtones.','');
    if(review.length)rows.push('Review pitches or hits in bars '+review.join(', ')+'.','');
    if(t.note)rows.push(clean(t.note),'');
  }
  rows.push('Automatic lines are estimates. Check repeated attacks, octaves, chord tones, slides and bends. Edit draft.json and rebuild into a new directory.','');
  return rows.join('\n');
}
function textTabs(draft,tracks,times){
  const {steps}=timing(draft);
  const lines=[draft.title+' · 1/'+draft.grid+' per column · ~ sustain · ? review',''];
  for(const t of tracks){
    const drums=t.role==='drums';
    const rows=drums?[36,38,42,46,49]:t.tuning;
    lines.push(t.name);
    let next=0;
    for(let i=0;i<draft.bars;i++){
      const cells=rows.map(()=>Array(steps).fill('---'));
      const flags=Array(steps).fill('   ');
      for(let j=0;j<steps;j++){
        const step=i*steps+j,e=t.events[next];
        if(!e||e.step>step)continue;
        if(e.review&&e.step===step)flags[j]=' ? ';
        e.notes.forEach((note,k)=>{
          const s=drums?rows.indexOf(note):e.positions[k];
          const value=drums?'x':note-rows[s];
          cells[s][j]=e.step===step?String(value).padStart(2,'-')+'-':'-~-';
        });
        if(step+1===e.step+e.length)next++;
      }
      lines.push('Bar '+(i+1)+' · '+(draft.start+times[i]).toFixed(3)+' s');
      for(let k=rows.length-1;k>=0;k--){
        const label=drums?['K','SN','HH','OH','CR'][k]:pitch(rows[k]);
        lines.push(label.padStart(3)+'|'+cells[k].join('')+'|');
      }
      if(flags.includes(' ? '))lines.push('    '+flags.join(''));
      lines.push('');
    }
  }
  return lines.join('\n');
}
function mapping(d){
  if(!Array.isArray(d.sources)||!d.sources.length||!Array.isArray(d.tracks)||!d.tracks.length)throw Error('Map sources to written tracks in the plan');
  const names=new Set();
  for(const s of d.sources){
    if(!string(s.name)||names.has(s.name)||!string(s.file))throw Error('Name each source uniquely and provide a local file');
    names.add(s.name);
    if(s.members!==undefined&&(!Array.isArray(s.members)||!s.members.length||!s.members.every(string)))throw Error('List source members as track names or IDs');
    if((s.members?.length>1||d.tracks.filter(t=>t.source===s.name).length>1)&&!string(s.decision))
      throw Error('Resolve the musical parts for '+s.name+' before grouping. Record the decision in the source entry.');
  }
  for(const t of d.tracks){
    if(!Object.hasOwn(roles,t.role)||!names.has(t.source))throw Error('Choose a known role and an existing audio source for each part');
    t.name??=roles[t.role].name;
    t.tuning??=roles[t.role].tuning;
  }
}
export async function buildKit({input,out}){
  if(!input||!out)throw Error('Use kit --input plan.json --out <new folder>');
  const dest=path.resolve(out);
  if(fs.existsSync(dest))throw Error('Output already exists. Choose a new folder.');
  const d=JSON.parse(fs.readFileSync(input,'utf8'));
  d.start??=0; d.grid??=16; d.meter??='4/4';
  if(!Number.isFinite(d.start)||d.start<0)throw Error('Use a nonnegative start in seconds');
  const {steps}=timing(d);
  const {times,boundaries}=clock(d);
  const duration=times.at(-1),frames=Math.round(duration*rate);
  if(duration>1800)throw Error('Split long sessions into excerpts of up to 30 minutes');
  d.sections??=Array.from({length:Math.ceil(d.bars/4)},(_,i)=>({bar:4*i+1,name:'Bar '+(4*i+1)}));
  const mixers=planMixes(d.sources);
  mapping(d);
  // Validate track and event shapes before allocating any audio buffers.
  arrange({...d,tracks:d.tracks.map(t=>({events:[],...t}))});
  const versions=[],peaks={};
  function consume(i,s,audio){
    const first=Math.round(d.start*rate);
    if(first+frames>audio.length+.025*rate)throw Error(s.name+' ends before the plan. Check source, bar count, start and tempo.');
    const clip=audio.subarray(first,first+frames);
    const id='take'+(i+1);
    const {url,peaks:wave}=preview(clip,frames);
    versions[i]={id,name:s.name,label:s.members?.join(' + ')||'Listening copy',parts:['band'],audio:{band:url}};
    peaks[id+'-band']=wave;

    for(const t of d.tracks.filter(t=>t.source===s.name)){
      if(t.events===undefined)Object.assign(t,transcribe(t,clip,boundaries,steps));
      if(!t.events?.length)throw Error('No notes found for '+t.name+'. Check source, range and alignment.');
    }
  }
  for(const [i,s] of d.sources.entries()){
    if(s.mix)continue;
    const file=path.resolve(path.dirname(input),s.file);
    const audio=await decode(file);
    mixers.add(s,audio);
    consume(i,s,audio);
    s.file=path.relative(dest,file);
  }
  const mixes=mixers.finish();
  for(const [i,s] of d.sources.entries()){
    if(s.mix)consume(i,s,mixes.find(m=>m.file===s.file).audio);
  }
  const tracks=arrange(d);
  const gp=guitarPro(d,tracks);
  const score=parseScore('band.gp',Buffer.from(gp));
  const parts=tracks.map((t,i)=>({name:t.name,file:'part-'+(i+1)+'.mid',data:midi(d,[t])}));
  const files=[{name:'All parts',file:'band.mid',data:midi(d,tracks)},...parts];
  const song={kind:'kit',title:d.title,bpm:score.bpm,end:score.bars.at(-1).end,speed:1,
    sections:score.sections,notes:d.sections.map(s=>[s.chords||'',s.hint||'Check this draft against the recording.']),
    scores:[{...score,id:'draft',name:'Draft'}],versions,peaks,duration,barSeconds:times,variableTempo:!!d.barSeconds,
    downloads:files.map(({name,file,data})=>({name,file,url:'data:audio/midi;base64,'+data.toString('base64')}))};
  if(score.sections.length!==d.sections.length||score.sections.some((s,i)=>s.bar+1!==d.sections[i].bar))
    throw Error('GP sections changed on export');
  const page=html(song);
  const results={'draft.json':json(d),'band.gp':gp,'tabs.txt':textTabs(d,tracks,times),
    'START_HERE.md':sheet(d,tracks,times),'practice.html':page};
  fs.mkdirSync(path.dirname(dest),{recursive:true});
  fs.mkdirSync(dest);
  for(const mix of mixes)fs.writeFileSync(path.join(dest,mix.file),encodeWave(mix.audio),{flag:'wx'});
  for(const [name,data] of Object.entries(results))fs.writeFileSync(path.join(dest,name),data);
  for(const f of files)fs.writeFileSync(path.join(dest,f.file),f.data);
  return path.join(dest,'practice.html');
}
