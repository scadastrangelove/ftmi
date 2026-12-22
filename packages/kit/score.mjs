import {model as m, Settings, exporter, importer} from '@coderline/alphatab';
import {parseMidi,writeMidi} from 'midi-file';
import assert from 'node:assert/strict';

export const roles={
  bass:{name:'Bass',tuning:[28,33,38,43],program:33},
  guitar:{name:'Guitar',tuning:[40,45,50,55,59,64],program:27},
  lead:{name:'Lead',tuning:[40,45,50,55,59,64],program:29},
  drums:{name:'Drums',tuning:[],program:0}
};
const glyph=m.MusicFontSymbol;
const regular=[glyph.NoteheadBlack,glyph.NoteheadHalf,glyph.NoteheadWhole];
const drumMap=new Map([
  [36,['Kick Drum',7,...regular]], [38,['Snare',3,...regular]],
  [42,['Charley',-1,...Array(3).fill(glyph.NoteheadXBlack)]],
  [46,['Charley',-1,...Array(3).fill(glyph.NoteheadCircleX)]],
  [49,['Crash High',-2,...Array(3).fill(glyph.NoteheadHeavyX)]]
]);
export const pitch=n=>'C C# D D# E F F# G G# A A# B'.split(' ')[n%12]+(Math.floor(n/12)-1);
export function timing({bpm,meter,grid}) {
  if(!Number.isInteger(bpm)||bpm<20||bpm>400)throw Error('Use an integer tempo of 20–400 BPM');
  if(!/^(?:[1-9]|1[0-6])\/(4|8)$/.test(meter)||![8,16].includes(grid))throw Error('Choose a meter like 4/4 or 6/8 and an 8 or 16 grid');
  const [num,den]=meter.split('/').map(Number);
  const steps=num*grid/den, seconds=240/grid/bpm;
  return {num,den,steps,seconds};
}

// Pick a low, compact voicing and avoid jumping positions between attacks.
// The draft uses low-to-high tuning order. Explicit string numbers follow
// guitar convention (1 is the highest string).
function voice(track,event,last) {
  const {tuning}=track;
  const {notes,strings}=event;
  const choices=[];
  function search(seq){
    if(seq.length===notes.length){
      const frets=seq.map((s,i)=>notes[i]-tuning[s]).filter(Boolean);
      const hand=frets.length?Math.min(...frets):last;
      const span=frets.length?Math.max(...frets)-hand:0;
      if(span>4)return;
      const cost=Math.abs(hand-last)*.7+span*2+frets.reduce((a,b)=>a+b*.38,0);
      choices.push({seq,hand,cost});
      return;
    }
    const i=seq.length;
    for(let s=0;s<tuning.length;s++){
      if(seq.includes(s)||(strings&&strings[i]!==tuning.length-s))continue;
      const fret=notes[i]-tuning[s];
      if(fret>=0&&fret<=22)search([...seq,s]);
    }
  }
  search([]);
  const best=choices.sort((a,b)=>a.cost-b.cost)[0];
  if(!best)throw Error(track.name+' step '+event.step+' has no playable fingering. Check tuning, range or forced strings.');
  return best;
}
export function arrange(draft) {
  const {steps}=timing(draft);
  const {bars,tracks,sections,start,title}=draft;
  if(!Number.isInteger(bars)||bars<1||bars>2048||!Number.isFinite(start)||start<0||
     typeof title!=='string'||!title.trim())throw Error('Invalid title, start or bar count');
  if(!Array.isArray(sections)||!sections.length||sections.some((x,i)=>!x||!Number.isInteger(x.bar)||
    (i===0?x.bar!==1:x.bar<=sections[i-1].bar)||x.bar>bars||typeof x.name!=='string'||!x.name.trim()))
    throw Error('Name sections in increasing bars beginning at bar 1');
  if(!Array.isArray(tracks)||!tracks.length||tracks.length>7||new Set(tracks.map(t=>t.name)).size!==tracks.length||tracks.filter(t=>t.role==='drums').length>1)throw Error('Use 1–7 named parts with unique names and at most one drum kit');
  let pair=0;
  return tracks.map(t=>{
    const drums=t.role==='drums';
    if(!Object.hasOwn(roles,t.role)||typeof t.name!=='string'||!t.name.trim()||!Array.isArray(t.events)||
        !Array.isArray(t.tuning)||(drums?t.tuning.length!==0:t.tuning.length<1||t.tuning.length>7)||
        t.tuning.some((n,i)=>!Number.isInteger(n)||n<0||n>105||(i>0&&n<=t.tuning[i-1])))throw Error('Check track roles, names, events and ascending MIDI tunings');
    let end=0,hand=2;
    const events=t.events.map(e=>{
      const {notes,step,length,strings}=e;
      if(!Number.isInteger(step)||step<end||!Number.isInteger(length)||length<1||step+length>bars*steps||
          !Array.isArray(notes)||!notes.length||notes.length>(drums?drumMap.size:t.tuning.length)||
          new Set(notes).size!==notes.length||notes.some(n=>!Number.isInteger(n)||n<0||n>127||(drums&&!drumMap.has(n)))||
          (strings!==undefined&&(!Array.isArray(strings)||strings.length!==notes.length)))
        throw Error(t.name+' step '+step+' has invalid notes, overlap or duration. Group simultaneous pitches in one event.');
      end=step+length;
      if(drums)return e;
      const result=voice(t,e,hand);
      hand=result.hand;
      return {...e,positions:result.seq};
    });
    const channel=drums?9:[0,2,4,6,10,12,14][pair++];
    return {...t,events,channel};
  });
}

export function clock(draft){
  const {num,den,seconds,steps}=timing(draft);
  const {bars,barSeconds}=draft;
  if(!Number.isInteger(bars)||bars<1||bars>2048)throw Error('Specify 1–2048 bars');
  const times=barSeconds??Array.from({length:bars+1},(_,i)=>i*steps*seconds);
  if(!Array.isArray(times)||times.length!==bars+1||times[0]!==0||!times.every(Number.isFinite))
    throw Error('barSeconds needs one start per bar from zero and a final end');
  const tempos=times.slice(1).map((v,i)=>Math.round(1e6*(v-times[i])*den/(4*num)));
  if(tempos.some(t=>t<150000||t>3000000))throw Error('Check bar order and timing, expected 20–400 BPM');
  const boundaries=Array.from({length:bars*steps},(_,i)=>{
    const b=Math.floor(i/steps);
    return times[b]+(times[b+1]-times[b])*(i%steps)/steps;
  });
  boundaries.push(times.at(-1));
  return {times,tempos,boundaries};
}

export function guitarPro(draft,tracks) {
  const {bars,sections,grid}=draft;
  const bpms=clock(draft).tempos.map(t=>Math.round(6e7/t));
  const {num,den,steps}=timing(draft);
  const score=new m.Score();
  score.title=draft.title;
  score.subTitle='Rehearsal draft';
  for(let i=0;i<bars;i++){
    const master=new m.MasterBar();
    master.timeSignatureNumerator=num;master.timeSignatureDenominator=den;
    if(bpms[i]!==bpms[i-1])master.tempoAutomations.push(m.Automation.buildTempoAutomation(false,0,bpms[i],2));
    const section=sections.find(s=>s.bar===i+1);
    if(section)master.section=Object.assign(new m.Section(),{text:section.name});
    score.addMasterBar(master);
  }
  for(const t of tracks){
    const drums=t.role==='drums';
    const track=new m.Track();
    score.addTrack(track);
    track.name=t.name;
    const {channel}=t;
    const {program}=roles[t.role];
    Object.assign(track.playbackInfo,{primaryChannel:channel,secondaryChannel:drums?9:channel+1,program});
    const staff=new m.Staff();
    track.addStaff(staff);
    staff.stringTuning=new m.Tuning('',drums?Array(6).fill(0):[...t.tuning].reverse());
    staff.displayTranspositionPitch=drums?0:-12;
    staff.showTablature=!drums;
    staff.isPercussion=drums;
    let index=0;
    for(let i=0;i<bars;i++){
      const bar=new m.Bar();
      staff.addBar(bar);
      bar.clef=drums?m.Clef.Neutral:t.role==='bass'?m.Clef.F4:m.Clef.G2;
      const v=new m.Voice();
      bar.addVoice(v);
      const end=(i+1)*steps;
      for(let pos=i*steps;pos<end;){
        const e=t.events[index];
        const active=e&&e.step<=pos;
        const stop=active?e.step+e.length:e?.step??end;
        let size=grid;
        while(size>Math.min(end,stop)-pos||(pos%steps)%size)size/=2;
        const beat=new m.Beat();
        beat.duration=grid/size;
        v.addBeat(beat);
        if(active)for(const [j,n] of e.notes.entries()){
          const note=new m.Note();
          if(drums){
            const [type,line,...glyphs]=drumMap.get(n);
            note.percussionArticulation=track.getOrRegisterPercussionArticulation(m.InstrumentArticulation.create(n,type,line,n,...glyphs));
          }else{
            note.string=e.positions[j]+1;
            note.fret=n-t.tuning[e.positions[j]];
          }
          note.isTieDestination=pos!==e.step;
          beat.addNote(note);
        }
        pos+=size;
        if(active&&pos===stop)index++;
      }
    }
  }
  score.finish(new Settings());
  const bytes=new exporter.Gp7Exporter().export(score);
  // Read the deliverable again. In particular a percussion articulation
  // index is not a GM pitch, and ties must not introduce new attacks.
  const read=importer.ScoreLoader.loadScoreFromBytes(bytes,new Settings());
  assert.equal(read.tempo,bpms[0]);
  assert.equal(read.masterBars.length,bars);
  assert.equal(read.tracks.length,tracks.length);
  for(const [i,t] of tracks.entries()){
    const st=read.tracks[i].staves[0];
    if(t.role!=='drums')assert.deepEqual([...st.tuning].reverse(),t.tuning,'GP tuning changed on '+t.name);
    const actual=[];
    let duration=0;
    for(const bar of st.bars){
      assert.equal(bar.calculateDuration(),steps*3840/grid,'GP bar length changed on '+t.name);
      for(const beat of bar.voices[0].beats){
        if(beat.notes.length)duration+=beat.playbackDuration;
        const notes=beat.notes.filter(n=>!n.isTieDestination).map(n=>n.realValue).sort((a,b)=>a-b);
        if(notes.length)actual.push([beat.absolutePlaybackStart*grid/3840,notes]);
      }
    }
    assert.equal(duration,t.events.reduce((s,e)=>s+e.length*3840/grid,0),'GP duration changed on '+t.name);
    const expected=t.events.map(e=>[e.step,[...e.notes].sort((a,b)=>a-b)]);
    assert.deepEqual(actual,expected,'GP readback failed on '+t.name);
  }
  return bytes;
}

export function midi(draft,tracks){
  const {num,den,steps}=timing(draft);
  const ticks=3840/draft.grid;
  function timed(events){
    let prev=0;
    events.sort((a,b)=>a.step-b.step);
    return [...events,{type:'endOfTrack',step:draft.bars*steps}].map(({step,...e})=>{
      const deltaTime=(step-prev)*ticks;
      prev=step;
      return {...e,deltaTime};
    });
  }
  const conductor=timed([
    ...clock(draft).tempos.map((microsecondsPerBeat,i)=>({step:i*steps,type:'setTempo',microsecondsPerBeat})),
    {step:0,type:'timeSignature',numerator:num,denominator:den,metronome:24,thirtyseconds:8},
    ...draft.sections.map(s=>({step:(s.bar-1)*steps,type:'marker',text:utf8(s.name)}))
  ]);
  const parts=tracks.map(t=>{
    const {channel}=t;
    const {program}=roles[t.role];
    const messages=[{step:0,type:'trackName',text:utf8(t.name)},{step:0,type:'programChange',channel,programNumber:program}];
    for(const e of t.events){
      for(const n of e.notes)messages.push({step:e.step,type:'noteOn',channel,noteNumber:n,velocity:90});
      for(const n of e.notes)messages.push({step:e.step+e.length,type:'noteOff',channel,noteNumber:n,velocity:0});
    }
    return timed(messages);
  });
  const bytes=Buffer.from(writeMidi({header:{format:1,ticksPerBeat:960},tracks:[conductor,...parts]}));
  const read=parseMidi(bytes);
  assert.equal(read.header.ticksPerBeat,960);
  for(const [i,events] of read.tracks.entries()){
    assert.equal(events.reduce((s,e)=>s+e.deltaTime,0),draft.bars*steps*ticks);
    if(i===0)continue;
    const attacks=list=>list.filter(e=>e.type==='noteOn'||e.type==='noteOff')
      .map(e=>[e.type,e.deltaTime,e.channel,e.noteNumber]);
    assert.deepEqual(attacks(events),attacks(parts[i-1]),'MIDI readback failed on '+tracks[i-1].name);
  }
  return bytes;
}
const utf8=text=>Buffer.from(text).toString('latin1');
