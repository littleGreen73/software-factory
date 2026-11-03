import test from 'node:test';
import assert from 'node:assert/strict';
import { PASOS, TUTORIAL_KEY, ETAPAS_MOTOR, initialProgress, normalizeProgress, transition, evaluar, loadProgress, saveProgress } from '../dashboard/tutorial-model.js';
import { diagnostics, TOOL_NAMES } from '../dashboard/diagnostics.js';
import { diagnosticRuntime } from '../dashboard/tutorial.js';

test('diagnostic runtime label reflects Python without changing the existing Node display', () => {
  assert.equal(diagnosticRuntime({ python: '3.12.10', node: null }), 'Python 3.12.10');
  assert.equal(diagnosticRuntime({ node: 'v24.0.0' }), 'Node v24.0.0');
});

// Foto «todo hecho» y cómo debe verse cada paso para darse por cumplido
const listo = {
  generar: { demo: { existe: true }, proyecto: 'demo' },
  diseno: { vista: 'diseno' },
  propuesta: { eventos: [{ tipo: 'abrir', ruta: '01_Propuestas/PROP-01-Lista-de-compras.md' }] },
  duda: { design: { docs: { dudas: 0 } } },
  requisitos: { eventos: [{ tipo: 'abrir', ruta: '02_Requisitos/REQ-F1-01-Lista-de-compras-Requisitos.md' }] },
  spec: { design: { docs: { specs: [{ id: 'SPEC-001', aprobada: true }, { id: 'SPEC-002', aprobada: true }] } } },
  arquitectura: { eventos: [{ tipo: 'abrir', ruta: '03_Arquitectura_y_Codigo/TEC-01-Lista-de-compras.md' }] },
  enviar: { status: { pendientes: ['T-001-anadir.md', 'T-002-validar.md'], hechas: [] } },
  ficha: { hash: '#demo/tareas/T-002' },
  motor: { demo: { existe: true, motor: ETAPAS_MOTOR } },
  documentos: { eventos: [{ tipo: 'guardar', ruta: 'BITACORA.md' }] },
  chat: { chat: { aplicado: true } },
  pausa: { eventos: [{ tipo: 'pausa' }, { tipo: 'reanudar' }], status: { state: null } },
  fin: { demo: { existe: false } },
};
const noListo = {
  generar: { demo: { existe: true }, proyecto: 'hodie' }, diseno: { vista: 'desarrollo' },
  propuesta: { eventos: [{ tipo: 'abrir', ruta: 'REQ-F1-01.md' }] }, duda: { design: { docs: { dudas: 1 } } },
  requisitos: { eventos: [{ tipo: 'guardar', ruta: 'REQ-F1-01.md' }] }, spec: { design: { docs: { specs: [{ id: 'SPEC-002', aprobada: false }] } } },
  arquitectura: { eventos: [] }, enviar: { status: { pendientes: ['T-001-a.md'], hechas: [] } }, ficha: { hash: '#demo/tareas/T-001' },
  motor: { demo: { existe: true, motor: 3 } }, documentos: { eventos: [{ tipo: 'abrir', ruta: 'x.md' }] }, chat: { chat: { aplicado: false } },
  pausa: { eventos: [{ tipo: 'pausa' }], status: { state: { status: 'pausada' } } }, fin: { demo: { existe: true } },
};

test('cada paso explica qué es y qué hacer, y tiene comprobación positiva y negativa', () => {
  assert.equal(new Set(PASOS.map(p => p.key)).size, PASOS.length);
  assert.deepEqual(PASOS.map(p => p.key), Object.keys(listo));
  for (const p of PASOS) {
    for (const k of ['titulo', 'fase', 'texto', 'haz']) assert.ok(p[k], `${p.key}.${k}`);
    assert.equal(p.hecho(listo[p.key]), true, `${p.key} hecho`);
    assert.equal(p.hecho(noListo[p.key]), false, `${p.key} no hecho`);
  }
  assert.equal(PASOS[0].accion, 'generar'); assert.equal(PASOS.at(-1).accion, 'borrar');
});

test('no se avanza sin hacer el paso; evaluar lo marca y recorre todo el tutorial', () => {
  let p = transition(initialProgress(), 'start', { anterior: 'hodie' });
  assert.equal(p.activo, true); assert.equal(p.anterior, 'hodie');
  assert.equal(transition(p, 'next').paso, 0);
  for (let i = 0; i < PASOS.length; i++) {
    assert.equal(p.paso, i);
    p = evaluar(p, noListo[PASOS[i].key]); assert.equal(p.hechos.includes(PASOS[i].key), false);
    for (const e of listo[PASOS[i].key].eventos || []) p = transition(p, 'event', e);
    p = transition(evaluar(p, listo[PASOS[i].key]), 'next');
  }
  assert.equal(p.paso, PASOS.length - 1); assert.equal(p.hechos.length, PASOS.length);
  assert.equal(transition(p, 'back').paso, PASOS.length - 2);
  const fin = transition(p, 'finish');
  assert.equal(fin.activo, false); assert.equal(fin.paso, 0); assert.equal(fin.offered, true);
});

test('el demo nunca se guarda como proyecto al que volver; saltar y pausar conservan el progreso', () => {
  assert.equal(transition(initialProgress(), 'start', { anterior: 'demo' }).anterior, '');
  let p = transition(initialProgress(), 'start', { anterior: 'criba' });
  p = transition(p, 'saltar'); assert.equal(p.paso, 1); assert.deepEqual(p.hechos, ['generar']);
  p = transition(p, 'pause'); assert.equal(p.activo, false); assert.equal(p.paso, 1);
  p = transition(p, 'start', { anterior: 'demo' }); assert.equal(p.anterior, 'criba'); assert.equal(p.paso, 1);
  p = transition(p, 'reset'); assert.equal(p.paso, 0); assert.deepEqual(p.hechos, []); assert.equal(p.anterior, 'criba');
  assert.equal(transition(transition(p, 'skip'), 'enable').enabled, true);
});

test('el progreso se guarda acotado y normalizado; el antiguo (v1) solo cuenta como ya ofrecido', () => {
  const values = new Map(), storage = { getItem: k => values.get(k) ?? null, setItem: (k, v) => values.set(k, v) };
  assert.deepEqual(loadProgress(storage), initialProgress());
  values.set('factory.tutorial.v1', '{"version":1}');
  assert.equal(loadProgress(storage).offered, true);
  let p = transition(initialProgress(), 'start');
  for (let i = 0; i < 60; i++) p = transition(p, 'event', { tipo: 'abrir', ruta: `n${i}.md` });
  saveProgress(storage, p); assert.equal(loadProgress(storage).eventos.length, 40);
  values.set(TUTORIAL_KEY, '{bad');
  assert.throws(() => loadProgress(storage));
  assert.throws(() => saveProgress({ setItem() { throw new Error('denied'); } }, p), /denied/);
  assert.equal(normalizeProgress({ version: 2, paso: 999, hechos: ['nope', 'diseno', 'diseno'] }).paso, PASOS.length - 1);
  assert.deepEqual(normalizeProgress({ version: 2, hechos: ['nope', 'diseno', 'diseno'] }).hechos, ['diseno']);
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
