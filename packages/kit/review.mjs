import fs from 'node:fs';
import path from 'node:path';
import FFT from 'fft.js';
import {decode,decodeWave,encodeWave,rate,toMono} from './audio.mjs';
import {spectrum} from './analyze.mjs';
import {arrange,clock,midi,pitch,timing} from './score.mjs';
import {makeGuide} from './guide.mjs';

const round = s=>Math.round(s*10000)/10000;
const db = x=>Math.round(20*Math.log10(Math.max(1e-6,x)));
const bands = [[25,100],[120,230],[300,2300],[4800,7900]];

// Local maxima, with a parabolic correction between FFT bins. Keep several
// peaks so a player can distinguish a moving fundamental from its overtones.
function partials(samples, center) {
  const bins = spectrum(samples,center-rate*.06,.12);
  const hz = rate/(2*bins.length);
  const peaks = [];
  for (let k=Math.ceil(30/hz); k*hz<2800; k++) {
    const [a,b,c]=[bins[k-1],bins[k],bins[k+1]];
    if (b<.000125 || b<a || b<=c) continue;
    const f = (k+.5*(a-c)/(a-2*b+c))*hz;
    const m = 69+12*Math.log2(f/440);
    peaks.push({hz:Math.round(f*10)/10, note:pitch(Math.round(m)),
      cents:Math.round(100*(m-Math.round(m))), db:db(4*b)});
  }
  peaks.sort((a,b)=>b.db-a.db);
  const kept=[];
  for (const p of peaks) {
    if (p.db<peaks[0].db-30 || kept.length===6) break;
    if (kept.every(x=>Math.abs(p.hz-x.hz)>14)) kept.push(p);
  }
  return kept;
}

// Detect fast attacks independently of the notation grid. Flux in a short
// window is more useful here than changes in the loudest pitch.
function attacks(samples,first,last,stamp) {
  const n=1024, fft=new FFT(n), frame=new Float32Array(n), out=fft.createComplexArray();
  const prev=new Float32Array(n/2), hop=rate*.005, rows=[];
  const window=Float32Array.from({length:600},(_,j)=>.5-.5*Math.cos(2*Math.PI*j/600));
  for (let i=first-8*hop; i<last; i+=hop) {
    for(let j=0; j<window.length; j++) frame[j]=(samples[i+j-window.length/2]??0)*window[j];
    fft.realTransform(out,frame);
    let flux=0;
    const energy=bands.map(()=>0);
    for(let k=1; k<n/2; k++) {
      const power=(out[2*k]**2+out[2*k+1]**2)/(window.length/2)**2;
      const compressed=power**.325;
      flux+=Math.max(0,compressed-prev[k]);
      prev[k]=compressed;
      const f=k*rate/n;
      for(let j=0;j<bands.length;j++) if(f>=bands[j][0]&&f<bands[j][1]) energy[j]+=power;
    }
    if(i>=first) rows.push({i,flux,energy});
  }
  const max=rows.reduce((v,r)=>Math.max(v,r.flux),0);
  const selected=[];
  for(const [k,r] of rows.entries()){
    if(r.flux<Math.max(.01,max*.125)||r.flux<=(rows[k-1]?.flux??0)||r.flux<(rows[k+1]?.flux??0))continue;
    if(selected.length && r.i-selected.at(-1).i < rate*.08){
      if(r.flux<=selected.at(-1).flux)continue;
      selected.pop();
    }
    selected.push(r);
  }
  return selected.map(r=>({...stamp(r.i),strength:Math.round(100*r.flux/max),
    bandDb:r.energy.map(p=>db(Math.sqrt(p)))}));
}

function selection(options) {
  const {input,part,source,from,through,start,end,gm}=options;
  if (!fs.statSync(input).isDirectory()) {
    if (part!==undefined||source!==undefined||from!==undefined||through!==undefined||gm)
      throw Error('Use an exported kit folder for parts, bar numbers or --gm.');
    return {file:input,name:path.basename(input),start:Number(start??0),end:Number(end)};
  }
  if (start!==undefined||end!==undefined) throw Error('Use --from and --through for kit bars.');
  const d=JSON.parse(fs.readFileSync(path.join(input,'draft.json'),'utf8'));
  const tracks=arrange(d);
  const index=tracks.findIndex(t=>t.name===part);
  if(index<0) throw Error('Choose --part from '+tracks.map(t=>t.name).join(', '));
  const track=tracks[index], s=d.sources.find(x=>x.name===(source??track.source));
  if(!s) throw Error('Choose --source from '+d.sources.map(x=>x.name).join(', '));
  const a=Number(from), b=Number(through??from);
  if(!Number.isInteger(a)||!Number.isInteger(b)||a<1||b<a||b>d.bars)
    throw Error('Choose inclusive kit bars with --from and --through.');
  const {times,boundaries}=clock(d), {steps}=timing(d);
  const data=fs.readFileSync(path.join(input,'part-'+(index+1)+'.mid'));
  if(!data.equals(midi(d,[track])))throw Error('Part MIDI differs from draft.json. Rebuild the kit before review.');
  const written=track.events.filter(e=>e.step<b*steps&&e.step+e.length>(a-1)*steps).map(e=>({
    bar:1+Math.floor(e.step/steps), player:round(boundaries[e.step]),
    source:round(d.start+boundaries[e.step]), end:round(d.start+boundaries[e.step+e.length]),
    notes:e.notes, ...(track.role==='drums'?{}:{pitches:e.notes.map(pitch)}), review:!!e.review
  }));
  return {file:path.resolve(input,s.file),name:s.name,start:d.start+times[a-1],end:d.start+times[b],
    kit:{part,from:a,through:b,playerStart:round(times[a-1]),playerEnd:round(times[b]),written},
    data, times, offset:d.start};
}

function comparison(source,guide) {
  const gap=rate/2, result=new Float32Array(2*source.length+gap);
  for(const [i,samples] of [source,guide].entries()) {
    let peak=0;
    for(const x of samples) peak=Math.max(peak,Math.abs(x));
    if(peak<1e-6)throw Error('Silent passage in '+(i?'MIDI':'recording')+'. Check the source or bar range.');
    const gain=Math.min(8,.85/peak);
    for(let j=0;j<samples.length;j++) result[i*(source.length+gap)+j]=samples[j]*gain;
  }
  return encodeWave(result);
}

export async function review(options) {
  if(!options.input||!options.out) throw Error('Use review --input file-or-kit --out <new folder>');
  const dest=path.resolve(options.out);
  if(fs.existsSync(dest))throw Error('Output already exists. Choose a new folder.');
  const {file,name,start,end,kit,data,times,offset}=selection(options);
  if(!Number.isFinite(start)||!Number.isFinite(end)||start<0||end-start<.05||end-start>60.00001)
    throw Error('Review 0.05 to 60 seconds. Use --start and --end in source seconds for a recording.');
  const samples=await decode(file);
  const first=Math.round(start*rate), last=Math.round(end*rate);
  if(last>samples.length+(kit ? .025*rate : 0))throw Error('Review extends past the source.');
  const stamp=i=>({source:round(i/rate),...(kit?{player:round(i/rate-offset),
    bar:times.findLastIndex(t=>t<=i/rate-offset+.5/rate)+1}:{})});
  const frames=[];
  for(let i=first;i<last;i+=rate*.06)frames.push({...stamp(i),peaks:partials(samples,i)});
  const report={recording:name,start:round(start),end:round(end),...kit,
    guide:'Seconds on the source and player clocks. Spectral peaks include harmonics. Attack strength is relative to this clip. Check by ear.',
    bandsHz:bands,attacks:attacks(samples,first,last,stamp),frames};
  const source=new Float32Array(last-first);
  source.set(samples.subarray(first,last));
  const files={'source.wav':encodeWave(source)};
  if(options.gm) {
    // Render the complete part first to retain held notes across the left edge.
    const all=toMono(decodeWave(makeGuide(data,times.at(-1))));
    const begin=Math.round(times[kit.from-1]*rate);
    files['compare.wav']=comparison(source,all.subarray(begin,begin+source.length));
    report.compare={file:'compare.wav',recording:0,score:round(source.length/rate+.5)};
  }
  fs.mkdirSync(path.dirname(dest),{recursive:true});
  fs.mkdirSync(dest);
  for(const [file,bytes] of Object.entries(files))fs.writeFileSync(path.join(dest,file),bytes,{flag:'wx'});
  const target=path.join(dest,'review.json');
  fs.writeFileSync(target,JSON.stringify(report,null,2)+'\n',{flag:'wx'});
  return target;
}
