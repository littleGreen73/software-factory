// Pruebas del servidor del dashboard (Diseño, escrituras solo-añadir, seguridad, guía). Sin dependencias.
// Uso: node --test engine/tests/server.test.js
import test, { before, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import { fileURLToPath } from 'node:url';
import { createServer } from '../dashboard/server.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, '..', '..');
const TOKEN = 'token-de-prueba';
let tmp, home, app, port, providersFile;

const vaultPath = (...p) => path.join(home, 'vault', ...p);
const exists = (...p) => fs.existsSync(vaultPath(...p));
const read = (...p) => fs.readFileSync(vaultPath(...p), 'utf8');

function request(method, url, { body, headers = {} } = {}) {
  return new Promise((resolve, reject) => {
    const data = body === undefined ? null : JSON.stringify(body);
    const req = http.request({ host: '127.0.0.1', port, path: url, method, headers: {
      ...(data ? { 'content-type': 'application/json', 'content-length': Buffer.byteLength(data) } : {}), ...headers } }, res => {
      const chunks = [];
      res.on('data', c => chunks.push(c));
      res.on('end', () => {
        const text = Buffer.concat(chunks).toString('utf8');
        let json = null; try { json = JSON.parse(text); } catch {}
        resolve({ status: res.statusCode, text, json });
      });
    });
    req.on('error', reject);
    if (data) req.write(data);
    req.end();
  });
}
const post = (url, body, headers = { 'x-factory-token': TOKEN }) => request('POST', url, { body: { project: 'p', ...body }, headers });
const get = url => request('GET', url);
const postPlan = async (url, body) => { const p = await post('/api/plan', { ...body, op: url.split('/').pop() }); assert.equal(p.status, 200); return post(url, { ...body, planHash: p.json.planHash }); };

before(async () => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-server-'));
  home = path.join(tmp, 'proyecto');
  fs.mkdirSync(home, { recursive: true });
  fs.cpSync(path.join(repo, 'template', 'vault'), path.join(home, 'vault'), { recursive: true });
  const registryFile = path.join(tmp, 'projects.json');
  fs.writeFileSync(registryFile, JSON.stringify({ p: home }));
  providersFile = path.join(tmp, 'providers.json');
  app = createServer({ registryFile, providersFile, token: TOKEN, guideDir: repo });
  port = await app.listen(Number(process.env.FACTORY_TEST_PORT) || 0);
});
after(async () => { await app.close(); fs.rmSync(tmp, { recursive: true, force: true }); });

test('Diseño sobre la plantilla vacía: todo vacío y la siguiente acción es la propuesta', async () => {
  const r = await get('/api/design?project=p');
  assert.equal(r.status, 200);
  assert.equal(r.json.siguiente, 'propuesta');
  for (const k of ['propuesta', 'wiki', 'requisitos', 'specs', 'arquitectura', 'backlog']) assert.equal(r.json.stages[k].estado, 'empty', k);
});

test('proyecto inexistente o con ../ → 404', async () => {
  assert.equal((await get('/api/design?project=nope')).status, 404);
  assert.equal((await get('/api/design?project=..%2F..')).status, 404);
});

test('/api/objetos construye la lista desde la bóveda sin ejecutar la auditoría Git', async () => {
  const dir = vaultPath('03_Arquitectura_y_Codigo', 'tasks', 'pending');
  const file = path.join(dir, 'T-987654-prueba-dashboard.md');
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(file, 'titulo: "Prueba del dashboard"\n');
  try {
    const r = await get('/api/objetos?project=p&kind=tareas&all=1');
    assert.equal(r.status, 200);
    assert.equal(r.json.tareas.some(t => t.id === 'T-987654'), true);
  } finally { fs.rmSync(file, { force: true }); }
});

test('development status returns indexed queue and rejects corrupt engine state', async () => {
  const fdir = path.join(home, '.factory'), file = path.join(fdir, 'state.json');
  fs.mkdirSync(fdir, { recursive: true });
  try {
    const r = await get('/api/status?project=p');
    assert.equal(r.status, 200);
    assert.ok(Array.isArray(r.json.pendientes));
    fs.writeFileSync(file, '{broken');
    await new Promise(resolve => setTimeout(resolve, 2100));
    const broken = await get('/api/status?project=p');
    assert.equal(broken.status, 503);
    assert.match(broken.json.error, /state.json/);
    assert.equal((await get('/api/status?project=missing')).status, 404);
  } finally { fs.rmSync(file, { force: true }); }
});

test('escrituras sin token, con token malo, con Origin ajeno o con Host raro → 403', async () => {
  const body = { filename: 'a.md', contentBase64: Buffer.from('x').toString('base64') };
  assert.equal((await post('/api/design/upload', body, {})).status, 403);
  assert.equal((await post('/api/design/upload', body, { 'x-factory-token': 'malo' })).status, 403);
  assert.equal((await post('/api/design/upload', body, { 'x-factory-token': TOKEN, origin: 'http://evil.example' })).status, 403);
  assert.equal((await post('/api/design/upload', body, { 'x-factory-token': TOKEN, host: 'evil.example' })).status, 403);
  assert.equal(fs.readdirSync(vaultPath('02_Requisitos_y_Consultoria', 'inputs_cliente')).filter(f => f.endsWith('.md')).length, 0);
});

test('provider protection requires local authorization and preserves malformed configuration', async () => {
  const legacy = JSON.stringify({ fixture: { adaptador: 'codex', env: { OPENAI_API_KEY: 'synthetic-only-1234' } } });
  fs.writeFileSync(providersFile, legacy);
  try {
    assert.equal((await post('/api/proveedores/proteger', {}, {})).status, 403);
    assert.equal((await post('/api/proveedores/proteger', {}, { 'x-factory-token': TOKEN, origin: 'http://evil.example' })).status, 403);
    assert.equal(fs.readFileSync(providersFile, 'utf8'), legacy);
    assert.equal((await post('/api/proveedores/proteger', {})).status, 200);
    assert.doesNotMatch(fs.readFileSync(providersFile, 'utf8'), /synthetic-only/);
    const config = await get('/api/proveedores/config?project=p');
    assert.equal(config.json.propios[0].env[0].protegida, true);
    fs.writeFileSync(providersFile, '{broken');
    const bad = await post('/api/proveedores/proteger', {});
    assert.equal(bad.status, 503);
    assert.match(bad.json.error, /No se pudo leer/);
    assert.equal(fs.readFileSync(providersFile, 'utf8'), '{broken');
  } finally { fs.writeFileSync(providersFile, '{}'); }
});

test('subir material: solo añade, no sobrescribe y sanea el nombre', async () => {
  const mk = txt => ({ filename: 'Reunión inicial.md', contentBase64: Buffer.from(txt).toString('base64') });
  const a = await post('/api/design/upload', mk('primero'));
  const b = await post('/api/design/upload', mk('segundo'));
  assert.equal(a.status, 201); assert.equal(b.status, 201);
  assert.notEqual(a.json.creado, b.json.creado);
  assert.match(a.json.creado, /inputs_cliente\/\d{4}-\d{2}-\d{2}_reunion-inicial\.md$/);
  assert.match(b.json.creado, /-2\.md$/);
  assert.equal(fs.readFileSync(path.join(home, a.json.creado), 'utf8'), 'primero');
  const t = await post('/api/design/upload', { filename: '../../../escape.md', contentBase64: Buffer.from('x').toString('base64') });
  assert.equal(t.status, 201);
  assert.ok(path.resolve(home, t.json.creado).startsWith(path.resolve(home, 'vault', '02_Requisitos_y_Consultoria', 'inputs_cliente')));
});

test('subir material: extensión no permitida, vacío y más de 10 MB', async () => {
  assert.equal((await post('/api/design/upload', { filename: 'virus.exe', contentBase64: 'eA==' })).status, 400);
  assert.equal((await post('/api/design/upload', { filename: 'a.md', contentBase64: '' })).status, 400);
  const big = Buffer.alloc(10 * 1024 * 1024 + 1, 1).toString('base64');
  assert.equal((await post('/api/design/upload', { filename: 'grande.pdf', contentBase64: big })).status, 413);
});

test('nueva propuesta y nuevo requisito desde la plantilla, con número libre', async () => {
  const p = await post('/api/design/new', { kind: 'propuesta', fields: { titulo: 'Acme Ñandú' } });
  assert.equal(p.status, 201);
  assert.match(p.json.creado, /PROP-01-acme-nandu\.md$/);
  assert.match(read('01_Comercial_y_Propuestas', 'PROP-01-acme-nandu.md'), /Acme Ñandú/);
  const p2 = await post('/api/design/new', { kind: 'propuesta', fields: { titulo: 'Otra' } });
  assert.match(p2.json.creado, /PROP-02-otra\.md$/);
  assert.equal((await post('/api/design/new', { kind: 'req', fields: { titulo: 'Facturación' } })).status, 400);
  assert.equal((await post('/api/design/new', { kind: 'req', fields: { titulo: 'Facturación', fase: 'F1' } })).status, 400);
  const r = await post('/api/design/new', { kind: 'req', fields: { titulo: 'Facturación', fase: 'F1', resultado: 'Reducir errores de facturación; métrica pendiente' } });
  assert.match(r.json.creado, /REQ-F1-01-facturacion-Requisitos\.md$/);
  const text = read('02_Requisitos_y_Consultoria', 'REQ-F1-01-facturacion-Requisitos.md');
  assert.doesNotMatch(text, /\[Nombre del Requisito\]/);
  assert.match(text, /Resultado de negocio esperado:\*\* Reducir errores/);
  assert.match(text, /\*\*Fase:\*\* F1/);
});

test('nueva spec: numeración tras las existentes (también las de la factory), en Borrador y sin el comentario de cabecera', async () => {
  fs.writeFileSync(vaultPath('02_Requisitos_y_Consultoria', 'specs', 'SPEC-005-vieja.md'), '# SPEC-005 · Vieja\n\n**Estado**: Borrador\n**Origen**: tarea [[T-005-x]]\n');
  const s = await post('/api/design/new', { kind: 'spec', fields: { titulo: 'Login con "comillas"', rf: 'RF-03' } });
  assert.equal(s.status, 201);
  assert.match(s.json.creado, /SPEC-006-login-con-comillas\.md$/);
  const txt = read('02_Requisitos_y_Consultoria', 'specs', 'SPEC-006-login-con-comillas.md');
  assert.match(txt, /^# SPEC-006 · Login con "comillas"/m);
  assert.match(txt, /^\*\*Estado\*\*: Borrador$/m);
  assert.match(txt, /^\*\*Requisito\*\*: RF-03$/m);
  assert.doesNotMatch(txt, /Plantilla de spec/);  // se quita el comentario de cabecera de la plantilla
  const s2 = await post('/api/design/new', { kind: 'spec', fields: { titulo: 'Sin RF', rf: 'rm -rf' } });
  assert.match(read('02_Requisitos_y_Consultoria', 'specs', path.basename(s2.json.creado)), /^\*\*Requisito\*\*: sin RF$/m);
});

test('nueva tarea: número libre en toda la cola, spec solo si es válida y riesgo acotado', async () => {
  const tasks = vaultPath('03_Arquitectura_y_Codigo', 'tasks');
  for (const k of ['pending', 'done', 'blocked']) fs.mkdirSync(path.join(tasks, k), { recursive: true });
  fs.writeFileSync(path.join(tasks, 'done', 'T-010-hecha.md'), 'x');
  fs.writeFileSync(path.join(tasks, 'blocked', 'T-012-bloq.md'), 'x');
  const t = await post('/api/design/new', { kind: 'tarea', fields: { titulo: 'Hacer cosas', riesgo: 'alto', spec: 'SPEC-006', que: 'Algo', criterios: 'Uno\nDos' } });
  assert.equal(t.status, 201);
  assert.match(t.json.creado, /tasks\/pending\/T-013-hacer-cosas\.md$/);
  const txt = fs.readFileSync(path.join(home, t.json.creado), 'utf8');
  assert.match(txt, /^id: T-013$/m); assert.match(txt, /^riesgo: alto$/m); assert.match(txt, /^spec: SPEC-006$/m);
  assert.match(txt, /- \[ \] Uno\n- \[ \] Dos/);
  const t2 = await post('/api/design/new', { kind: 'tarea', fields: { titulo: 'Mala', riesgo: 'cualquiera', spec: 'SPEC-1; rm -rf' } });
  const txt2 = fs.readFileSync(path.join(home, t2.json.creado), 'utf8');
  assert.match(txt2, /^riesgo: bajo$/m); assert.doesNotMatch(txt2, /^spec:/m);
  assert.equal((await post('/api/design/new', { kind: 'tarea', fields: {} })).status, 400);
  assert.equal((await post('/api/design/new', { kind: 'raro', fields: { titulo: 'x' } })).status, 400);
});

test('estado de las etapas con documentos reales', async () => {
  fs.writeFileSync(vaultPath('02_Requisitos_y_Consultoria', 'REQ-F1-01-facturacion-Requisitos.md'), '# REQ\n**Fase:** F1\nRF-01 una\nRF-02 dos\nRF-01 otra vez');
  fs.writeFileSync(vaultPath('02_Requisitos_y_Consultoria', 'specs', 'SPEC-006-login-con-comillas.md'), '# SPEC-006 · Login\n\n**Estado**: Aprobada (01/01/2026)\n**Origen**: reunión\n- **FR-001**: a\n- **SC-001**: b\n');
  await get('/api/md/indice?project=p');
  const r = await get('/api/design?project=p&fase=todas');
  assert.equal(r.json.stages.requisitos.estado, 'ok');
  assert.match(r.json.stages.requisitos.resumen, /2 RF/);
  const spec6 = r.json.docs.specs.find(s => s.id === 'SPEC-006');
  assert.equal(spec6.aprobada, true); assert.equal(spec6.fr, 1); assert.equal(spec6.sc, 1);
  assert.equal(r.json.docs.specs.find(s => s.id === 'SPEC-005').factory, true);
  assert.match(r.json.stages.specs.resumen, /autogeneradas por la factory/);
});

test('enviar a Desarrollo: crea solo las tareas que faltan, con spec, y no repite', async () => {
  const tec = `# TEC-01\n\n### F1 · Base (10 h · deadline 01/01/2027)\n\n| ID | Tarea | Labels | h | Depende | RF | Entorno | Hecho cuando… |\n| :--- | :--- | :--- | :---: | :--- | :--- | :---: | :--- |\n| T-101 | Login | backend | 2 | — | SPEC-006/FR-001 | 🪟 | El usuario entra |\n| T-102 | Informe | frontend | 3 | T-101 | RF-02 | 🪟 | Se descarga el PDF |\n| T-103 | Fila rota | x | 1 | — |\n`;
  fs.writeFileSync(vaultPath('03_Arquitectura_y_Codigo', 'TEC-01-prueba-Planificacion.md'), tec);
  await get('/api/md/indice?project=p');
  const d = await get('/api/design?project=p');
  assert.deepEqual(d.json.handoff.map(h => h.id), ['T-101', 'T-102']);
  assert.equal(d.json.handoff[0].spec, 'SPEC-006'); assert.equal(d.json.handoff[0].specAprobada, true);
  assert.equal(d.json.handoff[1].spec, null);
  const h = await postPlan('/api/design/handoff', { ids: ['T-101', 'T-102', 'T-999', 'x; rm'], altos: ['T-102'] });
  assert.equal(h.status, 201);
  assert.equal(h.json.creadas.length, 2);
  assert.ok(h.json.omitidas.some(o => o.id === 'T-999'));
  const t101 = fs.readFileSync(path.join(home, h.json.creadas.find(c => c.includes('T-101'))), 'utf8');
  assert.match(t101, /^spec: SPEC-006$/m); assert.match(t101, /El usuario entra/);
  const t102 = fs.readFileSync(path.join(home, h.json.creadas.find(c => c.includes('T-102'))), 'utf8');
  assert.match(t102, /^riesgo: alto$/m); assert.doesNotMatch(t102, /^spec:/m);
  const again = await postPlan('/api/design/handoff', { ids: ['T-101', 'T-102'] });
  assert.equal(again.json.creadas.length, 0);
  assert.ok(again.json.omitidas.every(o => o.motivo === 'ya está en la cola'));
  const after = await get('/api/design?project=p');
  assert.equal(after.json.stages.backlog.estado, 'ok');
});

test('Diseño por fase: specs aprobadas de F0 no completan F1; TEC compartido, legado y cola permanecen separados', async () => {
  const statusFile = vaultPath('00_STATUS_CLIENTE.md'), originalStatus = fs.readFileSync(statusFile);
  const files = [
    [vaultPath('02_Requisitos_y_Consultoria', 'REQ-F0-90-base.md'), '# REQ\nRF-90 Base'],
    [vaultPath('02_Requisitos_y_Consultoria', 'REQ-F1-90-mvp.md'), '# REQ\n**Fase:** F1\nRF-91 MVP'],
    [vaultPath('02_Requisitos_y_Consultoria', 'specs', 'SPEC-901-base.md'), '# SPEC-901 · Base\n**Fase**: Fase 0\n**Estado**: Aprobada'],
    [vaultPath('02_Requisitos_y_Consultoria', 'specs', 'SPEC-902-mvp.md'), '# SPEC-902 · MVP\n**Fase**: F1\n**Estado**: Borrador'],
    [vaultPath('03_Arquitectura_y_Codigo', 'TEC-90-incrementos.md'), '# TEC\n### F0 · Base\n| T-901 | Base | back | 1 | — | SPEC-901/FR-001 | Windows | lista |\n### F1 · MVP\n| T-902 | MVP | front | 1 | T-901 | SPEC-902/FR-001 | Windows | lista |'],
    [vaultPath('03_Arquitectura_y_Codigo', 'TEC-91-borrador.md'), '# TEC\n### F2 · Futuro\nPendiente de concretar las tareas'],
    [vaultPath('03_Arquitectura_y_Codigo', 'tasks', 'pending', 'T-901-base.md'), '---\nid: T-901\norigen: "TEC-90 · F0 · Base"\n---\nBase'],
  ];
  try {
    fs.writeFileSync(statusFile, '# Estado\n| Fase | Estado | Progreso |\n| --- | --- | --- |\n| F0 · Base | ✅ | (100%) |\n| F1 · MVP | 🔄 | (0%) |\n');
    for (const [file, content] of files) fs.writeFileSync(file, content);
    await get('/api/md/indice?project=p');
    const f0 = (await get('/api/design?project=p&fase=F0')).json;
    const f1 = (await get('/api/design?project=p&fase=F1')).json;
    assert.equal(f0.fase, 'F0');
    assert.equal(f1.fase, 'F1');
    assert.equal(f0.stages.specs.estado, 'ok');
    assert.equal(f1.stages.specs.estado, 'wip');
    assert.deepEqual(f0.docs.reqs.map(r => r.nombre), ['REQ-F0-90-base.md']);
    assert.ok(f1.docs.reqs.every(r => r.fase === 'F1'));
    assert.deepEqual(f0.docs.specs.map(s => s.id), ['SPEC-901']);
    assert.deepEqual(f1.docs.specs.map(s => s.id), ['SPEC-902']);
    assert.ok(f0.docs.tec.includes('TEC-90-incrementos.md'));
    assert.ok(f1.docs.tec.includes('TEC-90-incrementos.md'));
    assert.equal(f0.cola.pendientes, 1);
    assert.equal(f1.cola.pendientes, 2);
    assert.deepEqual(f1.handoff.map(t => t.id), ['T-902']);
    assert.equal(f1.handoff[0].specAprobada, false);
    assert.deepEqual(f0.docs.propuestas, f1.docs.propuestas);
    assert.deepEqual(f0.docs.wiki, f1.docs.wiki);
    assert.equal((await get('/api/design?project=p&fase=auto')).json.fase, 'F1');
    const unassigned = (await get('/api/design?project=p&fase=SIN-FASE')).json;
    assert.ok(unassigned.docs.specs.some(s => s.id === 'SPEC-006'));
    assert.ok(!unassigned.docs.reqs.some(r => r.fase));
    assert.equal((await get('/api/design?project=p&fase=F999')).status, 400);
    const f2 = (await get('/api/design?project=p&fase=F2')).json;
    assert.equal(f2.stages.arquitectura.estado, 'wip');
    assert.deepEqual(f2.docs.tec, ['TEC-91-borrador.md']);
    assert.equal(f2.handoff.length, 0);
  } finally {
    for (const [file] of files) fs.rmSync(file, { force: true });
    fs.writeFileSync(statusFile, originalStatus);
    await get('/api/md/indice?project=p');
  }
});

test('documentos del proyecto: bitácora, log y STATUS desde la lista blanca', async () => {
  fs.writeFileSync(vaultPath('03_Arquitectura_y_Codigo', 'BITACORA.md'), '# Bitácora de prueba\n\n#### [2026-01-01] - T-001\n');
  const b = await get('/api/doc?project=p&doc=bitacora');
  assert.equal(b.status, 200);
  assert.match(b.json.markdown, /Bitácora de prueba/);
  assert.equal(b.json.titulo, 'Bitácora');
  assert.equal((await get('/api/doc?project=p&doc=status')).status, 200);
  assert.equal((await get('/api/doc?project=p&doc=log')).status, 200);
  assert.equal((await get('/api/doc?project=p&doc=..%2F..%2Fsecreto')).status, 404);
  assert.equal((await get('/api/doc?project=nope&doc=bitacora')).status, 404);
});

test('guía: solo las dos de la lista blanca', async () => {
  const uso = await get('/api/guide?doc=uso');
  assert.equal(uso.status, 200);
  assert.match(uso.json.markdown, /Guía de uso de la Software Factory/);
  assert.equal((await get('/api/guide?doc=configuracion')).status, 200);
  assert.equal((await get('/api/guide?doc=..%2F..%2Fsecretos')).status, 404);
});

test('estáticos: solo la lista blanca y el token se inyecta en index.html', async () => {
  assert.equal((await get('/server.js')).status, 404);
  assert.equal((await get('/../server.js')).status, 404);
  const idx = await get('/');
  if (idx.status === 200) assert.doesNotMatch(idx.text, /__TOKEN__/);
});

test('métodos no permitidos', async () => {
  assert.equal((await request('PUT', '/api/design/new', { body: {} })).status, 405);
  assert.equal((await request('DELETE', '/api/status')).status, 405);
});

test('watch devuelve una firma ligera que cambia con el estado del proyecto', async () => {
  const file = path.join(home, '.factory', 'state.json');
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const previous = fs.existsSync(file) ? fs.readFileSync(file) : null;
  try {
    fs.writeFileSync(file, '{"status":"paused"}');
    const first = await get('/api/watch?project=p');
    assert.equal(first.status, 200);
    assert.equal(typeof first.json.signature, 'string');
    fs.writeFileSync(file, '{"status":"running","id":"T-1"}');
    const second = await get('/api/watch?project=p');
    assert.notEqual(second.json.signature, first.json.signature);
    assert.equal((await get('/api/watch?project=missing')).status, 404);
  } finally {
    if (previous) fs.writeFileSync(file, previous);
    else fs.rmSync(file, { force: true });
  }
});

test('health and tutorial resources work without AI credentials', async () => {
  const r = await get('/api/health');
  assert.equal(r.status, 200); assert.equal(r.json.application, 'software-factory-local');
  assert.equal(r.json.version, fs.readFileSync(path.join(repo, 'engine', 'VERSION'), 'utf8').trim());
  for (const resource of ['/tutorial.js', '/tutorial-model.js', '/documentos.js', '/chat-ui.js']) assert.equal((await get(resource)).status, 200, resource);
});

test('indexed document APIs paginate, search deep documents and reject invalid paths', async () => {
  const ruta = 'a/b/c/d/e/f/g/h/profundo.md';
  fs.mkdirSync(path.dirname(vaultPath(...ruta.split('/'))), { recursive: true });
  fs.writeFileSync(vaultPath(...ruta.split('/')), '# Único\nTexto identificable');
  fs.writeFileSync(vaultPath('enlace.md'), '[[a/b/c/d/e/f/g/h/profundo]]');
  await get('/api/md/indice?project=p');
  const first = await get('/api/md/lista?project=p&limit=2');
  assert.equal(first.status, 200); assert.equal(first.json.ficheros.length, 2);
  assert.equal(first.json.nextOffset, 2);
  const second = await get('/api/md/lista?project=p&limit=2&offset=2');
  assert.ok(!second.json.ficheros.some(f => first.json.ficheros.includes(f)));
  const search = await get('/api/md/buscar?project=p&q=identificable');
  assert.deepEqual(search.json.resultados.map(r => r.ruta), [ruta]);
  const backlinks = await get(`/api/md/backlinks?project=p&ruta=${encodeURIComponent(ruta)}`);
  assert.deepEqual(backlinks.json.ficheros, ['enlace.md']);
  const resolve = await get('/api/md/resolver?project=p&nombre=profundo');
  assert.equal(resolve.json.ruta, ruta);
  assert.equal((await get('/api/md/lista?project=p&limit=0')).status, 400);
  assert.equal((await get('/api/md/backlinks?project=p&ruta=..%2Ffuera.md')).status, 403);
});

test('chat API paginates history with stable proposal references and requires the reviewed version', async () => {
  const chatDir = path.join(home, '.factory', 'chat');
  fs.mkdirSync(chatDir, { recursive: true });
  fs.writeFileSync(path.join(chatDir, 'api123.jsonl'), Array.from({ length: 60 }, (_, i) => JSON.stringify({ rol: 'usuario', texto: `Mensaje ${i}`, ts: '2026-10-30' })).join('\n') + '\n'
    + JSON.stringify({ rol: 'asistente', texto: '<<<CAMBIO chat-api.md>>>\n# Propuesta\n<<<FIN>>>', ts: '2026-10-30' }) + '\n');
  const r = await get('/api/chat?project=p&id=api123&limit=20');
  assert.equal(r.status, 200); assert.equal(r.json.mensajes.length, 20);
  assert.equal(r.json.mensajes.at(-1).idx, 60);
  const older = await get(`/api/chat?project=p&id=api123&limit=20&before=${r.json.before}`);
  assert.ok(older.json.mensajes.at(-1).idx < r.json.mensajes[0].idx);
  assert.equal((await get('/api/chat/lista?project=p')).json.total, 1);
  assert.equal((await get('/api/chat?project=p&id=..%2Fx')).status, 400);
  const historyVersion = r.json.mensajes.at(-1).cambios[0].historyVersion;
  assert.equal((await post('/api/chat/aplicar', { id: 'api123', msg: 60, i: 0 })).status, 409);
  assert.equal((await post('/api/chat/aplicar', { id: 'api123', msg: 60, i: 0, version: '' }, {})).status, 403);
  assert.equal((await post('/api/chat/aplicar', { id: 'api123', msg: 60, i: 0, version: '', historyVersion: 'b'.repeat(64) })).status, 409);
  assert.equal((await post('/api/chat/aplicar', { id: 'api123', msg: 60, i: 0, version: '', historyVersion })).status, 200);
});

test('ampliación: Diseño da títulos, rel y avisos; wiki «dudas» por páginas; resolver duda con token y confirmación', async () => {
  fs.writeFileSync(vaultPath('02_Requisitos_y_Consultoria', 'REQ-F1-02-sin-titulo.md'), 'texto\n- **RF-31**:\n- **RF-32**: Exportar — CSV\n');
  fs.writeFileSync(vaultPath('02_Requisitos_y_Consultoria', 'specs', 'SPEC-031-fr.md'), '# SPEC-031 · Exportar\n\n**Estado**: Borrador\n- **FR-001**:\n- **FR-002**: Botón — La app DEBE\n');
  fs.mkdirSync(vaultPath('revisar'), { recursive: true });
  fs.writeFileSync(vaultPath('revisar', 'iva.md'), '---\norigen: reunion-01\n---\n# ¿IVA?\n\nNo está claro.\n');
  fs.writeFileSync(vaultPath('revisar', 'T-9-bloqueada.md'), '# Bloqueo\n');
  await get('/api/md/indice?project=p');
  const d = (await get('/api/design?project=p&fase=todas')).json;
  const req = d.docs.reqs.find(r => r.nombre.startsWith('REQ-F1-02'));
  assert.equal(req.rel, '02_Requisitos_y_Consultoria/REQ-F1-02-sin-titulo.md');
  assert.ok(d.avisos.some(a => a.tipo === 'doc' && /REQ-F1-02/.test(a.texto)));
  assert.ok(d.avisos.some(a => a.tipo === 'rf' && /RF-31/.test(a.texto) && !/RF-32/.test(a.texto)));
  assert.ok(d.avisos.some(a => a.tipo === 'fr' && /SPEC-031: FR-001 sin/.test(a.texto)));
  const w = (await get('/api/wiki?project=p&grupo=dudas')).json;
  assert.equal(w.carpeta, 'revisar');
  assert.deepEqual(w.paginas.map(p => p.rel), ['revisar/iva.md']);
  assert.equal(w.paginas[0].titulo, '¿IVA?');
  assert.match(w.paginas[0].origen, /reunion-01/);
  assert.match(w.paginas[0].descripcion, /No está claro/);
  assert.equal((await post('/api/wiki/resolver-duda', { ruta: 'revisar/iva.md', confirmar: true }, {})).status, 403);
  assert.equal((await post('/api/wiki/resolver-duda', { ruta: 'revisar/iva.md' })).status, 400);
  assert.equal((await post('/api/wiki/resolver-duda', { ruta: 'revisar/T-9-bloqueada.md', confirmar: true })).status, 403);
  const r = await post('/api/wiki/resolver-duda', { ruta: 'revisar/iva.md', confirmar: true });
  assert.equal(r.status, 200);
  assert.equal(exists('revisar', 'iva.md'), false);
  assert.match(read('revisar', 'resueltas', 'iva.md'), /estado: resuelta/);
  assert.equal((await get('/api/wiki?project=p&grupo=dudas')).json.paginas.length, 0);
});

test('/api/design: pagina las colecciones visibles, informa totales y permite carga completa explícita', async () => {
  const dir = vaultPath('02_Requisitos_y_Consultoria', 'inputs_cliente');
  fs.mkdirSync(dir, { recursive: true });
  for (let i = 1; i <= 13; i++) fs.writeFileSync(path.join(dir, `paginacion-${String(i).padStart(2, '0')}.txt`), `material ${i}`);
  const total = fs.readdirSync(dir).filter(f => !f.startsWith('.') && f !== 'README_ASSETS.md').length;
  const page1 = await get('/api/design?project=p&fase=todas&limite=5&p_inputs=1');
  const page2 = await get('/api/design?project=p&fase=todas&limite=5&p_inputs=2');
  assert.equal(page1.status, 200); assert.equal(page2.status, 200);
  assert.equal(page1.json.docs.inputs.length, 5); assert.equal(page2.json.docs.inputs.length, 5);
  assert.equal(page1.json.paginacion.inputs.total, total);
  assert.equal(page2.json.paginacion.inputs.page, 2);
  assert.ok(page1.json.docs.inputs.every(x => !page2.json.docs.inputs.some(y => y.nombre === x.nombre)));
  const complete = await get('/api/design?project=p&fase=todas&all=1');
  assert.equal(complete.json.docs.inputs.length, total);
  assert.equal(complete.json.handoff.length, complete.json.handoffTotal);
  assert.equal((await get('/api/design?project=p&limite=101')).status, 400);
  assert.equal((await get('/api/design?project=p&p_inputs=0')).status, 400);
});
