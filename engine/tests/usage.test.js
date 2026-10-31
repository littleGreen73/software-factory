// Pruebas del resumen de consumo (fase G). Sin dependencias.
// Uso: node --test engine/tests/usage.test.js
import test, { before, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import { createServer } from '../dashboard/server.js';
import { usageSummary } from '../dashboard/status-lib.js';
import { formatCostUSD } from '../dashboard/ui.js';

test('unknown monetary costs are never displayed as free calls', () => {
  assert.equal(formatCostUSD(0, 3), 'coste desconocido (3)');
  assert.equal(formatCostUSD(0.5, 1), '$0.50 medidos + coste desconocido (1)');
  assert.equal(formatCostUSD(0, 0), '$0.00');
});

let tmp, home, app, port;
const L = o => JSON.stringify(o);
const filas = [
  L({ task: 'T-1', agent: 'builder', retry: false, model: 'claude-sonnet-5-5', wallMs: 60000, measured: true, input: 100, output: 50, cacheRead: 1000, cacheWrite: 200, costUSD: 0.5, turns: 5 }),
  L({ task: 'T-1', agent: 'reviewer', retry: false, model: 'claude-opus-5-5', wallMs: 20000, measured: true, input: 10, output: 5, cacheRead: 100, cacheWrite: 20, costUSD: 0.25, turns: 2 }),
  L({ task: 'T-1', agent: 'reviewer', retry: true, model: 'claude-opus-5-5', wallMs: 5000, measured: true, input: 1, output: 1, cacheRead: 0, cacheWrite: 0, costUSD: 0.01, turns: 1 }),
  L({ task: 'T-2', agent: 'builder', retry: false, model: 'claude-sonnet-5-5', wallMs: 1000, measured: false, timedOut: true }),
];

function request(url) {
  return new Promise((resolve, reject) => http.get({ host: '127.0.0.1', port, path: url }, res => {
    const c = []; res.on('data', d => c.push(d)); res.on('end', () => resolve({ status: res.statusCode, json: JSON.parse(Buffer.concat(c).toString('utf8')) }));
  }).on('error', reject));
}

before(async () => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-usage-'));
  home = path.join(tmp, 'p');
  fs.mkdirSync(path.join(home, '.factory'), { recursive: true });
  fs.mkdirSync(path.join(home, 'vault'), { recursive: true });
  fs.writeFileSync(path.join(home, '.factory', 'usage.jsonl'), '﻿' + filas.join('\r\n') + '\r\n{linea rota\r\n', 'utf8');
  const registryFile = path.join(tmp, 'projects.json');
  fs.writeFileSync(registryFile, JSON.stringify({ p: home }));
  app = createServer({ registryFile, token: 't' });
  port = await app.listen(0);
});
after(async () => { await app.close(); fs.rmSync(tmp, { recursive: true, force: true }); });

test('totales: suma tokens, coste, reintentos, no medidas y timeouts; ignora líneas rotas y BOM', () => {
  const u = usageSummary(home);
  assert.equal(u.hayDatos, true);
  assert.equal(u.total.llamadas, 4);
  assert.equal(u.total.input, 111); assert.equal(u.total.output, 56);
  assert.equal(u.total.costUSD, 0.76);
  assert.equal(u.total.reintentos, 1); assert.equal(u.total.sinMedir, 1); assert.equal(u.total.timeouts, 1);
});

test('por tarea, por agente+modelo y por modelo', () => {
  const u = usageSummary(home);
  assert.deepEqual(u.porTarea.map(t => [t.task, t.llamadas]), [['T-1', 3], ['T-2', 1]]);
  const rev = u.porAgente.find(a => a.agent === 'reviewer');
  assert.equal(rev.model, 'claude-opus-5-5'); assert.equal(rev.llamadas, 2); assert.equal(rev.reintentos, 1);
  assert.deepEqual(u.porModelo.map(m => m.model), ['claude-sonnet-5-5', 'claude-opus-5-5']);   // ordenado por coste
});

test('por proveedor: sin campo cuenta como claude y suma peticiones premium', () => {
  const home2 = path.join(tmp, 'p2');
  fs.mkdirSync(path.join(home2, '.factory'), { recursive: true });
  fs.writeFileSync(path.join(home2, '.factory', 'usage.jsonl'), [
    L({ task: 'T-1', agent: 'builder', model: 'm', wallMs: 1000, costUSD: 0.5 }),
    L({ task: 'T-1', agent: 'builder', model: 'gpt', provider: 'copilot', premiumRequests: 3, wallMs: 2000 }),
    L({ task: 'T-2', agent: 'builder', model: 'gpt', provider: 'copilot', premiumRequests: 1, wallMs: 2000 }),
  ].join('\n'), 'utf8');
  const p = usageSummary(home2).porProveedor;
  assert.deepEqual(p.map(x => [x.proveedor, x.llamadas, x.premium]), [['copilot', 2, 4], ['claude', 1, 0]]);
});

test('sin fichero: vacío y sin errores', () => {
  const u = usageSummary(path.join(tmp, 'no-existe'));
  assert.equal(u.hayDatos, false); assert.equal(u.total.llamadas, 0); assert.deepEqual(u.porTarea, []);
});

test('GET /api/estado rechaza historial dañado explícitamente y permite recuperar la fuente', async () => {
  const damaged = await request('/api/estado?project=p');
  assert.equal(damaged.status, 503);
  assert.match(damaged.json.error, /Línea inválida/);
  fs.writeFileSync(path.join(home, '.factory', 'usage.jsonl'), filas.join('\n') + '\n');
  const r = await request('/api/estado?project=p');
  assert.equal(r.status, 200);
  assert.equal(r.json.consumo.total.llamadas, 4);
});
