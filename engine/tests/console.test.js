// Pruebas de la consola del panel: lista cerrada de acciones, validación, un solo trabajo a la vez, sondeo y parada. Sin dependencias.
// Los trabajos de prueba son scripts de node (no se lanza el motor real ni se gasta cuota).
// Uso: node --test engine/tests/console.test.js
import test, { before, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import { createServer } from '../dashboard/server.js';
import { ACTIONS } from '../dashboard/console.js';
import { executionReviewText } from '../dashboard/ui.js';
import { executionPreview, configVersion } from '../dashboard/execution-preview.js';
import { bindConsola, prepararAccion, toggleConsola } from '../dashboard/consola.js';

let tmp, home, app, port, providersFile, script = '';
const request = (method, url, body, headers = {}) => new Promise((resolve, reject) => {
  const data = body ? JSON.stringify(body) : null;
  const req = http.request({ host: '127.0.0.1', port, path: url, method, headers: { host: `127.0.0.1:${port}`, ...(data ? { 'content-type': 'application/json', 'content-length': Buffer.byteLength(data) } : {}), ...headers } }, res => {
    const c = []; res.on('data', d => c.push(d)); res.on('end', () => resolve({ status: res.statusCode, json: JSON.parse(Buffer.concat(c).toString('utf8') || '{}') }));
  });
  req.on('error', reject); if (data) req.write(data); req.end();
});
const post = (url, body) => request('POST', url, body, { 'x-factory-token': 't' });
const esperar = async (cond, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await cond(); if (v) return v; await new Promise(r => setTimeout(r, 100)); } throw new Error('tiempo agotado'); };

test('configured tests UI sends explicit confirmation after its reviewed preview', async t => {
  const savedDocument = Object.getOwnPropertyDescriptor(globalThis, 'document');
  const savedConfirm = Object.getOwnPropertyDescriptor(globalThis, 'confirm');
  const handlers = [], sent = [];
  globalThis.document = { getElementById: () => null, querySelector: () => ({ content: 'synthetic' }), addEventListener() {} };
  globalThis.confirm = () => true;
  t.after(() => {
    toggleConsola(false);
    if (savedDocument) Object.defineProperty(globalThis, 'document', savedDocument);
    else delete globalThis.document;
    if (savedConfirm) Object.defineProperty(globalThis, 'confirm', savedConfirm);
    else delete globalThis.confirm;
  });
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    let value;
    if (url.startsWith('/api/console/actions')) value = { acciones: [{ id: 'tests', label: 'Tests', campos: [], cuesta: false }] };
    else if (url === '/api/console/preview') value = {
      label: 'Tests', project: 'demo', action: 'tests', args: {}, version: 'reviewed-tests',
      providers: {}, effects: 'Configured command', isolation: 'No sandbox',
      config: { fallback: [], limits: {}, testCommand: 'synthetic', prRemote: 'origin' },
    };
    else if (url === '/api/console/start') { sent.push(JSON.parse(options.body)); value = { id: 'synthetic' }; }
    else value = { status: 'ok', action: 'tests', label: 'Tests', lineas: [], total: 0 };
    return { ok: true, json: async () => value };
  });
  bindConsola({ classList: { toggle() {} }, setAttribute() {}, querySelector: () => null,
    addEventListener: (name, fn) => { if (name === 'click') handlers.push(fn); } }, () => 'demo');
  await prepararAccion('tests');
  handlers.forEach(handler => handler({ target: { closest: () => ({ dataset: { co: 'run' } }) } }));
  await esperar(() => sent.length);
  assert.equal(sent[0].confirmar, true);
  assert.equal(sent[0].reviewedVersion, 'reviewed-tests');
  assert.deepEqual(sent[0].args, {});
});

before(async () => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-console-'));
  home = path.join(tmp, 'p');
  fs.mkdirSync(path.join(home, 'target'), { recursive: true });
  fs.mkdirSync(path.join(home, '.factory'), { recursive: true });
  fs.writeFileSync(path.join(home, 'factory.psd1'), "@{\n    TestCmd = 'node --test'\n}\n");
  const registryFile = path.join(tmp, 'projects.json');
  fs.writeFileSync(registryFile, JSON.stringify({ p: home }));
  providersFile = path.join(tmp, 'providers.json');
  fs.writeFileSync(providersFile, '{}');
  app = createServer({ registryFile, providersFile, token: 't', consoleBuild: () => ({ cmd: process.execPath, args: ['-e', script] }) });
  port = await app.listen(0);
});
after(async () => { await post('/api/console/stop', {}); await new Promise(r => setTimeout(r, 300)); await app.close(); fs.rmSync(tmp, { recursive: true, force: true }); });

test('lista de acciones: solo las cerradas, y «run» avisa de que gasta cuota', async () => {
  const r = await request('GET', '/api/console/actions');
  assert.equal(r.status, 200);
  assert.deepEqual(r.json.acciones.map(a => a.id).sort(), Object.keys(ACTIONS).filter(k => !ACTIONS[k].oculta).sort());
  assert.ok(!r.json.acciones.some(a => a.id === 'chat'), 'el chat tiene su propia pestaña');
  assert.equal(r.json.acciones.find(a => a.id === 'run').cuesta, true);
  assert.equal(r.json.acciones.find(a => a.id === 'status').cuesta, false);
});

test('execution preview reads actual configuration without running actions or writing chat', async () => {
  const file = path.join(home, 'factory.psd1'), original = fs.readFileSync(file, 'utf8');
  try {
    fs.writeFileSync(file, "@{ Provider='codex'; Providers=@{ reviewer='copilot' }; Models=@{ builder='modelo' }; ProviderFallback=@('claude'); MaxCallsPerProject=2; AutoPR=$true; AutoMergeBajo=$true; PrRemote='publicacion'; TestCmd='echo review-only'; PrivateValue='secret-not-in-preview' }");
    const r = await post('/api/console/preview', { project: 'p', action: 'run', args: { max: 1 } });
    assert.equal(r.status, 200);
    assert.equal(r.json.providers.builder.provider, 'codex');
    assert.equal(r.json.providers.reviewer.provider, 'copilot');
    assert.equal(r.json.config.limits.MaxCallsPerProject, 2);
    assert.equal(r.json.repository, path.join(home, 'target'));
    assert.match(r.json.version, /^[a-f0-9]{64}$/);
    assert.equal(r.json.config.autoPR, true);
    assert.equal(r.json.config.autoMergeBajo, true);
    assert.doesNotMatch(JSON.stringify(r.json), /secret-not-in-preview|PrivateValue/);
    assert.match(executionReviewText(r.json), /AutoPR: activo/);
    assert.match(executionReviewText(r.json), /TestCmd: echo review-only/);
    assert.equal((await request('GET', '/api/console/actions')).json.actual, null);
    const chat = await post('/api/console/preview', { project: 'p', action: 'chat', args: { conv: 'preview1', mensaje: 'no escribir' } });
    assert.equal(chat.status, 200);
    assert.equal(chat.json.providers.assistant.provider, 'codex');
    assert.equal(fs.existsSync(path.join(home, '.factory', 'chat', 'preview1.jsonl')), false);
    const publish = await post('/api/console/preview', { project: 'p', action: 'publicar', args: { modo: 'publicar' } });
    assert.match(publish.json.effects, /auto-merge/);
    assert.equal((await post('/api/console/start', { project: 'p', action: 'run', args: { max: 1 }, confirmar: true, reviewedVersion: 'stale' })).status, 409);
    assert.equal((await request('POST', '/api/console/preview', { project: 'p', action: 'status' })).status, 403);
    assert.equal((await post('/api/console/preview', { project: 'p', action: 'arbitrary' })).status, 400);
    fs.writeFileSync(file, '@{ INVALID');
    assert.equal((await post('/api/console/preview', { project: 'p', action: 'run' })).status, 503);
  } finally { fs.writeFileSync(file, original); }
});

test('preview resolves custom model/adapter without secrets and rejects config changes during review', async () => {
  const engineDir = path.join(tmp, 'preview-engine');
  fs.mkdirSync(engineDir);
  fs.writeFileSync(path.join(engineDir, 'providers.json'), JSON.stringify({ custom: { adaptador: 'codex', modelo: 'custom-model', env: { API_KEY: 'private-test-value' } } }));
  const configuration = { roles: Object.fromEntries(['spec_writer', 'builder', 'reviewer', 'assistant', 'vault_prompt'].map(role => [role, { provider: role === 'builder' ? 'custom' : 'claude', model: 'default' }])), fallback: [], limits: {}, autoPR: false, autoMergeBajo: false, prRemote: 'origin' };
  const r = await executionPreview(engineDir, home, 'run', {}, async () => ({ stdout: JSON.stringify(configuration) }));
  assert.equal(r.providers.builder.adapter, 'codex');
  assert.equal(r.providers.builder.model, 'custom-model');
  assert.match(r.providers.builder.billing, /CLI Codex/);
  assert.doesNotMatch(JSON.stringify(r), /private-test-value|API_KEY/);
  const before = configVersion(home, engineDir);
  fs.writeFileSync(path.join(engineDir, 'providers.json'), '{}');
  assert.notEqual(configVersion(home, engineDir), before);
  await assert.rejects(executionPreview(engineDir, home, 'run', {}, async () => {
    fs.writeFileSync(path.join(engineDir, 'providers.json'), '{"changed":{}}');
    return { stdout: JSON.stringify(configuration) };
  }), e => e.status === 409);
  await assert.rejects(executionPreview(engineDir, home, 'run', {}, async () => { throw new Error('sensitive raw stdout'); }), e => e.status === 503 && !e.message.includes('sensitive'));
});

test('execution preview distinguishes direct API billing from CLI subscriptions', async () => {
  const engineDir = path.join(tmp, 'api-preview-engine');
  fs.mkdirSync(engineDir);
  fs.writeFileSync(path.join(engineDir, 'providers.json'), JSON.stringify({ account1: { adaptador: 'openai-api', modelo: 'fixture-model', env: { OPENAI_API_KEY: 'private-test-value' } } }));
  const configuration = { roles: Object.fromEntries(['spec_writer', 'builder', 'reviewer', 'assistant', 'vault_prompt'].map(role => [role, { provider: role === 'builder' ? 'account1' : 'claude', model: 'default' }])), fallback: [], limits: {}, autoPR: false, autoMergeBajo: false, prRemote: 'origin' };
  const r = await executionPreview(engineDir, home, 'run', {}, async () => ({ stdout: JSON.stringify(configuration) }));
  assert.equal(r.providers.builder.adapter, 'openai-api');
  assert.match(r.providers.builder.billing, /API directa.*facturado/);
  assert.match(executionReviewText(r), /no usa la suscripción del CLI/);
  assert.doesNotMatch(JSON.stringify(r), /private-test-value|OPENAI_API_KEY/);
});

test('server uses the same provider file for configuration, review and child environment', async () => {
  const file = path.join(home, 'factory.psd1'), original = fs.readFileSync(file, 'utf8');
  try {
    fs.writeFileSync(file, "@{ Provider='local1' }");
    fs.writeFileSync(providersFile, JSON.stringify({ local1: { adaptador: 'codex', modelo: 'fixture-model', env: {} } }));
    const r = await post('/api/console/preview', { project: 'p', action: 'chat', args: { conv: 'review1', mensaje: 'fixture' } });
    assert.equal(r.status, 200);
    assert.equal(r.json.providers.assistant.model, 'fixture-model');
    const version = r.json.version;
    fs.writeFileSync(providersFile, '{}');
    assert.equal((await post('/api/console/start', { project: 'p', action: 'chat', args: { conv: 'review1', mensaje: 'fixture' }, confirmar: true, reviewedVersion: version })).status, 409);
    script = 'console.log(process.env.FACTORY_PROVIDERS)';
    const job = await post('/api/console/start', { project: 'p', action: 'status' });
    assert.equal(job.status, 202);
    const result = await esperar(async () => { const p = await request('GET', `/api/console/job?id=${job.json.id}`); return p.json.status !== 'running' && p.json; });
    assert.ok(result.lineas.includes(providersFile));
  } finally { fs.writeFileSync(file, original); fs.writeFileSync(providersFile, '{}'); }
});

test('las acciones construyen sus comandos con argumentos separados (sin shell ni interpolación)', () => {
  const ctx = { name: 'hodie', home, script: f => path.join('E', 'scripts', f) };
  const run = ACTIONS.run.build(ctx, { max: 2 });
  assert.equal(run.cmd, 'powershell'); assert.deepEqual(run.args.slice(-4), ['-Project', 'hodie', '-Max', '2']);
  assert.deepEqual(ACTIONS.prompt.build(ctx, { agent: 'builder' }).args.slice(-4), ['-Stage', 'prompt', '-Agent', 'builder']);
  const t = ACTIONS.tests.build(ctx, {});
  assert.deepEqual([t.cmd, t.args.at(-1)], ['cmd', 'node --test']); assert.equal(t.cwd, path.join(home, 'target'));
});

test('validación: acción desconocida, proyecto, confirmación de cuota y argumentos', async () => {
  assert.equal((await post('/api/console/start', { project: 'p', action: 'rm -rf' })).status, 400);
  assert.equal((await post('/api/console/start', { project: 'p', action: 'status;calc' })).status, 400);
  assert.equal((await post('/api/console/start', { project: '..\\x', action: 'status' })).status, 400);
  assert.equal((await post('/api/console/start', { project: 'nada', action: 'status' })).status, 404);
  assert.equal((await post('/api/console/start', { project: 'p', action: 'run' })).status, 400, 'run exige confirmar');
  assert.equal((await post('/api/console/start', { project: 'p', action: 'run', confirmar: true, args: { max: 9 } })).status, 400);
  assert.equal((await post('/api/console/start', { project: 'p', action: 'prompt', args: { agent: 'otro' } })).status, 400);
  assert.equal((await post('/api/console/start', { project: 'p', action: 'import-issues', args: { repo: 'a b; calc', label: 'factory' } })).status, 400);
  assert.equal((await post('/api/console/start', { project: 'p', action: 'import-issues', args: { repo: 'u/hodie', label: 'x`y' } })).status, 400);
});

test('escribir exige token', async () => {
  const sin = await request('POST', '/api/console/start', { project: 'p', action: 'status' });
  assert.equal(sin.status, 403);
  assert.equal((await request('POST', '/api/console/stop', {})).status, 403);
});

test('un trabajo termina bien: salida por sondeo incremental y registro en console.log', async () => {
  script = "console.log('hola'); console.log('adios');";
  const r = await post('/api/console/start', { project: 'p', action: 'status' });
  assert.equal(r.status, 202);
  const fin = await esperar(async () => { const j = await request('GET', `/api/console/job?id=${r.json.id}`); return j.json.status !== 'running' ? j.json : null; });
  assert.equal(fin.status, 'ok'); assert.equal(fin.exit, 0); assert.deepEqual(fin.lineas, ['hola', 'adios']);
  const inc = await request('GET', `/api/console/job?id=${r.json.id}&desde=1`);
  assert.deepEqual(inc.json.lineas, ['adios']); assert.equal(inc.json.total, 2);
  const lg = fs.readFileSync(path.join(home, '.factory', 'console.log'), 'utf8');
  assert.match(lg, /INICIO status/); assert.match(lg, /FIN status · ok/);
});

test('un trabajo que falla queda como error con su código', async () => {
  script = "console.error('mal'); process.exit(3);";
  const r = await post('/api/console/start', { project: 'p', action: 'status' });
  const fin = await esperar(async () => { const j = await request('GET', `/api/console/job?id=${r.json.id}`); return j.json.status !== 'running' ? j.json : null; });
  assert.equal(fin.status, 'error'); assert.equal(fin.exit, 3); assert.ok(fin.lineas.includes('mal'));
});

test('solo un trabajo a la vez; se puede parar y entonces entra el siguiente', async () => {
  script = "console.log('arranca'); setInterval(() => {}, 1000);";
  const a = await post('/api/console/start', { project: 'p', action: 'status' });
  assert.equal(a.status, 202);
  await esperar(async () => (await request('GET', `/api/console/job?id=${a.json.id}`)).json.lineas.includes('arranca'));
  assert.equal((await post('/api/console/start', { project: 'p', action: 'status' })).status, 409);
  assert.equal((await request('GET', '/api/console/actions')).json.actual.id, a.json.id);
  assert.equal((await post('/api/console/stop', {})).json.parado, true);
  const fin = await esperar(async () => { const j = await request('GET', `/api/console/job?id=${a.json.id}`); return j.json.status !== 'running' ? j.json : null; });
  assert.equal(fin.status, 'parado');
  assert.equal((await request('GET', '/api/console/actions')).json.actual, null);
  script = "console.log('otra');";
  assert.equal((await post('/api/console/start', { project: 'p', action: 'status' })).status, 202);
  await esperar(async () => (await request('GET', '/api/console/actions')).json.actual === null);
});

test('prompts de la bóveda: la lista sale del disco, sin los ajustes de agentes, y no se acepta otro nombre', async () => {
  const pr = path.join(home, 'vault', 'prompts');
  fs.mkdirSync(pr, { recursive: true });
  for (const f of ['status_update.md', 'wiki_compilar.md', 'builder.override.md', 'raro nombre.md', 'notas.txt']) fs.writeFileSync(path.join(pr, f), '# x');
  const r = await request('GET', '/api/console/actions?project=p');
  const campo = r.json.acciones.find(a => a.id === 'vault-prompt').campos.find(c => c.name === 'prompt');
  assert.deepEqual(campo.opciones, ['status_update.md', 'wiki_compilar.md']);
  assert.equal(r.json.acciones.find(a => a.id === 'vault-prompt').cuesta, true);
  const sin = await request('GET', '/api/console/actions');
  assert.deepEqual(sin.json.acciones.find(a => a.id === 'vault-prompt').campos[0].opciones, []);
  const mal = nombre => post('/api/console/start', { project: 'p', action: 'vault-prompt', confirmar: true, args: { prompt: nombre } });
  assert.equal((await mal('../../x.md')).status, 400);
  assert.equal((await mal('builder.override.md')).status, 400);
  assert.equal((await mal('no-existe.md')).status, 400);
  assert.equal((await post('/api/console/start', { project: 'p', action: 'vault-prompt', args: { prompt: 'status_update.md' } })).status, 400, 'gasta cuota: exige confirmar');
});

test('prompts de la bóveda: se lanza con el fichero y la indicación saneada como argumentos separados', async () => {
  const ctx = { name: 'hodie', home, script: f => path.join('E', 'scripts', f) };
  const b = ACTIONS['vault-prompt'].build(ctx, { prompt: 'status_update.md', nota: 'sobre SPEC-004' });
  assert.deepEqual(b.args.slice(-6), ['-Stage', 'vaultprompt', '-Agent', 'status_update.md', '-Note', 'sobre SPEC-004']);
  assert.ok(!ACTIONS['vault-prompt'].build(ctx, { prompt: 'status_update.md', nota: '' }).args.includes('-Note'));
  script = "console.log('ok');";
  const r = await post('/api/console/start', { project: 'p', action: 'vault-prompt', confirmar: true, args: { prompt: 'status_update.md', nota: 'a "b" `c`' } });
  assert.equal(r.status, 202);
  await esperar(async () => (await request('GET', '/api/console/actions')).json.actual === null);
});

test('parar sin nada en marcha y trabajo desconocido', async () => {
  assert.equal((await post('/api/console/stop', {})).json.parado, false);
  assert.equal((await request('GET', '/api/console/job?id=999')).status, 404);
});

test('chat: exige confirmar, valida la conversación, guarda el mensaje y lanza la etapa chat sin texto libre en el comando', async () => {
  const ctx = { name: 'hodie', home, script: f => path.join('E', 'scripts', f) };
  const b = ACTIONS.chat.build(ctx, { conv: 'conv12345', mensaje: 'hola' });
  assert.deepEqual(b.args.slice(-4), ['-Stage', 'chat', '-Agent', 'conv12345']);
  assert.ok(!b.args.includes('hola'));
  assert.throws(() => ACTIONS.chat.build(ctx, { conv: '../x', mensaje: 'hola' }), e => e.status === 400);
  assert.equal((await post('/api/console/start', { project: 'p', action: 'chat', args: { conv: 'conv12345', mensaje: 'hola' } })).status, 400, 'gasta cuota: exige confirmar');
  assert.equal((await post('/api/console/start', { project: 'p', action: 'chat', confirmar: true, args: { conv: '../x', mensaje: 'hola' } })).status, 400);
});

test('publicar: simular no pide confirmación; publicar de verdad sí, y el comando lleva -Publicar solo entonces', async () => {
  const ctx = { name: 'hodie', home, script: f => path.join('E', 'scripts', f) };
  assert.ok(!ACTIONS.publicar.build(ctx, { modo: 'simular' }).args.includes('-Publicar'));
  assert.ok(ACTIONS.publicar.build(ctx, { modo: 'publicar' }).args.includes('-Publicar'));
  assert.equal((await request('GET', '/api/console/actions')).json.acciones.find(a => a.id === 'publicar').publica, true);
  assert.equal((await post('/api/console/start', { project: 'p', action: 'publicar', args: { modo: 'publicar' } })).status, 400, 'escribe en GitHub: exige confirmar');
  assert.equal((await post('/api/console/start', { project: 'p', action: 'publicar', args: { modo: 'otro' } })).status, 400);
  script = "console.log('ok');";
  assert.equal((await post('/api/console/start', { project: 'p', action: 'publicar', args: { modo: 'simular' } })).status, 202);
  await esperar(async () => (await request('GET', '/api/console/actions')).json.actual === null);
});
