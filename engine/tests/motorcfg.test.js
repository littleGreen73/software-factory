import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import * as m from '../dashboard/motorcfg.js';

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'motorcfg-'));
const root = path.join(tmp, 'root'), home = path.join(tmp, 'p1');
const w = (p, t) => { fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, t); };
w(path.join(root, 'engine', 'prompts', 'builder.md'), 'v1');
w(path.join(root, 'template', 'vault', 'AGENTS.md'), 'plantilla v1');
w(path.join(root, 'template', 'vault', 'CLAUDE.md'), 'claude v1');
w(path.join(home, 'vault', 'CLAUDE.md'), 'personalizado');

test('rechaza rutas fuera del motor y guarda con backup', () => {
  assert.throws(() => m.leer(root, { tipo: 'prompt', rel: '../x.md' }), /no válida/);
  assert.throws(() => m.leer(root, { tipo: 'otro', rel: 'a.md' }), /Tipo/);
  const l = m.leer(root, { tipo: 'prompt', rel: 'builder.md' });
  m.guardar(root, { tipo: 'prompt', rel: 'builder.md', markdown: 'v2', version: l.version });
  assert.equal(fs.readFileSync(path.join(root, 'engine', 'prompts', 'builder.md'), 'utf8'), 'v2');
  assert.equal(fs.readdirSync(path.join(root, '.factory', 'engine-backups')).length, 1);
  assert.throws(() => m.guardar(root, { tipo: 'prompt', rel: 'builder.md', markdown: 'v3', version: l.version }), /cambió/);
});

test('replica: nuevo se copia, personalizado no se pisa sin permiso, y luego es actualizable', () => {
  const est = Object.fromEntries(m.estadoReplica(root, home).map(e => [e.rel, e.estado]));
  assert.deepEqual(est, { 'AGENTS.md': 'nuevo', 'CLAUDE.md': 'personalizado' });
  assert.throws(() => m.replicar(root, home, { ficheros: ['AGENTS.md'] }), /confirmación/);
  const r = m.replicar(root, home, { ficheros: ['AGENTS.md', 'CLAUDE.md'], confirmar: true });
  assert.deepEqual(r, { replicados: ['AGENTS.md'], omitidos: ['CLAUDE.md'] });
  assert.equal(fs.readFileSync(path.join(home, 'vault', 'CLAUDE.md'), 'utf8'), 'personalizado');
  w(path.join(root, 'template', 'vault', 'AGENTS.md'), 'plantilla v2');
  assert.equal(m.estadoReplica(root, home).find(e => e.rel === 'AGENTS.md').estado, 'actualizable');
  const r2 = m.replicar(root, home, { ficheros: ['CLAUDE.md'], sobrescribirPersonalizados: true, confirmar: true });
  assert.deepEqual(r2.replicados, ['CLAUDE.md']);
  assert.ok(fs.readdirSync(path.join(home, '.factory', 'md-backups')).some(f => f.includes('replica-CLAUDE')));
});
