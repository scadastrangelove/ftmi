'use strict';
const $=id=>document.getElementById(id);
const song=JSON.parse($('data').textContent);
const demo=song.kind==='demo';
const kit=song.kind==='kit';
const linked=demo||kit;
const scoreOnly=song.kind==='score';
const audioOnly=song.kind==='rehearsal';
const clamp=(v,a,b)=>Math.max(a,Math.min(v,b));
const time=x=>Math.floor(x/60)+':'+String(Math.floor(x%60)).padStart(2,'0');
const bytes=s=>Uint8Array.from(atob(s),x=>x.charCodeAt(0));
const params=new URLSearchParams(location.hash.slice(1));
const skins=[...$('skin').options].map(o=>o.value);
function setSkin(name){
  if(!skins.includes(name))name='steel';
  document.documentElement.dataset.skin=$('skin').value=name;
}
let lastSkin;
try{lastSkin=localStorage.getItem('ftmi.skin')}catch{}
setSkin(params.get('skin')||lastSkin);
$('skin').onchange=()=>{
  setSkin($('skin').value);
  try{localStorage.setItem('ftmi.skin',$('skin').value)}catch{}
  $('skin').blur();
  drawSpectrum(true);
};
const unit=linked?song.bpm*960/60:1;
// The notation clock counts ticks. Each recording follows the supplied
// downbeats, including live tempo changes between bars.
function secondsAt(tick){
  if(!kit)return tick/unit;
  const i=at(score().bars,tick),b=score().bars[i],t=song.barSeconds;
  return t[i]+(tick-b.start)/(b.end-b.start)*(t[i+1]-t[i]);
}
function tickAt(seconds){
  if(!kit)return seconds*unit;
  const t=song.barSeconds,i=clamp(t.findLastIndex(x=>x<=seconds),0,t.length-2);
  const b=score().bars[i];
  return b.start+(seconds-t[i])/(t[i+1]-t[i])*(b.end-b.start);
}
const partName={band:kit?'Source':'Full mix',bass:'Bass',drums:'Drums',rhythm:'Rhythm',lead:'Lead',guitar:'Guitars'};
function make(tag,text,cls) {
  const x=document.createElement(tag);
  if(text!=null)x.textContent=text;
  if(cls)x.className=cls;
  return x;
}
function button(text,action,cls) {
  const b=make('button',text,cls);
  b.onclick=action;
  return b;
}
function select(el,active) {
  el.classList.toggle('active',active);
  el.setAttribute('aria-pressed',String(active));
}
function error(msg) {
  $('error').hidden=!msg;
  $('error').textContent=msg?'Playback · '+msg:'';
}
function scrollIntoBox(box,child){
  const outer=box.getBoundingClientRect(),inner=child.getBoundingClientRect();
  if(inner.top<outer.top||inner.bottom>outer.bottom)box.scrollTop+=inner.top-outer.top-outer.height*.35;
  if(inner.left<outer.left||inner.right>outer.right)box.scrollLeft+=inner.left-outer.left-outer.width*.3;
}
let audioMode=audioOnly, edition=0, part=song.defaultPart??0, take=0, stem='band';
// The visible view and the playback engine are independent. There is only
// one media clock, shared by Rehearsal and the backed score.
let backing=false, lastCursorTick=-1;
const recorded=()=>audioMode||backing;
let api=null, ready=false, playing=false, looping=false, solo=false, position=0, current=-1;
let markA=null, markB=null, pendingTick=0, resumeScore=false;
let end=song.end||0, sections=song.sections;
const score=()=>song.scores[edition];
const version=()=>song.versions[take];
const rate=()=>Number($('speed').value);
const at=(list,v)=>Math.max(0,list.findLastIndex(x=>x.start<=v));
const sectionEnd=i=>sections[i+1]?.start??end;
const bounds=()=>[markA??sections[current]?.start??0,markB??sectionEnd(current)];
const audioCache=new Map();
let audio=null;
$('title').textContent=song.title;
document.title=song.title+' · FTMI';
$('speed').value=String(song.speed);
$('modes').hidden=!linked;
$('files').hidden=audioOnly;
$('shortcuts').textContent=audioOnly?'Space   Play / pause     ·     I / O   Loop points     ·     L   Loop':$('shortcuts').textContent;
// FTMI Live's Flip motion on the header kit's 3 px grid. Use the same
// 24 measured bands as the spectrum. Synth playback follows score beats.
const live=setupLive();
const brand=document.querySelector('.brand');
const brandPaths=[...brand.querySelectorAll('svg > path')];
const brandRest=brandPaths[0].getAttribute('d');
const reduceMotion=matchMedia('(prefers-reduced-motion: reduce)');
let lastPulse=-1,forcedAt=-Infinity;
function pulseLogo(){
  const beat=audioOnly?position*song.bpm/60:position/960;
  const age=(performance.now()-forcedAt)/1000;
  const moving=playing&&(!audioOnly||song.bpm);
  const step=reduceMotion.matches||(!moving&&age>=1.32)?-1:
    age<1.32?100+Math.floor(age*30):Math.floor(beat*12)%96;
  if(step===lastPulse)return;
  lastPulse=step;
  const ease=x=>{x=clamp(x,0,1);return x*x*(3-2*x)};
  let shape=brandRest,peak=true;
  if(step>=0){
    const cycle=beat%8;
    let pose=Math.max(1-ease((cycle-1.42)/.3),ease((cycle-7.8)/.2));
    if(age<1.32)pose=age<.15?ease(age/.15):Math.max(pose,1-ease((age-1.04)/.28));
    const data=recorded()&&bands;
    const frame=Math.min(1799,Math.floor(position/unit*10));
    const edges=[0,5,9,14,19,24];
    shape='';peak=false;
    for(let i=0;i<5;i++){
      let live=2+5*(1-beat%1)+[0,1,2,1,-1][i];
      if(data){
        let sum=0;
        for(let j=edges[i];j<edges[i+1];j++)
          sum+=(data[frame*12+(j>>1)]>>(j%2?0:4))&15;
        live=1+8*clamp(sum/(edges[i+1]-edges[i])/12,0,1)**2;
      }else if(!moving)live=2;
      const top=Math.round(live*(1-pose)+[6,6,10,6,5][i]*pose);
      const base=Math.round([2,0,0,0,2][i]*pose);
      for(let j=base;j<top;j++){
        if(j===9){peak=true;continue}
        shape+='M'+(1+6*i)+' '+(27-j*3)+'h4v2h-4Z';
      }
    }
  }
  for(const path of brandPaths){
    path.setAttribute('d',shape);
    path.nextElementSibling.style.opacity=peak?'1':'0';
  }
}
function flipLogo(){
  forcedAt=performance.now();
  pulseLogo();
  live.wake();
}
brand.onclick=flipLogo;
brand.onkeydown=e=>{
  if(e.key==='Enter'||e.key===' '){e.preventDefault();e.stopPropagation();flipLogo()}
};
function refreshPlay(on){
  playing=on;
  pulseLogo();
  $('play').setAttribute('aria-label',on?'Pause':'Play');
  $('playShape').setAttribute('d',on?'M5 4h5v16H5zM14 4h5v16h-5z':'M6 3.5v17L20 12z');
}
function updateLoop(){
  select($('loop'),looping);
  document.body.classList.toggle('looped',looping);
  const [a,b]=bounds();
  $('looprange').hidden=!looping;
  if(end){
    $('looprange').style.left=a/end*100+'%';
    $('looprange').style.width=(b-a)/end*100+'%';
  }
  if(recorded()){
    for(const wave of $('takes').querySelectorAll('.wave')){
      wave.style.setProperty('--from',100*secondsAt(a)/secondsAt(end)+'%');
      wave.style.setProperty('--to',100*secondsAt(b)/secondsAt(end)+'%');
    }
    $('range').textContent=(markA!==null?'Custom · ':'')+time(secondsAt(a))+' – '+time(secondsAt(b));
    select($('markIn'),markA!==null);
    select($('markOut'),markB!==null);
  } else if(ready){
    api.playbackRange=looping?{startTick:Math.round(a),endTick:Math.round(b)-1}:null;
    api.isLooping=looping;
  }
}
function showSection(i){
  if(current===i)return;
  current=i;
  const section=sections[i];
  for(const [j,b] of [...$('sections').children].entries()){
    select(b,i===j);
    $('segments').children[j].className=i===j?'current':j<i?'done':'';
    if(i===j)scrollIntoBox($('sections'),b);
  }
  $('where').textContent=section.name;
  $('note').hidden=!song.notes;
  if(song.notes){
    $('chords').textContent=song.notes[i][0];
    $('hint').textContent=song.notes[i][1];
  }
  if(recorded())updateLoop();
}
function syncCursor(force=false){
  if(!backing||audioMode||!ready)return;
  const tick=Math.min(end-1,Math.round(position));
  // Drive the paused synth's notation from the recording. Don't accumulate
  // frame deltas or seek the media element in response to cursor updates.
  if(!force&&Math.abs(tick-lastCursorTick)<unit*.023)return;
  lastCursorTick=tick;
  api.tickPosition=tick;
}
function updatePosition(value) {
  if(!end||!sections.length)return;
  position=clamp(value,0,end);
  if(!looping||markA!==null||current<0)showSection(at(sections,position));
  const progress=position/end;
  $('counter').textContent=audioMode?time(secondsAt(position))+' / '+time(secondsAt(end)):'Bar '+(at(score().bars,position)+1)+' / '+score().bars.length;
  $('seek').value=String(Math.round(progress*100000));
  $('seek').setAttribute('aria-valuetext',$('counter').textContent);
  $('head').style.left=progress*100+'%';
  pulseLogo();
  drawSpectrum();
  syncCursor();
  if(audioMode)for(const x of $('takes').querySelectorAll('i'))x.style.left=secondsAt(position)/secondsAt(end)*100+'%';
}
function mapSong(){
  $('sections').replaceChildren();$('segments').replaceChildren();current=-1;
  $('count').textContent=sections.length;
  for(const [i,s] of sections.entries()){
    const b=button(s.name,()=>jump(i));
    b.prepend(make('span',s.bar!==undefined?String(s.bar+1).padStart(2,'0'):time(s.start/unit)));
    $('sections').append(b);
    const cell=make('i');
    cell.style.flex=String((sectionEnd(i)-s.start)/end);
    $('segments').append(cell);
  }
  updatePosition(position);
}
function seek(value){
  if(!end)return;
  value=clamp(value,0,Math.max(0,end-.01));
  if(looping&&(value<bounds()[0]||value>=bounds()[1])){looping=false;updateLoop()}
  if(recorded()){
    if(audio)audio.currentTime=secondsAt(value);
  } else if(ready)api.tickPosition=Math.round(value);
  else pendingTick=value;
  updatePosition(value);
  if(!audioMode)setTimeout(follow,80);
}
function jump(i){
  if(!sections.length)return;
  markA=markB=null;
  i=clamp(i,0,sections.length-1);
  showSection(i);
  updateLoop();
  seek(sections[i].start);
}
function toggleLoop(){
  if(!end)return;
  looping=!looping;
  updateLoop();
  if(looping)seek(bounds()[0]);
}
function mark(isStart){
  if(!recorded()||!end)return;
  if(isStart) {
    if(position>end-unit*.15)return;
    markA=position;markB=end;
    looping=false;
  } else {
    const start=markA??sections[current].start;
    if(position<=start+unit*.15){error('Set Out after In.');return}
    error('');markA=start;markB=position;looping=true;seek(markA);
  }
  updateLoop();
}
$('markIn').onclick=()=>mark(true);
$('markOut').onclick=()=>mark(false);
$('clear').onclick=()=>{markA=markB=null;looping=false;updateLoop();error('')};
$('seek').oninput=e=>seek(Number(e.target.value)/100000*end);
$('loop').onclick=toggleLoop;
$('back').onclick=()=>jump(current);
$('next').onclick=()=>jump(current+1);
$('speed').onchange=()=>{
  if(ready)api.playbackSpeed=rate();
  if(audio)audio.playbackRate=rate();
  $('speed').blur();
};
async function playAudio(el){
  try{
    const started=el.play();
    // Keep an immediate second switch playing while the media events are queued.
    if(el===audio&&recorded())refreshPlay(!el.paused);
    await started;
    if(el!==audio||!recorded())el.pause();
  }
  catch(e){if(el===audio&&recorded()&&e.name!=='AbortError'){refreshPlay(false);error('Check the local audio file and press Play again.')}}
}
function toggle(){
  if($('play').disabled)return;
  if(recorded()){
    if(audio.paused){if(looping&&(position>=bounds()[1]||position<bounds()[0]))seek(bounds()[0]);playAudio(audio)}
    else audio.pause();
  } else if(ready)api.playPause();
}
$('play').onclick=toggle;
function facts(){
  const bits=[kit?'Draft':song.key,song.bpm?song.bpm+' BPM':''];
  if(kit&&song.variableTempo)bits[1]='Tempo map';
  if(song.scores.length){
    const meters=[...new Set(score().bars.map(b=>b.meter))];
    bits.push(meters.length>2?'Mixed meter':meters.join(' + '),score().bars.length+' bars');
  } else if(end)bits.push(time(end));
  $('facts').replaceChildren(...bits.filter(Boolean).map(v=>make('span',v)));
}
function status(){
  if(audioMode){
    $('status').textContent=version().name+'  /  '+partName[stem]+'  ·  '+(demo?'Matched listening level':'Local audio');
  }else{
    const track=score().tracks[part];
    const notes=track?.tuning.map(n=>['C','C♯','D','D♯','E','F','F♯','G','G♯','A','A♯','B'][n%12]).join(' ');
    const sound=backing?version().name+' / '+partName[stem]:'Score synth';
    $('status').textContent=(track?.name||'Full score')+(notes?'  /  '+notes:'')+'  ·  '+sound;
  }
}
function follow(){
  if(audioMode)return;
  const cursor=$('paper').querySelector('.at-cursor-bar');
  if(!cursor)return;
  const rect=cursor.getBoundingClientRect(),paper=$('paper').getBoundingClientRect();
  if(rect.height>0&&(rect.top<paper.top-4||rect.bottom>paper.bottom-10)&&Math.abs(rect.top-paper.top)>12)
    $('paper').scrollTop+=rect.top-paper.top-9;
}
function applySolo(){
  if(!api?.score)return;
  api.changeTrackSolo(api.score.tracks,false);
  if(solo&&part>=0)api.changeTrackSolo([api.score.tracks[part]],true);
}
function layout(){
  const mode=Number($('layout').value);
  for(const t of api.score.tracks)for(const st of t.staves){
    const strings=!st.isPercussion && st.tuning?.length>0;
    st.showStandardNotation=!strings||mode!==0;
    st.showTablature=strings&&mode!==2;
    if(st.isPercussion)for(const bar of st.bars){bar.keySignature=0;bar.keySignatureType=0}
  }
}
function updateParts(){
  for(const [i,b] of [...$('parts').children].entries())select(b,i===part+1);
  $('solo').disabled=part<0||backing;
  if(part<0)solo=false;
  select($('solo'),solo);
  const t=score().tracks[part];
  $('layout').disabled=!!(t&&(t.drums||!t.tuning.length));
  applySolo();status();
}
function pickPart(i){
  if(!ready||!api.score)return;
  part=i;updateParts();
  api.renderTracks(i===-1?api.score.tracks:[api.score.tracks[i]]);
}
$('layout').onchange=()=>{if(api?.score){layout();api.render()}$('layout').blur()};
$('solo').onclick=()=>{solo=!solo;updateParts()};
function loadScore(index,resume=false){
  ready=false;edition=index;resumeScore=resume&&!recorded();
  pendingTick=position;
  $('play').disabled=!recorded();
  $('status').textContent='Loading score…';
  for(const [i,b] of [...$('editions').children].entries())select(b,i===edition);
  $('parts').replaceChildren(button('All',()=>pickPart(-1)),...score().tracks.map((t,i)=>button(t.name,()=>pickPart(i))));
  $('paper').scrollTop=0;
  api.load(bytes(score().data),part<0?score().tracks.map((_,i)=>i):[part]);
}
function initScore(){
  // A paused seek can finish after the next paint. Follow the actual bar
  // movement, even when no further playback frames will arrive.
  const barObserver=new MutationObserver(changes=>{
    if(!audioMode&&changes.some(m=>m.target.classList.contains('at-cursor-bar')))
      requestAnimationFrame(follow);
  });
  barObserver.observe($('score'),{attributes:true,attributeFilter:['style'],subtree:true});
  // alphaTab uses a copy of its own script for audio synthesis on file:// URLs.
  const text=new TextEncoder().encode($('lib').textContent);
  let code='';
  for(let i=0;i<text.length;i+=16384)code+=String.fromCharCode(...text.subarray(i,i+16384));
  const scriptFile='data:application/javascript;base64,'+btoa(code);
  const hide=['ScoreTitle','ScoreArtist','ScoreSubTitle','ScoreMusic','ScoreAlbum','ScoreWords','ScoreWordsAndMusic','GuitarTuning','TrackNames','EffectDynamics'];
  api=new alphaTab.AlphaTabApi($('score'),{
    core:{scriptFile,useWorkers:false,enableLazyLoading:false,smuflFontSources:new Map([[alphaTab.FontFileFormat.Woff2,'data:font/woff2;base64,'+song.font]])},
    notation:{rhythmMode:3,elements:new Map(hide.map(k=>[alphaTab.NotationElement[k],false]))},
    display:{staveProfile:0,scale:innerWidth < 600 ? .88 : .95,padding:[18,25,18,40]},
    player:{playerMode:2,outputMode:1,enableCursor:true,enableUserInteraction:true,enableSeekToClick:true,scrollMode:0}
  });
  api.error.on(e=>error(String(e)));
  api.player.ready.on(()=>api.loadSoundFont(bytes(song.bank)));
  api.scoreLoaded.on(()=>{layout();if(!audioMode)updateParts()});
  api.postRenderFinished.on(()=>{syncCursor(true);setTimeout(follow,60)});
  api.beatMouseUp.on(beat=>{
    if(!backing||audioMode||!beat||!ready)return;
    const start=api.tickCache.getMasterBarStart(beat.voice.bar.masterBar);
    seek(start+(api.tickCache.getRelativeBeatPlaybackRange(beat)?.startTick??beat.playbackStart));
  });
  api.playerReady.on(()=>{
    ready=true;
    if(audioMode)return;
    $('play').disabled=false;
    api.playbackSpeed=rate();
    updateLoop();
    if(backing)syncCursor(true);
    else api.tickPosition=pendingTick;
    updateParts();
    if(resumeScore&&!recorded()){resumeScore=false;api.play()}
  });
  api.playerStateChanged.on(e=>{if(!recorded())refreshPlay(e.state===1)});
  api.playerPositionChanged.on(e=>{
    if(recorded()||!ready)return;
    updatePosition(e.currentTick);
    if(playing||e.isSeek)requestAnimationFrame(follow);
  });
  $('editions').replaceChildren(...song.scores.map((s,i)=>button(s.name,()=>{
    if(!ready||edition===i)return;
    const wasPlaying=playing;
    if(!backing)api.pause();
    loadScore(i,wasPlaying);
  })));
  loadScore(0);
}
const display=$('spectrum'), ctx=display.getContext('2d');
let bands=null, lastFrame=-1;
function drawSpectrum(force=false){
  if(!bands||!recorded()||display.hidden)return;
  const index=Math.min(bands.length/12-1,Math.floor(position/unit*10));
  if(lastFrame===index&&!force)return;
  lastFrame=index;
  const colors=getComputedStyle(display);
  const led=colors.getPropertyValue('--led'),peak=colors.getPropertyValue('--peak');
  ctx.clearRect(0,0,144,45);
  for(let i=0;i<24;i++){
    const level=(bands[index*12+(i>>1)]>>(i%2?0:4))&15;
    for(let j=0;j<level;j++){
      ctx.fillStyle=j>=12?peak:led;
      ctx.fillRect(i*6,43-3*j,5,2);
    }
  }
}
async function localWaveform(){
  // Decode a low-rate preview independently. Native media playback stays available
  // on browsers with limited Web Audio support or very long recordings.
  if(end>1800 || !window.OfflineAudioContext)return;
  try{
    const preview=new OfflineAudioContext(1,1,24000);
    const data=bytes(audio.src.split(',')[1]);
    const pcm=await preview.decodeAudioData(data.buffer);
    const peaks=new Float32Array(720);
    live.analyze(pcm);
    for(let i=0;i<pcm.numberOfChannels;i++){
      const channel=pcm.getChannelData(i);
      for(let j=0;j<channel.length;j++){
        const k=Math.floor(j*720/channel.length);
        peaks[k]=Math.max(peaks[k],Math.abs(channel[j]));
      }
    }
    const top=Math.max(...peaks)||1;
    song.peaks={'audio-band':Array.from(peaks,x=>Math.round(x*100/top))};
    const old=$('takes').querySelector('.wave');
    if(old)old.replaceWith(waveform('audio-band'));
    updateLoop();updatePosition(position);
  }catch{ /* Seek and looping use native audio even without a preview. */ }
}
function waveform(name) {
  const peaks=song.peaks?.[name];
  const box=make('span',null,'wave');
  if(peaks){
    const ns='http://www.w3.org/2000/svg';
    const svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
    svg.setAttribute('viewBox','0 0 '+peaks.length+' 100');
    svg.setAttribute('preserveAspectRatio','none');
    path.setAttribute('d',peaks.map((v,i)=>{const h=Math.max(2,v);return 'M'+i+' '+(50-h/2)+'h.78v'+h+'h-.78Z'}).join(''));
    svg.append(path);box.append(svg);
    const slice=svg.cloneNode(true);
    slice.classList.add('selection');
    box.append(slice);
  }
  box.title='Click the waveform to seek';
  box.onclick=e=>{
    e.stopPropagation();
    const rect=box.getBoundingClientRect();
    const point=tickAt((e.clientX-rect.left)/rect.width*secondsAt(end));
    if(name!==version().id+'-'+stem)box.parentElement.click();
    seek(point);
  };
  box.append(make('i'));
  return box;
}
function renderTakes(){
  const packed=song.spectra?.[version().id+'-'+stem];
  bands=packed?bytes(packed):null;
  lastFrame=-1;
  display.hidden=!bands;
  $('audioParts').replaceChildren(...version().parts.map(id=>{
    const b=button(partName[id],()=>switchTrack(take,id));
    select(b,stem===id);
    return b;
  }));
  $('mixTitle').textContent=linked?'Compare takes':'Listen and repeat';
  $('mixNote').textContent=kit?'Compare recordings at the same bar. Check the draft against the sound before taking it to rehearsal.':demo?'Switch mixes with 1–6. Compare the same part where available. Suno has one guitar stem. Artist mix is stereo only.':'Select a cue or set In and Out while listening. The loop stays on the source timeline at any speed.';
  $('takes').replaceChildren(...song.versions.map((v,i)=>{
    const b=button('',()=>switchTrack(i),'take');
    const copy=make('span',null,'copy');
    copy.append(make('b',v.name),make('small',v.label));
    const key=v.parts.includes(stem)?stem:v.parts.includes('guitar')&&['lead','rhythm'].includes(stem)?'guitar':'band';
    b.append(make('kbd',i+1),copy,waveform(v.id+'-'+key),make('span',null,'light'));
    select(b,take===i);
    return b;
  }));
  updatePosition(position);
  updateLoop();
  status();
}
function switchTrack(index,id,play=playing){
  if(!recorded()||index<0||index>=song.versions.length)return;
  const pos=position;
  if(audio)audio.pause();
  error('');
  take=index;
  stem=id??stem;
  if(!version().parts.includes(stem)){
    if(['lead','rhythm'].includes(stem)&&version().parts.includes('guitar'))stem='guitar';
    else stem='band';
  }
  const key=version().id+'-'+stem;
  let el=audioCache.get(key);
  if(!el){
    el=new Audio();
    el.preload='auto';
    el.onplay=el.onpause=()=>{if(el===audio&&recorded())refreshPlay(!el.paused)};
    el.onerror=()=>{if(el===audio&&recorded())error('Audio unavailable. Keep the player with its media folder.')};
    el.onended=()=>{
      if(el!==audio||!recorded())return;
      if(looping){seek(bounds()[0]);playAudio(el)}
      else{refreshPlay(false);seek(0)}
    };
    el.src=version().audio[stem];
    audioCache.set(key,el);
  }
  audio=el;
  audio.playbackRate=rate();
  audio.preservesPitch=true;
  audio.currentTime=secondsAt(pos);
  refreshPlay(false);
  if(audioOnly&&!end) {
    el.onloadedmetadata=()=>{
      end=el.duration;
      if(!Number.isFinite(end)||end<=0){error('Unknown audio duration.');return}
      if(sections.some(s=>s.start>=end)){error('A cue is outside this recording.');return}
      if(!sections.length){
        const span=song.bpm?16*60/song.bpm:15;
        for(let i=0;i*span<end-.001;i++)sections.push({name:song.bpm?'Bars '+(4*i+1)+'–'+(4*i+4):'Phrase '+(i+1),start:i*span});
      }
      facts();mapSong();renderTakes();$('play').disabled=false;localWaveform();
    };
  }else{
    $('play').disabled=false;
    renderTakes();
    if(!audioMode)backingControls();
    if(play)playAudio(el);
  }
}
function frame(){
  if(recorded()&&audio&&!audio.paused&&end){
    let x=tickAt(audio.currentTime);
    if(looping&&x>=bounds()[1]){x=bounds()[0];audio.currentTime=secondsAt(x)}
    updatePosition(x);
  }
  if(forcedAt!==-Infinity){
    pulseLogo();
    if(performance.now()-forcedAt>=1320)forcedAt=-Infinity;
  }
  live.draw();
  requestAnimationFrame(frame);
}
function backingControls(){
  $('backingTools').hidden=audioMode||!linked;
  $('backing').value=backing?version().id:'synth';
  $('sourcePart').hidden=!backing||version().parts.length<2;
  if(backing){
    $('sourcePart').replaceChildren(...version().parts.map(id=>new Option(partName[id],id)));
    $('sourcePart').value=stem;
  }
  $('solo').hidden=backing;
  $('marks').hidden=!recorded();
  if(audioMode)$('audioTools').append($('marks'));
  else $('layout').before($('marks'));
  if(api&&linked){
    api.settings.player.enableSeekToClick=!backing;
    api.settings.player.enablePlaybackRangeSelection=!backing;
  }
  display.hidden=!recorded()||!bands;
}
function chooseBacking(id){
  if(!linked||audioMode)return;
  const index=song.versions.findIndex(v=>v.id===id);
  if(index<0&&id!=='synth')return;
  const resume=playing||resumeScore;
  resumeScore=false;
  if(index>=0){
    if(!backing){
      backing=true;
      api.pause();
      api.isLooping=false;
      api.playbackRange=null;
    }
    switchTrack(index,'band',resume);
    if(ready)updateParts();
    syncCursor(true);
  }else if(backing){
    const tick=position;
    backing=false;
    audio.pause();
    refreshPlay(false);
    error('');
    backingControls();
    // In/Out are recording times. Synth playback supports whole-section loops.
    if(markA!==null){markA=markB=null;looping=false}
    $('play').disabled=!ready;
    updateLoop();
    seek(tick);
    if(ready){
      updateParts();
      if(resume)api.play();
    }else resumeScore=resume;
  }
}
if(linked){
  for(const v of song.versions)$('backing').add(new Option(v.name,v.id));
  $('backing').onchange=e=>{e.target.blur();chooseBacking(e.target.value)};
  $('sourcePart').onchange=e=>{e.target.blur();switchTrack(take,e.target.value)};
}
function visibleMode(){
  select($('practice'),audioMode);select($('notation'),!audioMode);
  $('paper').hidden=$('scoreTools').hidden=audioMode;
  $('audioTools').hidden=$('mixer').hidden=!audioMode;
  $('recLabel').hidden=!audioMode;
  $('editions').hidden=audioMode||song.scores.length<2;
  backingControls();
  facts();
}
let takeOnEntry=-1;
function changeMode(toAudio){
  if(audioMode===toAudio||!linked)return;
  const resume=playing||resumeScore;
  resumeScore=false;
  const fromSynth=!recorded();
  audioMode=toAudio;
  error('');
  if(toAudio){
    takeOnEntry=backing?take:-1;
    if(fromSynth){
      api.pause();
      api.isLooping=false;
      api.playbackRange=null;
      switchTrack(take,stem,resume);
    }else renderTakes();
    visibleMode();
  }else{
    // Keep the actual media element running, including any custom loop.
    backing=true;
    visibleMode();
    const target=take===takeOnEntry?edition:version().id==='progressive'?1:0;
    if(target!==edition)loadScore(target);
    else if(ready){
      api.render();
      syncCursor(true);
      updateParts();
    }
    updateLoop();
    updatePosition(position);
    setTimeout(follow,80);
  }
}
$('notation').onclick=()=>changeMode(false);
$('practice').onclick=()=>changeMode(true);
function showDialog(title){
  const body=$('modalBody');
  body.replaceChildren();
  $('modalTitle').textContent=title;
  $('modal').showModal();
  return body;
}
$('close').onclick=()=>$('modal').close();
$('files').onclick=()=>{
  const body=showDialog('Session files');
  function add(name,url,filename){
    const a=make('a',name);a.href=url;a.download=filename??url.split('/').pop();body.append(a);
  }
  if(demo){
    body.append(make('h3','Rehearsal pack'));
    add('Practice sheet','examples/gulyayu/rehearsal.md');
    add('Suno MIDI draft',song.draft);
    body.append(make('p','The raw MIDI draft uses the longer, unedited timeline. The four arrangements below share the 60-bar edit.'));
  }
  if(kit){
    body.append(make('h3','Rehearsal MIDI'));
    for(const f of song.downloads)add(f.name,f.url,f.file);
  }
  for(const s of song.scores){
    body.append(make('h3',s.name+' · Guitar Pro'));
    add(s.filename.split('.').pop().toUpperCase(),'data:application/octet-stream;base64,'+s.data,s.filename);
    if(s.gp5)add('GP5',s.gp5);
  }
  for(const v of song.versions){
    body.append(make('h3',v.name+(v.midi?' · MIDI':' · Audio')));
    if(v.midi)for(const [id,url] of Object.entries(v.midi))add(partName[id],url,v.id+'-'+id+'.mid');
    if(kit)add('Listen · WAV',v.audio.band,v.id+'.wav');
    else add('Listen · MP3',v.audio.band);
  }
};
$('about').onclick=()=>{
  const body=showDialog('FTMI · Player guide');
  for(const line of ['Z  /  FTMI Live. Show the current mix, stem or score in full screen. Press Z or Esc to return.',
    'F  /  Flip the FTMI mark. The five columns follow the demo recording and snap into place every two bars.',
    'Space  /  Play or pause. Arrow keys  /  Move between sections. L  /  Loop the current section.',
    !audioOnly&&'Score  /  Choose a part to read it. Solo isolates that part in the synthesized score. Click a note to jump.',
    !scoreOnly&&'Rehearsal  /  I marks the start. O sets the end and starts the loop. Reset clears both marks.',
    kit&&'Backing  /  Choose a listening copy to check the draft. Press 0 to return to the synth. Solo isolates the written part.',
    demo&&'Backing  /  Choose a recording or press 1–6. The notes follow the recording. Select a stem to hear just that part. Press 0 for score synthesis and Solo.',
    demo&&'Click a name or press 1–6 to change takes at the same time. Click a waveform to seek. The recorded arrangements may differ from the score.']){
    if(line)body.append(make('p',line));
  }
  if(demo){
    const roadmap=make('a','Workflow roadmap');
    roadmap.href='roadmap.html';roadmap.target='_blank';roadmap.rel='noopener noreferrer';
    body.append(roadmap);
  }
  if(song.hosted){
    for(const [text,href] of [['Project on GitHub','https://github.com/scadastrangelove/ftmi'],
                             ['Watch the film · 1:09','https://youtu.be/lAAwmjvOCDo']]){
      const a=make('a',text);
      a.href=href;a.target='_blank';a.rel='noopener noreferrer';
      body.append(a);
    }
  }
  if(song.notices){
    const d=make('details');
    d.append(make('summary','alphaTab · Bravura · SONiVOX licenses'),make('pre',song.notices));
    body.append(d);
  }
};
document.addEventListener('keydown',e=>{
  if($('modal').open||e.altKey||e.ctrlKey||e.metaKey)return;
  const k=e.key.toLowerCase();
  if(k==='escape'&&!$('stage').hidden){live.close();return}
  if(k==='z'&&!e.repeat&&!e.target.matches('textarea,input:not([type=range])')){
    e.preventDefault();live.toggle();return;
  }
  if(e.target.matches('select,input,textarea'))return;
  if(k==='f'&&!e.repeat){e.preventDefault();flipLogo();return}
  if(![' ','arrowleft','arrowright','l','i','o','0','1','2','3','4','5','6'].includes(k))return;
  e.preventDefault();
  if(e.repeat)return;
  if(k===' ')toggle();
  if(k==='l')toggleLoop();
  if(k==='i'||k==='o')mark(k==='i');
  if(k==='arrowleft'||k==='arrowright')jump(current+(k==='arrowleft'?-1:1));
  if(audioMode&&Number(k))switchTrack(Number(k)-1);
  if(linked&&!audioMode&&/^[0-6]$/.test(k)&&(k==='0'||song.versions[Number(k)-1]))chooseBacking(k==='0'?'synth':song.versions[Number(k)-1].id);
});
visibleMode();
if(end)mapSong();
if(audioOnly)switchTrack(0,'band',false);
else initScore();
if(linked&&params.get('mode')==='rehearsal')changeMode(true);
else if(linked&&params.has('backing'))chooseBacking(params.get('backing'));
else if(song.hosted&&!params.has('mode'))chooseBacking('artist');
requestAnimationFrame(frame);
