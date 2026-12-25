import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {mkdtempSync,readFileSync,rmSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import path from 'node:path';

const scripts=fileURLToPath(new URL('../skills/daw-workflows/scripts/',import.meta.url));
const py=(process.env.FTMI_PYTHON?[process.env.FTMI_PYTHON]:['python3','python3.12','python'])
  .find(p=>spawnSync(p,['-B','-c','import numpy, scipy']).status===0);
const skip=py&&['ffmpeg','ffprobe'].every(p=>spawnSync(p,['-version']).status===0)
  ?false:'Install the audio audit dependencies to exercise the signal tests';
function run(cmd,args,cwd){
  const r=spawnSync(cmd,args,{cwd,encoding:'utf8',env:{...process.env,FTMI_PYTHON:py}});
  assert.equal(r.status,0,r.stderr||r.stdout);
}
function temp(t){
  const root=mkdtempSync(path.join(tmpdir(),'ftmi-qc-'));
  t.after(()=>rmSync(root,{recursive:true,force:true}));
  return root;
}

test('Stem QC checks measured offsets, weak evidence, polarity, rate and length before a residual', {skip},t=>{
  run(py,['-B','-c',String.raw`
import numpy as np
from audit import reference_check
from stemqc import alignment
r=24000
x=np.random.default_rng(42).normal(0,.1,(6*r,2))
def check(y,rate=r):
    ref=dict(rate=rate,frames=len(x),comparison=reference_check(y,x,r,lambda *args:None))
    result=alignment(dict(sampleRate=r,reference=ref,tracks=[dict(rate=r,frames=len(y))]))
    return result,ref['comparison']
assert check(x)[0]=='identical'
state,c=check(x*2)
assert state=='aligned' and c['trimDB']==-6.02 and c['matchedErrorDB']<-100
state,c=check(np.roll(x,73,axis=0))
assert state=='constant-offset' and [p['samples'] for p in c['lags']]==[73]*3
z=np.vstack([np.roll(a,k,axis=0) for a,k in zip(np.split(x,3),[7,19,53])])
assert check(z)[0]=='varying-offset'
assert check(-x)[0]=='check-polarity'
assert check(x[::-1])[0]=='uncertain'
assert check(np.zeros_like(x))[0]=='silent'
assert check(x,48000)[0]=='resampled'
assert check(x[:-1])[0]=='length-mismatch'
assert alignment({})=='no-reference'
`],scripts);
});

test('Shared timing alone does not pass as a copy. Real copies and opposite polarity trigger different cues', {skip},t=>{
  const dir=temp(t);
  run(py,['-B','-c',`
import numpy as np, wave
rng=np.random.default_rng(515)
n=24000*6
env=np.repeat(rng.uniform(.25,1,60),2400)
a,b=[(rng.normal(0,2200,n)*env).astype('<i2') for _ in range(2)]
for name,x in [('a',a),('b',b),('copy',a),('inverse',-a),('silent',a*0),('original',a+b+b),('delayed',np.roll(a+b,36))]:
    with wave.open(name+'.wav','wb') as f:
        f.setparams((1,2,24000,n,'NONE',''))
        f.writeframes(x.tobytes())
`],dir);
  const audit=(out,ref,ex,...args)=>{
    run(process.execPath,[path.join(scripts,'lookup.mjs'),'audit','--stem-qc','--input','.',
      '--out',out,'--reference',ref+'.wav','--exclude',ex+'.wav',...args],dir);
    return JSON.parse(readFileSync(path.join(dir,out,'audit.json'),'utf8'));
  };
  const d=audit('out','original','delayed');
  assert.equal(d.stemQC.alignment,'aligned');
  assert.equal(d.stemQC.pairs.length,10);
  const bands=(a,b)=>d.stemQC.pairs.find(p=>p.ids.join()===[a,b].join()).bands;
  assert.ok(bands('T01','T02').every(b=>b.active===3&&b.shared===0));
  assert.ok(bands('T01','T03').every(b=>b.shared===3&&b.peak.r===1));
  assert.ok(bands('T01','T04').every(b=>b.opposed===3));
  assert.ok(bands('T01','T05').every(b=>!b.active&&!b.peak));
  const cue=d.events.find(e=>e.kind==='Shared band');
  assert.ok(cue.bandTest.muted.T01.errorChangeDB>0);
  assert.ok(d.events.some(e=>e.kind==='Pair cancellation'));
  for(const key of ['SUM','REF','Pair','Residual','T01','minus-T01','T03','minus-T03'])
    assert.ok(existsSync(path.join(dir,'out',cue.modes[key].file)),key);
  assert.equal(d.stemQC.return.state,'no-matched-return');
  const delayed=audit('check','delayed','original');
  assert.equal(delayed.stemQC.alignment,'constant-offset');
  assert.ok(delayed.events.some(e=>e.kind==='Verify the reference'));
  assert.ok(delayed.events.every(e=>!e.modes.Residual&&!e.bandTest&&e.kind!=='Reference mismatch'));
  const silent=audit('silent','original','delayed','--no-audio');
  assert.deepEqual(silent.stemQC,d.stemQC);
  assert.ok(!existsSync(path.join(dir,'silent/clips')));
});

test('Eight-second returns require an active matching part, even with a strong sum match', {skip},()=>{
  run(py,['-B','-c',`
from stemqc import returns
import numpy as np
r=24000
rng=np.random.default_rng(127)
x=rng.normal(size=(8*r,1))*np.repeat(rng.uniform(.03,.25,80),r//10)[:,None]
sparse=np.zeros_like(x)
sparse[3*r:4*r]=x[3*r:4*r]
gap=np.zeros((r,1))
part=np.vstack([x,gap,x*.7,gap])
s=np.vstack([sparse,gap,sparse,gap])*.03
b=rng.normal(0,.002,part.shape)*np.repeat(rng.uniform(.05,1,180),r//10)[:,None]
a={'a':part, 's':s, 'b':b, 'SUM':part+s+b}
out=[]
d=returns([dict(id=i) for i in ['a','s','b']],a,r,lambda *args:out.append(args))
assert d['later']-d['first']==9 and len(out)==2, d
assert [i['state'] for i in d['tracks']]==['compare','sparse','different'],d
assert abs(d['tracks'][0]['delta']['rmsDB']+3.1)<.02
assert all(e[1]==['a'] for e in out)
`],scripts);
});
