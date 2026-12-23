// The CLI and standalone page use this same pure function. Keep it free of imports.
export function createMap(catalog) {
  const workflows = catalog.workflows.map((w, index) => ({...w, rank:index+1}));
  const skills = catalog.skills.map(s => ({
    ...s, usedBy:workflows.filter(w => w.steps.includes(s.id)).map(w => w.id)
  })).sort((a,b) => b.usedBy.length-a.usedBy.length || a.title.localeCompare(b.title,'en'));
  const all = [...workflows,...skills];
  const byID = new Map(all.map(row => [row.id, row]));
  const get = id => byID.get(id);
  const related = item => (item.steps ?? item.usedBy).map(get);
  const hasExample = item => !!(item.example || item.local?.length);
  function prompt(item) {
    const owner = item.owner ? ' Use the ' + item.owner + ' skill.' : '';
    const action = item.request ?? ('Help me with this step — ' + item.title + '. ' + item.note);
    const limit = item.status === 'missing'
      ? 'This route is incomplete. Check availability and give me a plan with alternatives. Make no changes.'
      : 'Check available tools first, preserve the original and report what you verified.';
    const scope = item.scope === 'development' ? 'This entry covers a development build. Confirm which tools are installed.' : '';
    return ['Read AGENTS.md and the FTMI roadmap entry "' + item.id + '".' + owner, scope, action, limit].filter(Boolean).join(' ');
  }
  function show(id) {
    const item = get(id);
    if (!item) throw Error('Unknown roadmap ID ' + id);
    return {...item, prompt:prompt(item), [item.steps?'skills':'workflows']:related(item)};
  }
  const norm = s => s.toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
  const search = new Map(all.map(item => [item.id,norm([
    item.id,item.title,item.category,item.owner,item.request,item.note,...(item.tools||[]),
    ...related(item).flatMap(r=>[r.title,...(r.tools||[])])
  ].join(' '))]));
  function list({kind='all',category,status,priority,example,q='',sort}={}) {
    const terms = norm(q).split(' ');
    const rows = kind === 'skills' ? skills : kind === 'workflows' ? workflows : all;
    const matches = rows.filter(item => (!category || category===item.category)
      && (!status || item.status===status) && (!priority || item.priority)
      && (!example || hasExample(item)) && terms.every(t=>search.get(item.id).includes(t)));
    if (sort==='name') matches.sort((a,b)=>a.title.localeCompare(b.title,'en'));
    if (sort==='priority') matches.sort((a,b)=>Number(!!b.priority)-Number(!!a.priority));
    if (q && !sort) {
      const score = row => terms.filter(t=>norm([row.id,row.title,...(row.tools||[])].join(' ')).includes(t)).length;
      matches.sort((a,b)=>score(b)-score(a));
    }
    return matches;
  }
  return {workflows,skills,get,list,show,related,prompt,hasExample};
}
