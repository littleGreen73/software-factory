import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { confirmTaskDiscard } from '../dashboard/ui.js';
import { designHTML, designCabeceraHTML, designStates } from '../dashboard/design.js';
import { destino } from '../dashboard/nav.js';
import { OBJ, inPhase, objetosHTML, paginar, POR_PAGINA } from '../dashboard/objetos.js';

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
  assert.match(builder, /^<!-- prompt-version: 1\.[23]\.\d+ -->/); assert.match(builder, /FICHEROS:/);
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
  const html = designCabeceraHTML(d) + designHTML(d);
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
test('hallazgosHTML: resumen, confirmados primero, escape y prompts del reviewer/verificador', async () => {
  const { hallazgosHTML, hallazgosResumen } = await import('../dashboard/ui.js');
  const h = { reportados: 3, unicos: 2, confirmados: 1, refutados: 1, verificado: true, veredicto: 'FALLOS', veredictoReviewer: 'OK', ronda: 2, lista: [
    { severidad: 'blocker', confianza: 90, ubicacion: 'b.js', defecto: 'refutado', estado: 'refutado', motivo: 'hay test' },
    { severidad: 'blocker', confianza: 95, ubicacion: 'a.js:1', defecto: '<script>', evidencia: 'e', arreglo: 'f', estado: 'confirmado' }] };
  assert.equal(hallazgosResumen(h), '3 reportados → 2 únicos → 1 confirmados (1 refutados)');
  const html = hallazgosHTML(h);
  assert.ok(html.indexOf('a.js:1') < html.indexOf('b.js'), 'confirmados primero');
  assert.match(html, /&lt;script&gt;/); assert.doesNotMatch(html, /<script>/);
  assert.match(html, /el reviewer dijo OK/); assert.match(html, /Verificador: hay test/);
  assert.equal(hallazgosHTML(null), '');
  const rev = text('engine/prompts/reviewer.md'), ver = text('engine/prompts/verifier.md');
  assert.match(rev, /prompt-version: 1\.1\.[1-9]/); assert.match(rev, /HALLAZGO: <severidad> \| <confianza/);
  assert.match(rev, /## Independencia/); assert.doesNotMatch(rev, /git log/);
  assert.match(rev, /^`VEREDICTO: OK` o `VEREDICTO: FALLOS`$/m);
  assert.match(ver, /el hallazgo es falso/); assert.match(ver, /VERIFICACION: HECHA/);
  assert.match(text('engine/prompts/CHANGELOG.md'), /Reviewer 1\.1\.0/);
});

test('paginación de Specs/Tareas: 50 por página, corrige la página fuera de rango y pinta el pie', () => {
  const xs = Array.from({ length: 120 }, (_, i) => i);
  assert.equal(POR_PAGINA, 50);
  const p1 = paginar(xs, 1); assert.equal(p1.items.length, 50); assert.equal(p1.paginas, 3); assert.equal(p1.desde, 1); assert.equal(p1.hasta, 50);
  const p3 = paginar(xs, 3); assert.equal(p3.items.length, 20); assert.equal(p3.hasta, 120);
  assert.equal(paginar(xs, 9).pagina, 3); assert.equal(paginar(xs, 0).pagina, 1); assert.equal(paginar([], 4).pagina, 1); assert.equal(paginar([], 1).desde, 0);
  const tareas = Array.from({ length: 60 }, (_, i) => ({ id: `T-${String(i + 1).padStart(3, '0')}`, titulo: `t${i}`, etapa: 'En cola', fase: '', specs: [] }));
  const prev = { ...OBJ, filtro: { ...OBJ.filtro }, pagina: { ...OBJ.pagina } };
  try {
    Object.assign(OBJ, { fase: '', q: '', agrupar: false, filtro: { specs: 'todas', tareas: 'todas' }, pagina: { specs: 1, tareas: 2 } });
    const h = objetosHTML('tareas', { tareas, specs: [], fases: [], pathTarea: ['En cola', 'Hecha'] });
    assert.match(h, /51–60 de 60 · página 2 de 2/); assert.match(h, /data-obj="task:T-051"/); assert.doesNotMatch(h, /data-obj="task:T-001"/);
    assert.match(h, /data-opagina="1"/);
  } finally { Object.assign(OBJ, prev); }
});

test('paginación recibida del servidor conserva totales/filtros y Diseño expone páginas por colección', () => {
  const prev = { filtro: { ...OBJ.filtro }, fase: OBJ.fase, q: OBJ.q, pagina: { ...OBJ.pagina } };
  try {
    OBJ.filtro.tareas = 'En cola'; OBJ.fase = ''; OBJ.q = ''; OBJ.pagina.tareas = 1;
    const tareas = Array.from({ length: 10 }, (_, i) => ({ id: `T-${i + 1}`, titulo: `Task ${i + 1}`, fase: 'F1', etapa: 'En cola', rf: [], costeUSD: 0 }));
    const html = objetosHTML('tareas', {
      tareas, specs: [], fases: [], pathTarea: ['En cola', 'Hecha'],
      paginacion: { items: tareas, page: 2, pagina: 2, pages: 3, paginas: 3, desde: 51, hasta: 100, total: 120, baseTotal: 125, filtros: { todas: 120, 'En cola': 100 }, acciones: {} },
    });
    assert.match(html, /51–100 de 120 · página 2 de 3/);
    assert.match(html, />En cola <span class="n">100<\/span>/);

    const docs = (n, prefix) => Array.from({ length: n }, (_, i) => ({ nombre: `${prefix}-${i + 1}.md`, titulo: `${prefix} ${i + 1}`, ruta: `02/${prefix}-${i + 1}.md` }));
    const stages = Object.fromEntries(['propuesta', 'wiki', 'requisitos', 'specs', 'arquitectura', 'backlog'].map(k => [k, { estado: 'empty', resumen: k }]));
    const design = designHTML({
      fase: 'todas', fases: [], stages, siguiente: 'propuesta',
      docs: { propuestas: docs(50, 'PROP'), inputs: [], inputsTotal: 0, reqs: docs(50, 'REQ'), specs: docs(50, 'SPEC'), tec: [], tecDocs: [], wiki: {}, dudas: 0 },
      cola: { pendientes: 0, hechas: 0, bloqueadas: 0 }, handoff: [], handoffTotal: 0,
      paginacion: { propuestas: { page: 1, pages: 2, desde: 1, hasta: 50, total: 51 }, reqs: { page: 1, pages: 1 }, specs: { page: 1, pages: 1 }, tecDocs: { page: 1, pages: 1 }, inputs: { page: 1, pages: 1 } },
    });
    assert.match(design, /data-dpage="propuestas" data-page="2"/);
    assert.match(design, /1–50 de 51 · página 1 de 2/);
    assert.match(design, /REQ 50/);
  } finally { Object.assign(OBJ, prev); }
});