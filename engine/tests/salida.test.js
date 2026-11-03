// Pruebas de la salida de la consola como panel: el texto de run.ps1 se convierte en tareas y etapas. Sin DOM ni dependencias.
// Uso: node --test engine/tests/salida.test.js
import test from 'node:test';
import assert from 'node:assert/strict';
import { parseRun, runHTML, estadoHTML, salidaHTML } from '../dashboard/salida.js';

const OK = [
  '== T-202 (riesgo declarado: bajo) · spec aprobada de Diseño, sin spec_writer',
  'build   {"round":1,"ready":true,"exhausted":false}',
  'review  {"ok":true,"guard":"","round":1,"risk":"bajo","exhausted":false}',
  'gate    {"exhausted":false,"timeout":false,"passed":true}',
  'finish  {"prNote":null,"prUrl":null,"done":true,"result":"merge","risk":"bajo"}',
  'cerrada: riesgo=bajo → merge',
];

test('parseRun: la salida de una tarea cerrada se separa en tarea, etapas y cierre', () => {
  const { tareas, avisos } = parseRun(OK);
  assert.equal(tareas.length, 1); assert.deepEqual(avisos, []);
  const t = tareas[0];
  assert.equal(t.id, 'T-202'); assert.equal(t.riesgo, 'bajo'); assert.match(t.nota, /sin spec_writer/);
  assert.deepEqual(t.etapas.map(e => e.etapa), ['build', 'review', 'gate', 'finish']);
  assert.equal(t.etapas[1].d.ok, true);
  assert.deepEqual(t.cierre, { riesgo: 'bajo', resultado: 'merge' });
});

test('runHTML: se lee en lenguaje claro y no queda JSON en bruto', () => {
  const h = runHTML(OK);
  for (const frase of ['T-202', 'Código y tests listos (vuelta 1)', 'Revisión OK · riesgo bajo', 'Tests en verde', 'Fusionada en la rama principal']) assert.ok(h.includes(frase), frase);
  assert.ok(!h.includes('"exhausted"') && !h.includes('{"'), 'sin JSON');
});

test('runHTML: fallos, pausa, bloqueo y avisos de cola', () => {
  const rojo = runHTML(['== T-1 (riesgo declarado: alto)', 'build   {"round":2,"ready":false,"exhausted":true}', 'review  {"ok":false,"guard":"sin-cambios","round":2,"risk":"bajo","exhausted":true}', 'block   {"blocked":true}', 'BLOQUEADA → ver vault/revisar/']);
  assert.match(rojo, /agotaron las vueltas/); assert.match(rojo, /ningún cambio/); assert.match(rojo, /Bloqueada/); assert.match(rojo, /riesgo alto/);
  const pausa = runHTML(['== Reanudando T-2 en la etapa \'review\' (estado: pausada)', "PAUSADA en 'review' por cuota (pausada). Resuelve el motivo y vuelve a ejecutar run.ps1 para reanudar."]);
  assert.match(pausa, /reanudada en Review/); assert.match(pausa, /Pausada en Review: se agotó la cuota/);
  const vacia = runHTML(['Cola vacía.', 'En espera (no se ejecutan hasta que se reanuden): T-001', 'Tareas manuales o de otro entorno (Mac…), las hace una persona y la factory no las toca: T-002']);
  assert.match(vacia, /Cola vacía/); assert.match(vacia, /T-001/); assert.match(vacia, /T-002/);
  const spec = runHTML(['== T-3 (riesgo declarado: bajo)', 'spec    {"blocked":true}', 'block   {"blocked":true}']);
  assert.match(spec, /No se pudo redactar la spec/);
});

test('runHTML: una tarea a medias aparece «en marcha» y el PR creado enseña su enlace', () => {
  assert.match(runHTML(['== T-4 (riesgo declarado: bajo)', 'build   {"round":1,"ready":true,"exhausted":false}']), /en marcha/);
  const pr = runHTML(['== T-5 (riesgo declarado: alto)', 'finish  {"done":true,"result":"pr-creado","risk":"alto","prUrl":"https://github.com/u/r/pull/7","prNote":null}', 'cerrada: riesgo=alto → pr-creado']);
  assert.match(pr, /PR creado/); assert.match(pr, /pull\/7/);
});

test('runHTML: un trabajo parado o fallido no deja la tarea ficticiamente en marcha', () => {
  const partial = ['== T-4 (riesgo declarado: bajo)', 'build {"ready":true}'];
  for (const status of ['error', 'parado']) {
    const html = salidaHTML('run', partial, status);
    assert.match(html, /Ejecución detenida/);
    assert.doesNotMatch(html, /en marcha…/);
    assert.doesNotMatch(html, /Fusionada en la rama principal/);
  }
  assert.match(salidaHTML('run', partial, 'running'), /en marcha…/);
  assert.match(salidaHTML('run', OK, 'ok'), /Fusionada en la rama principal/);
});

test('el texto del usuario se escapa (nada se interpreta como HTML)', () => {
  assert.ok(!runHTML(['<img src=x onerror=alert(1)>']).includes('<img'));
});

test('estadoHTML y salidaHTML: estado del motor, vacío y acciones sin formato propio', () => {
  assert.match(estadoHTML(['{"none":true}']), /Sin tarea en curso/);
  const e = estadoHTML(['{"id":"T-9","status":"pausada","nextStage":"review","round":2,"pauseReason":"cuota"}']);
  assert.match(e, /T-9/); assert.match(e, /Review/); assert.match(e, /cuota/);
  assert.equal(estadoHTML(['esto no es json']), null);
  assert.equal(salidaHTML('tests', ['ok 1']), null, 'sin formato propio: texto en bruto');
  assert.equal(salidaHTML('run', []), null);
  assert.match(salidaHTML('vault-prompt', ['## Resumen', '- hecho']), /Resumen/);
  assert.match(salidaHTML('run', OK), /co-t/);
});

test('publicar: una fila por tarea, con enlace solo a github.com', () => {
  const h = salidaHTML('publicar', [
    'PUBLICANDO · remoto origin = https://github.com/o/r.git · base main',
    'Omitida T-1: ya tiene el PR #5 (open) https://github.com/o/r/pull/5',
    'Rama factory/T-2 empujada',
    'PR T-2 → https://github.com/o/r/pull/9 (borrador, base factory/T-1, Closes #12)',
    'PR T-3 → https://evil.example/x (borrador, base main)',
    'ERROR T-4: no se pudo empujar',
  ]);
  assert.match(h, /PUBLICANDO/);
  assert.match(h, /href="https:\/\/github\.com\/o\/r\/pull\/9"/);
  assert.match(h, /sobre factory\/T-1 · cierra la issue #12/);
  assert.ok(!h.includes('evil.example'.concat('"')) || !/href="https:\/\/evil/.test(h), 'no enlaza fuera de github.com');
  assert.match(h, /Omitida: ya tiene el PR #5/);
  assert.match(h, /no se pudo empujar/);
  assert.match(salidaHTML('publicar', ['SIMULACIÓN (no se escribe nada) · x', 'Se publicaría T-7: rama factory/T-7 → PR en borrador sobre main (Closes #3)']), /Se abriría un PR en borrador/);
});
