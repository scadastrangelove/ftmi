import test from 'node:test';
import assert from 'node:assert/strict';
import {existsSync, readFileSync, readdirSync} from 'node:fs';
import {dirname, join, relative, resolve} from 'node:path';
import {execFileSync} from 'node:child_process';
import {tmpdir} from 'node:os';
import {guide} from '../tools/guide.mjs';

test('Agent entry points and local procedures link to reachable files and sections', () => {
  const files = ['AGENTS.md'];
  for (const name of readdirSync('skills')) {
    const dir = join('skills', name);
    if (!existsSync(join(dir, 'SKILL.md'))) continue;
    files.push(join(dir, 'SKILL.md'));
    const refs = join(dir, 'references');
    if (existsSync(refs)) {
      for (const f of readdirSync(refs)) if (f.endsWith('.md')) files.push(join(refs, f));
    }
  }
  for (const file of files) {
    const body = readFileSync(file, 'utf8');
    for (const [, target] of body.matchAll(/\]\(([^)]+)\)/g)) {
      if (/^https?:/.test(target)) continue;
      const [path, fragment] = target.split('#');
      const dest = path ? join(dirname(file), path) : file;
      assert.ok(existsSync(dest), file + ' → ' + target);
      if (fragment && dest.endsWith('.md')) {
        const name = relative('.', dest).replaceAll('\\', '/');
        assert.ok(guide(name + '#' + fragment).trim(), target);
      }
    }
  }
});

test('Section reads include nested steps, omit siblings and work outside the project', () => {
  const file = 'integrations/logic-mcp/MASTERING.md';
  const cli = resolve('tools/guide.mjs');
  const target = file + '#print-and-compare';
  const result = execFileSync(process.execPath, [cli, target, target], {cwd:tmpdir(), encoding:'utf8'});
  assert.equal(result.trim(), guide(target));
  assert.ok(result.includes(guide(file + '#recover-a-comparison-import')));
  assert.ok(!result.includes(guide(file + '#edit-one-parameter')));
  assert.ok(guide(file).split('\n').includes('#print-and-compare'));
  assert.throws(() => guide(file + '#missing-section'));
  assert.throws(() => guide('../AGENTS.md'));
});
