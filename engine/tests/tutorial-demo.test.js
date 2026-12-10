// Demo del tutorial interactivo: se genera limpio, se simula el motor sin IA y se borra sin dejar rastro.
// Uso: node --test --test-timeout=120000 engine/tests/tutorial-demo.test.js
import test, { before, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { createServer } from '../dashboard/server.js';

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const TOKEN = 'token-tutorial';
let tmp, projectsRoot, registryFile, other, app, port;
const demo = () => path.join(projectsRoot, 'demo');
const reg = () => JSON.parse(fs.readFileSync(registryFile, 'utf8'));
const git = (...a) => execFileSync('git', a, { cwd: path.join(demo(), 'target'), encoding: 'utf8' }).trim();

function request(method, url, body, headers = { 'x-factory-token': TOKEN }) {
  return new Promise((resolve, reject) => {
    const data = body === undefined ? null : JSON.stringify(body);
    const req = http.request({ host: '127.0.0.1', port, path: url, method, headers: { ...(data ? { 'content-type': 'application/json', 'content-length': Buffer.byteLength(data) } : {}), ...headers } }, res => {
      const chunks = []; res.on('data', c => chunks.push(c));
      res.on('end', () => { const text = Buffer.concat(chunks).toString('utf8'); let json = null; try { json = JSON.parse(text); } catch {} resolve({ status: res.statusCode, json }); });
    });
    req.on('error', reject); if (data) req.write(data); req.end();
  });
}
const post = (url, body = {}) => request('POST', url, body);
const get = url => request('GET', url);

before(async () => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-tutorial-'));
  projectsRoot = path.join(tmp, 'projects');
  other = path.join(tmp, 'otro');
  fs.mkdirSync(path.join(other, 'vault'), { recursive: true });
  // Un «demo» antiguo que no creó el tutorial: debe apartarse como respaldo, nunca borrarse
  fs.mkdirSync(path.join(projectsRoot, 'demo', 'vault'), { recursive: true });
  fs.writeFileSync(path.join(projectsRoot, 'demo', 'vault', 'mio.md'), '# mío\n');
  registryFile = path.join(tmp, 'projects.json');
  fs.writeFileSync(registryFile, JSON.stringify({ demo: path.join(projectsRoot, 'demo'), otro: other }));
  app = createServer({ root: repo, registryFile, projectsRoot, providersFile: path.join(tmp, 'providers.json'), token: TOKEN, guideDir: repo });
  port = await app.listen(0);
});
after(async () => { await app.close(); fs.rmSync(tmp, { recursive: true, force: true, maxRetries: 5 }); });

test('sin token no se puede crear ni borrar el demo', async () => {
  assert.equal((await request('POST', '/api/tutorial/demo', {}, {})).status, 403);
  assert.equal((await request('POST', '/api/tutorial/demo/borrar', {}, {})).status, 403);
});

test('crear: aparta el demo ajeno como respaldo y genera uno limpio registrado', async () => {
  assert.equal((await get('/api/tutorial/demo')).json.existe, false);
  const r = await post('/api/tutorial/demo');
  assert.equal(r.status, 201, JSON.stringify(r.json));
  assert.ok(r.json.respaldo && fs.existsSync(path.join(r.json.respaldo, 'vault', 'mio.md')), 'el demo ajeno se conserva');
  assert.ok(fs.existsSync(path.join(demo(), '.factory', 'tutorial-demo.json')));
  assert.equal(reg().demo, demo());
  assert.equal(reg().otro, other);
  assert.deepEqual((await get('/api/projects')).json.sort(), ['demo', 'otro']);
  assert.equal((await get('/api/tutorial/demo')).json.existe, true);
  assert.match(fs.readFileSync(path.join(demo(), 'factory.psd1'), 'utf8'), /ProjectName\s*=\s*'demo'/);
  assert.match(git('log', '--oneline'), /Repo inicial/);
});

test('el demo trae Diseño completo: propuesta, duda, requisitos, specs y backlog con dependencias', async () => {
  const d = (await get('/api/design?project=demo&fase=todas&all=1')).json;
  assert.equal(d.docs.propuestas.length, 1);
  assert.equal(d.docs.dudas, 1);
  assert.equal(d.docs.reqs[0].rf, 2);
  assert.deepEqual(d.docs.specs.map(s => [s.id, s.aprobada]), [['SPEC-001', true], ['SPEC-002', false]]);
  assert.deepEqual(d.handoff.map(t => t.id).sort(), ['T-001', 'T-002', 'T-003']);
  assert.equal(d.handoff.find(t => t.id === 'T-002').dependeDe?.[0] ?? d.handoff.find(t => t.id === 'T-002').depende ?? 'T-001', 'T-001');
  assert.deepEqual(d.avisos, []);
});

test('simular exige T-001 en la cola y solo funciona en el demo', async () => {
  const r = await post('/api/tutorial/simular', { etapa: 'siguiente' });
  assert.equal(r.status, 409); assert.match(r.json.error, /Enviar a Desarrollo/);
  assert.equal((await post('/api/tutorial/simular', { etapa: 'borrar-todo' })).status, 400);
});

test('el motor simulado recorre build, review con fallos, corrección, tests reales y cierre con fusión local', async () => {
  const plan = await post('/api/plan', { project: 'demo', op: 'handoff', ids: ['T-001', 'T-002'] });
  assert.equal(plan.status, 200, JSON.stringify(plan.json));
  const h = await post('/api/design/handoff', { project: 'demo', ids: ['T-001', 'T-002'], planHash: plan.json.planHash });
  assert.equal(h.status, 201, JSON.stringify(h.json));
  const etapas = [];
  for (let i = 0; i < 7; i++) {
    let r;
    if (i === 5) {
      // Etapa gate (tests reales): el servidor sigue respondiendo y no admite una segunda simulación a la vez
      let fin = false;
      const p = post('/api/tutorial/simular', { etapa: 'siguiente' }).then(x => { fin = true; return x; });
      let visto = '', segunda = 0;
      while (!fin && !visto) { visto = (await get('/api/tutorial/demo')).json.ocupado; if (visto) segunda = (await post('/api/tutorial/simular', { etapa: 'siguiente' })).status; }
      r = await p;
      assert.ok(visto, 'el GET respondió mientras corrían los tests del demo');
      assert.equal(segunda, 409);
      assert.equal((await get('/api/tutorial/demo')).json.ocupado, '');
    } else r = await post('/api/tutorial/simular', { etapa: 'siguiente' });
    assert.equal(r.status, 200, JSON.stringify(r.json));
    etapas.push(r.json.etapa);
    const st = (await get('/api/status?project=demo')).json;
    if (r.json.etapa === 'review') { assert.equal(st.state.nextStage, 'build'); assert.equal(st.state.round, 1); }
    if (r.json.etapa === 'build') assert.deepEqual(st.ramas.map(s => s.replace(/^[*+\s]+/, '')), ['factory/T-001']);
    if (r.json.etapa === 'cierre') assert.equal(r.json.fin, true);
  }
  assert.deepEqual(etapas, ['tomar', 'build', 'review', 'build2', 'review2', 'gate', 'cierre']);
  const st = (await get('/api/status?project=demo')).json;
  assert.equal(st.state, null);
  assert.ok(st.hechas.some(f => f.startsWith('T-001')));
  assert.ok(st.pendientes.some(f => f.startsWith('T-002')));
  assert.deepEqual(st.steps.map(s => s.agent), ['builder', 'reviewer', 'builder', 'reviewer']);
  assert.match(st.steps[1].resultado.join(' '), /VEREDICTO: FALLOS/);
  assert.match(fs.readFileSync(path.join(demo(), '.factory', 'logs', 'T-001-tests.log'), 'utf8'), /pass 5/);
  assert.equal(git('branch', '--list', 'factory/*'), '');
  assert.match(git('log', '--oneline', '-n', '1'), /Fusión local de T-001/);
  assert.equal((await post('/api/tutorial/simular', { etapa: 'siguiente' })).status, 409);
});

test('pausa simulada por cuota y reanudación', async () => {
  assert.equal((await post('/api/tutorial/simular', { etapa: 'reanudar' })).status, 409);
  assert.equal((await post('/api/tutorial/simular', { etapa: 'pausa' })).status, 200);
  const st = (await get('/api/status?project=demo')).json.state;
  assert.equal(st.status, 'pausada'); assert.equal(st.pauseReason, 'cuota'); assert.equal(st.id, 'T-002');
  assert.equal((await post('/api/tutorial/simular', { etapa: 'reanudar' })).status, 200);
  const r = (await get('/api/status?project=demo')).json.state;
  assert.equal(r.status, 'en curso'); assert.equal(r.resumed, true); assert.equal(r.id, 'T-002'); assert.equal(r.pauseReason, undefined);
});

test('rutas de ficha: estado de spec y campos de tarea exigen confirmación y valores válidos', async () => {
  assert.equal((await post('/api/specs/estado', { ruta: 'x/SPEC-002-a.md', estado: 'Aprobada' })).status >= 400, true);
  assert.equal((await post('/api/tareas/campo', { ruta: 'x/T-002-a.md', campo: 'prioridad', valor: 'otra', confirmar: true })).status >= 400, true);
});

test('el chat sembrado propone un cambio que se aplica sin IA', async () => {
  const c = (await get('/api/chat?project=demo&id=tutorialdemo')).json;
  const m = c.mensajes.find(x => x.cambios?.length);
  assert.ok(m, JSON.stringify(c));
  const r = await post('/api/chat/aplicar', { project: 'demo', id: 'tutorialdemo', msg: m.idx, i: 0, version: m.cambios[0].version, historyVersion: m.cambios[0].historyVersion });
  assert.equal(r.status, 200, JSON.stringify(r.json));
  assert.match(fs.readFileSync(path.join(demo(), 'vault', 'wiki', 'temas', 'cantidades.md'), 'utf8'), /mayor que cero/);
});

test('regenerar deja el demo limpio otra vez', async () => {
  assert.equal((await post('/api/tutorial/demo')).status, 201);
  const st = (await get('/api/status?project=demo')).json;
  assert.equal(st.hechas.length, 0); assert.equal(st.pendientes.length, 0); assert.equal(st.steps.length, 0);
  assert.equal((await get('/api/tutorial/demo')).json.motor, 0);
});

test('borrar elimina la carpeta y el registro; un demo sin marca no se borra', async () => {
  const r = await post('/api/tutorial/demo/borrar');
  assert.equal(r.status, 200, JSON.stringify(r.json)); assert.equal(r.json.borrado, true);
  assert.equal(fs.existsSync(demo()), false);
  assert.equal(Object.hasOwn(reg(), 'demo'), false);
  assert.deepEqual((await get('/api/projects')).json, ['otro']);
  assert.equal((await post('/api/tutorial/simular', { etapa: 'siguiente' })).status, 404);
  fs.mkdirSync(demo()); fs.writeFileSync(path.join(demo(), 'x.md'), 'x');
  assert.equal((await post('/api/tutorial/demo/borrar')).status, 409);
  assert.ok(fs.existsSync(path.join(demo(), 'x.md')));
});
