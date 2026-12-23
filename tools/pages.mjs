// Public demo and roadmap only. Never copy user exports from output/.
import {buildPage, catalog} from './roadmap.mjs';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {demo, html} from '../packages/player/builder.mjs';

const root=fileURLToPath(new URL('../',import.meta.url));
const out=path.resolve(process.argv[2]||'output/pages');
const song=demo();
const files=new Set(['docs/FTMI-live.html','docs/youtube.png',song.sheet,song.draft]);
for(const score of song.scores){
  files.add(score.gp5);
  files.add('examples/gulyayu/'+score.file);
}
for(const v of song.versions){
  for(const name of Object.values(v.audio))files.add(name);
  for(const name of Object.values(v.midi||{}))files.add(name);
}
for(const file of files){
  if(!/^(docs\/(FTMI-live\.html|youtube\.png)|examples\/gulyayu\/(rehearsal\.md|[a-z0-9/-]+\.(mp3|mid|gp5?)))$/.test(file))
    throw Error('Unexpected public path '+file);
  if(!fs.lstatSync(path.join(root,file)).isFile())throw Error('Missing media '+file);
}
fs.mkdirSync(path.dirname(out),{recursive:true});
fs.mkdirSync(out); // Never reuse a directory containing files from a previous export.
for(const file of files){
  fs.mkdirSync(path.dirname(path.join(out,file)),{recursive:true});
  fs.copyFileSync(path.join(root,file),path.join(out,file));
}

const url='https://scadastrangelove.github.io/ftmi/';
const meta=`<title>FTMI:// Play along with Gulyayu</title>
<meta name="description" content="Practice with interactive guitar tabs, six backing tracks and isolated stems. Loop a riff, slow it down and compare arrangements.">
<meta property="og:title" content="FTMI:// Made it in Suno. Now what?">
<meta property="og:type" content="website">
<meta property="og:description" content="Play along with Gulyayu. Switch between tabs, stems and MIDI arrangements in your browser.">
<meta property="og:url" content="${url}">
<meta property="og:image" content="${url}docs/youtube.png">
<meta name="twitter:card" content="summary_large_image">`;
const page=html({...song,hosted:true}).replace('<title>FTMI · Practice</title>',meta);
fs.writeFileSync(path.join(out,'index.html'),page);
fs.writeFileSync(path.join(out,'roadmap.html'),buildPage({hosted:true}));
fs.writeFileSync(path.join(out,'roadmap.json'),JSON.stringify(catalog,null,2)+'\n');
console.log('FTMI Pages · '+(files.size+3)+' files · '+out);
