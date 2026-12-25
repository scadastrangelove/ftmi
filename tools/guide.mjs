// Print a section of a local FTMI guide. A path without a fragment lists its headings.
import {readFileSync, realpathSync} from 'node:fs';
import {resolve, sep} from 'node:path';
import {fileURLToPath} from 'node:url';

const root = realpathSync(fileURLToPath(new URL('../', import.meta.url)));

export function guide(target) {
  const [file, fragment] = target.split('#');
  if (!/^(?:[\w.-]+\/)*[\w.-]+\.md$/.test(file) || file.split('/').includes('..')) {
    throw Error('Expected a repository Markdown path');
  }
  const path = realpathSync(resolve(root, file));
  if (!path.startsWith(root + sep)) throw Error('Outside repository');
  const lines = readFileSync(path, 'utf8').split(/\r?\n/);
  const headings = [];
  let fence;
  for (const [index, line] of lines.entries()) {
    if (fence) {
      if (line.trim().startsWith(fence)) fence = undefined;
      continue;
    }
    fence = line.match(/^ {0,3}(`{3,}|~{3,})/)?.[1];
    const hit = line.match(/^(#{1,6})\s+(.+)/);
    if (!hit) continue;
    const slug = hit[2].toLowerCase().replace(/[^\p{L}\p{N}_ -]/gu, '').replaceAll(' ', '-');
    headings.push({index, depth:hit[1].length, slug});
  }
  if (!fragment) return headings.map(h => '#' + h.slug).join('\n');
  const matches = headings.filter(h => h.slug === fragment);
  if (matches.length !== 1) throw Error('Missing or ambiguous section in ' + target);
  const [start] = matches;
  const end = headings.find(h => h.index > start.index && h.depth <= start.depth);
  return lines.slice(start.index, end?.index).join('\n').trimEnd();
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const targets = process.argv.slice(2);
    if (!targets.length) throw Error('Use node tools/guide.mjs FILE.md[#section] ...');
    console.log([...new Set(targets)].map(guide).join('\n\n'));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
