const $ = selector => document.querySelector(selector);
const cat=JSON.parse($('#catalog').textContent), model=createMap(cat);
const mobile=matchMedia('(max-width:880px)');
const labels={tested:'Tested',expected:'Should work',missing:'Not built',priority:'Priority',example:'Has example'};
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const icon=(name,cls='')=>'<svg class="ico '+cls+'" aria-hidden="true"><use href="#i-'+name+'"/></svg>';
const tag=i=>'<span class="state '+i.status+'" title="'+esc(cat.status[i.status])+'">'+labels[i.status]+'</span>';
const pad=n=>String(n).padStart(2,'0');

function url(path) {
  if (publicWeb && !/^(?:index\.html|roadmap\.json)/.test(path))
    return 'https://github.com/scadastrangelove/ftmi/blob/main/'+path;
  return rootPath+path;
}
const link=(text,path,cls='',i='')=>'<a class="'+cls+'" href="'+esc(url(path))+'" target="_blank" rel="noopener">'+(i?icon(i):'')+esc(text)+icon('out','out')+'</a>';
$('#brand').href=$('#player').href=url('index.html');
$('#json').href=rootPath+'roadmap.json';
$('#about').setAttribute('aria-label','Status guide');
$('#about').onclick=()=>$('#guide').showModal();
for(const el of document.querySelectorAll('dialog .close')) el.onclick=()=>el.closest('dialog').close();
$('#key').innerHTML=Object.entries({...cat.status,...cat.flags}).map(([id,line])=>
  (cat.status[id]?tag({status:id}):'<strong>'+icon(id==='example'?'example':'flag')+' '+labels[id]+'</strong>')+
  '<p>'+esc(line)+'</p>').join('')+'<strong>Demand and reach</strong><p>'+esc(cat.order)+'</p><p>Workflow status describes the whole run in its stated scope. Individual steps may need a person, a DAW or a local helper. Private examples appear only in a local build.</p>';

// Lead guitar peaks from the demo, condensed to fit the header.
function drawWave(){
  let bars='',ticks='';
  for(let i=0;i<180;i++){
    const peak=waveData.slice(i*4,i*4+4).reduce((a,b)=>a+b)/400;
    const h=Math.round(2+peak**1.8*41);
    const x=(i*3.16).toFixed(2);
    bars+='M'+x+' '+(55-h)+'v'+(2*h);
    if(i%3===0) ticks+='M'+x+' 7v'+(i%15?3:6)+'M'+x+' 103v-'+(i%15?3:6);
  }
  $('#wave').innerHTML='<defs><linearGradient id="tape"><stop stop-color="#37e6cc" stop-opacity="0"/><stop offset=".18" stop-color="#26c9b2" stop-opacity=".55"/><stop offset=".66" stop-color="#39e5cf"/><stop offset="1" stop-color="#21a999" stop-opacity=".16"/></linearGradient></defs>'+
    '<path d="'+ticks+'" stroke="#2b3843"/><path d="'+bars+'" stroke="url(#tape)" stroke-width="1.85"/>'+
    '<path d="M383 6v98" stroke="#fd845c" stroke-width="1.5"/><path d="M378 4h10v4l-5 5-5-5Z" fill="#fd845c"/>';
}
drawWave();
const tabs=[...document.querySelectorAll('[data-kind]')];
const list=$('#results'),detail=$('#detail');
const defaults={kind:'workflows',q:'',category:'',status:'',priority:false,example:false,sort:'',id:'',open:false};
let state={...defaults},stack=[];
function badges(i){
  return (i.priority?'<span title="Priority" aria-label="Priority">'+icon('flag')+'</span>':'')+
    (model.hasExample(i)?'<span title="Has example" aria-label="Has example">'+icon('example','example')+'</span>':'');
}
function row(item){
  const n=item.rank?pad(item.rank):item.usedBy.length+'×';
  return '<button class="result" data-id="'+item.id+'" aria-current="'+(state.id===item.id)+'">'+
    '<span class="num">'+n+'</span><span class="name">'+esc(item.title)+badges(item)+'</span>'+tag(item)+icon('next','next')+'</button>';
}
function renderDetails(){
  const item=model.get(state.id),from=stack.at(-1);
  const back=from||mobile.matches?'<button class="back">'+icon('next')+esc(from?.label||'Back to results')+'</button>':'';
  document.body.classList.toggle('open',state.open && !!item);
  document.title=(item?item.title+' · ':'')+'FTMI roadmap';
  if(!item){ detail.innerHTML='<div class="empty"><h3>No matching entries</h3>Try fewer terms or remove a filter.</div>'; return; }
  const rel=model.related(item),isJob=!!item.steps;
  const counter=isJob?rel.length+' steps':rel.length+' workflow'+(rel.length===1?'':'s');
  const top=(isJob?'Workflow '+pad(item.rank):'Skill')+' &nbsp;/&nbsp; '+esc(item.category);
  const related=rel.map((r,j)=>'<button data-id="'+r.id+'" class="connection"><span class="step">'+
    (isJob?j+1:pad(r.rank))+'</span><span class="name">'+esc(r.title)+badges(r)+'</span>'+tag(r)+icon('next','next')+'</button>').join('');
  const proof=item.proof?link('View evidence',item.proof):'';
  const tools=item.tools?.length?'<div class="links"><span class="micro">MCP</span><code>'+item.tools.map(esc).join(', ')+'</code></div>':'';
  const local=(item.local||[]).map(e=>link(e.label,e.file)).join('');
  const text=isJob?item.request:item.note;
  const main=!isJob?cat.status[item.status]:item.note;
  const scope=item.scope==='development' ? 'Development build · Check tool availability' : '';
  const fallback=item.owner?'skills/'+item.owner+'/SKILL.md':null;
  detail.innerHTML=back+
    '<div class="meta"><span class="eyebrow">'+top+'</span>'+tag(item)+
    (item.priority?'<span class="priority">'+icon('flag')+'Priority</span>':'')+'</div>'+
    '<h2>'+esc(item.title)+'</h2><p class="request">'+esc(text)+'</p>'+
    '<div class="actions"><button id="copy" class="btn primary" aria-live="polite">'+icon('copy')+'Copy prompt</button>'+
    (item.guide?link('Guide',item.guide,'btn','book'):fallback?link('Skill guide',fallback,'btn','book'):'')+
    (item.example?link('Example',item.example,'btn','example'):'')+'</div>'+
    tools+(local?'<div class="links"><span class="micro">Local</span>'+local+'</div>':'')+
    '<div class="section-head"><h3>'+(isJob?'Skills in this workflow':'Used in workflows')+'</h3><span class="micro">'+counter+'</span></div>'+
    '<div class="'+(isJob?'steps':'related')+'">'+related+'</div>'+
    '<div class="hint"><div class="micro">'+(scope || (item.status==='tested'?'Verification':item.status==='missing'?'What’s missing':'What to check'))+'</div><p>'+esc(main)+'</p>'+
    (proof?'<div class="links">'+proof+'</div>':'')+'</div>';
  if($('.back')) $('.back').onclick=goBack;
  $('#copy').onclick=async e=>{
    const button=e.currentTarget, prompt=model.prompt(item);
    try {
      await navigator.clipboard.writeText(prompt);
      button.innerHTML=icon('check')+'Copied';
      setTimeout(()=>button.innerHTML=icon('copy')+'Copy prompt',1700);
    } catch {
      const field=$('#manual textarea');
      field.value=prompt;
      $('#manual').showModal();
      field.select();
    }
  };
}
function render(reveal=false){
  const rows=model.list(state);
  if(!rows.some(r=>r.id===state.id)) state.id=rows[0]?.id||'';
  for(const tab of tabs){
    tab.setAttribute('aria-pressed',String(tab.dataset.kind===state.kind));
    tab.querySelector('b').textContent=model[tab.dataset.kind].length;
  }
  $('#category').length=1;
  for(const name of [...new Set(model[state.kind].map(i=>i.category))].sort())
    $('#category').add(new Option(name,name));
  $('#query').value=state.q;
  for(const id of ['status','category','sort']){
    $('#'+id).value=state[id];
    $('#'+id).classList.toggle('chosen',!!state[id]);
  }
  for(const id of ['priority','example']) $('#'+id).setAttribute('aria-pressed',String(state[id]));
  $('#sort').options[0].textContent=state.q.trim()?'Best match':state.kind==='skills'?'Most used':'Estimated demand';
  $('#reset').hidden=!(state.status||state.category||state.example||state.priority||state.q||state.sort);
  $('#total').textContent=rows.length+' '+(rows.length===1?state.kind.slice(0,-1):state.kind);
  list.innerHTML=rows.map(row).join('')||'<div class="empty"><h3>No matching entries</h3><button id="clear">Clear search and filters</button></div>';
  if($('#clear')) $('#clear').onclick=reset;
  renderDetails();
  if(reveal && !mobile.matches){
    const active=$('.result[aria-current=true]');
    if(active) {
      const y=active.getBoundingClientRect().top-list.getBoundingClientRect().top;
      if(y<0||y+active.offsetHeight>list.clientHeight) list.scrollTop+=y-list.clientHeight/3;
    }
  }
}
function remember(replace=false){
  const hash=state.id && state.open?'#'+state.id:'#'+state.kind;
  history[replace?'replaceState':'pushState']({state,stack},'',hash);
}
function visit(id,related=false){
  if(related) stack.push({state:{...state},label:'Back to '+model.get(state.id).title,scroll:list.scrollTop});
  else stack=[];
  const fromList=state.kind;
  state={...(related?defaults:state),kind:model.get(id).steps?'workflows':'skills',id,open:true};
  if(related || fromList!==state.kind) render(true);
  else {
    for(const node of list.querySelectorAll('.result'))node.setAttribute('aria-current',String(node.dataset.id===id));
    renderDetails();
  }
  remember();
  if(mobile.matches) window.scrollTo(0,0);
  else if(detail.getBoundingClientRect().top<0) detail.scrollIntoView({block:'start'});
  if(mobile.matches||related) detail.focus({preventScroll:true});
}
function goBack(){
  if(stack.length) {
    const src=stack.pop();
    state=src.state;
    render();
    list.scrollTop=src.scroll;
    detail.focus({preventScroll:true});
    if(mobile.matches || detail.getBoundingClientRect().top<0) detail.scrollIntoView();
  } else {
    state.open=false; render();
    $('.result[aria-current=true]')?.focus();
  }
  remember(true);
}
function start(){
  const id=location.hash.slice(1),item=model.get(id);
  stack=[];
  state={...defaults,kind:id==='skills'||item?.usedBy?'skills':'workflows',id:item?.id||'',open:!!item};
  render(true);
}
function change(next,replace=true){
  stack=[];
  state={...state,id:'',open:false,...next};
  render();
  list.scrollTop=0;
  remember(replace);
}
function reset(){change({...defaults,kind:state.kind});}
$('#reset').onclick=reset;
for(const btn of tabs) btn.onclick=()=>{
  const kind=btn.dataset.kind;
  if(kind!==state.kind) change({kind,category:'',sort:''},false);
};
$('#query').oninput=e=>change({q:e.target.value});
for(const k of ['category','status','sort']) $('#'+k).onchange=e=>change({[k]:e.target.value});
for(const k of ['priority','example']) $('#'+k).onclick=()=>change({[k]:!state[k]});
for(const node of [list,detail]) node.addEventListener('click',e=>{
  const button=e.target.closest('button[data-id]');
  if(button) visit(button.dataset.id,node===detail);
});
document.addEventListener('keydown',e=>{
  if(e.ctrlKey||e.altKey||e.metaKey||$('dialog[open]')||e.target.matches('input,textarea,select'))return;
  if(e.key==='/' && (!mobile.matches||!state.open)){ e.preventDefault(); $('#query').focus(); }
  if(e.key==='Escape'&&(stack.length||mobile.matches&&state.open)) goBack();
});
window.addEventListener('popstate',e=>{
  if(!e.state?.state) return start();
  state=e.state.state;stack=e.state.stack;render(true);
});
mobile.addEventListener('change',()=>render(true));
start();
history.replaceState({state,stack},'');
