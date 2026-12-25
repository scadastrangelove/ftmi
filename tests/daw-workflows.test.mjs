import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {mkdtempSync, readFileSync, readdirSync, rmSync, existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import path from 'node:path';

const skill = fileURLToPath(new URL('../skills/daw-workflows/', import.meta.url));
const lookup = path.join(skill, 'scripts', 'lookup.mjs');

function run(...args) {
  const result = spawnSync(process.execPath, [lookup, ...args], {encoding:'utf8', cwd:tmpdir()});
  assert.equal(result.status, 0, result.stderr);
  return result.stdout.trim();
}

test('A musician can find a workflow by symptom or desired outcome', () => {
  for (const [phrase, id] of [
    ['metallic cymbals', 'cymbals'], ['suno stems', 'rebuild'], ['bass phase', 'bass-body'],
    ['kick bass sidechain', 'kick-bass'], ['match synth preset', 'synth-match'],
    ['lip smacks', 'clicks'], ['muddy mix', 'masking'], ['group tracks', 'prepare'],
    ['phase cancellation mono', 'mono'], ['timing humanize midi', 'groove'],
    ['channel bus processing', 'bus-processing'], ['soundcheck multitrack', 'soundcheck'],
    ['neurofix', 'soundfix'], ['soundfix', 'soundfix'], ['stem qc', 'soundcheck']
  ]) {
    assert.equal(run('find', phrase).split('\t')[1], id, phrase);
  }
});

test('Neurofix opens the Soundfix recipe with an editable A/B and separate mastering', () => {
  const fix = run('show', 'neurofix');
  assert.equal(fix, run('show', 'soundfix'));
  assert.match(fix, /### Neurofix/);
  assert.match(fix, /editable alternative/);
  assert.match(fix, /Mastering is a separate request/);
  assert.doesNotMatch(fix, /^## (mastering|soundcheck)$/m);
});

test('A combined request includes shared checks once and leaves conditional edits optional', () => {
  const entries = run('show', 'bass-body', 'kick-bass', 'bass-body', '--style', 'hip-hop')
    .split(/^## /m).slice(1).map(block => block.split('\n')[0]);
  assert.equal(entries.length, new Set(entries).size);
  for (const id of ['bass-body', 'kick-bass', 'detector', 'compare', 'hip-hop', 'notes']) {
    assert.ok(entries.includes(id), id);
  }
  for (const id of ['rock-metal', 'deliver', 'replace']) assert.ok(!entries.includes(id), id);
});

test('The catalog is self-contained and expands from a different working directory', () => {
  const keys = run('list').split('\n').map(row => row.split('\t')[1]);
  const all = run('show', ...keys);
  assert.equal(all.split(/^## /m).length - 1, keys.length);
  const refs = path.join(skill, 'references');
  for (const file of [path.join(skill, 'SKILL.md'), ...readdirSync(refs).map(f => path.join(refs, f))]) {
    for (const [, target] of readFileSync(file, 'utf8').matchAll(/\]\(([^)]+)\)/g)) {
      if (target.startsWith('https://')) continue;
      assert.ok(existsSync(path.resolve(path.dirname(file), target.split('#')[0])), target);
    }
  }
});

test('Bad queries and unknown entry paths fail without writing a file', t => {
  const cwd = mkdtempSync(path.join(tmpdir(), 'ftmi-lookup-'));
  t.after(() => rmSync(cwd, {force:true, recursive:true}));
  for (const args of [['show', '../plugin.json'], ['show', 'mono', '--style', 'compare'],
                      ['show', 'not-an-entry'], ['find', 'zzzzzzz']]) {
    const result = spawnSync(process.execPath, [lookup, ...args], {cwd, encoding:'utf8'});
    assert.equal(result.status, 1);
    assert.equal(result.stdout, '');
    assert.ok(result.stderr.trim());
  }
  assert.deepEqual(readdirSync(cwd), []);
});
