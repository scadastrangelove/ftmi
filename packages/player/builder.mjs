import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import * as tab from '@coderline/alphatab';

const root = fileURLToPath(new URL('../../', import.meta.url));
const template = name => fs.readFileSync(path.join(root, 'templates/player', name), 'utf8');
const lib = name => fs.readFileSync(path.join(root, 'node_modules/@coderline/alphatab', name));
const readJSON = p => JSON.parse(fs.readFileSync(p, 'utf8'));
const b64 = b => b.toString('base64');
const brand = file => fs.readFileSync(path.join(root,'assets/brand',file));

// Inline the kit so a single exported page still works under file://.
function brandAssets(){
  const logos=['steel','tracker'].map(name=>brand('header/FTMI-'+name+'.svg')
    .toString().replace('<svg ', '<svg class="logo-'+name+'" ')).join('');
  const icons=[16,32,64,180].map(size=>{
    const apple=size===180;
    const png=brand('icon/'+(apple?'apple-touch-icon':'ftmi-'+size)+'.png');
    return '<link rel="'+(apple?'apple-touch-icon':'icon')+'" sizes="'+size+'x'+size+
           '" type="image/png" href="data:image/png;base64,'+b64(png)+'">';
  }).join('\n');
  const live=brand('logo/FTMI-transparent.svg').toString()
    .replace('<svg ', '<svg id="liveArt" ')
    .replace('<path ', '<path id="liveBars" ')
    .replace('<rect ', '<rect id="livePeak" ');
  return {LOGOS:logos,ICONS:icons,LIVE:live};
}

export function parseScore(file) {
  const bytes = fs.readFileSync(file);
  if (!/\.(gp|gp5)$/i.test(file) || !bytes.length) throw Error('Expected a GP or GP5 score');
  let score;
  try {
    score = tab.importer.ScoreLoader.loadScoreFromBytes(new Uint8Array(bytes), new tab.Settings());
  } catch {
    throw Error('Cannot read ' + path.basename(file) + ' as a Guitar Pro score.');
  }
  if (!score?.tracks.length || !score.masterBars.length) throw Error('No playable tracks');
  const bars = score.masterBars.map(b => ({
    start:b.start, end:b.start + b.calculateDuration(true),
    meter:b.timeSignatureNumerator+'/'+b.timeSignatureDenominator,
    label:b.section?.text || b.section?.marker || ''
  }));
  const sections = [];
  const marked = bars.some(b => b.label);
  for (const [i,b] of bars.entries()) {
    if (!i || b.label || (!marked && i%4===0)) {
      sections.push({bar:i, start:b.start, name:b.label || ('Bar ' + (i+1))});
    }
  }
  const tracks = score.tracks.map((t,i) => ({
    name:t.name || 'Part ' + (i+1), drums:t.staves[0].isPercussion,
    tuning:t.staves[0].isPercussion ? [] : [...t.staves[0].tuning].reverse()
  }));
  return {title:score.title || path.parse(file).name,bpm:score.tempo,tracks,bars,sections,
          data:b64(bytes), filename:path.basename(file)};
}

export function demo() {
  const base='examples/gulyayu/';
  const dir=path.join(root,base);
  const a=readJSON(path.join(dir,'song.json'));
  a.peaks=readJSON(path.join(dir,'peaks.json'));
  a.spectra=readJSON(path.join(dir,'spectra.json'));
  const check = f => {
    if (!fs.statSync(path.join(dir,f)).size) throw Error('Empty demo file '+f);
    return base+f;
  };
  a.scores=a.scores.map(s=>({...s,...parseScore(path.join(dir,s.file)), gp5:check(s.file+'5')}));
  const first=a.scores[0];
  for (const score of a.scores) {
    if (score.bars.length!==a.bars || score.bpm!==a.bpm ||
        score.bars.some((b,i)=>b.start!==i*3840 || b.end!==3840*(i+1)) ||
        JSON.stringify(score.sections)!==JSON.stringify(first.sections)) {
      throw Error('The demo needs matching score timelines.');
    }
  }
  if (a.notes.length!==first.sections.length) throw Error('Incomplete practice notes');
  for(const v of a.versions) {
    v.audio={};
    for (const id of v.parts) {
      const key=v.id+'-'+id;
      if (Buffer.from(a.spectra[key]||'', 'base64').length!==180*10*12) throw Error('Missing spectrum '+key);
      if (!a.peaks[key]?.length) throw Error('Missing waveform '+key);
      v.audio[id]=check('audio/'+key+'.mp3');
    }
    if (v.parts.includes('lead')) v.midi=Object.fromEntries(v.parts.map(id=>[id,check('midi/'+v.id+'/'+id+'.mid')]));
  }
  return {...a,kind:'demo',draft:check('midi/suno-draft.mid'),sheet:check('rehearsal.md'),
          sections:first.sections, end:first.bars.at(-1).end, duration:180, speed:1};
}

export function prepare(mode,opts) {
  const input=opts.input;
  if (!input) throw Error('Specify --input <file>');
  const speed=Number(opts.speed??1);
  if (![.5,.6,.75,.875,1,1.25].includes(speed)) throw Error('Use 0.5, 0.6, 0.75, 0.875, 1 or 1.25 for --speed');
  if (mode==='score') {
    const s=parseScore(input);
    let index=0;
    if (opts.part) {
      const wanted=opts.part.toLowerCase();
      const names=s.tracks.map(t=>t.name.toLowerCase());
      let found=names.flatMap((n,i)=>n===wanted?[i]:[]);
      if (!found.length) found=names.flatMap((n,i)=>n.includes(wanted)?[i]:[]);
      if (found.length!==1) throw Error('Choose a unique --part from '+s.tracks.map(t=>t.name).join(', '));
      index=found[0];
    }
    return {kind:mode,title:s.title,bpm:s.bpm,defaultPart:index,sections:s.sections,end:s.bars.at(-1).end,
            scores:[{...s,id:'score',name:'Score'}],versions:[],speed};
  }
  if(mode!=='rehearsal') throw Error('Expected score or rehearsal');
  const ext=path.extname(input).toLowerCase();
  if(!['.wav','.mp3'].includes(ext)) throw Error('Use a WAV or MP3 recording');
  const bytes=fs.readFileSync(input);
  const valid=ext==='.wav' ? bytes.toString('ascii',0,4)==='RIFF' && bytes.toString('ascii',8,12)==='WAVE'
          : bytes.toString('ascii',0,3)==='ID3' || (bytes[0]===255 && (bytes[1]&224)===224);
  if (!valid || bytes.length<44) throw Error('Invalid audio header');
  const bpm=opts.bpm===undefined?null:Number(opts.bpm);
  if (bpm!==null && !(bpm>=20 && bpm<=400)) throw Error('Use 20–400 BPM');
  let sections=[];
  if(opts.cues) {
    sections=readJSON(opts.cues);
    if (!Array.isArray(sections)||!sections.length||sections.some((v,i)=>!v||!Number.isFinite(v.start)||
       (i===0?v.start!==0:v.start<=sections[i-1].start)||typeof v.name!=='string'||!v.name.trim()))
      throw Error('Supply named cues in increasing seconds starting at zero');
    sections=sections.map(({name,start})=>({name,start}));
  }
  const type=ext==='.wav'?'wav':'mpeg';
  return {kind:mode,scores:[],sections,title:path.parse(input).name,bpm,speed,
          versions:[{id:'audio',name:'Recording',label:'Local file',parts:['band'],
                     audio:{band:'data:audio/'+type+';base64,'+b64(bytes)}}]};
}

export function html(song) {
  const data={...song};
  let script='';
  if (song.scores.length) {
    data.font=b64(lib('dist/font/Bravura.woff2'));
    data.bank=b64(lib('dist/soundfont/sonivox.sf2'));
    data.notices=['LICENSE','dist/font/Bravura-OFL.txt','dist/soundfont/LICENSE'].map(p=>lib(p).toString())
       .concat(fs.readFileSync(path.join(root,'licenses/Apache-2.0.txt'),'utf8')).join('\n\n');
    script=lib('dist/alphaTab.min.js').toString();
  }
  // Score titles, cue labels and filenames are untrusted in an inline script.
  const chunks={...brandAssets(),LIB:script,STYLE:[template('style.css'),template('skins.css'),template('live.css')].join('\n'),APP:[template('live.js'),template('app.js')].join('\n'),
    DATA:JSON.stringify(data).replaceAll('<','\\u003c')};
  return template('index.html').replace(/@@(LIB|STYLE|APP|DATA|LOGOS|ICONS|LIVE)@@/g,(_,key)=>chunks[key]);
}

export function build(mode,opts) {
  if(mode==='demo') {
    const file=path.join(root,'index.html');
    fs.writeFileSync(file,html(demo()));
    return file;
  }
  if(!opts.out) throw Error('Specify --out <new folder>');
  const target=path.resolve(opts.out);
  if(fs.existsSync(target)) throw Error('Output already exists. Choose a new folder.');
  const song=prepare(mode,opts);
  const page=html(song);
  fs.mkdirSync(path.dirname(target),{recursive:true});
  // Exclusive creation avoids replacing an existing song or project.
  fs.mkdirSync(target);
  const info={title:song.title,mode,bpm:song.bpm,sections:song.sections,tracks:song.scores[0]?.tracks,
              bars:song.scores[0]?.bars.length,speed:song.speed};
  fs.writeFileSync(path.join(target,'song.json'),JSON.stringify(info,null,2)+'\n');
  const guide=mode==='score' ? 'Select a part and press Solo to hear just that line. Playback uses a synthesized score.'
    : 'Choose a cue, or position the playhead and mark In and Out to repeat a phrase. Playback uses your recording.';
  fs.writeFileSync(path.join(target,'START_HERE.md'),'# Practice\n\nOpen practice.html and press Play. '+guide+
                   ' Use Space to play or pause and L to toggle the loop. Press Z for FTMI Live and F to flip the mark. This page embeds your input. Keep it private.\n');
  fs.writeFileSync(path.join(target,'practice.html'),page);
  return path.join(target,'practice.html');
}
