// Pruebas de la trazabilidad por fase: Fase → RF → Spec → FR → Tarea, y sus huecos. Sin dependencias.
// Uso: node --test engine/tests/traza.test.js
import test, { before, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import { createServer } from '../dashboard/server.js';
import { traceability } from '../dashboard/status-lib.js';

let tmp, home, app, port;
const V = (...p) => path.join(home, 'vault', ...p);
const w = (p, txt) => { fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, txt, 'utf8'); };
const spec = (n, titulo, { estado = 'Aprobada (01/01/2026)', rf = 'RF-01', fase = 'F0 · Base', frs = ['FR-001'], origen = 'reunión' } = {}) =>
  `# SPEC-${n} · ${titulo}\n\n**Creada**: 01/01/2026\n**Estado**: ${estado}\n**Fase**: ${fase}\n**Requisito**: ${rf}\n**Origen**: ${origen}\n\n${frs.map(f => `- **${f}**: algo`).join('\n')}\n`;

const REQ = `# REQ-01

### RF-01 · Matrícula de alumnos
### RF-02 · Libro de notas
- **RF-03** Avisos a familias

| RF | Spec |
| :--- | :--- |
| RF-01 | SPEC-001 |
`;
const TEC = `# TEC-01

### F0 · Base (6 h · deadline 01/10/2026)

| ID | Tarea | Labels | h | Depende | RF | Entorno | Hecho cuando… |
| :--- | :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| T-001 | Alta | backend | 3 | — | SPEC-001/FR-001 | W | ok |
| T-002 | Alta bis | backend | 3 | T-001 | SPEC-001/FR-001 | W | ok |
| T-102 | Mal puesta | backend | 2 | — | SPEC-003/FR-001 | W | ok |

### F1 · MVP (10 h · deadline 01/02/2027)

| ID | Tarea | Labels | h | Depende | RF | Entorno | Hecho cuando… |
| :--- | :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| T-101 | Notas | backend | 4 | — | SPEC-002/FR-001 | W | ok |
| T-103 | Suelta | backend | 1 | — | — | W | ok |
| T-104 | Fantasma | backend | 1 | — | SPEC-099/FR-001 | W | ok |
| T-105 | FR roto | backend | 1 | — | SPEC-002/FR-009 | W | ok |
| T-106 | Solo RF | backend | 1 | — | RF-02 | W | ok |
`;

function request(url) {
  return new Promise((resolve, reject) => http.get({ host: '127.0.0.1', port, path: url }, res => {
    const c = []; res.on('data', d => c.push(d)); res.on('end', () => resolve({ status: res.statusCode, json: JSON.parse(Buffer.concat(c).toString('utf8')) }));
  }).on('error', reject));
}

before(async () => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-traza-'));
  home = path.join(tmp, 'proyecto');
  w(V('02_Requisitos_y_Consultoria', 'REQ-01-x-Requisitos.md'), REQ);
  const sp = V('02_Requisitos_y_Consultoria', 'specs');
  w(path.join(sp, 'SPEC-001-alta.md'), spec('001', 'Alta', { frs: ['FR-001', 'FR-002'] }));
  w(path.join(sp, 'SPEC-002-notas.md'), spec('002', 'Notas', { estado: 'Borrador', rf: 'RF-02', fase: 'F1 · MVP' }));
  w(path.join(sp, 'SPEC-003-suelta.md'), spec('003', 'Suelta', { rf: 'sin RF', fase: 'F1 · MVP' }));
  w(path.join(sp, 'SPEC-004-auto.md'), spec('004', 'Autogenerada', { rf: 'sin RF', origen: 'tarea [[T-009-x]]' }));
  w(path.join(sp, 'SPEC-005-huerfana.md'), spec('005', 'Huérfana', { rf: 'RF-09', fase: '' }).replace(/^\*\*Fase\*\*:.*\n/m, ''));
  w(V('03_Arquitectura_y_Codigo', 'TEC-01-x-Planificacion.md'), TEC);
  const t = V('03_Arquitectura_y_Codigo', 'tasks');
  for (const id of ['T-001-alta', 'T-002-alta-bis']) w(path.join(t, 'done', `${id}.md`), 'x');
  w(path.join(t, 'pending', 'T-101-notas.md'), 'x');
  w(path.join(t, 'pending', 'T-201-extra.md'), '---\nid: T-201\ntitulo: "Extra manual"\nspec: SPEC-001\n---\n');
  const registryFile = path.join(tmp, 'projects.json');
  fs.writeFileSync(registryFile, JSON.stringify({ p: home }));
  app = createServer({ registryFile, token: 't' });
  port = await app.listen(0);
});
after(async () => { await app.close(); fs.rmSync(tmp, { recursive: true, force: true }); });

const huecos = z => z.huecos.map(h => `${h.tipo}:${h.ref}`);

test('requisitos: se leen del REQ por su definición y no por la tabla de índice', () => {
  const z = traceability(home);
  assert.deepEqual(z.rf.map(r => r.id), ['RF-01', 'RF-02', 'RF-03']);
  assert.equal(z.rf[0].titulo, 'Matrícula de alumnos');
  assert.equal(z.rf[2].titulo, 'Avisos a familias');
  assert.deepEqual(z.rf[0].specs, ['SPEC-001']);
});

test('fases: RF, specs (aprobadas) y tareas (hechas) por fase', () => {
  const z = traceability(home);
  const f0 = z.fases.find(f => f.codigo === 'F0'), f1 = z.fases.find(f => f.codigo === 'F1');
  assert.deepEqual(f0.rf, ['RF-01']);
  assert.deepEqual([f0.specs.total, f0.specs.aprobadas], [1, 1]);
  assert.deepEqual([f0.tareas.total, f0.tareas.hechas], [4, 2]);          // T-001 y T-002 (hechas), T-102 mal puesta y T-201 (solo en la cola, hereda F0 de su spec)
  assert.deepEqual(f1.rf, ['RF-02']);                                     // SPEC-003 no declara RF
  assert.deepEqual([f1.specs.total, f1.specs.aprobadas], [2, 1]);         // SPEC-002 borrador y SPEC-003 aprobada
  assert.equal(f1.tareas.total, 5);                                       // T-101, T-103, T-104, T-105 y T-106
});

test('las tareas solo de la cola (con spec:) cuentan en la spec y heredan su fase', () => {
  const z = traceability(home);
  const t = z.tareas.find(x => x.id === 'T-201');
  assert.equal(t.origen, 'cola'); assert.equal(t.fase, 'F0'); assert.equal(t.cola, 'pending');
  assert.ok(z.specs.find(s => s.id === 'SPEC-001').tareas.some(x => x.id === 'T-201'));
});

test('las specs autogeneradas por la factory se cuentan aparte y no generan huecos', () => {
  const z = traceability(home);
  assert.equal(z.autogeneradas, 1);
  assert.ok(!huecos(z).some(h => h.endsWith('SPEC-004')));
  assert.equal(z.resumen.specs, 4);
});

test('huecos: cada tipo se detecta con su nivel', () => {
  const z = traceability(home);
  const h = huecos(z);
  assert.ok(h.includes('rf-sin-spec:RF-03'));
  assert.ok(h.includes('spec-sin-rf:SPEC-003'));
  assert.ok(h.includes('rf-inexistente:SPEC-005'));
  assert.ok(h.includes('spec-sin-fase:SPEC-005'));
  assert.ok(h.includes('tarea-fase-distinta:T-102'));
  assert.ok(h.includes('tarea-sin-rf:T-103'));
  assert.ok(h.includes('spec-inexistente:T-104'));
  assert.ok(h.includes('fr-inexistente:T-105'));
  assert.ok(h.includes('tarea-sin-spec:T-106'));
  assert.ok(h.includes('fr-sin-tarea:SPEC-001'));
  assert.ok(h.includes('spec-sin-tareas:SPEC-005'), 'una spec aprobada sin tareas se señala');
  assert.equal(z.huecos.find(x => x.tipo === 'spec-inexistente').nivel, 'bad');
  assert.equal(z.huecos.find(x => x.tipo === 'fr-sin-tarea').nivel, 'info');
});

test('los huecos salen ordenados de más a menos grave', () => {
  const orden = { bad: 0, warn: 1, info: 2 };
  const n = traceability(home).huecos.map(h => orden[h.nivel]);
  assert.deepEqual(n, [...n].sort((a, b) => a - b));
});

test('un FR cubierto no aparece como hueco y una spec sin tareas aprobada sí', () => {
  const sp = V('02_Requisitos_y_Consultoria', 'specs');
  w(path.join(sp, 'SPEC-006-sola.md'), spec('006', 'Sola', { rf: 'RF-03', fase: 'F1 · MVP' }));
  const z = traceability(home);
  assert.ok(huecos(z).includes('spec-sin-tareas:SPEC-006'));
  assert.ok(!huecos(z).includes('rf-sin-spec:RF-03'));                    // ahora RF-03 ya tiene spec
  fs.rmSync(path.join(sp, 'SPEC-006-sola.md'));
});

test('proyecto vacío: sin errores', () => {
  const z = traceability(path.join(tmp, 'no-existe'));
  assert.deepEqual([z.fases.length, z.huecos.length, z.rf.length], [0, 0, 0]);
});

test('GET /api/estado incluye la trazabilidad y el número de huecos en el resumen', async () => {
  const r = await request('/api/estado?project=p');
  assert.equal(r.status, 200);
  assert.ok(r.json.traza.fases.length >= 2);
  assert.equal(r.json.resumen.huecos, r.json.traza.huecos.length);
});
