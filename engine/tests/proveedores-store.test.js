import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { alta, baja, listar, asignar } from '../dashboard/proveedores-store.js';

const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'prov-'));

test('alta guarda la clave pero listar solo devuelve las 4 últimas cifras', () => {
  const f = path.join(tmp(), 'providers.json');
  alta(f, { nombre: 'DeepSeek', adaptador: 'claude', modelo: 'deepseek-chat', env: [{ nombre: 'ANTHROPIC_AUTH_TOKEN', valor: 'sk-secreto-1234' }, { nombre: 'ANTHROPIC_BASE_URL', valor: 'https://api.example.com' }] });
  const [p] = listar(f);
  assert.equal(p.nombre, 'deepseek');
  assert.ok(!JSON.stringify(p).includes('sk-secreto'));
  assert.equal(p.env.find(v => v.nombre === 'ANTHROPIC_AUTH_TOKEN').fin, '1234');
  assert.equal(p.env.find(v => v.nombre === 'ANTHROPIC_BASE_URL').valor, 'https://api.example.com');
});

test('editar con valor vacío conserva la clave anterior', () => {
  const f = path.join(tmp(), 'providers.json');
  alta(f, { nombre: 'x1', adaptador: 'codex', env: [{ nombre: 'OPENAI_API_KEY', valor: 'abc-9999' }] });
  alta(f, { nombre: 'x1', adaptador: 'codex', modelo: 'gpt-x', env: [{ nombre: 'OPENAI_API_KEY', valor: '' }] });
  assert.equal(JSON.parse(fs.readFileSync(f, 'utf8')).x1.env.OPENAI_API_KEY, 'abc-9999');
  baja(f, 'x1');
  assert.deepEqual(listar(f), []);
});

test('rechaza nombres integrados, adaptadores y variables no válidos', () => {
  const f = path.join(tmp(), 'providers.json');
  assert.throws(() => alta(f, { nombre: 'claude', adaptador: 'claude' }), /integrado/);
  assert.throws(() => alta(f, { nombre: 'ok1', adaptador: 'otro' }), /Adaptador/);
  assert.throws(() => alta(f, { nombre: 'ok1', adaptador: 'claude', env: [{ nombre: 'path;x', valor: 'a' }] }), /variable/);
  assert.throws(() => alta(f, { nombre: 'ok1', adaptador: 'claude', env: [{ nombre: 'KEY_A', valor: '' }] }), /Falta/);
});

test('asignar escribe Providers y ProviderFallback en el psd1 sin tocar el resto', () => {
  const f = path.join(tmp(), 'factory.psd1');
  fs.writeFileSync(f, "@{\r\n    ProjectName = 'x'\r\n    Models = @{ builder = 'm' }   # c\r\n    AutoPR = $false\r\n}\r\n");
  const validos = ['claude', 'copilot', 'codex', 'deepseek'];
  asignar(f, { porRol: { reviewer: 'codex' }, respaldo: ['deepseek'] }, validos);
  let t = fs.readFileSync(f, 'utf8');
  assert.match(t, /Providers = @\{ reviewer = 'codex' \}/);
  assert.match(t, /ProviderFallback = @\('deepseek'\)/);
  assert.match(t, /AutoPR = \$false/);
  asignar(f, { porRol: { builder: 'copilot' }, respaldo: [] }, validos);
  t = fs.readFileSync(f, 'utf8');
  assert.match(t, /Providers = @\{ builder = 'copilot' \}/);
  assert.ok(!/ProviderFallback/.test(t) && !/reviewer = 'codex'/.test(t));
  assert.throws(() => asignar(f, { porRol: { builder: 'nope' } }, validos), /desconocido/);
});
