import test from 'node:test';
import assert from 'node:assert/strict';
import { LESSONS, TUTORIAL_KEY, initialProgress, normalizeProgress, transition, loadProgress, saveProgress } from '../dashboard/tutorial-model.js';
import { DESIGN_STAGES, DEV_STAGES } from '../dashboard/stages.js';
import { diagnostics, TOOL_NAMES } from '../dashboard/diagnostics.js';

test('tutorial reuses every design and development stage and covers safe review', () => {
  assert.equal(new Set(LESSONS.map(s => s.key)).size, LESSONS.length);
  for (const [prefix, stages] of [['design', DESIGN_STAGES], ['dev', DEV_STAGES]]) {
    for (const s of stages) assert.ok(LESSONS.some(l => l.key === `${prefix}-${s.key}` && l.nombre === s.nombre));
  }
  for (const l of LESSONS) for (const key of ['que', 'entra', 'sale', 'listo', 'action', 'result']) assert.ok(l[key], `${l.key}.${key}`);
});

test('first offer, skip, enable, disable and reset do not authorize actions', () => {
  let p = initialProgress();
  assert.equal(p.offered, false);
  p = transition(p, 'skip');
  assert.equal(p.offered, true); assert.equal(p.enabled, false);
  p = transition(p, 'enable');
  p = transition(transition(p, 'complete'), 'next');
  const disabled = transition(p, 'disable');
  assert.equal(disabled.enabled, false); assert.equal(disabled.step, 1);
  p = transition(disabled, 'reset');
  assert.equal(p.step, 0); assert.deepEqual(p.completed, []); assert.equal(p.offered, true);
});

test('cannot advance without interaction; every lesson is resumable and bounded', () => {
  let p = initialProgress();
  assert.equal(transition(p, 'next').step, 0);
  for (let i = 0; i < LESSONS.length; i++) {
    assert.equal(p.step, i);
    p = transition(transition(p, 'complete'), 'next');
  }
  assert.equal(p.step, LESSONS.length - 1);
  assert.equal(p.completed.length, LESSONS.length);
  assert.equal(transition(p, 'back').step, LESSONS.length - 2);
});

test('progress persistence normalizes inputs and exposes failures', () => {
  const values = new Map(), storage = { getItem: k => values.get(k) ?? null, setItem: (k, v) => values.set(k, v) };
  assert.deepEqual(loadProgress(storage), initialProgress());
  const p = transition(initialProgress(), 'enable');
  saveProgress(storage, p); assert.deepEqual(loadProgress(storage), p);
  values.set(TUTORIAL_KEY, '{bad');
  assert.throws(() => loadProgress(storage));
  assert.throws(() => saveProgress({ setItem() { throw new Error('denied'); } }, p), /denied/);
  assert.equal(normalizeProgress({ version: 1, step: 999, completed: ['nope', 'inicio', 'inicio'] }).step, LESSONS.length - 1);
  assert.deepEqual(normalizeProgress({ version: 1, completed: ['nope', 'inicio', 'inicio'] }).completed, ['inicio']);
});

test('diagnostics only discovers commands, never starts a provider or exposes paths', async () => {
  const result = await diagnostics(async (exe, args, opts) => {
    assert.equal(exe, 'powershell'); assert.ok(args.includes('-NonInteractive'));
    assert.match(args.at(-1), /Get-Command/);
    assert.doesNotMatch(args.at(-1), /login|--version|Invoke-|Start-Process|& /);
    assert.equal(opts.timeout, 10000);
    return { stdout: JSON.stringify(TOOL_NAMES.map(name => ({ name, available: name === 'git' }))) };
  });
  assert.equal(result.authChecked, false); assert.equal(result.quotaChecked, false);
  assert.equal(result.tools.find(t => t.name === 'claude').available, false);
  assert.match(result.application.version, /beta/);
  assert.equal(result.application.indexSchema, 2);
  assert.equal(result.prompts.length, 3);
  assert.ok(result.prompts.every(p => /^[a-f0-9]{64}$/.test(p.sha256) && p.version));
  assert.doesNotMatch(JSON.stringify(result), /Users|\\vault|API_KEY|token|prompt-content/i);
  await assert.rejects(diagnostics(async () => ({ stdout: '{}' })), /no válida/);
});
