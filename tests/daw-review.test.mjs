import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, readFileSync, writeFileSync, rmSync, mkdirSync, existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';

const cli = fileURLToPath(new URL('../skills/daw-workflows/scripts/lookup.mjs', import.meta.url));
const song = fileURLToPath(new URL('../examples/gulyayu/audio/artist-band.mp3', import.meta.url));
const candidates = process.env.FTMI_PYTHON ? [process.env.FTMI_PYTHON] :
  process.platform === 'win32' ? ['python'] : ['python3', 'python3.12'];
const ready = candidates.some(p => spawnSync(p, ['-B','-c','import numpy, scipy']).status === 0)
  && ['ffmpeg','ffprobe'].every(p => spawnSync(p,['-version']).status === 0);
const skip = ready ? false : 'Optional Python audio dependencies or FFmpeg unavailable';

function setup(t) {
  const dir = mkdtempSync(path.join(tmpdir(), 'ftmi-review-'));
  t.after(() => rmSync(dir, {recursive:true, force:true}));
  const run = (binary, args) => spawnSync(binary, args, {cwd:dir, encoding:'utf8'});
  function edit(file, filter, start=30, seconds=18) {
    const r = run('ffmpeg', ['-nostdin','-v','error','-ss',String(start),'-t',String(seconds),'-i',song,
      '-map','0:a:0','-af',filter,'-ar','24000','-c:a','pcm_f32le',file]);
    assert.equal(r.status, 0, r.stderr);
  }
  const check = (...args) => run(process.execPath, [cli,'review',...args]);
  function review(folder, ...args) {
    const r = check(...args,'--out',folder);
    assert.equal(r.status,0,r.stderr);
    const report = readFileSync(path.join(dir,folder,'review.json'),'utf8');
    assert.ok(!report.includes(dir));
    return JSON.parse(report);
  }
  return {dir, edit, check, review};
}

test('Review aligns a delayed gain change and reports the requested range separately', {skip}, t => {
  const {dir,edit,review,check}=setup(t);
  mkdirSync(path.join(dir,'parts'));
  edit('mix.wav','volume=0.4');
  edit('parts/source.wav','volume=0.4');
  edit('print.wav','adelay=80:all=1,volume=0.2');
  const r=review('report','print.wav','--before','mix.wav','--inspect','3','12','--sources','parts');
  assert.ok(Math.abs(r.alignment.lag_ms-80)<0.2);
  assert.ok(!r.cues.some(e=>['third-partial','contrast'].includes(e.kind)));
  const e=r.cues.find(e=>e.kind==='requested');
  assert.equal(e.matches[0].file,'source.wav');
  assert.ok(Math.abs(e.matches[0].source_s-2.92)<0.005);
  assert.ok(Math.abs(e.evidence.mix.crest_db-e.evidence.print.crest_db)<0.05);
  const md = path.join(dir,'report','review.md');
  const old=readFileSync(md);
  assert.notEqual(check('print.wav','--out','report').status,0);
  assert.deepEqual(readFileSync(md),old);
});

test('Review recognizes a return but keeps a structural cue separate from repairs', {skip}, t => {
  const {edit,review}=setup(t);
  edit('loop.wav','aresample=24000,atrim=end_sample=240000,aloop=loop=1:size=240000');
  const r=review('out','loop.wav');
  const e=r.cues.find(e=>e.kind==='return');
  assert.ok(e && e.evidence.envelope_r>.99);
  assert.ok(Math.abs(e.start-e.evidence.first_s-10)<.051);
  assert.ok(!r.cues.some(e=>['third-partial','contrast'].includes(e.kind)));
});

test('Unsupported comparisons fall back to a single print and silence yields no defect', {skip},t=>{
  const {dir,edit,review,check}=setup(t);
  edit('blank.wav','volume=0');
  edit('mix.wav','volume=0.5');
  const r=review('out','blank.wav','--before','mix.wav');
  assert.ok(!r.alignment && r.warnings.length===1);
  assert.deepEqual(r.cues,[]);
  assert.deepEqual(r.changes,[]);
  assert.notEqual(check('mix.wav','--inspect','1','23','--out','bad').status,0);
  assert.ok(!existsSync(path.join(dir,'bad')));
});

test('Phase cancellation survives stereo analysis even when the mono fold is silent', {skip},t=>{
  const {edit,review}=setup(t);
  edit('wide.wav','pan=stereo|c0=0.25*c0|c1=-0.25*c0');
  const r=review('out','wide.wav');
  assert.ok(r.cues.some(e=>e.kind==='mono' && e.evidence.band==='full' && e.evidence.mono_db< -60));
});

test('First-listen pass traces an image change to a shifted source and keeps all file clocks distinct', {skip}, t=>{
  const {dir,edit,review}=setup(t);
  mkdirSync(path.join(dir,'parts'));
  // An existing recording with a brief polarity change on one side, then a short export delay.
  const part="pan=stereo|c0=0.25*c0|c1=0.25*c0,aeval=exprs='val(0)|if(between(t,7,9),-val(1),val(1))':c=stereo";
  edit('parts/guitar.wav',part);
  edit('mix.wav',part+',adelay=300:all=1');
  edit('print.wav',part+',adelay=380:all=1');
  edit('parts/silent.wav','volume=0');
  const r=review('report','print.wav','--artifacts','--sources','parts','--before','mix.wav');
  const a=r.artifacts.find(x=>x.probe==='image' && (Math.abs(x.at-7.38)<.17||Math.abs(x.at-9.38)<.17));
  assert.ok(a);
  assert.equal(a.in_mix,'also-present');
  assert.equal(a.sources.length,1);
  assert.equal(a.sources[0].file,'guitar.wav');
  assert.equal(a.sources[0].relation,'also-present');
  assert.ok(Math.abs(a.at-a.sources[0].source_s-.38)<.002);
  assert.equal(r.spectra.print.status,'insufficient-active-audio');
  assert.equal(r.spectra.files.length,2);
  assert.match(readFileSync(path.join(dir,'report','review.md'),'utf8'), /First listen/);
});

test('Artifact scan handles silence and never infers source evidence from a missing reference', {skip},t=>{
  const {edit,review}=setup(t);
  edit('mute.wav','volume=0');
  edit('unrelated.wav','volume=0.15');
  const report=review('blank','mute.wav','--artifacts','--before','unrelated.wav');
  assert.deepEqual(report.artifacts,[]);
  assert.equal(report.spectra.print.active_10s_blocks,0);
  assert.ok(!report.spectra.mix);
  const mono=review('only','unrelated.wav','--artifacts');
  assert.ok(mono.artifacts.every(x=>x.in_mix==='unresolved' && !x.sources.length));
});

test('Spectral pilot retains four independent provenance fields and ignores incomplete audio blocks', {skip},t=>{
  const {dir,edit,review,check}=setup(t);
  edit('track.wav','volume=0.2',15,32);
  const r=review('review','track.wav','--artifacts');
  const g=r.spectra.print.grid;
  assert.ok(g.shift_rank>=1 && g.shift_rank<=200);
  assert.deepEqual(g.blocks.map(b=>b.at),[0,10,20]);
  const manifest='id,work,composition,arrangement,performance,renderer,source,chain,file\nA,example,human,unknown,sequenced,tracker,test,pcm,track.wav\n';
  writeFileSync(path.join(dir,'pilot.csv'),manifest);
  const run=()=>spawnSync(process.execPath,[cli,'spectral','pilot.csv','--out','bench'],{cwd:dir,encoding:'utf8'});
  const first=run();
  assert.equal(first.status,0,first.stderr);
  const [entry]=JSON.parse(readFileSync(path.join(dir,'bench','observations.json'),'utf8'));
  assert.equal(entry.renderer,'tracker');
  assert.equal(entry.performance,'sequenced');
  assert.equal(entry.composition,'human');
  assert.equal(entry.arrangement,'unknown');
  assert.ok(!entry.file);
  assert.equal(entry.residue.active_10s_blocks,3);
  assert.notEqual(run().status,0);
});

test('Multitrack comparison tests the same blocks, skips a silent channel and embeds private listening copies', {skip},t=>{
  const {dir,edit}=setup(t);
  mkdirSync(path.join(dir,'parts'));
  edit('parts/main.wav','volume=0.25',15,32);
  edit('parts/mute.wav','volume=0',15,32);
  edit('parts/guide.wav','volume=0.1',15,7);
  function run(out, ...args){
    return spawnSync(process.execPath,[cli,'contribution','--input','parts','--out',out,...args],{cwd:dir,encoding:'utf8'});
  }
  assert.notEqual(run('bad').status,0);
  assert.ok(!existsSync(path.join(dir,'bad')));
  const opts=['--exclude','guide.wav','--listen','0','20'];
  const result=run('out',...opts);
  assert.equal(result.status,0,result.stderr);
  const r=JSON.parse(readFileSync(path.join(dir,'out','contribution.json'),'utf8'));
  assert.equal(r.tracks.length,2);
  assert.equal(r.tracks[0].common_blocks,0);
  assert.equal(r.tracks[0].delta_db,null);
  assert.equal(r.tracks[1].delta_db,0);
  assert.equal(r.tracks[1].changes.length,3);
  assert.equal(r.tracks[1].solo.grid_db,null);
  const page=readFileSync(path.join(dir,'out','listen.html'),'utf8');
  assert.ok(!page.includes(dir));
  const embedded=JSON.parse(page.match(/<script id="data" type="application\/json">(.*?)<\/script>/)[1]);
  assert.deepEqual(embedded.clips.map(x=>x.start),[0,20]);
  assert.equal(Buffer.from(embedded.clips[0].channels[0].audio,'base64').subarray(0,4).toString(),'fLaC');
  assert.notEqual(run('out',...opts).status,0);
  assert.notEqual(run('invalid','--exclude','guide.wav','--listen','35').status,0);
  assert.ok(!existsSync(path.join(dir,'invalid')));
});

test('Soundcheck tests each mute, keeps ambiguous parts and auditions only a local edit', {skip}, t => {
  const {dir,edit}=setup(t);
  mkdirSync(path.join(dir,'parts'));
  // An existing recording, deliberately made very wide for two seconds.
  const part="pan=stereo|c0=0.25*c0|c1=0.25*c0,aeval=exprs='val(0)|if(between(t,7,9),-val(1),val(1))':c=stereo";
  edit('parts/wide.wav',part,30,32);
  edit('parts/center.wav','pan=mono|c0=0.09*c0',70,32);
  edit('parts/mute.wav','volume=0',30,32);
  function run(out, ...args){
    return spawnSync(process.execPath,[cli,'contribution','--input','parts','--out',out,'--trials',...args],{cwd:dir,encoding:'utf8'});
  }
  const wav=path.join(dir,'parts/wide.wav');
  const bytes=readFileSync(wav);
  const result=run('out');
  assert.equal(result.status,0,result.stderr);
  assert.deepEqual(readFileSync(wav),bytes);
  const report=JSON.parse(readFileSync(path.join(dir,'out','contribution.json')));
  const low=report.trials.find(c=>c.recipe?.method==='side' && c.track==='wide.wav');
  assert.ok(low,JSON.stringify(report.trials.map(c=>[c.at,c.band_hz,c.track])));
  assert.ok(low.mutes[0].drop>.5);
  assert.equal(low.mutes.length,3);
  assert.equal(low.mutes.find(m=>m.file==='mute.wav').drop,0);
  assert.ok(low.trial.mono_db>low.original.mono_db);
  assert.ok(low.trial.value<low.original.value);
  const page=readFileSync(path.join(dir,'out','trials.html'),'utf8');
  assert.ok(!page.includes(dir));
  const embedded=JSON.parse(page.match(/<script id="data" type="application\/json">(.*?)<\/script>/)[1]);
  const clip=embedded.clips.find(c=>c.label==='Bass width');
  assert.equal(clip.track,'wide.wav');
  assert.equal(clip.channels.length,5);
  const channels=clip.channels.map(({audio})=>{
    const f=spawnSync('ffmpeg',['-v','error','-i','-','-f','s16le','-'],{input:Buffer.from(audio,'base64')});
    assert.equal(f.status,0);
    return new Int16Array(f.stdout.buffer,f.stdout.byteOffset,f.stdout.length/2);
  });
  const [a,muted,solo,b,soloB]=channels;
  const trial=report.trials.find(c=>c.at===clip.at && c.recipe?.method==='side');
  assert.ok(Math.abs(trial.preview_lufs[0]-trial.preview_lufs[1])<.201);
  const gain=10**(clip.trim/20);
  let changed=0, mismatch=0, mono=0;
  for(let i=0;i<a.length;i+=2){
    mismatch=Math.max(mismatch,Math.abs(a[i]-muted[i]-solo[i]),Math.abs(b[i]/gain-muted[i]-soloB[i]));
    mono=Math.max(mono,Math.abs(soloB[i]+soloB[i+1]-solo[i]-solo[i+1]));
    if(Math.abs(solo[i]-soloB[i])>1){
      changed++;
      const time=clip.start+i/48000;
      assert.ok(time>=trial.recipe.start_s && time<=trial.recipe.end_s);
    }
  }
  assert.ok(changed>100);
  assert.ok(mismatch<=2 && mono<=2);
  assert.notEqual(run('out').status,0);
  assert.notEqual(run('bad','--focus','999').status,0);
  assert.ok(!existsSync(path.join(dir,'bad')));
  // Two identical copies of the part should not result in arbitrary track attribution.
  writeFileSync(path.join(dir,'parts/double.wav'),bytes);
  const twice=run('two');
  assert.equal(twice.status,0,twice.stderr);
  const ambiguous=JSON.parse(readFileSync(path.join(dir,'two','contribution.json'))).trials;
  const doubles=ambiguous.filter(c=>c.probe==='image' && c.band_hz[0]===25 && c.at>6 && c.at<10);
  assert.ok(doubles.length);
  assert.ok(doubles.every(c=>!c.track && c.decision==='keep' && !c.trial));
});

test('Soundcheck does not manufacture a comparison on silent stems', {skip},t=>{
  const {dir,edit}=setup(t);
  mkdirSync(path.join(dir,'parts'));
  edit('parts/one.wav','volume=0',20,31);
  edit('parts/two.wav','volume=0',20,31);
  const r=spawnSync(process.execPath,[cli,'contribution','--input','parts','--out','out','--trials'],{cwd:dir,encoding:'utf8'});
  assert.equal(r.status,0,r.stderr);
  assert.deepEqual(JSON.parse(readFileSync(path.join(dir,'out','contribution.json'))).trials,[]);
  assert.ok(!existsSync(path.join(dir,'out','trials.html')));
  assert.match(readFileSync(path.join(dir,'out','trials.md'),'utf8'),/No cues/);
});
