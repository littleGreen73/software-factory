// Pruebas de la actividad en vivo (barra de estado). Sin dependencias.
// Uso: node --test engine/tests/live.test.js
import test, { before, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import { createServer } from '../dashboard/server.js';
import { liveSummary, humanizeLive } from '../dashboard/status-lib.js';

let tmp, home, app, port;
const L = o => JSON.stringify({ ts: '2026-10-30T10:00:00', agent: 'builder', task: 'T-9', ...o });
const write = lineas => fs.writeFileSync(path.join(home, '.factory', 'live.jsonl'), lineas.join('\n') + '\n', 'utf8');

function request(url) {
  return new Promise((resolve, reject) => http.get({ host: '127.0.0.1', port, path: url }, res => {
    const c = []; res.on('data', d => c.push(d)); res.on('end', () => resolve({ status: res.statusCode, json: JSON.parse(Buffer.concat(c).toString('utf8')) }));
  }).on('error', reject));
}

before(async () => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-live-'));
  home = path.join(tmp, 'p');
  fs.mkdirSync(path.join(home, '.factory'), { recursive: true });
  fs.mkdirSync(path.join(home, 'vault'), { recursive: true });
  const registryFile = path.join(tmp, 'projects.json');
  fs.writeFileSync(registryFile, JSON.stringify({ p: home }));
  app = createServer({ registryFile, token: 't' });
  port = await app.listen(0);
});
after(async () => { await app.close(); fs.rmSync(tmp, { recursive: true, force: true }); });

test('humanizeLive: cada herramienta se dice en español y con el fichero corto', () => {
  assert.equal(humanizeLive({ kind: 'tool', name: 'Read', target: 'C:\\r\\web\\js\\store.js' }), 'Leyendo js/store.js');
  assert.equal(humanizeLive({ kind: 'tool', name: 'Edit', target: '/a/b/c.js' }), 'Editando b/c.js');
  assert.equal(humanizeLive({ kind: 'tool', name: 'Write', target: 'test/humo.test.js' }), 'Escribiendo test/humo.test.js');
  assert.equal(humanizeLive({ kind: 'tool', name: 'Grep', target: 'macros' }), 'Buscando «macros»');
  assert.equal(humanizeLive({ kind: 'tool', name: 'Bash', target: 'node --test' }), 'Ejecutando node --test');
  assert.equal(humanizeLive({ kind: 'step', text: 'Tests en verde' }), 'Tests en verde');
  assert.match(humanizeLive({ kind: 'start', agent: 'builder', model: 'm' }), /Arranca builder \(m\)/);
});

test('sin actividad ni tarea: vacío y sin errores', () => {
  const l = liveSummary(path.join(tmp, 'no-existe'));
  assert.equal(l.estado, null); assert.equal(l.herramientas, 0); assert.deepEqual(l.recientes, []);
});

test('resumen de la llamada en curso: última acción, herramientas, recientes y cuota', () => {
  write([
    L({ kind: 'start', model: 'claude-sonnet-5-5', ts: '2026-10-30T10:00:00' }),
    L({ kind: 'tool', name: 'Read', target: 'CONVENCIONES.md', ts: '2026-10-30T10:00:05' }),
    L({ kind: 'quota', limit: 'seven_day', status: 'allowed', utilization: 0.5, resetsAt: 1 }),
    L({ kind: 'tool', name: 'Write', target: 'test/humo.test.js', ts: '2026-10-30T10:00:20' }),
    '{línea cortada',
  ]);
  fs.writeFileSync(path.join(home, '.factory', 'state.json'), JSON.stringify({ id: 'T-9', status: 'en curso', nextStage: 'build', round: 2 }));
  const l = liveSummary(home);
  assert.equal(l.estado, 'en curso'); assert.equal(l.tarea, 'T-9'); assert.equal(l.vuelta, 2); assert.equal(l.etapa, 'build');
  assert.equal(l.agente, 'builder'); assert.equal(l.modelo, 'claude-sonnet-5-5');
  assert.equal(l.ultima, 'Escribiendo test/humo.test.js');
  assert.equal(l.herramientas, 2); assert.equal(l.inicio, '2026-10-30T10:00:00'); assert.equal(l.terminada, false);
  assert.deepEqual(l.recientes.map(r => r.texto), ['Escribiendo test/humo.test.js', 'Leyendo CONVENCIONES.md', 'Arranca builder (claude-sonnet-5-5)']);
  assert.equal(l.cuota.uso, 0.5);
});

test('solo cuenta la última llamada al agente y detecta que terminó', () => {
  write([
    L({ kind: 'start', agent: 'builder' }), L({ kind: 'tool', name: 'Read', target: 'a.js', agent: 'builder' }), L({ kind: 'end', agent: 'builder' }),
    L({ kind: 'start', agent: 'reviewer' }), L({ kind: 'end', agent: 'reviewer', ok: true }),
  ]);
  const l = liveSummary(home);
  assert.equal(l.agente, 'reviewer'); assert.equal(l.herramientas, 0); assert.equal(l.terminada, true);
});

test('etapas del motor sin agente (tests) y tarea pausada con su motivo', () => {
  write([L({ kind: 'step', agent: 'motor', text: 'Ejecutando los tests: node --test' })]);
  fs.writeFileSync(path.join(home, '.factory', 'state.json'), JSON.stringify({ id: 'T-9', status: 'pausada', pauseReason: 'cuota', nextStage: 'review' }));
  const l = liveSummary(home);
  assert.equal(l.agente, 'motor'); assert.equal(l.ultima, 'Ejecutando los tests: node --test');
  assert.equal(l.estado, 'pausada'); assert.equal(l.motivo, 'cuota');
});

test('GET /api/live devuelve el resumen y 404 con un proyecto desconocido', async () => {
  const r = await request('/api/live?project=p');
  assert.equal(r.status, 200); assert.equal(r.json.tarea, 'T-9');
  assert.equal((await request('/api/live?project=nada')).status, 404);
});
