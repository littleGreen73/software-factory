// Pruebas de la pestaña Estado: lectura del STATUS, auditoría técnica real, comparativa y partes de avance. Sin dependencias.
// Uso: node --test engine/tests/estado.test.js
import test, { before, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { createServer } from '../dashboard/server.js';
import { parseStatus, technicalAudit, compare, normPhase, listPartes } from '../dashboard/status-lib.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, '..', '..');
const TOKEN = 'tok';
let tmp, home, app, port;

// Estructura real del panel de estado (sintética: sin datos de ningún proyecto)
const STATUS = `# 📊 Panel de Control y Estado: Proyecto X

**Tipo:** proyecto propio · **Última actualización:** 01/01/2020 · detalle
**📅 DEADLINE FINAL:** sin fechas
**Fase Activa Actual:** 🔄 Fase 1: MVP
**Propuesta:** [[PROP-01-x]]

#### 🎯 Objetivos (ODD)
* **OBJ-1:** Primero
* **OBJ-2:** Segundo

#### ⏳ 1. Línea de Tiempo y Desglose Multi-Fase
| Fase / Módulo | Responsable | Estado | Progreso | Horas Invertidas / Estimadas | Deadline |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **Fase 0: Preparación** | Ana | ✅ | ██████████ (100%) | 6h / 6h | 01/10/2020 |
| **Fase 1: MVP** | Ana | 🔄 | ███░░░░░░░ (30%) | 3h / 10h | Sin fecha |
| **Fase 5a: Extra** | Ana | ⏳ | ░░░░░░░░░░ (0%) | 0h / 8,5h | Sin fecha |
| **🏁 Proyecto completo** | Ana | 🔄 | █░░░░░░░░░ (15%) | 9h / 24,5h | Sin fecha |

##### 📐 Specs
| Spec | RF | Fase | Estado | Aprobada |
| :--- | :--- | :--- | :--- | :--- |
| [[SPEC-001-a\\|SPEC-001]] · Alta | RF-01 | F0 | ✅ Aprobada | 01/01/2020 |

##### 🔍 Auditoría dual (20/10/2026)
| Fuente | Qué se ha comprobado | Resultado |
| :--- | :--- | :--- |
| **Git** | \`main\` limpio | ✅ |
| **Negocio** | Sin cambios de alcance | ✅ |

#### 🛑 3. Bloqueos Actuales
- Falta acceso al servidor de pruebas

#### 📌 Pendientes del usuario
- [ ] Enviar los datos de ejemplo
- [x] Firmar la propuesta

#### ⚠️ Riesgos abiertos
- Dependencia de un tercero
`;
const TEC = `# TEC-01

### F0 · Preparación (6 h · deadline 01/10/2020)

| ID | Tarea | Labels | h | Depende | RF | Entorno | Hecho cuando… |
| :--- | :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| T-001 | Uno | infra | 3 | — | RF-01 | W | ok |
| T-002 | Dos | infra | 3 | T-001 | RF-01 | W | ok |

### F1 · MVP (10 h · deadline 01/02/2020)

| ID | Tarea | Labels | h | Depende | RF | Entorno | Hecho cuando… |
| :--- | :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| T-101 | Tres | backend | 4 | — | RF-02 | W | ok |
| T-102 | Cuatro | backend | 6 | T-101 | RF-02 | W | ok |
`;

const git = (cwd, ...a) => execFileSync('git', ['-C', cwd, '-c', 'user.name=t', '-c', 'user.email=t@t', ...a], { stdio: ['ignore', 'pipe', 'ignore'] });
const w = (p, txt) => { fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, txt, 'utf8'); };
const V = (...p) => path.join(home, 'vault', ...p);

function request(method, url, { body, headers = {} } = {}) {
  return new Promise((resolve, reject) => {
    const data = body === undefined ? null : JSON.stringify(body);
    const req = http.request({ host: '127.0.0.1', port, path: url, method, headers: { ...(data ? { 'content-type': 'application/json', 'content-length': Buffer.byteLength(data) } : {}), ...headers } }, res => {
      const c = []; res.on('data', d => c.push(d));
      res.on('end', () => { const text = Buffer.concat(c).toString('utf8'); let json = null; try { json = JSON.parse(text); } catch {} resolve({ status: res.statusCode, json, text }); });
    });
    req.on('error', reject); if (data) req.write(data); req.end();
  });
}
const post = (u, b, h = { 'x-factory-token': TOKEN }) => request('POST', u, { body: { project: 'p', ...b }, headers: h });

before(async () => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-estado-'));
  home = path.join(tmp, 'proyecto');
  w(V('00_STATUS_CLIENTE.md'), STATUS);
  w(V('03_Arquitectura_y_Codigo', 'TEC-01-x-Planificacion.md'), TEC);
  for (const id of ['T-001-uno', 'T-002-dos', 'T-101-tres']) w(V('03_Arquitectura_y_Codigo', 'tasks', 'done', `${id}.md`), 'x');
  w(V('03_Arquitectura_y_Codigo', 'tasks', 'pending', 'T-102-cuatro.md'), 'x');
  const t = path.join(home, 'target');
  fs.mkdirSync(t, { recursive: true });
  git(t, 'init', '-q', '-b', 'main');
  for (const m of ['T-001: uno', 'T-002: dos', 'T-101: tres', 'T-999: huérfano']) { w(path.join(t, `${m.slice(0, 5)}.txt`), m); git(t, 'add', '-A'); git(t, 'commit', '-q', '-m', m); }
  const registryFile = path.join(tmp, 'projects.json');
  fs.writeFileSync(registryFile, JSON.stringify({ p: home }));
  app = createServer({ registryFile, token: TOKEN, guideDir: repo });
  port = await app.listen(0);
});
after(async () => { await app.close(); fs.rmSync(tmp, { recursive: true, force: true }); });

test('normPhase unifica los códigos de fase del STATUS y del TEC', () => {
  assert.equal(normPhase('Fase 1: MVP'), 'F1');
  assert.equal(normPhase('F1 · MVP'), 'F1');
  assert.equal(normPhase('Fase 5a: Extra'), 'F5a');
  assert.equal(normPhase('Proyecto completo'), null);
});

test('parseStatus lee cabecera, fases, horas con coma, total, specs, auditoría y secciones', () => {
  const s = parseStatus(STATUS);
  assert.equal(s.plantilla, false);
  assert.equal(s.tipo, 'proyecto propio');
  assert.equal(s.ultimaActualizacion, '2020-01-01');
  assert.match(s.faseActiva, /Fase 1: MVP/);
  assert.deepEqual(s.fases.map(f => f.codigo), ['F0', 'F1', 'F5a']);
  const f1 = s.fases[1];
  assert.equal(f1.pct, 30); assert.equal(f1.horasHechas, 3); assert.equal(f1.horasTotal, 10); assert.equal(f1.estado, 'active');
  assert.equal(s.fases[0].estado, 'done');
  assert.equal(s.fases[2].horasTotal, 8.5);
  assert.equal(s.total.pct, 15);
  assert.equal(s.specs.length, 1); assert.equal(s.specs[0].rf, 'RF-01');
  assert.equal(s.auditoria.fecha, '20/10/2026'); assert.equal(s.auditoria.filas.length, 2);
  assert.equal(s.objetivos.length, 2);
  assert.deepEqual(s.bloqueos.map(b => b.texto), ['Falta acceso al servidor de pruebas']);
  assert.deepEqual(s.pendientes.map(p => p.hecho), [false, true]);
  assert.equal(s.riesgos.length, 1);
});

test('parseStatus detecta la plantilla sin rellenar y no falla con ficheros vacíos o raros', () => {
  const tpl = fs.readFileSync(path.join(repo, 'template', 'vault', '00_STATUS_CLIENTE.md'), 'utf8');
  const s = parseStatus(tpl);
  assert.equal(s.plantilla, true);
  assert.ok(s.fases.length >= 1);
  for (const raw of ['', '# solo título', '| a | b |\n| - | - |\n| 1 | 2 |']) assert.doesNotThrow(() => parseStatus(raw));
});

test('auditoría técnica: tareas, horas del TEC y commits por fase', () => {
  const a = technicalAudit(home);
  assert.equal(a.origen, 'TEC');
  const f0 = a.fases.find(f => f.codigo === 'F0'), f1 = a.fases.find(f => f.codigo === 'F1');
  assert.deepEqual([f0.hechas, f0.total, f0.pct, f0.horasHechas, f0.horasTotal], [2, 2, 100, 6, 6]);
  assert.deepEqual([f1.hechas, f1.total, f1.pct, f1.horasHechas, f1.horasTotal], [1, 2, 50, 4, 10]);
  assert.deepEqual([a.global.hechas, a.global.total, a.global.pct], [3, 4, 75]);
  assert.equal(a.commits.total, 4);
  assert.ok(a.commits.ids['T-101']);
  assert.ok(a.incoherencias.some(i => /T-999.*no está en la cola/.test(i)));
  assert.equal(a.limpio, true);
});

test('comparativa: desvío de 20 puntos = aviso, STATUS desactualizado y deadline vencido', () => {
  const c = compare(parseStatus(STATUS), technicalAudit(home), new Date('2026-10-29'));
  const f1 = c.fases.find(f => f.codigo === 'F1');
  assert.equal(f1.desvio, 20); assert.equal(f1.nivel, 'warn');
  assert.equal(c.fases.find(f => f.codigo === 'F0').nivel, 'ok');
  assert.equal(c.fases.find(f => f.codigo === 'F5a').tecnico, null);
  assert.equal(c.desactualizado, true);
  assert.equal(c.semaforo.nivel, 'warn');
  const grande = parseStatus(STATUS.replace('███░░░░░░░ (30%)', '█░░░░░░░░░ (10%)'));
  assert.equal(compare(grande, technicalAudit(home)).semaforo.nivel, 'bad');
});

test('auditoría técnica: reutiliza las consultas git y las renueva al cambiar el repo', () => {
  const h3 = path.join(tmp, 'gitcache');
  w(path.join(h3, 'vault', '03_Arquitectura_y_Codigo', 'tasks', 'done', 'T-001-a.md'), 'x');
  const t = path.join(h3, 'target');
  fs.mkdirSync(t, { recursive: true });
  git(t, 'init', '-q', '-b', 'main');
  w(path.join(t, 'a.txt'), 'a'); git(t, 'add', '-A'); git(t, 'commit', '-q', '-m', 'T-001: a');
  assert.equal(technicalAudit(h3).commits.total, 1);
  const t0 = performance.now(); technicalAudit(h3); const cacheado = performance.now() - t0;
  assert.ok(cacheado < 200, `la segunda auditoría debería salir de caché (${Math.round(cacheado)} ms)`);
  w(path.join(t, 'b.txt'), 'b'); git(t, 'add', '-A'); git(t, 'commit', '-q', '-m', 'T-002: b');
  const a = technicalAudit(h3);
  assert.equal(a.commits.total, 2);
  assert.ok(a.commits.ids['T-002']);
  git(t, 'checkout', '-q', '-b', 'factory/T-003');
  w(path.join(t, 'c.txt'), 'c'); git(t, 'add', '-A'); git(t, 'commit', '-q', '-m', 'T-003: c');
  git(t, 'checkout', '-q', 'main');
  assert.deepEqual(technicalAudit(h3).ramasSinFusionar, ['factory/T-003']);
  w(path.join(t, 'd.txt'), 'd'); git(t, 'add', '-A');
  assert.equal(technicalAudit(h3).limpio, false);
});

test('sin TEC usa la cola como una fase', () => {
  const h2 = path.join(tmp, 'sintec');
  w(path.join(h2, 'vault', '03_Arquitectura_y_Codigo', 'tasks', 'done', 'T-001-a.md'), 'x');
  w(path.join(h2, 'vault', '03_Arquitectura_y_Codigo', 'tasks', 'pending', 'T-002-b.md'), 'x');
  const a = technicalAudit(h2);
  assert.equal(a.origen, 'cola');
  assert.deepEqual([a.fases[0].codigo, a.fases[0].hechas, a.fases[0].total, a.global.pct], ['COLA', 1, 2, 50]);
  assert.equal(technicalAudit(path.join(tmp, 'vacio')).fases.length, 0);
});

test('GET /api/estado devuelve el resumen para la franja', async () => {
  const r = await request('GET', '/api/estado?project=p');
  assert.equal(r.status, 200);
  assert.match(r.json.resumen.faseActiva, /Fase 1/);
  assert.equal(r.json.resumen.pct, 15); assert.equal(r.json.resumen.pctTecnico, 75);
  assert.equal(r.json.resumen.plantilla, false);
  assert.equal(r.json.resumen.horasTec.total, 16);
  assert.equal((await request('GET', '/api/estado?project=nope')).status, 404);
});

test('parte de avance: solo-añadir, numeración, foto técnica y validación', async () => {
  assert.equal((await post('/api/estado/parte', { notas: 'x' }, {})).status, 403);
  assert.equal((await post('/api/estado/parte', { notas: 'x' }, { 'x-factory-token': TOKEN, origin: 'http://evil.example' })).status, 403);
  assert.equal((await post('/api/estado/parte', {})).status, 400);
  assert.equal((await post('/api/estado/parte', { notas: 'x', horas: 500 })).status, 400);
  assert.equal((await post('/api/estado/parte', { notas: 'x', horas: 'mucho' })).status, 400);
  assert.equal((await post('/api/estado/parte', { notas: 'x', fase: 'F1; rm' })).status, 400);
  const a = await post('/api/estado/parte', { notas: 'Reunión: el cliente aprobó la spec 3', horas: 2.5, fase: 'F1' });
  assert.equal(a.status, 201);
  assert.match(a.json.creado, /partes\/\d{4}-\d{2}-\d{2}-parte\.md$/);
  const b = await post('/api/estado/parte', { notas: 'Segundo parte' });
  assert.match(b.json.creado, /-parte-2\.md$/);
  const txt = fs.readFileSync(path.join(home, a.json.creado), 'utf8');
  assert.match(txt, /^horas_anotadas: 2.5$/m); assert.match(txt, /^fase: F1$/m);
  assert.match(txt, /el cliente aprobó la spec 3/);
  assert.match(txt, /\| F1 \| 1\/2 \| 4h \/ 10h \| 50% \| 30% \| \+20 \|/);
  assert.match(txt, /## Cambios propuestos al STATUS/); assert.match(txt, /\| F1 \| 30% \| 50% \|/);
  assert.match(txt, /T-999 aparece en un commit/);
  assert.doesNotMatch(txt, /^\*\*Aplicado\*\*:/m);
});

test('los partes se listan, suman horas y se reconocen como aplicados', async () => {
  const lista = listPartes(V());
  assert.equal(lista.length, 2);
  assert.equal(lista.reduce((s, p) => s + p.horas, 0), 2.5);
  assert.ok(lista.every(p => p.aplicado === false));
  const first = path.join(V('03_Arquitectura_y_Codigo', 'partes'), lista[0].nombre);
  fs.appendFileSync(first, '\n**Aplicado**: 29/10/2026\n');
  const r = await request('GET', '/api/estado?project=p');
  await new Promise(res => setTimeout(res, 2100));            // la caché del servidor dura 2 s
  const r2 = await request('GET', '/api/estado?project=p');
  assert.equal(r2.json.partes.filter(p => p.aplicado).length, 1);
  assert.equal(r2.json.resumen.partesSinAplicar, 1);
  assert.ok(r.json.partes.length === 2);
});
