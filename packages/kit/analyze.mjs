import FFT from 'fft.js';
import {rate} from './audio.mjs';

const percentile=(v,p)=>[...v].sort((a,b)=>a-b)[Math.floor(p*(v.length-1))]||0;
const hz=n=>440*2**((n-69)/12);
const size=8192,fft=new FFT(size);

// A listening aid. A pulse lag alone cannot identify meter, bar one or half-time.
export function inspectAudio(samples){
  const levels=[],onsets=[];
  for(let i=0;i<samples.length;i+=rate/100){
    let energy=0;
    for(let j=i;j<Math.min(i+rate/100,samples.length);j++)energy+=samples[j]**2;
    levels.push(Math.sqrt(energy/(rate/100)));
    onsets.push(Math.max(0,levels.at(-1)-(levels.at(-3)||0)));
  }
  const ref=percentile(levels,.995),active=x=>x>Math.max(.0001,ref*.05);
  const first=levels.findIndex(active),last=levels.findLastIndex(active);
  const lags=[];
  for(let lag=30;lag<=120&&lag*4<levels.length;lag++){
    let weight=0;
    for(let j=lag;j<onsets.length;j++)weight+=onsets[j]*onsets[j-lag];
    if(weight>0)lags.push({bpm:Math.round(6000/lag),weight});
  }
  const pulseCandidates=[];
  for(const {bpm} of lags.sort((a,b)=>b.weight-a.weight)){
    if(pulseCandidates.every(b=>Math.abs(b-bpm)>6))pulseCandidates.push(bpm);
    if(pulseCandidates.length===3)break;
  }
  return {duration:samples.length/rate,activity:first<0?null:[first/100,(last+1)/100],pulseCandidates,upperRegisterWindows:listenAbove(samples,ref)};
}

// Inspect the whole source before choosing an instrument or a grid. Rank
// short runs by pitch movement, salience and presence over the lower voice.
function listenAbove(samples,ref){
  const hop=rate/8,frames=[],windows=[];
  if(ref<.0001)return [];
  for(let i=0;i<samples.length;i+=hop){
    const bins=spectrum(samples,i,.14);
    const high=candidate(bins,[58,84])[0];
    const low=candidate(bins,[32,57])[0];
    frames.push(high.value>Math.max(.03*ref,low.value*.85)?high:null);
  }
  for(let i=0;i<frames.length;i+=8){
    const phrase=frames.slice(i,i+32).filter(Boolean);
    const distinct=new Set(phrase.map(p=>p.n)).size;
    if(phrase.length<10||distinct<3)continue;
    const weight=phrase.reduce((s,p)=>s+Math.min(1,p.value/ref),0);
    windows.push({start:i/8,weight:weight*Math.sqrt(distinct)});
  }
  const picked=[];
  for(const {start} of windows.sort((a,b)=>b.weight-a.weight)){
    if(picked.every(t=>Math.abs(t-start)>=6))picked.push(start);
    if(picked.length>=4)break;
  }
  return picked.map(t=>[t,Math.min(t+4,samples.length/rate)]);
}

export function spectrum(samples,start,span){
  const frame=new Float32Array(size),out=new Float64Array(2*size);
  const count=Math.min(size,Math.round(span*rate));
  for(let i=0;i<count;i++)frame[i]=(samples[start+i]||0)*(.5-.5*Math.cos(2*Math.PI*i/count));
  fft.realTransform(out,frame);
  const bins=new Float32Array(size/2);
  for(let i=1;i<bins.length;i++)bins[i]=Math.hypot(out[2*i],out[2*i+1])/count;
  return bins;
}
function peak(bins,lo,hi){
  let x=0;
  for(let i=Math.max(1,Math.round(lo*size/rate));i<=Math.min(bins.length-1,Math.round(hi*size/rate));i++)x=Math.max(x,bins[i]);
  return x;
}
function candidate(bins,range){
  const scores=[];
  for(let n=range[0];n<=range[1];n++){
    const f=hz(n);
    let value=0;
    for(let h=1;h<=6;h++){
      const bin=Math.round(h*f*size/rate);
      const width=Math.max(1,Math.round(bin*.014));
      let strength=0;
      for(let k=bin-width;k<=bin+width;k++){
        if(bins[k]>=bins[k-1]&&bins[k]>bins[k+1])strength=Math.max(strength,bins[k]);
      }
      value+=strength/Math.sqrt(h);
    }
    scores.push({n,value});
  }
  scores.sort((a,b)=>b.value-a.value);
  return scores;
}

export function transcribe(t,samples,boundaries,steps) {
  const drums=t.role==='drums';
  const ranges=t.passages??[];
  let last=0;
  for(const p of ranges){
    if(!Number.isInteger(p.bar)||!Number.isInteger(p.through)||p.bar<=last||p.through<p.bar||
       p.through*steps>=boundaries.length)throw Error('Use ordered, non-overlapping passages within the song');
    last=p.through;
  }
  const low=t.tuning[0],high=t.tuning.at(-1)+22;
  const normal=t.range??[low,Math.min(high,t.role==='bass'?55:86)];
  if(!drums)for(const r of [normal,...ranges.map(p=>p.range)]){
    if(!Array.isArray(r)||r.length!==2||!r.every(Number.isInteger)||r[0]<low||r[1]>high||r[0]>r[1])
      throw Error('Check the MIDI search range against the tuning for '+t.name);
  }
  const rows=[];
  let previous;
  for(let i=0;i<boundaries.length-1;i++){
    const at=boundaries[i],span=boundaries[i+1]-at;
    const start=Math.round((at+span*.07)*rate);
    const bins=spectrum(samples,start,Math.min(.32,span*.88));
    const bar=Math.floor(i/steps)+1;
    const range=ranges.find(p=>p.bar<=bar&&bar<=p.through)?.range??normal;
    const bands=[[36,115],[135,340],[4200,7600]].map(([l,h])=>peak(bins,l,h));
    const scores=drums?[]:candidate(bins,range);
    let flux=0,total=0;
    for(let j=1;j<2000;j++){
      flux+=Math.max(0,bins[j]-(previous?.[j]??0));
      total+=bins[j];
    }
    const row={bands,flux:flux/(total||1),scores};
    if(!drums&&range[1]<60)row.upper=candidate(bins,[60,84])[0];
    rows.push(row);
    previous=bins;
  }
  const gates=[0,1,2].map(j=>Math.max(.0002,percentile(rows.map(r=>r.bands[j]),.99)*[.22,.25,.19][j]));
  const floor=Math.max(.0001,percentile(rows.map(r=>r.scores[0]?.value??0),.99)*.055);
  const events=[],checks=new Map();
  for(const [step,r] of rows.entries()){
    if(drums){
      const notes=[36,38,42].filter((_,j)=>r.bands[j]>gates[j]&&r.bands[j]>(rows[step-1]?.bands[j]??0)*1.6);
      if(notes.length)events.push({step,length:1,notes,review:true});
      continue;
    }
    const [best,other]=r.scores;
    if(r.upper&&r.upper.value>Math.max(best.value*1.25,floor*2)){
      const bar=Math.floor(step/steps)+1;
      if(!checks.has(bar))checks.set(bar,[]);
      checks.get(bar).push(r.upper.n);
    }
    if(best.value<floor)continue;
    const old=events.at(-1);
    const review=(other?.value??0)>best.value*.78||best.value<floor*2;
    if(old&&old.step+old.length===step&&best.n===old.notes[0]&&r.flux<.48){
      old.length++;
      if(review)old.review=true;
    }else{
      events.push({step,length:1,notes:[best.n],...(review?{review:true}:{})});
    }
  }
  // Prominent *changing* high pitches can indicate a missing part. Distortion
  // also creates overtones, so this is a listening queue, never a new track.
  const upperRegisterChecks=[...checks].filter(([,n])=>n.length>=steps/3)
    .map(([bar,n])=>({bar,weight:n.length*new Set(n).size}))
    .sort((a,b)=>b.weight-a.weight).slice(0,8).map(x=>x.bar);
  return {events,upperRegisterChecks};
}
