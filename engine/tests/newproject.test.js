// Pruebas de «Nuevo proyecto» (comprobación en seco, adoptar bóveda/repo existentes) y del wiki. Sin dependencias.
// Uso: node --test engine/tests/newproject.test.js   (el último test lanza new-project.ps1 de verdad: tarda ~30 s)
import test, { before, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import { execFileSync } from 'node:child_process';
import { createServer } from '../dashboard/server.js';
import { checkNew, loadRequired } from '../dashboard/newproject.js';

const engineDir = path.resolve(path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1')), '..');
let tmp, repo, vaultExistente, projectsRoot, registryFile, app, port, ctx;
const w = (p, txt) => { fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, txt, 'utf8'); };
const git = (cwd, ...a) => execFileSync('git', ['-C', cwd, '-c', 'user.name=t', '-c', 'user.email=t@t', ...a], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
const nivel = (r, id) => r.checks.find(c => c.id === id)?.nivel;

function request(method, url, body, headers = {}) {
  return new Promise((resolve, reject) => {
    const data = body ? JSON.stringify(body) : null;
    const req = http.request({ host: '127.0.0.1', port, path: url, method, headers: { ...(data ? { 'content-type': 'application/json', 'content-length': Buffer.byteLength(data) } : {}), ...headers } }, res => {
      const c = []; res.on('data', d => c.push(d)); res.on('end', () => resolve({ status: res.statusCode, json: JSON.parse(Buffer.concat(c).toString('utf8') || '{}') }));
    });
    req.on('error', reject); if (data) req.write(data); req.end();
  });
}
const post = (url, body) => request('POST', url, body, { 'x-factory-token': 't', host: `127.0.0.1:${port}` });

before(async () => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-np-'));
  repo = path.join(tmp, 'repo-hodie');
  fs.mkdirSync(repo); git(repo, 'init', '-q', '-b', 'main'); w(path.join(repo, 'package.json'), '{}'); git(repo, 'add', '-A'); git(repo, 'commit', '-q', '-m', 'base');
  vaultExistente = path.join(tmp, 'boveda-hodie');
  w(path.join(vaultExistente, '03_Arquitectura_y_Codigo', 'CONVENCIONES.md'), '# Convenciones propias de Hodie\n');
  w(path.join(vaultExistente, 'wiki', 'glosario.md'), '# Glosario de Hodie\n');
  w(path.join(vaultExistente, 'wiki', 'temas', 'pagos.md'), '# Pagos\nTexto sobre pagos.\n');
  w(path.join(vaultExistente, 'index.md'), '# Índice de Hodie\n');
  projectsRoot = path.join(tmp, 'factory-projects');
  registryFile = path.join(tmp, 'projects.json');
  fs.writeFileSync(registryFile, JSON.stringify({}));
  ctx = { registry: {}, projectsRoot, engineDir, registryFile, required: loadRequired(engineDir) };
  app = createServer({ registryFile, token: 't', projectsRoot, root: path.resolve(engineDir, '..') });
  port = await app.listen(0);
});
after(async () => { await app.close(); fs.rmSync(tmp, { recursive: true, force: true }); });

test('nombre: inválido, libre y repetido', () => {
  assert.equal(nivel(checkNew({ name: 'mi proyecto' }, ctx), 'nombre'), 'bad');
  assert.equal(nivel(checkNew({ name: 'hodie' }, ctx), 'nombre'), 'ok');
  assert.equal(nivel(checkNew({ name: 'hodie' }, { ...ctx, registry: { hodie: '/x' } }), 'nombre'), 'bad');
});

test('todo nuevo: repo vacío y bóveda de plantilla, sin errores', () => {
  const r = checkNew({ name: 'nuevo' }, ctx);
  assert.equal(r.ok, true);
  assert.ok(r.plan.some(p => /Repo vacío/.test(p)) && r.plan.some(p => /plantilla/.test(p)));
});

test('repo local válido: rama base y comando npm sin package.json', () => {
  const ok = checkNew({ name: 'hodie', repo, repoMode: 'clonar' }, ctx);
  assert.equal(nivel(ok, 'repo'), 'ok'); assert.equal(nivel(ok, 'rama'), 'ok');
  assert.equal(nivel(checkNew({ name: 'hodie', repo, baseBranch: 'develop' }, ctx), 'rama'), 'bad');
  const vacio = path.join(tmp, 'sin-pkg'); fs.mkdirSync(vacio); git(vacio, 'init', '-q', '-b', 'main'); git(vacio, 'commit', '-q', '--allow-empty', '-m', 'x');
  assert.equal(nivel(checkNew({ name: 'hodie', repo: vacio }, ctx), 'tests'), 'warn');
});

test('repo: carpeta que no es un repo, ruta inexistente, opciones tipo git y transportes peligrosos', () => {
  const noRepo = path.join(tmp, 'carpeta'); fs.mkdirSync(noRepo);
  assert.equal(nivel(checkNew({ name: 'a', repo: noRepo }, ctx), 'repo'), 'bad');
  assert.equal(nivel(checkNew({ name: 'a', repo: path.join(tmp, 'no-existe') }, ctx), 'repo'), 'bad');
  assert.equal(nivel(checkNew({ name: 'a', repo: '--upload-pack=calc' }, ctx), 'repo'), 'bad');
  assert.equal(nivel(checkNew({ name: 'a', repo: 'ext::sh -c calc' }, ctx), 'repo'), 'bad');
  assert.equal(nivel(checkNew({ name: 'a', repo: 'https://x.invalid/r.git', repoMode: 'enlazar' }, ctx), 'repo'), 'bad');
});

test('enlazar exige una carpeta local', () => {
  assert.equal(nivel(checkNew({ name: 'a', repoMode: 'enlazar' }, ctx), 'repo'), 'bad');
  assert.equal(nivel(checkNew({ name: 'a', repo, repoMode: 'enlazar' }, ctx), 'repo'), 'ok');
});

test('bóveda existente: se adopta y se listan solo los elementos que faltan', () => {
  const r = checkNew({ name: 'hodie', vault: vaultExistente }, ctx);
  assert.equal(nivel(r, 'boveda'), 'ok');
  assert.equal(nivel(r, 'estructura'), 'warn');
  const detalle = r.checks.find(c => c.id === 'estructura').detalle;
  assert.ok(detalle.includes('03_Arquitectura_y_Codigo/tasks/pending/'));
  assert.ok(!detalle.includes('CONVENCIONES.md'), 'la que ya existe no se vuelve a crear');
  assert.ok(!detalle.includes('wiki/glosario.md'));
  assert.equal(nivel(checkNew({ name: 'a', vault: path.join(tmp, 'no-existe') }, ctx), 'boveda'), 'bad');
});

test('el prompt de lecciones propone conocimiento local y deja la promoción general a la persona', () => {
  const prompt = fs.readFileSync(path.join(engineDir, '..', 'template', 'vault', 'prompts', 'lecciones_conocimiento.md'), 'utf8');
  assert.ok(ctx.required.files.includes('prompts/lecciones_conocimiento.md'));
  assert.match(prompt, /wiki\/lecciones\/AAAA-MM-DD-fase-N\.md/);
  assert.match(prompt, /_para_conocimiento\/AAAA-MM-DD-tema\.md/);
  assert.match(prompt, /No muevas nada a la bóveda de conocimiento/);
  assert.match(prompt, /Luis Miguel revisa/);
});

test('una bóveda no puede pertenecer a dos proyectos', () => {
  const home = path.join(tmp, 'otro'); fs.mkdirSync(home);
  fs.symlinkSync(vaultExistente, path.join(home, 'vault'), 'junction');
  const r = checkNew({ name: 'b', vault: vaultExistente }, { ...ctx, registry: { otro: home } });
  assert.equal(nivel(r, 'boveda'), 'bad');
});

test('comando de tests con comilla simple o salto de línea se rechaza', () => {
  assert.equal(nivel(checkNew({ name: 'a', testCmd: "npm test'; calc" }, ctx), 'tests'), 'bad');
  assert.equal(nivel(checkNew({ name: 'a', testCmd: 'npm test\ncalc' }, ctx), 'tests'), 'bad');
});

test('la comprobación no escribe nada', () => {
  const antes = fs.readdirSync(tmp).sort().join();
  checkNew({ name: 'nada', repo, vault: vaultExistente }, ctx);
  assert.equal(fs.readdirSync(tmp).sort().join(), antes);
  assert.ok(!fs.existsSync(path.join(projectsRoot, 'nada')));
  assert.ok(!fs.existsSync(path.join(vaultExistente, '03_Arquitectura_y_Codigo', 'tasks')), 'la bóveda sigue intacta');
});

test('POST /api/projects/check pide token y devuelve la comprobación', async () => {
  const sin = await request('POST', '/api/projects/check', { name: 'x' }, { host: `127.0.0.1:${port}` });
  assert.equal(sin.status, 403);
  const r = await post('/api/projects/check', { name: 'hodie', repo, vault: vaultExistente });
  assert.equal(r.status, 200);
  assert.equal(r.json.ok, true);
});

test('POST /api/projects/new con errores devuelve 409 con la comprobación y no crea nada', async () => {
  const r = await post('/api/projects/new', { name: 'mal nombre' });
  assert.equal(r.status, 409);
  assert.equal(r.json.comprobacion.ok, false);
  assert.ok(!fs.existsSync(path.join(projectsRoot, 'mal nombre')));
});

test('wiki: índice, glosario, carpeta de temas y grupo desconocido', async t => {
  t.after(() => fs.writeFileSync(registryFile, JSON.stringify({})));
  fs.writeFileSync(registryFile, JSON.stringify({ w: path.join(tmp, 'wproj') }));
  fs.mkdirSync(path.join(tmp, 'wproj'));
  fs.symlinkSync(vaultExistente, path.join(tmp, 'wproj', 'vault'), 'junction');
  const idx = await request('GET', '/api/wiki?project=w&grupo=indice');
  assert.match(idx.json.markdown, /Índice de Hodie/);
  const gl = await request('GET', '/api/wiki?project=w&grupo=glosario');
  assert.match(gl.json.markdown, /Glosario de Hodie/);
  const te = await request('GET', '/api/wiki?project=w&grupo=temas');
  assert.equal(te.json.total, 1); assert.match(te.json.markdown, /## pagos/);
  const lec = await request('GET', '/api/wiki?project=w&grupo=lecciones');
  assert.equal(lec.json.total, 0);
  assert.equal((await request('GET', '/api/wiki?project=w&grupo=../../etc')).status, 404);
  const st = await request('GET', '/api/status?project=w');
  assert.equal(path.resolve(st.json.vault).toLowerCase(), path.resolve(fs.realpathSync.native(vaultExistente)).toLowerCase());
});

test('con una bóveda adoptada, las rutas de Abrir/Copiar son las reales (Obsidian no reconoce la unión)', async t => {
  t.after(() => fs.writeFileSync(registryFile, JSON.stringify({})));
  const home = path.join(tmp, 'rproj'); fs.mkdirSync(home);
  fs.symlinkSync(vaultExistente, path.join(home, 'vault'), 'junction');
  w(path.join(vaultExistente, '02_Requisitos_y_Consultoria', 'specs', 'SPEC-100-prueba.md'), '# SPEC-100 · Prueba\n\n**Estado**: Borrador\n');
  fs.writeFileSync(registryFile, JSON.stringify({ r: home }));
  const d = await request('GET', '/api/design?project=r');
  const spec = d.json.docs.specs.find(s => s.id === 'SPEC-100');
  assert.ok(spec, 'la spec aparece');
  const real = fs.realpathSync.native(vaultExistente).toLowerCase();
  assert.ok(spec.ruta.toLowerCase().startsWith(real), `ruta real, no la de la unión: ${spec.ruta}`);
  assert.ok(!spec.ruta.toLowerCase().includes('rproj'));
});

test('crear de verdad: adopta la bóveda y el repo, completa lo que falta sin tocar lo existente y registra el proyecto', async () => {
  const conv = path.join(vaultExistente, '03_Arquitectura_y_Codigo', 'CONVENCIONES.md');
  const antes = fs.readFileSync(conv, 'utf8');
  const customPrompt = path.join(vaultExistente, 'prompts', 'lecciones_conocimiento.md');
  w(customPrompt, '# Custom project lessons\nDo not overwrite');
  const r = await post('/api/projects/new', { name: 'hodie', repo, repoMode: 'clonar', vault: vaultExistente, testCmd: 'npm run test:ci', baseBranch: 'main' });
  assert.equal(r.status, 201, JSON.stringify(r.json));
  const home = path.join(projectsRoot, 'hodie');
  assert.ok(fs.lstatSync(path.join(home, 'vault')).isSymbolicLink(), 'vault es una unión a la bóveda real');
  assert.equal(fs.readFileSync(conv, 'utf8'), antes, 'no se sobrescribe lo existente');
  assert.ok(fs.existsSync(path.join(vaultExistente, '03_Arquitectura_y_Codigo', 'tasks', 'pending')), 'se crea lo que faltaba');
  assert.ok(fs.existsSync(path.join(vaultExistente, 'wiki', 'lecciones')));
  assert.equal(fs.readFileSync(customPrompt, 'utf8'), '# Custom project lessons\nDo not overwrite');
  for (const name of ctx.required.files.filter(name => name.startsWith('prompts/') && name !== 'prompts/lecciones_conocimiento.md').concat('AGENTS.md')) {
    assert.equal(fs.readFileSync(path.join(vaultExistente, ...name.split('/')), 'utf8'), fs.readFileSync(path.join(engineDir, '..', 'template', 'vault', ...name.split('/')), 'utf8'), name);
  }
  assert.ok(fs.existsSync(path.join(home, 'target', 'package.json')), 'clon del repo');
  assert.notEqual(path.resolve(home, 'target'), path.resolve(repo));
  assert.match(fs.readFileSync(path.join(home, 'factory.psd1'), 'utf8'), /TestCmd\s*=\s*'npm run test:ci'/);
  assert.equal(JSON.parse(fs.readFileSync(registryFile, 'utf8').replace(/^﻿/, '')).hodie, home);
  const dup = await post('/api/projects/new', { name: 'hodie' });
  assert.equal(dup.status, 409);
});

test('bóveda compartida: sin marcarlo se rechaza; marcado, se crea el segundo proyecto y se reparten las tareas', async () => {
  const pend = path.join(vaultExistente, '03_Arquitectura_y_Codigo', 'tasks', 'pending');
  w(path.join(pend, 'T-1-antigua.md'), '---\nid: T-1\ntitulo: "Antigua"\n---\ntarea');           // pendiente de «hodie» sin proyecto: (anterior a compartir)
  const sin = await post('/api/projects/check', { name: 'hodie2', repo, vault: vaultExistente });
  assert.equal(sin.json.ok, false); assert.equal(nivel(sin.json, 'boveda'), 'bad');
  const rechazado = await post('/api/projects/new', { name: 'hodie2', repo, vault: vaultExistente });
  assert.equal(rechazado.status, 409);
  const hueco = await post('/api/projects/check', { name: 'hodie2', repo, vault: vaultExistente, sharedVault: true });
  assert.equal(hueco.json.ok, true); assert.equal(nivel(hueco.json, 'compartida'), 'warn');
  assert.ok(hueco.json.checks.find(c => c.id === 'compartida').titulo.includes('hodie'));
  const solo = await post('/api/projects/check', { name: 'otro', vault: path.join(tmp, 'boveda-nueva-xyz'), sharedVault: true });
  assert.equal(solo.json.ok, false, 'compartir exige una bóveda que ya tenga dueño');

  const r = await post('/api/projects/new', { name: 'hodie2', repo, repoMode: 'clonar', vault: vaultExistente, sharedVault: true, testCmd: 'node --test', baseBranch: 'main' });
  assert.equal(r.status, 201, JSON.stringify(r.json));
  const cfg = n => fs.readFileSync(path.join(projectsRoot, n, 'factory.psd1'), 'utf8');
  assert.match(cfg('hodie2'), /ProjectName\s*=\s*'hodie2'/); assert.match(cfg('hodie2'), /SharedVault\s*=\s*\$true/);
  assert.match(cfg('hodie'), /SharedVault\s*=\s*\$true/, 'el proyecto que ya existía pasa a compartida');
  assert.match(cfg('hodie'), /ProjectName\s*=\s*'hodie'/);
  assert.match(fs.readFileSync(path.join(pend, 'T-1-antigua.md'), 'utf8'), /^proyecto: hodie$/m, 'su tarea pendiente sin proyecto se le anota');

  w(path.join(pend, 'T-2-nueva.md'), '---\nid: T-2\nproyecto: hodie2\n---\ntarea');
  w(path.join(pend, 'T-3-huerfana.md'), '---\nid: T-3\n---\ntarea');
  const a = (await request('GET', '/api/status?project=hodie')).json, b = (await request('GET', '/api/status?project=hodie2')).json;
  assert.deepEqual(a.pendientes, ['T-1-antigua.md']);
  assert.deepEqual(b.pendientes, ['T-2-nueva.md']);
  assert.equal(a.compartida, true); assert.deepEqual(b.sinProyecto, ['T-3-huerfana.md']);
});
