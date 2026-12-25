// Read the same Markdown an agent can use directly. No DAW, network or package imports.
import {readFileSync} from 'node:fs';
import {parseArgs} from 'node:util';

const books = ['session', 'repair', 'rhythm', 'production', 'styles', 'moves'];
const entries = new Map();
for (const book of books) {
  const file = new URL('../references/' + book + '.md', import.meta.url);
  const [, ...parts] = readFileSync(file, 'utf8').split(/^## /m);
  for (const part of parts) {
    const [key, ...lines] = part.trim().split('\n');
    if (!/^[a-z][a-z0-9-]*$/.test(key) || entries.has(key)) throw Error('Bad or duplicate entry ' + key);
    const body = lines.join('\n').trim();
    const label = body.split('\n')[0].replaceAll('**', '');
    const links = [...body.matchAll(/\]\(([\w-]+)\.md#([\w-]+)\)/g)];
    entries.set(key, {key, book, label, body, links});
  }
}
for (const item of entries.values()) {
  for (const [, book, key] of item.links) {
    if (entries.get(key)?.book !== book) throw Error('Broken link in ' + item.key + ' to ' + key);
  }
}

function get(key) {
  // The rehearsal catalog already owns review. Preserve the earlier DAW lookup.
  // Neurofix is the generated-audio branch of Soundfix.
  const entry = entries.get(key === 'review' ? 'soundcheck' : key === 'neurofix' ? 'soundfix' : key);
  if (!entry) throw Error('Unknown entry "' + key + '". Try list or find.');
  return entry;
}

function terms(text) {
  return new Set((text.toLowerCase().match(/[a-z0-9]+/g) || [])
    .map(word => word.replace(/(?<=[a-z]{3})s$/, ''))
    .filter(word => !['a','an','i','my','how','to','the','is','it','for','and','on','in','with','of'].includes(word)));
}

function find(query) {
  const words = terms(query);
  if (!words.size) throw Error('Use short English terms, for example "bass phase".');
  const results = [];
  for (const entry of entries.values()) {
    if (['styles', 'moves'].includes(entry.book)) continue;
    const label = terms(entry.key + ' ' + entry.label);
    const body = terms(entry.body.replace(/\]\([^)]+\)/g, ']'));
    let hits = 0, priority = 0;
    for (const term of words) {
      if (label.has(term)) priority++;
      if (body.has(term) || label.has(term)) hits++;
    }
    if (hits) results.push({entry, hits, priority});
  }
  results.sort((a,b) => b.hits - a.hits || b.priority - a.priority);
  if (!results.length) throw Error('No matching workflow. Try list or a shorter English query.');
  return results.slice(0, 5).map(r => r.entry);
}

function show(keys, style) {
  if (!keys.length) throw Error('Supply an entry ID after show.');
  const selection = new Set(keys.map(get));
  if (style !== undefined) {
    const entry = get(style);
    if (entry.book !== 'styles') throw Error('Choose a style from list.');
    selection.add(entry);
  }
  // Follow supporting operations once. Other workflow links are conditional branches.
  for (const {links} of selection) {
    for (const [, book, key] of links) if (book === 'moves') selection.add(get(key));
  }
  return [...selection].map(({key, body}) => '## ' + key + '\n\n' + body).join('\n\n');
}

function main() {
  const {values, positionals: [action = 'list', ...args]} = parseArgs({
    options: {style: {type: 'string'}}, allowPositionals: true
  });
  if (action === 'show') return show(args, values.style);
  if (values.style !== undefined) throw Error('Use --style with show.');
  if (action !== 'find' && (action !== 'list' || args.length)) {
    throw Error('Use list, find "words", show ID [ID ...] [--style ID], null A.wav B.wav, compare A.wav B.wav --end SECONDS --out FOLDER, audit --input STEMS --out FOLDER, review PRINT [--artifacts] [--before MIX] --out FOLDER, spectral MANIFEST --out FOLDER, or contribution --input STEMS --out FOLDER [--trials] [--listen START ...].');
  }
  const rows = action === 'find' ? find(args.join(' ')) : [...entries.values()];
  return rows.map(({book,key,label}) => [book,key,label].join('\t')).join('\n');
}

try {
  if (['audit', 'null', 'review', 'spectral', 'contribution'].includes(process.argv[2])) {
    const command = process.argv[2];
    const {spawnSync} = await import('node:child_process');
    const {fileURLToPath} = await import('node:url');
    const candidates = process.env.FTMI_PYTHON ? [process.env.FTMI_PYTHON] :
      process.platform === 'win32' ? ['python'] : ['python3', 'python3.12'];
    const modules = command === 'null' ? 'numpy' : 'numpy, scipy';
    const py = candidates.find(bin => spawnSync(bin, ['-B','-c','import ' + modules]).status === 0);
    if (!py) throw Error('This command needs Python with ' + modules + '. Set FTMI_PYTHON to the interpreter path.');
    const file = fileURLToPath(new URL('./' + command + '.py', import.meta.url));
    const r = spawnSync(py, ['-B', file, ...process.argv.slice(3)], {stdio:'inherit'});
    if (r.error) throw r.error;
    process.exitCode = r.status ?? 1;
  } else if (process.argv[2] === 'compare') {
    const {compareCommand} = await import('./compare.mjs');
    console.log(compareCommand(process.argv.slice(3)));
  } else console.log(main());
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
