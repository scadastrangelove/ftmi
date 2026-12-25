import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {execFileSync} from 'node:child_process';
import {buildPage,catalog} from '../tools/roadmap.mjs';
import {createMap} from '../packages/roadmap/model.mjs';

const model=createMap(catalog);
const entries=model.list();
const files=new Map();
function checkPath(target) {
  const [path,fragment]=target.split('#');
  assert.match(path,/^(?:[\w-]+\/)*[\w.-]+$/);
  assert.doesNotMatch(path,/^(output|input|node_modules)\//);
  assert.ok(fs.statSync(path).isFile(),path);
  if (!fragment || path==='index.html') return;
  if (!files.has(path)) {
    const headings=[...fs.readFileSync(path,'utf8').matchAll(/^#+ (.+)$/gm)];
    files.set(path,headings.map(m=>m[1].toLowerCase().replace(/[^\w -]/g,'').replaceAll(' ','-')));
  }
  assert.ok(files.get(path).includes(fragment),target);
}

test('IDs, readiness evidence and public paths resolve independently of local exports',()=>{
  assert.equal(new Set(entries.map(r=>r.id)).size,entries.length);
  for(const entry of entries){
    assert.match(entry.id,/^[a-z][a-z0-9-]*$/);
    assert.ok(entry.note && entry.category && entry.title,entry.id);
    assert.ok(Object.hasOwn(catalog.status,entry.status));
    assert.equal(entry.status==='tested',!!entry.proof,entry.id);
    if(entry.status!=='missing') assert.ok(entry.guide,entry.id);
    for(const key of ['guide','proof','example']) if(entry[key]) checkPath(entry[key]);
    if(entry.steps){
      assert.ok(entry.steps.length && entry.request);
      assert.equal(new Set(entry.steps).size,entry.steps.length);
      checkPath('skills/'+entry.owner+'/SKILL.md');
      for(const s of model.related(entry))assert.ok(s?.usedBy.includes(entry.id),entry.id);
    }else{
      assert.ok(entry.usedBy.length,entry.id);
      for(const w of model.related(entry))assert.ok(w.steps.includes(entry.id));
    }
  }
});

test('All DAW workflows and linked moves are represented with their existing IDs',()=>{
  for(const book of ['session','repair','rhythm','production','moves']){
    const file='skills/daw-workflows/references/'+book+'.md';
    for (const block of fs.readFileSync(file,'utf8').split(/^## /m).slice(1)) {
      const id=block.split('\n')[0],entry=model.get(id);
      assert.ok(entry,id);
      assert.equal(entry.guide,file+'#'+id);
      for(const [,move] of block.matchAll(/moves\.md#([\w-]+)/g)) assert.ok(entry.steps.includes(move),id+' / '+move);
    }
  }
});

test('Demand, reach, status, priority, examples and search are distinct',()=>{
  assert.equal(model.workflows[0].rank,1);
  assert.deepEqual(model.workflows.map(w=>w.id),catalog.workflows.map(w=>w.id));
  assert.ok(model.skills.every((s,i)=>i===0||s.usedBy.length<=model.skills[i-1].usedBy.length));
  assert.ok(model.list({q:'logic_compressor',kind:'skills'}).some(i=>i.id==='compression'));
  assert.ok(model.list({q:'logic_compressor',kind:'workflows'}).some(i=>i.id==='bus-processing'));
  assert.equal(model.list({q:'mix prep'})[0].id,'prepare');
  assert.ok(model.list({priority:true,category:'Logic Pro',kind:'skills'}).some(s=>s.id==='remote-write'));
  assert.ok(model.list({priority:true,status:'expected'}).length);
  assert.ok(model.list({example:true,kind:'workflows'}).some(s=>s.id==='play-score'));
  assert.deepEqual(model.list({q:'zzzxq'}),[]);
  assert.throws(()=>model.show('not-found'),/Unknown/);
  const local=structuredClone(catalog);
  local.workflows[0].local=[{label:'Trial',file:'output/test.html'}];
  assert.ok(createMap(local).list({example:true}).some(i=>i.id===local.workflows[0].id));
  assert.equal(model.get(local.workflows[0].id).local,undefined);
});

test('Agent JSON expands dependencies and backlinks, including gaps',()=>{
  const run=(...args)=>JSON.parse(execFileSync(process.execPath,['tools/roadmap.mjs',...args,'--json']));
  const prepare=run('show','prepare');
  assert.equal(prepare.owner,'daw-workflows');
  assert.deepEqual(prepare.skills.map(s=>s.id),prepare.steps);
  assert.ok(run('show','route').workflows.some(w=>w.id==='prepare'));
  assert.ok(run('skills','--status','missing').every(s=>s.status==='missing'));
  assert.ok(run('find','Suno').some(r=>r.id==='rebuild'));
  assert.match(run('show','separate').prompt,/Make no changes/);
  assert.equal(run('show','logic-bounce').status,'tested');
  const master=run('show','logic-master');
  assert.ok(master.skills.some(s=>s.tools?.includes('logic_plugin_automation')));
  assert.ok(master.skills.some(s=>s.tools?.includes('logic_bounce')));
});

test('Soundcheck exposes the stem checks separately from unverified attribution and repairs',()=>{
  const steps=model.show('soundcheck').skills;
  for(const id of ['stem-sync','stem-residual','stem-overlap','stem-phase','stem-returns']){
    const skill=steps.find(s=>s.id===id);
    assert.equal(skill.status,'tested');
    assert.ok(skill.usedBy.includes('audit'));
    assert.ok(skill.proof.endsWith('daw-stem-qc.test.mjs'));
  }
  assert.ok(model.list({q:'stem qc',kind:'workflows'}).some(w=>w.id==='soundcheck'));
  assert.equal(model.get('stem-cause').status,'expected');
  for(const id of ['stem-events','stem-pitch'])assert.equal(model.get(id).status,'missing');
  assert.ok(model.show('soundfix').steps.includes('stem-cause'));
  assert.ok(!model.show('soundfix').steps.includes('output-chain'));
});

test('Offline roadmap is current. Hosted build cannot include private links',()=>{
  assert.equal(buildPage(),fs.readFileSync('roadmap.html','utf8'),'Run npm run roadmap -- build');
  assert.throws(()=>buildPage({hosted:true,local:true}),/Private/);
  for (const html of [buildPage(),buildPage({hosted:true})]) {
    const data=JSON.parse(html.match(/id="catalog">(.+?)<\/script>/)[1]);
    assert.deepEqual(data,catalog);
    assert.doesNotMatch(html,/@@[A-Z]+@@|\/Users\/|file:\/\/|output\/|\.private\/|<script src=/i);
    for (const r of [...data.skills,...data.workflows]) assert.equal(r.local,undefined);
  }
});
