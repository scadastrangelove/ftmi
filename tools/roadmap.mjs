import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {parseArgs} from 'node:util';
import {createMap} from '../packages/roadmap/model.mjs';

const root=fileURLToPath(new URL('../',import.meta.url));
const read=file=>fs.readFileSync(path.join(root,file),'utf8');
export const catalog=JSON.parse(read('roadmap.json'));

// Local-only overlays live under ignored output/. Neither the public build nor Pages reads them.
function overlay() {
  const copy=structuredClone(catalog);
  const entries=[...copy.workflows,...copy.skills];
  for (const [id,links] of Object.entries(JSON.parse(read('output/roadmap-links.json')))) {
    const row=entries.find(x=>x.id===id);
    if (!row) throw Error('Unknown local roadmap ID '+id);
    row.local=Object.entries(links).map(([label,file])=>{
      if (!/^output\//.test(file) || file.split('/').includes('..') || /[?#\\]/.test(file)
          || !fs.statSync(path.join(root,file)).isFile()) throw Error('Invalid local file '+file);
      return {label,file};
    });
  }
  return copy;
}

export function buildPage({local=false,hosted=false}={}) {
  if (local && hosted) throw Error('Private examples cannot be hosted.');
  const data=local ? overlay() : catalog;
  const peaks=JSON.parse(read('examples/gulyayu/peaks.json'))['original-lead'];
  const slots={
    BRAND:read('assets/brand/header/FTMI-tracker.svg'),
    ICON:fs.readFileSync(path.join(root,'assets/brand/icon/ftmi-32.png')).toString('base64'),
    STYLE:read('packages/roadmap/roadmap.css'),
    MODEL:createMap.toString(),
    BASE:local?'../':'./',HOSTED:String(hosted),
    DATA:JSON.stringify(data).replaceAll('<','\\u003c'),
    WAVE:JSON.stringify(peaks),
    CLIENT:read('packages/roadmap/browser.js')
  };
  return read('templates/roadmap.html').replace(/@@([A-Z]+)@@/g,(_,key)=>slots[key]);
}

function main() {
  const {values:v,positionals:[action='list',...args]}=parseArgs({
    options: {json:{type:'boolean'},priority:{type:'boolean'},example:{type:'boolean'},
      status:{type:'string'},category:{type:'string'},local:{type:'boolean'}},allowPositionals:true
  });
  if (action==='build') {
    const file=v.local?'output/roadmap.html':'roadmap.html';
    fs.writeFileSync(path.join(root,file),buildPage({local:v.local}));
    return file;
  }
  const model=createMap(v.local?overlay():catalog);
  if (action==='show' && args.length===1) {
    const entry=model.show(args[0]);
    if (v.json) return JSON.stringify(entry,null,2);
    return [entry.title+' ['+entry.status+']',entry.note,entry.prompt,
      entry.guide,entry.proof,entry.example,entry.steps?'Steps':'Used by',
      ...(entry.skills??entry.workflows).map(s=>[s.id,s.status,s.title,s.guide].filter(Boolean).join('\t'))
    ].filter(Boolean).join('\n');
  }
  if (!(action==='find' && args.join(' ').trim() || ['skills','list'].includes(action) && !args.length))
    throw Error('Use list, skills, find "words", show ID or build. Filters: --status, --category, --priority, --example. Add --json for structured output or --local for private examples.');
  if (v.status && !Object.hasOwn(catalog.status,v.status)) throw Error('Unknown status '+v.status);
  const rows=model.list({...v,kind:action==='list'?'workflows':action,q:args.join(' ')});
  if (v.json) return JSON.stringify(rows,null,2);
  return rows.map(i=>[i.id,i.status,i.priority?'priority':'-',model.hasExample(i)?'example':'-',
    i.rank?'#'+i.rank:i.usedBy.length+' uses',i.title].join('\t')).join('\n');
}

if (process.argv[1] && path.resolve(process.argv[1])===fileURLToPath(import.meta.url)) {
  try { console.log(main()); }
  catch(e) {console.error(e.message);process.exitCode=1;}
}
