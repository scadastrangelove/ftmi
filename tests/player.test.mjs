import {execFileSync} from 'node:child_process';
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {parseScore,demo,prepare,html,build} from '../packages/player/builder.mjs';

const dir='examples/gulyayu/';
const input=dir+'scores/original.gp5';
const audio=dir+'audio/artist-band.mp3';
function temp(t){
  const base=fs.mkdtempSync(path.join(os.tmpdir(),'ftmi-'));
  t.after(()=>fs.rmSync(base,{recursive:true}));
  return base;
}

test('Both GP file formats retain the 60-bar edit and tunings',()=>{
  for(const name of ['original','progressive']){
    const score=parseScore(dir+'scores/'+name+'.gp');
    const legacy=parseScore(dir+'scores/'+name+'.gp5');
    assert.deepEqual(score.bars,legacy.bars);
    assert.deepEqual(score.tracks,legacy.tracks);
    assert.equal(score.tracks.length,4);
    assert.equal(score.tracks[0].tuning[0],name==='original'?40:36);
    assert.equal(score.tracks[2].tuning[0],name==='original'?28:24);
    assert.equal(score.tracks[3].drums,true);
    assert.equal(score.bpm,80);
    assert.equal(score.bars.length,60);
    assert.equal(score.sections.length,15);
    assert.deepEqual(score.sections.map(({name,start})=>({name,start:start/1280})),
                     JSON.parse(fs.readFileSync(dir+'cues.json')));
  }
});

test('The listening copies, synth parts, cue map and draft are present',()=>{
  const song=demo();
  assert.equal(song.versions.length,6);
  assert.equal(song.duration*1280,song.end);
  assert.equal(song.notes.length,song.sections.length);
  assert.equal(song.versions.flatMap(v=>Object.keys(v.audio)).length,25);
  assert.equal(song.versions.filter(v=>v.midi).length,4);
  for(const v of song.versions){
    for(const part of v.parts){
      const key=v.id+'-'+part;
      assert.equal(song.peaks[key].length,720);
      assert.equal(Buffer.from(song.spectra[key],'base64').length,21600);
      assert.ok(fs.statSync(v.audio[part]).size>100000);
    }
    if(v.midi)assert.equal(Object.keys(v.midi).length,5);
  }
  for(const file of [song.draft,...song.versions.flatMap(v=>Object.values(v.midi??{}))])
    assert.equal(fs.readFileSync(file).toString('ascii',0,4),'MThd');
  assert.deepEqual(song.versions[2].parts,['band']);
  assert.deepEqual(song.versions[0].parts,['band','bass','drums','guitar']);
  assert.equal(fs.readFileSync('index.html','utf8')===html(song),true,'Run npm run build after edits');
});

test('Score export accepts a unique part and never replaces an existing song',t=>{
  const out=path.join(temp(t),'Café 01','practice');
  const output=build('score',{input,part:'lead',out,speed:'.75'});
  const info=JSON.parse(fs.readFileSync(path.join(out,'song.json')));
  assert.equal(info.speed,.75);
  const page=fs.readFileSync(output,'utf8');
  assert.ok(page.includes('"defaultPart":1'));
  assert.ok(page.includes(fs.readFileSync(input).toString('base64')));
  assert.throws(()=>build('score',{input,out}),/already exists/);
  assert.throws(()=>prepare('score',{input,part:'guitar'}),/unique/);
  assert.throws(()=>prepare('score',{input,part:'violin'}),/unique/);
  assert.throws(()=>prepare('score',{input,speed:4}),/speed/);
});

test('Standalone rehearsal HTML embeds the MP3 and treats cue names as plain text',t=>{
  const cues=path.join(temp(t),'cues.json');
  const label='</script><script>unexpected()</script>';
  fs.writeFileSync(cues,JSON.stringify([{name:label,start:0}]));
  const song=prepare('rehearsal',{input:audio,cues,bpm:80});
  const page=html(song);
  assert.ok(page.includes('data:audio/mpeg;base64,'));
  assert.ok(!page.includes(label));
  const decoded=JSON.parse(page.split('<script id="data" type="application/json">')[1].split('</script>')[0]);
  assert.equal(decoded.sections[0].name,label);
  assert.equal(decoded.bpm,80);
});

test('Bad input fails before any output folder is created',t=>{
  const base=temp(t),cues=path.join(base,'cues.json'),out=path.join(base,'result');
  for(const times of [[],[1],[0,2,2],[0,3,-1],[0,'5']]){
    fs.writeFileSync(cues,JSON.stringify(times.map(start=>({name:'Cue',start}))));
    assert.throws(()=>build('rehearsal',{input:audio,cues,out}),/increasing/);
    assert.ok(!fs.existsSync(out));
  }
  const wav=path.join(base,'broken.wav');
  fs.writeFileSync(wav,'Invalid WAV');
  assert.throws(()=>prepare('rehearsal',{input:wav}),/header/);
  assert.throws(()=>prepare('rehearsal',{input:audio,bpm:-3}),/BPM/);
  assert.throws(()=>parseScore(audio),/GP5/);
});

test('Pages includes the referenced song files and leaves private and build inputs out',t=>{
  const out=path.join(temp(t),'ftmi');
  execFileSync(process.execPath,['tools/pages.mjs',out]);
  const page=fs.readFileSync(path.join(out,'index.html'),'utf8');
  assert.match(page,/property="og:image"/);
  const data=JSON.parse(page.split('<script id="data" type="application\/json">')[1].split('</script>')[0]);
  assert.equal(data.hosted,true);
  assert.match(page,/roadmap\.href='roadmap\.html'/);
  const road=fs.readFileSync(path.join(out,'roadmap.html'),'utf8');
  assert.match(road,/const publicWeb=true/);
  assert.ok(!road.includes("output/") && !road.includes(".private/"));
  assert.deepEqual(JSON.parse(fs.readFileSync(path.join(out,'roadmap.json'))),JSON.parse(fs.readFileSync('roadmap.json')));
  const expected=['index.html','roadmap.html','roadmap.json','docs/FTMI-live.html','docs/youtube.png',data.sheet,data.draft];
  for(const s of data.scores)expected.push('examples/gulyayu/'+s.file,s.gp5);
  for(const v of data.versions)expected.push(...Object.values(v.audio),...Object.values(v.midi||{}));
  const files=fs.readdirSync(out,{recursive:true}).filter(f=>fs.statSync(path.join(out,f)).isFile());
  assert.deepEqual(files.map(f=>f.split(path.sep).join('/')).sort(),expected.sort());
  for(const file of expected)assert.ok(fs.statSync(path.join(out,file)).size>0);
});
