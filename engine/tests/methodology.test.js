import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { confirmTaskDiscard } from '../dashboard/ui.js';
import { designHTML, designStates } from '../dashboard/design.js';
import { destino } from '../dashboard/nav.js';
import { OBJ, inPhase, objetosHTML } from '../dashboard/objetos.js';

const text = relative => fs.readFileSync(new URL('../../' + relative, import.meta.url), 'utf8');

test('ODD and BDD contracts preserve phase outcomes and single-line FR/SC parsing', () => {
  const req = text('template/vault/02_Requisitos_y_Consultoria/REQ-F1-01_PLANTILLA_REQUISITOS.md');
  assert.match(req, /Resultado de negocio esperado/);
  assert.match(req, /Indicador y criterio de éxito/);
  assert.match(req, /Cómo y cuándo verificarlo/);
  const spec = text('template/vault/02_Requisitos_y_Consultoria/SPEC-01_PLANTILLA_ESPECIFICACIONES.md');
  const scenarios = [...spec.matchAll(/^\d+\. \*\*(EA-\d+)\*\*.*$/gm)];
  assert.ok(scenarios.length >= 4);
  assert.equal(new Set(scenarios.map(m => m[1])).size, scenarios.length);
  for (const [line] of scenarios) {
    assert.match(line, /FR-\d+/);
    for (const word of ['Dado', 'Cuando', 'Entonces']) assert.ok(line.includes(`**${word}**`));
  }
  assert.match(spec, /^- \*\*FR-001\*\*:/m);
  assert.match(spec, /^- \*\*SC-001\*\*:/m);
  assert.match(text('template/vault/prompts/req_analisis.md'), /REQ-Fn-NN/);
  assert.match(text('template/vault/prompts/spec_revision.md'), /EA-NNN/);
  const builder = text('engine/prompts/builder.md');
  assert.match(builder, /^<!-- prompt-version: 1\.1\.0 -->/);
  assert.match(builder, /tests antes de implementar/);
  assert.match(builder, /rojo y verde/);
  assert.match(builder, /BLOQUEADO/);
  assert.match(text('engine/prompts/CHANGELOG.md'), /Builder 1\.1\.0/);
});

test('discard confirmation: cancel, blank, overlong and declined never authorize writes', () => {
  let confirmed = 0;
  const dialogs = { prompt: () => null, confirm: () => { confirmed++; return true; } };
  assert.equal(confirmTaskDiscard(['T-1'], undefined, dialogs), null);
  assert.equal(confirmed, 0);
  assert.throws(() => confirmTaskDiscard(['T-1'], ' \n ', dialogs), /motivo/);
  assert.throws(() => confirmTaskDiscard(['T-1'], 'x'.repeat(201), dialogs), /motivo/);
  assert.equal(confirmed, 0);
  assert.equal(confirmTaskDiscard(['T-1'], 'fuera de alcance', { confirm: () => false }), null);
  assert.equal(confirmTaskDiscard(['T-1', 'T-2'], ' cambio\n de alcance ', { confirm: message => {
    assert.match(message, /T-1, T-2/);
    assert.match(message, /fase abierta/);
    assert.match(message, /no demuestra/);
    return true;
  } }), 'cambio  de alcance');
});

test('Design selector and chips carry phase; object counters and batch scope exclude other phases', () => {
  const stages = Object.fromEntries(['propuesta', 'wiki', 'requisitos', 'specs', 'arquitectura', 'backlog'].map(k => [k, { estado: 'empty', resumen: k }]));
  const d = { fase: 'F1', fases: [{ codigo: 'F0', nombre: 'Base' }, { codigo: 'F1', nombre: 'MVP' }],
    stages, siguiente: 'requisitos', docs: { propuestas: [], inputs: [], reqs: [], specs: [], tec: [], wiki: {}, dudas: 0 },
    cola: { pendientes: 1, hechas: 0, bloqueadas: 0 }, handoff: [] };
  const html = designHTML(d);
  assert.match(html, /value="F1" selected/);
  assert.match(html, /data-go="tareas" data-filtro="En cola" data-fase="F1"/);
  assert.equal(designStates(d)[2], 'empty');
  assert.equal(destino({ go: 'tareas', fase: 'SIN-FASE' }).fase, 'SIN-FASE');
  assert.equal(destino({ go: 'tareas', fase: 'F1A' }).fase, 'F1a');
  try {
    OBJ.fase = 'F1';
    OBJ.filtro.tareas = 'En cola';
    const task = fase => ({ id: `T-${fase === 'F0' ? '1' : '2'}`, titulo: 'Task', fase, etapa: 'En cola', origen: 'TEC', rf: [], costeUSD: 0 });
    const data = { tareas: [task('F0'), task('F1')], specs: [], fases: [], pathTarea: ['En cola', 'Hecha'] };
    assert.deepEqual(data.tareas.filter(inPhase).map(t => t.id), ['T-2']);
    const table = objetosHTML('tareas', data);
    assert.match(table, /Devolver todas al backlog \(1\)/);
    assert.doesNotMatch(table, /data-obj="task:T-1"/);
    OBJ.fase = 'SIN-FASE';
    assert.equal(inPhase({ fase: null }), true);
    assert.equal(inPhase({ fase: 'F1' }), false);
  } finally { OBJ.fase = ''; OBJ.filtro.tareas = 'todas'; }
});

test('planTexto resume el plan masivo con aplicadas, omitidas y huella', async () => {
  const { planTexto } = await import('../dashboard/ui.js');
  const t = planTexto({ op: 'descartar', motivo: 'fuera', planHash: 'abcdef0123456789', efectos: { descartadas: [{ id: 'T-1' }, { id: 'T-2' }], omitidas: [{ id: 'T-3', motivo: 'ya está hecha' }] } });
  assert.match(t, /Descartar \(motivo: fuera\)/); assert.match(t, /Se aplicará a 2: T-1, T-2/); assert.match(t, /T-3: ya está hecha/); assert.match(t, /abcdef012345…/);
  assert.match(planTexto({ op: 'handoff', planHash: 'x', efectos: { creadas: ['vault/03/tasks/pending/T-9-x.md'], omitidas: [] } }), /Enviar a Desarrollo[\s\S]*T-9-x/);
});