// Quitar un proyecto de la factoría: solo sale del registro; los ficheros se conservan y el motor en marcha lo impide.
import test, { before, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import { fileURLToPath } from 'node:url';
import { createServer } from '../dashboard/server.js';

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const TOKEN = 'token-quitar';
let tmp, registryFile, a, b, app, port;

const post = (url, body, headers = { 'x-factory-token': TOKEN }) => new Promise((resolve, reject) => {
  const data = JSON.stringify(body);
  const req = http.request({ host: '127.0.0.1', port, path: url, method: 'POST', headers: { 'content-type': 'application/json', 'content-length': Buffer.byteLength(data), ...headers } }, res => {
    const c = []; res.on('data', x => c.push(x));
    res.on('end', () => { let json = null; try { json = JSON.parse(Buffer.concat(c).toString('utf8')); } catch {} resolve({ status: res.statusCode, json }); });
  });
  req.on('error', reject); req.write(data); req.end();
});
const reg = () => JSON.parse(fs.readFileSync(registryFile, 'utf8'));

before(async () => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-quitar-'));
  a = path.join(tmp, 'a'); b = path.join(tmp, 'b');
  for (const d of [a, b]) fs.mkdirSync(path.join(d, 'vault'), { recursive: true });
  fs.writeFileSync(path.join(a, 'vault', 'nota.md'), '# nota\n');
  registryFile = path.join(tmp, 'projects.json');
  fs.writeFileSync(registryFile, JSON.stringify({ a, b }));
  app = createServer({ root: repo, registryFile, projectsRoot: path.join(tmp, 'p'), providersFile: path.join(tmp, 'providers.json'), token: TOKEN, guideDir: repo });
  port = await app.listen(0);
});
after(async () => { await app.close(); fs.rmSync(tmp, { recursive: true, force: true, maxRetries: 5 }); });

test('exige token, confirmación y un proyecto registrado', async () => {
  assert.equal((await post('/api/projects/quitar', { name: 'a', confirmar: true }, {})).status, 403);
  assert.equal((await post('/api/projects/quitar', { name: 'a' })).status, 400);
  assert.equal((await post('/api/projects/quitar', { name: 'zzz', confirmar: true })).status, 404);
  assert.deepEqual(Object.keys(reg()), ['a', 'b']);
});

test('un proyecto con el motor en marcha no se quita', async () => {
  fs.mkdirSync(path.join(b, '.factory'), { recursive: true });
  fs.writeFileSync(path.join(b, '.factory', 'state.json'), JSON.stringify({ id: 'T-001', status: 'en curso' }));
  assert.equal((await post('/api/projects/quitar', { name: 'b', confirmar: true })).status, 409);
  assert.ok(reg().b);
});

test('quitar deja el registro sin el proyecto, con copia, y conserva los ficheros', async () => {
  const r = await post('/api/projects/quitar', { name: 'a', confirmar: true });
  assert.equal(r.status, 200, JSON.stringify(r.json));
  assert.deepEqual(Object.keys(reg()), ['b']);
  assert.ok(fs.existsSync(r.json.copiaRegistro));
  assert.ok(fs.existsSync(path.join(a, 'vault', 'nota.md')));
});
