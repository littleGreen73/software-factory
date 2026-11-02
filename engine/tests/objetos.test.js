// Pruebas de los objetos del panel (Specs y Tareas unidas con su estado, riesgo y coste). Sin dependencias.
// Uso: node --test engine/tests/objetos.test.js
import test, { before, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import { execFileSync } from 'node:child_process';
import { createServer } from '../dashboard/server.js';

process.env.FACTORY_INDEX_REFRESH_MAX_MS = '2000';               // los tests esperan 2,2 s a que el índice vea los cambios

let tmp, home, app, port;
const V = (...p) => path.join(home, 'vault', ...p);
const w = (p, txt) => { fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, txt, 'utf8'); };
const spec = (n, titulo, { estado = 'Aprobada (01/01/2026)', rf = 'RF-01', fase = 'F0 · Base', frs = ['FR-001'] } = {}) =>
  `# SPEC-${n} · ${titulo}\n\n**Estado**: ${estado}\n**Fase**: ${fase}\n**Requisito**: ${rf}\n\n${frs.map(f => `- **${f}**: algo`).join('\n')}\n`;
const TEC = `# TEC-01

### F0 · Base (6 h)

| ID | Tarea | Labels | h | Depende | RF | Entorno | Hecho cuando… |
| :--- | :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| T-001 | Alta | backend | 3 | — | SPEC-001/FR-001 | W | ok |
| T-002 | Alta bis | backend | 3 | T-001 | SPEC-001/FR-001 | W | ok |
| T-003 | Cierre | backend | 1 | — | SPEC-001/FR-001 | W | ok |
| T-004 | Bloqueada | backend | 1 | — | SPEC-001/FR-001 | W | ok |

### F1 · MVP (10 h)

| ID | Tarea | Labels | h | Depende | RF | Entorno | Hecho cuando… |
| :--- | :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| T-101 | Notas | backend | 4 | — | SPEC-002/FR-001 | W | ok |
| T-102 | Sin enviar | backend | 4 | — | SPEC-002/FR-001 | W | ok |
`;

function get(url) {
  return new Promise((resolve, reject) => http.get({ host: '127.0.0.1', port, path: url }, res => {
    const c = []; res.on('data', d => c.push(d)); res.on('end', () => resolve({ status: res.statusCode, json: JSON.parse(Buffer.concat(c).toString('utf8')) }));
  }).on('error', reject));
}

before(async () => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-obj-'));
  home = path.join(tmp, 'p');
  fs.mkdirSync(path.join(home, '.factory'), { recursive: true });
  w(path.join(home, 'factory.psd1'), "@{\n    ProjectName = 'p'\n    SharedVault = $false\n}\n");
  w(V('02_Requisitos_y_Consultoria', 'REQ-01-x-Requisitos.md'), '### RF-01 · Cosa\n');
  const sp = V('02_Requisitos_y_Consultoria', 'specs');
  w(path.join(sp, 'SPEC-001-uno.md'), spec('001', 'Primera'));
  w(path.join(sp, 'SPEC-002-dos.md'), spec('002', 'Segunda', { estado: 'Borrador', fase: 'F1 · MVP' }));
  w(V('03_Arquitectura_y_Codigo', 'TEC-01-x-Planificacion.md'), TEC);
  const t = V('03_Arquitectura_y_Codigo', 'tasks');
  w(path.join(t, 'done', 'T-001-alta.md'), '---\nid: T-001\nriesgo: bajo\n---\nx');
  w(path.join(t, 'pending', 'T-002-alta-bis.md'), '---\nid: T-002\nriesgo: alto\n---\nx');
  w(path.join(t, 'pending', 'T-003-cierre.md'), '---\nid: T-003\n---\nx');
  w(path.join(t, 'blocked', 'T-004-bloq.md'), '---\nid: T-004\n---\nx');
  w(path.join(t, 'pending', 'T-101-notas.md'), '---\nid: T-101\n---\nx');
  w(path.join(home, '.factory', 'state.json'), JSON.stringify({ id: 'T-003', status: 'en curso', nextStage: 'review', round: 2 }));
  w(path.join(home, '.factory', 'usage.jsonl'), [{ task: 'T-001', agent: 'builder', model: 'm', measured: true, input: 1, output: 1, cacheRead: 0, cacheWrite: 0, costUSD: 0.5, retry: false, wallMs: 1000 }, { task: 'T-001', agent: 'reviewer', model: 'm', measured: true, input: 1, output: 1, cacheRead: 0, cacheWrite: 0, costUSD: 0.25, retry: false, wallMs: 1000 }].map(o => JSON.stringify(o)).join('\n') + '\n');
  // repo de trabajo con commits que citan tareas (T-0012 no debe contar como T-001), bitácora y una nota de bloqueo
  const target = path.join(home, 'target'); fs.mkdirSync(target, { recursive: true });
  const g = (...a) => execFileSync('git', ['-C', target, '-c', 'user.name=t', '-c', 'user.email=t@t', ...a], { stdio: 'ignore' });
  g('init', '-q', '-b', 'main'); g('commit', '-q', '--allow-empty', '-m', 'feat(T-001): alta de alumnos'); g('commit', '-q', '--allow-empty', '-m', 'chore(T-0012): otra cosa');
  w(V('03_Arquitectura_y_Codigo', 'BITACORA.md'), '# bitacora\n\n#### [2026-10-30] - T-001\n- Spec: [[SPEC-001-uno]] · Revisión: OK en 1 vuelta(s)\n\n#### [2026-10-30] - T-002\n- otra\n');
  w(V('revisar', '2026-10-30-T-004-bloqueada.md'), '# Tarea T-004 bloqueada\n\nTests en rojo tras las vueltas permitidas.');
  const registryFile = path.join(tmp, 'projects.json');
  fs.writeFileSync(registryFile, JSON.stringify({ p: home }));
  app = createServer({ registryFile, token: 't' });
  port = await app.listen(0);
});
// Acción masiva: pide el plan y lo aplica con su hash (como hace el panel)
const postPlan = async (url, body) => { const p = await post('/api/plan', { ...body, op: url.split('/').pop() }); assert.equal(p.status, 200, JSON.stringify(p.json)); return post(url, { ...body, planHash: p.json.planHash }); };
after(async () => { await app.close(); fs.rmSync(tmp, { recursive: true, force: true }); });

test('tareas: etapa según la cola y el motor (hecha, bloqueada, en curso, en cola, sin enviar)', async () => {
  const r = (await get('/api/objetos?project=p')).json;
  const e = id => r.tareas.find(t => t.id === id);
  assert.equal(e('T-001').etapa, 'Hecha');
  assert.equal(e('T-002').etapa, 'En cola');
  assert.equal(e('T-003').etapa, 'Review'); assert.equal(e('T-003').vuelta, 2); assert.equal(e('T-003').pausada, false);
  assert.equal(e('T-004').etapa, 'Bloqueada');
  assert.equal(e('T-101').etapa, 'En cola');
  assert.equal(e('T-102').etapa, 'Sin enviar');
});

test('tareas: riesgo de la cola, coste del consumo y espera por spec sin aprobar', async () => {
  const r = (await get('/api/objetos?project=p')).json;
  const e = id => r.tareas.find(t => t.id === id);
  assert.equal(e('T-002').riesgo, 'alto'); assert.equal(e('T-001').riesgo, 'bajo'); assert.equal(e('T-102').riesgo, null);
  assert.equal(e('T-001').costeUSD, 0.75); assert.equal(e('T-001').llamadas, 2);
  assert.match(e('T-101').espera, /SPEC-002/);
  assert.equal(e('T-002').espera, '');
});

test('specs: etapa del proceso, tareas hechas y coste acumulado', async () => {
  const r = (await get('/api/objetos?project=p')).json;
  const s = id => r.specs.find(x => x.id === id);
  assert.equal(s('SPEC-001').etapa, 'En desarrollo');                       // T-001 hecha y T-003 en revisión
  assert.deepEqual([s('SPEC-001').tareas.total, s('SPEC-001').tareas.hechas], [4, 1]);
  assert.equal(s('SPEC-001').costeUSD, 0.75);
  assert.equal(s('SPEC-002').etapa, 'Borrador'); assert.equal(s('SPEC-002').aprobada, false);
  assert.deepEqual(r.fases.map(f => f.codigo), ['F0', 'F1']);
});

test('/api/objetos: páginas, filtros y modo completo explícito sin romper el modo legacy', async () => {
  const first = await get('/api/objetos?project=p&kind=specs&limite=1&pagina=1');
  const second = await get('/api/objetos?project=p&kind=specs&limite=1&pagina=2');
  assert.equal(first.status, 200); assert.equal(second.status, 200);
  assert.equal(first.json.specs.length, 1); assert.equal(second.json.specs.length, 1);
  assert.equal(first.json.paginacion.paginas, 2);
  assert.equal(first.json.paginacion.desde, 1); assert.equal(second.json.paginacion.desde, 2);
  assert.notEqual(first.json.specs[0].id, second.json.specs[0].id);
  assert.equal(second.json.paginacion.filtros.Borrador, 1);
  const filtered = await get('/api/objetos?project=p&kind=specs&filtro=Borrador');
  assert.deepEqual(filtered.json.specs.map(s => s.id), ['SPEC-002']);
  const all = await get('/api/objetos?project=p&kind=specs&all=1&fase=F1');
  assert.deepEqual(all.json.specs.map(s => s.id), ['SPEC-002']);
  assert.deepEqual(all.json.tareas, []);
  assert.equal((await get('/api/objetos?project=p&kind=specs&pagina=0')).status, 400);
  assert.equal((await get('/api/objetos?project=p&kind=specs&limite=101')).status, 400);
  const legacy = await get('/api/objetos?project=p');
  assert.ok(legacy.json.tareas.length > 0);
  assert.ok(legacy.json.specs.length > 0);
  assert.equal(legacy.json.paginacion, undefined);
});

test('tarea pausada: se marca y conserva su etapa', async () => {
  fs.writeFileSync(path.join(home, '.factory', 'state.json'), JSON.stringify({ id: 'T-003', status: 'pausada', pauseReason: 'cuota', nextStage: 'build', round: 1 }));
  await new Promise(r => setTimeout(r, 2200));                               // la caché del servidor dura 2 s
  const t = (await get('/api/objetos?project=p')).json.tareas.find(x => x.id === 'T-003');
  assert.equal(t.etapa, 'Build'); assert.equal(t.pausada, true);
});

test('puerta de fase y «Depende»: una tarea espera si hay una fase anterior abierta o una dependencia sin cerrar; urgente se salta ambas', async () => {
  const t = V('03_Arquitectura_y_Codigo', 'tasks', 'pending');
  w(path.join(t, 'T-806-f0.md'), '---\nid: T-806\norigen: "TEC-01 · F0 · Base"\n---\nx');
  w(path.join(t, 'T-805-f1.md'), '---\nid: T-805\norigen: "TEC-01 · F1 · MVP"\n---\n(Depende de: T-806 · RF: —)');
  w(path.join(t, 'T-807-f1.md'), '---\nid: T-807\nprioridad: urgente\norigen: "TEC-01 · F1 · MVP"\n---\nx');
  await new Promise(r => setTimeout(r, 2200));
  const r = (await get('/api/objetos?project=p')).json;
  const e = id => r.tareas.find(x => x.id === id);
  assert.match(e('T-805').esperaFase, /F0/); assert.match(e('T-805').esperaDepende, /T-806/);
  assert.equal(e('T-806').esperaFase, '');
  assert.equal(e('T-807').esperaFase, ''); assert.equal(e('T-807').urgente, true);
});

test('proyecto desconocido: 404', async () => {
  assert.equal((await get('/api/objetos?project=nada')).status, 404);
});

test('bóveda compartida: solo las tareas de este proyecto (y las que no dicen de quién son)', async () => {
  fs.writeFileSync(path.join(home, 'factory.psd1'), "@{\n    ProjectName = 'p'\n    SharedVault = $true\n}\n");
  w(V('03_Arquitectura_y_Codigo', 'tasks', 'pending', 'T-101-notas.md'), '---\nid: T-101\nproyecto: otro\n---\nx');
  const r = (await get('/api/objetos?project=p')).json;
  assert.equal(r.compartida, true);
  assert.ok(!r.tareas.some(t => t.id === 'T-101' && t.etapa === 'En cola'), 'la tarea del otro proyecto no aparece como suya');
});

test('ficha de una tarea: ejecuciones, commits exactos, bitácora, bloqueo y fichero', async () => {
  const f = (await get('/api/ficha?project=p&kind=task&id=T-001')).json;
  assert.equal(f.etapa, 'Hecha'); assert.equal(f.specTitulo, 'Primera');
  assert.deepEqual(f.runs.map(r => r.agente), ['builder', 'reviewer']);
  assert.equal(f.runs[0].costeUSD, 0.5);
  assert.deepEqual(f.commits.map(c => c.asunto), ['feat(T-001): alta de alumnos'], 'T-0012 no cuenta como T-001');
  assert.equal(f.bitacora.length, 1); assert.match(f.bitacora[0], /Revisión: OK/);
  assert.match(f.ruta, /T-001-alta\.md$/);
  const b = (await get('/api/ficha?project=p&kind=task&id=T-004')).json;
  assert.match(b.bloqueo, /Tests en rojo/); assert.equal(b.etapa, 'Bloqueada');
});

test('ficha de una spec: tareas, requisitos con y sin tarea, documentos y fichero', async () => {
  const f = (await get('/api/ficha?project=p&kind=spec&id=SPEC-001')).json;
  assert.equal(f.titulo, 'Primera'); assert.equal(f.tareas.length, 4);
  assert.deepEqual(f.requisitos, [{ id: 'FR-001', titulo: 'algo', linea: 7, md: '02_Requisitos_y_Consultoria/specs/SPEC-001-uno.md', cubierto: true }]);
  const tec = f.docs.find(d => d.nombre === 'TEC-01-x-Planificacion');
  assert.ok(tec);
  assert.equal(tec.md, '03_Arquitectura_y_Codigo/TEC-01-x-Planificacion.md');
  assert.equal(tec.titulo, 'TEC-01');
  assert.equal(tec.tipo, 'TEC');
  assert.ok(f.rfs.some(r => r.id === 'RF-01'));
  const t = (await get('/api/ficha?project=p&kind=task&id=T-001')).json;
  assert.deepEqual(t.frs.map(x => [x.spec, x.id, x.titulo, x.linea]), [['SPEC-001', 'FR-001', 'algo', 7]]);
  assert.match(t.frs[0].md, /^02_Requisitos_y_Consultoria\/specs\/SPEC-001-uno\.md$/);
  assert.match(f.ruta, /SPEC-001-uno\.md$/);
});

test('ficha de una tarea: resumen de hallazgos de la última revisión (o null)', async () => {
  w(path.join(home, '.factory', 'logs', 'T-001-hallazgos.json'), JSON.stringify({ reportados: 3, unicos: 2, confirmados: 1, refutados: 1, verificado: true, veredicto: 'FALLOS', veredictoReviewer: 'FALLOS', ronda: 1, lista: [{ severidad: 'blocker', confianza: 95, ubicacion: 'a.js:1', defecto: 'x', evidencia: 'e', arreglo: 'f', estado: 'confirmado' }, { severidad: 'blocker', confianza: 90, ubicacion: 'b.js:2', defecto: 'y', evidencia: 'e', arreglo: 'f', estado: 'refutado', motivo: 'm' }] }));
  try {
    const f = (await get('/api/ficha?project=p&kind=task&id=T-001')).json;
    assert.equal(f.hallazgos.confirmados, 1); assert.equal(f.hallazgos.verificado, true);
    assert.deepEqual(f.hallazgos.lista.map(x => x.estado), ['confirmado', 'refutado']);
    assert.equal(f.hallazgos.lista[1].motivo, 'm');
  } finally { fs.rmSync(path.join(home, '.factory', 'logs', 'T-001-hallazgos.json'), { force: true }); }
  assert.equal((await get('/api/ficha?project=p&kind=task&id=T-002')).json.hallazgos, null);
});

test('ficha: identificadores no válidos y registros inexistentes', async () => {
  assert.equal((await get('/api/ficha?project=p&kind=task&id=../x')).status, 400);
  assert.equal((await get('/api/ficha?project=p&kind=otra&id=T-001')).status, 400);
  assert.equal((await get('/api/ficha?project=p&kind=task&id=T-999')).status, 404);
  assert.equal((await get('/api/ficha?project=nada&kind=task&id=T-001')).status, 404);
});

test('orden de prioridad de las tareas por enviar: por fase, sin dependencias primero y ciclos sin colgarse', async () => {
  const { ordenPrioridad } = await import('../dashboard/status-lib.js');
  const t = (id, fase, depende = '—') => ({ id, fase, depende });
  const o = ordenPrioridad([t('T-205', 'F2 · Estándar'), t('T-102', 'F1 · MVP', 'T-101'), t('T-101', 'F1 · MVP'), t('T-103', 'F1 · MVP', 'T-102, T-101'), t('T-001', 'F0 · Base'), t('T-104', 'F1 · MVP', 'T-999')]);
  assert.deepEqual(o.map(x => x.id), ['T-001', 'T-101', 'T-104', 'T-102', 'T-103', 'T-205'], 'fase, luego dependencias (T-999 no está en la lista y no bloquea)');
  assert.deepEqual(o.map(x => x.prioridad), [1, 2, 3, 4, 5, 6]);
  assert.deepEqual(o.find(x => x.id === 'T-103').dependeDe, ['T-102', 'T-101']);
  const ciclo = ordenPrioridad([t('T-1', 'F1', 'T-2'), t('T-2', 'F1', 'T-1')]);
  assert.deepEqual(ciclo.map(x => x.id), ['T-1', 'T-2'], 'un ciclo de dependencias se rompe por el número menor');
});

// ---------- descartar y restaurar tareas ----------
const post = (url, body, token = 't') => new Promise((resolve, reject) => {
  const data = JSON.stringify(body);
  const req = http.request({ host: '127.0.0.1', port, path: url, method: 'POST', headers: { host: `127.0.0.1:${port}`, 'content-type': 'application/json', 'content-length': Buffer.byteLength(data), ...(token ? { 'x-factory-token': token } : {}) } }, res => {
    const c = []; res.on('data', d => c.push(d)); res.on('end', () => resolve({ status: res.statusCode, json: JSON.parse(Buffer.concat(c).toString('utf8') || '{}') }));
  });
  req.on('error', reject); req.write(data); req.end();
});
const colaDir = k => path.join(home, 'vault', '03_Arquitectura_y_Codigo', 'tasks', k);

test('descartar exige confirmación booleana y motivo válido antes de mutar el lote; estado corrupto bloquea', async () => {
  const pending = fs.readdirSync(colaDir('pending')).find(f => f.startsWith('T-002'));
  const file = path.join(colaDir('pending'), pending), before = fs.readFileSync(file);
  for (const invalid of [{ motivo: 'fuera de alcance' }, { motivo: 'fuera de alcance', confirmar: false },
    { motivo: 'fuera de alcance', confirmar: 'true' }, { confirmar: true }, { motivo: ' \n ', confirmar: true },
    { motivo: 'x'.repeat(201), confirmar: true }]) {
    const r = await post('/api/tareas/descartar', { project: 'p', ids: ['T-002', 'T-102'], ...invalid });
    assert.equal(r.status, 400);
    assert.deepEqual(fs.readFileSync(file), before);
    assert.ok(!fs.existsSync(colaDir('discarded')) || !fs.readdirSync(colaDir('discarded')).some(f => /^(T-002|T-102)\b/.test(f)));
  }
  const state = path.join(home, '.factory', 'state.json'), original = fs.readFileSync(state);
  try {
    fs.writeFileSync(state, '{broken');
    const r = await post('/api/tareas/descartar', { project: 'p', ids: ['T-002'], motivo: 'fuera de alcance', confirmar: true });
    assert.equal(r.status, 503);
    assert.match(r.json.error, /state.json/);
    assert.deepEqual(fs.readFileSync(file), before);
  } finally { fs.writeFileSync(state, original); }
});

test('descartar: una tarea pendiente pasa a discarded con su motivo y sale de la cola, de la trazabilidad y de «enviar»', async () => {
  fs.writeFileSync(path.join(home, 'factory.psd1'), "@{\n    ProjectName = 'p'\n    SharedVault = $false\n}\n");
  fs.rmSync(path.join(home, '.factory', 'state.json'));                       // sin tarea en curso
  await new Promise(r => setTimeout(r, 2200));
  const r = await post('/api/tareas/descartar', { project: 'p', ids: ['T-002'], motivo: 'ya no la quiero', confirmar: true });
  assert.equal(r.status, 200); assert.deepEqual(r.json.descartadas.map(x => [x.id, x.desde]), [['T-002', 'pending']]);
  assert.ok(!fs.readdirSync(colaDir('pending')).some(f => f.startsWith('T-002')));
  const f = fs.readdirSync(colaDir('discarded')).find(x => x.startsWith('T-002'));
  const txt = fs.readFileSync(path.join(colaDir('discarded'), f), 'utf8');
  assert.match(txt, /^estado: descartada$/m); assert.match(txt, /^motivo: "ya no la quiero"$/m); assert.match(txt, /^descartada: \d{4}-\d{2}-\d{2}$/m);
  const o = (await get('/api/objetos?project=p')).json;
  const t = o.tareas.find(x => x.id === 'T-002');
  assert.equal(t.etapa, 'Descartada'); assert.equal(t.motivo, 'ya no la quiero');
  assert.equal(o.specs.find(s => s.id === 'SPEC-001').tareas.total, 3, 'ya no cuenta en su spec (eran 4)');
  const d = (await get('/api/design?project=p')).json;
  assert.ok(!d.handoff.some(h => h.id === 'T-002'), 'no se vuelve a ofrecer');
});

test('descartar: una tarea del TEC sin enviar deja una marca (stub) y no vuelve a salir; restaurar la borra', async () => {
  assert.ok((await get('/api/design?project=p&fase=todas')).json.handoff.some(h => h.id === 'T-102'));
  const r = await post('/api/tareas/descartar', { project: 'p', ids: ['T-102'], motivo: 'manual', confirmar: true });
  assert.deepEqual(r.json.descartadas.map(x => x.desde), ['TEC']);
  assert.match(fs.readFileSync(path.join(colaDir('discarded'), fs.readdirSync(colaDir('discarded')).find(x => x.startsWith('T-102'))), 'utf8'), /^stub: true$/m);
  assert.ok(!(await get('/api/design?project=p')).json.handoff.some(h => h.id === 'T-102'));
  const o = (await get('/api/objetos?project=p')).json;
  assert.equal(o.tareas.find(x => x.id === 'T-102').etapa, 'Descartada');
  const b = await post('/api/tareas/restaurar', { project: 'p', ids: ['T-102'] });
  assert.deepEqual(b.json.restauradas.map(x => x.a), ['TEC']);
  assert.ok(!fs.readdirSync(colaDir('discarded')).some(f => f.startsWith('T-102')));
  assert.ok((await get('/api/design?project=p&fase=todas')).json.handoff.some(h => h.id === 'T-102'), 'vuelve a ofrecerse');
});

test('restaurar: una pendiente descartada vuelve a pending como pendiente y sin la marca', async () => {
  const b = await post('/api/tareas/restaurar', { project: 'p', ids: ['T-002'] });
  assert.deepEqual(b.json.restauradas.map(x => x.a), ['pending']);
  const txt = fs.readFileSync(path.join(colaDir('pending'), fs.readdirSync(colaDir('pending')).find(x => x.startsWith('T-002'))), 'utf8');
  assert.match(txt, /^estado: pendiente$/m); assert.doesNotMatch(txt, /descartada|motivo/);
  assert.equal((await get('/api/objetos?project=p')).json.tareas.find(x => x.id === 'T-002').etapa, 'En cola');
});

test('descartar: no se puede con una tarea hecha, en curso, inexistente o ya descartada; pide token e ids válidos', async () => {
  fs.writeFileSync(path.join(home, '.factory', 'state.json'), JSON.stringify({ id: 'T-003', status: 'en curso', nextStage: 'build', round: 1 }));
  await new Promise(r => setTimeout(r, 2200));
  const r = await postPlan('/api/tareas/descartar', { project: 'p', ids: ['T-001', 'T-003', 'T-999'], motivo: 'prueba de protecciones', confirmar: true });
  assert.deepEqual(r.json.descartadas, []);
  const por = Object.fromEntries(r.json.omitidas.map(x => [x.id, x.motivo]));
  assert.match(por['T-001'], /hecha/); assert.match(por['T-003'], /ejecutando/); assert.match(por['T-999'], /no está/);
  fs.rmSync(path.join(home, '.factory', 'state.json'));
  assert.equal((await post('/api/tareas/descartar', { project: 'p', ids: ['T-002'] }, '')).status, 403);
  assert.equal((await post('/api/tareas/descartar', { project: 'p', ids: ['../x', 'abc'] })).status, 400);
  await post('/api/tareas/descartar', { project: 'p', ids: ['T-004'], motivo: 'fuera de alcance', confirmar: true });
  assert.match((await post('/api/tareas/descartar', { project: 'p', ids: ['T-004'], motivo: 'fuera de alcance', confirmar: true })).json.omitidas[0].motivo, /ya estaba descartada/);
  assert.equal((await post('/api/tareas/restaurar', { project: 'p', ids: ['T-001'] })).json.omitidas[0].motivo, 'no está descartada');
});

test('restaurar varias a la vez (el botón «Restaurar todas»): las de la cola vuelven y las del TEC se vuelven a ofrecer', async () => {
  const d = await postPlan('/api/tareas/descartar', { project: 'p', ids: ['T-002', 'T-102'], motivo: 'prueba', confirmar: true });
  assert.equal(d.json.descartadas.length, 2);
  const o1 = (await get('/api/objetos?project=p')).json.tareas.filter(t => t.descartada).map(t => t.id).sort();
  assert.ok(o1.includes('T-002') && o1.includes('T-102'));
  const r = await postPlan('/api/tareas/restaurar', { project: 'p', ids: o1 });
  assert.equal(r.json.omitidas.length, 0);
  assert.equal((await get('/api/objetos?project=p')).json.tareas.filter(t => t.descartada).length, 0);
  assert.ok((await get('/api/design?project=p')).json.handoff.some(h => h.id === 'T-102'));
  assert.equal((await get('/api/objetos?project=p')).json.tareas.find(t => t.id === 'T-002').etapa, 'En cola');
});

test('devolver al backlog: una tarea de la cola que viene del TEC vuelve a «Sin enviar» y se vuelve a ofrecer; el fichero se archiva', async () => {
  fs.rmSync(path.join(home, '.factory', 'state.json'), { force: true });
  w(path.join(colaDir('pending'), 'T-201-extra.md'), '---\nid: T-201\n---\nsin TEC');
  await new Promise(r => setTimeout(r, 2200));
  assert.equal((await get('/api/objetos?project=p')).json.tareas.find(t => t.id === 'T-002').etapa, 'En cola');
  const r = await postPlan('/api/tareas/devolver', { project: 'p', ids: ['T-002', 'T-201', 'T-001', 'T-999'] });
  assert.deepEqual(r.json.devueltas.map(x => x.id), ['T-002']);
  const por = Object.fromEntries(r.json.omitidas.map(x => [x.id, x.motivo]));
  assert.match(por['T-201'], /no viene del TEC/); assert.match(por['T-001'], /no está en la cola/); assert.match(por['T-999'], /no está en la cola/);
  assert.ok(!fs.readdirSync(colaDir('pending')).some(f => f.startsWith('T-002')), 'sale de la cola');
  assert.ok(fs.readdirSync(path.join(home, 'vault', 'archivo')).some(f => /^\d{4}-\d{2}-\d{2}-T-002/.test(f)), 'se archiva con la fecha, no se borra');
  assert.equal((await get('/api/objetos?project=p')).json.tareas.find(t => t.id === 'T-002').etapa, 'Sin enviar');
  assert.ok((await get('/api/design?project=p')).json.handoff.some(h => h.id === 'T-002'), 'vuelve a salir en Enviar a Desarrollo');
  fs.writeFileSync(path.join(home, '.factory', 'state.json'), JSON.stringify({ id: 'T-003', status: 'en curso', nextStage: 'build', round: 1 }));
  await new Promise(r => setTimeout(r, 2200));
  assert.match((await post('/api/tareas/devolver', { project: 'p', ids: ['T-003'] })).json.omitidas[0].motivo, /ejecutando/);
  assert.equal((await post('/api/tareas/devolver', { project: 'p', ids: ['T-101'] }, '')).status, 403);
});

test('poner en espera y reanudar: la tarea sigue en la cola con una marca, cambia de etapa y no cuenta como esperando a la factory', async () => {
  fs.rmSync(path.join(home, '.factory', 'state.json'), { force: true });
  await new Promise(r => setTimeout(r, 2200));
  assert.equal((await get('/api/objetos?project=p')).json.tareas.find(t => t.id === 'T-003').etapa, 'En cola');
  const a = await postPlan('/api/tareas/pausar', { project: 'p', ids: ['T-003', 'T-999', 'T-001'], motivo: 'espero a Supabase' });
  assert.deepEqual(a.json.enEspera.map(x => x.id), ['T-003']);
  const por = Object.fromEntries(a.json.omitidas.map(x => [x.id, x.motivo]));
  assert.match(por['T-999'], /ni en el TEC/); assert.match(por['T-001'], /hecha, bloqueada o descartada/);
  const fich = fs.readdirSync(colaDir('pending')).find(f => f.startsWith('T-003'));
  const txt = fs.readFileSync(path.join(colaDir('pending'), fich), 'utf8');
  assert.match(txt, /^en_espera: true$/m); assert.match(txt, /^en_espera_motivo: "espero a Supabase"$/m);
  const t = (await get('/api/objetos?project=p')).json.tareas.find(x => x.id === 'T-003');
  assert.equal(t.etapa, 'En espera'); assert.equal(t.enEspera, true); assert.equal(t.motivoEspera, 'espero a Supabase');
  assert.deepEqual((await get('/api/status?project=p')).json.enEspera.filter(f => f.startsWith('T-003')).length, 1);
  assert.match((await post('/api/tareas/pausar', { project: 'p', ids: ['T-003'] })).json.omitidas[0].motivo, /ya estaba en espera/);
  const b = await post('/api/tareas/reanudar', { project: 'p', ids: ['T-003'] });
  assert.deepEqual(b.json.reanudadas.map(x => x.id), ['T-003']);
  assert.doesNotMatch(fs.readFileSync(path.join(colaDir('pending'), fich), 'utf8'), /en_espera/);
  assert.equal((await get('/api/objetos?project=p')).json.tareas.find(x => x.id === 'T-003').etapa, 'En cola');
  assert.match((await post('/api/tareas/reanudar', { project: 'p', ids: ['T-003'] })).json.omitidas[0].motivo, /no estaba en espera/);
  assert.equal((await post('/api/tareas/pausar', { project: 'p', ids: ['T-003'] }, '')).status, 403);
});

test('en espera también las tareas sin enviar: marca en waiting, salen sin marcar al enviar, se reanudan y enviarlas las reanuda', async () => {
  const h0 = (await get('/api/design?project=p')).json.handoff;
  assert.ok(h0.some(h => h.id === 'T-102' && !h.enEspera));
  const a = await postPlan('/api/tareas/pausar', { project: 'p', ids: ['T-102', 'T-777'], motivo: 'aún no' });
  assert.deepEqual(a.json.enEspera.map(x => x.id), ['T-102']); assert.match(a.json.omitidas[0].motivo, /ni en el TEC/);
  const stub = fs.readdirSync(colaDir('waiting')).find(f => f.startsWith('T-102'));
  assert.match(fs.readFileSync(path.join(colaDir('waiting'), stub), 'utf8'), /^stub: true$/m);
  assert.ok(!fs.readdirSync(colaDir('pending')).some(f => f.startsWith('T-102')), 'no entra en la cola');
  const t = (await get('/api/objetos?project=p')).json.tareas.find(x => x.id === 'T-102');
  assert.equal(t.etapa, 'En espera'); assert.equal(t.sinEnviar, true); assert.equal(t.motivoEspera, 'aún no');
  const h1 = (await get('/api/design?project=p')).json.handoff.find(h => h.id === 'T-102');
  assert.equal(h1.enEspera, true); assert.equal(h1.motivoEspera, 'aún no');
  assert.match((await post('/api/tareas/pausar', { project: 'p', ids: ['T-102'] })).json.omitidas[0].motivo, /ya estaba en espera/);
  const r = await post('/api/tareas/reanudar', { project: 'p', ids: ['T-102'] });
  assert.deepEqual(r.json.reanudadas.map(x => x.id), ['T-102']);
  assert.equal((await get('/api/objetos?project=p')).json.tareas.find(x => x.id === 'T-102').etapa, 'Sin enviar');
  await post('/api/tareas/pausar', { project: 'p', ids: ['T-102'] });
  const env = await post('/api/design/handoff', { project: 'p', ids: ['T-102'], altos: [] });
  assert.equal(env.status, 201);
  assert.equal(fs.readdirSync(colaDir('waiting')).filter(f => f.startsWith('T-102')).length, 0, 'enviarla quita la espera');
  assert.equal((await get('/api/objetos?project=p')).json.tareas.find(x => x.id === 'T-102').etapa, 'En cola');
});

test('descartar una tarea sin enviar que estaba en espera borra su marca de espera', async () => {
  fs.appendFileSync(V('03_Arquitectura_y_Codigo', 'TEC-01-x-Planificacion.md'), '| T-106 | Extra | backend | 1 | — | SPEC-001/FR-001 | W | ok |\n');
  await new Promise(r => setTimeout(r, 2200));
  const pz = await post('/api/tareas/pausar', { project: 'p', ids: ['T-106'], motivo: 'x' });
  assert.ok(pz.json.enEspera?.length === 1, JSON.stringify(pz.json));
  assert.ok(fs.readdirSync(colaDir('waiting')).some(f => f.startsWith('T-106')));
  const d = await post('/api/tareas/descartar', { project: 'p', ids: ['T-106'], motivo: 'no', confirmar: true });
  assert.deepEqual(d.json.descartadas.map(x => x.id), ['T-106']);
  assert.ok(!fs.readdirSync(colaDir('waiting')).some(f => f.startsWith('T-106')));
  assert.equal((await get('/api/objetos?project=p')).json.tareas.find(x => x.id === 'T-106').etapa, 'Descartada');
});

test('tareas manuales por entorno (🍎 Mac): salen marcadas, sin marcar en «enviar», y al enviarlas el fichero lleva su entorno', async () => {
  fs.appendFileSync(V('03_Arquitectura_y_Codigo', 'TEC-01-x-Planificacion.md'), '| T-107 | Atajo de iOS | infra | 2 | — | SPEC-001/FR-001 | 🍎 | ok |\n');
  await new Promise(r => setTimeout(r, 2200));
  const h = (await get('/api/design?project=p')).json.handoff;
  assert.equal(h.find(x => x.id === 'T-107').manual, true); assert.equal(h.find(x => x.id === 'T-107').entorno, '🍎');
  assert.equal(h.find(x => x.id === 'T-105')?.manual ?? false, false);
  const t = (await get('/api/objetos?project=p')).json.tareas.find(x => x.id === 'T-107');
  assert.equal(t.manual, true); assert.equal(t.etapa, 'Sin enviar');
  await post('/api/design/handoff', { project: 'p', ids: ['T-107'], altos: [] });
  const f = fs.readdirSync(colaDir('pending')).find(x => x.startsWith('T-107'));
  assert.match(fs.readFileSync(path.join(colaDir('pending'), f), 'utf8'), /^entorno: 🍎$/m);
});

test('marcar como hecha a mano: pasa a done con cierre manual, cuenta como hecha en su spec y sale de la cola y de «enviar»', async () => {
  const tec = V('03_Arquitectura_y_Codigo', 'TEC-01-x-Planificacion.md');
  fs.appendFileSync(tec, '| T-108 | Hecha a mano sin enviar | backend | 1 | — | SPEC-001/FR-001 | 🪟 | ok |\n| T-109 | Hecha a mano en cola | backend | 1 | — | SPEC-001/FR-001 | 🪟 | ok |\n');
  w(path.join(colaDir('pending'), 'T-109-hecha-a-mano-en-cola.md'), '---\nid: T-109\nestado: pendiente\nen_espera: true\nen_espera_motivo: "x"\n---\ncuerpo');
  fs.rmSync(path.join(home, '.factory', 'state.json'), { force: true });
  await new Promise(r => setTimeout(r, 2200));
  const antes = (await get('/api/objetos?project=p')).json.specs.find(s => s.id === 'SPEC-001').tareas.hechas;
  const r = await postPlan('/api/tareas/cerrar', { project: 'p', ids: ['T-108', 'T-109', 'T-001', 'T-999'], motivo: 'hecha en el commit 0776259' });
  assert.deepEqual(r.json.cerradas.map(x => x.id), ['T-108', 'T-109']);
  const por = Object.fromEntries(r.json.omitidas.map(x => [x.id, x.motivo]));
  assert.match(por['T-001'], /ya estaba hecha/); assert.match(por['T-999'], /ni en la cola/);
  const f109 = fs.readdirSync(colaDir('done')).find(x => x.startsWith('T-109'));
  const t109 = fs.readFileSync(path.join(colaDir('done'), f109), 'utf8');
  assert.match(t109, /^estado: hecha$/m); assert.match(t109, /^cierre: manual$/m); assert.match(t109, /^nota: "hecha en el commit 0776259"$/m);
  assert.doesNotMatch(t109, /en_espera/); assert.doesNotMatch(t109, /estado: pendiente/);
  assert.ok(!fs.readdirSync(colaDir('pending')).some(x => x.startsWith('T-109')), 'sale de la cola');
  assert.match(fs.readFileSync(path.join(colaDir('done'), fs.readdirSync(colaDir('done')).find(x => x.startsWith('T-108'))), 'utf8'), /^stub: true$/m);
  const o = (await get('/api/objetos?project=p')).json;
  assert.equal(o.tareas.find(x => x.id === 'T-108').etapa, 'Hecha'); assert.equal(o.tareas.find(x => x.id === 'T-109').etapa, 'Hecha');
  assert.equal(o.specs.find(s => s.id === 'SPEC-001').tareas.hechas, antes + 2);
  assert.ok(!(await get('/api/design?project=p')).json.handoff.some(h => ['T-108', 'T-109'].includes(h.id)), 'no se ofrecen para enviar');
  fs.writeFileSync(path.join(home, '.factory', 'state.json'), JSON.stringify({ id: 'T-003', status: 'en curso', nextStage: 'build', round: 1 }));
  await new Promise(r => setTimeout(r, 2200));
  assert.match((await post('/api/tareas/cerrar', { project: 'p', ids: ['T-003'] })).json.omitidas[0].motivo, /ejecutando/);
  assert.equal((await post('/api/tareas/cerrar', { project: 'p', ids: ['T-004'] }, '')).status, 403);
  fs.rmSync(path.join(home, '.factory', 'state.json'), { force: true });
});

test('plan con hash (idea adaptada de ericrisco/rsc-harness): la acción masiva exige el plan visto; si el estado cambia, 409 PLAN_CAMBIADO y no se escribe nada', async () => {
  fs.rmSync(path.join(home, '.factory', 'state.json'), { force: true });
  w(path.join(colaDir('pending'), 'T-301-a.md'), '---\nid: T-301\nestado: pendiente\n---\nuno');
  w(path.join(colaDir('pending'), 'T-302-b.md'), '---\nid: T-302\nestado: pendiente\n---\ndos');
  const antes = () => fs.readdirSync(colaDir('pending')).sort().join('|');
  const foto = antes();
  const sinPlan = await post('/api/tareas/pausar', { project: 'p', ids: ['T-301', 'T-302'], motivo: 'x' });
  assert.equal(sinPlan.status, 409); assert.equal(sinPlan.json.codigo, 'PLAN_CAMBIADO'); assert.ok(sinPlan.json.plan.planHash);
  const p = await post('/api/plan', { project: 'p', op: 'pausar', ids: ['T-301', 'T-302', 'T-999'], motivo: 'x' });
  assert.equal(p.status, 200);
  assert.deepEqual(p.json.efectos.enEspera.map(x => x.id), ['T-301', 'T-302']);
  assert.equal(p.json.efectos.omitidas[0].id, 'T-999');
  assert.match(p.json.planHash, /^[0-9a-f]{64}$/);
  assert.equal(antes(), foto, 'el plan no escribe nada');
  assert.ok(!/en_espera/.test(fs.readFileSync(path.join(colaDir('pending'), 'T-301-a.md'), 'utf8')));
  assert.equal((await post('/api/plan', { project: 'p', op: 'pausar', ids: ['T-301', 'T-302', 'T-999'], motivo: 'x' })).json.planHash, p.json.planHash, 'mismo estado → mismo hash');
  w(path.join(colaDir('pending'), 'T-302-b.md'), '---\nid: T-302\nestado: pendiente\n---\ndos (editada)');
  const tarde = await post('/api/tareas/pausar', { project: 'p', ids: ['T-301', 'T-302', 'T-999'], motivo: 'x', planHash: p.json.planHash });
  assert.equal(tarde.status, 409); assert.equal(tarde.json.codigo, 'PLAN_CAMBIADO');
  assert.notEqual(tarde.json.plan.planHash, p.json.planHash);
  assert.ok(!/en_espera/.test(fs.readFileSync(path.join(colaDir('pending'), 'T-301-a.md'), 'utf8')), 'con el plan caducado no se toca ninguna');
  const ok = await post('/api/tareas/pausar', { project: 'p', ids: ['T-301', 'T-302', 'T-999'], motivo: 'x', planHash: tarde.json.plan.planHash });
  assert.equal(ok.status, 200); assert.deepEqual(ok.json.enEspera.map(x => x.id), ['T-301', 'T-302']);
  const otroMotivo = await post('/api/tareas/reanudar', { project: 'p', ids: ['T-301', 'T-302'], planHash: p.json.planHash });
  assert.equal(otroMotivo.status, 409, 'un hash de otra acción no vale');
  assert.equal((await post('/api/plan', { project: 'p', op: 'borrarTodo', ids: ['T-301'] })).status, 400);
  assert.equal((await post('/api/plan', { project: 'p', op: 'pausar', ids: ['T-301'] }, '')).status, 403);
  assert.equal((await post('/api/tareas/reanudar', { project: 'p', ids: ['T-301'] })).status, 200, 'una sola tarea no necesita plan');
});