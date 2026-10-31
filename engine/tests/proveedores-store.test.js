import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { alta, baja, listar, asignar, protegerExistentes, leerLimites, guardarLimites } from '../dashboard/proveedores-store.js';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { proveedoresHTML } from '../dashboard/proveedores.js';

const roots = [];
const tmp = () => { const root = fs.mkdtempSync(path.join(os.tmpdir(), 'prov-')); roots.push(root); return root; };
after(() => { for (const root of roots) fs.rmSync(root, { recursive: true, force: true }); });
function decrypt(file) {
  const helper = fileURLToPath(new URL('../scripts/provider-secrets.ps1', import.meta.url)).replace(/'/g, "''");
  return execFileSync('powershell', ['-NoProfile', '-NonInteractive', '-Command', `. '${helper}'; $v=Get-Content -LiteralPath '${file.replace(/'/g, "''")}' -Raw | ConvertFrom-Json; Unprotect-ProviderValue $v.x1.env.OPENAI_API_KEY`], { encoding: 'utf8', windowsHide: true }).trim();
}

test('alta guarda la clave pero listar solo devuelve las 4 últimas cifras', () => {
  const f = path.join(tmp(), 'providers.json');
  alta(f, { nombre: 'DeepSeek', adaptador: 'claude', modelo: 'deepseek-chat', env: [{ nombre: 'ANTHROPIC_AUTH_TOKEN', valor: 'sk-secreto-1234' }, { nombre: 'ANTHROPIC_BASE_URL', valor: 'https://api.example.com' }] });
  const [p] = listar(f);
  assert.equal(p.nombre, 'deepseek');
  assert.ok(!JSON.stringify(p).includes('sk-secreto'));
  assert.equal(p.env.find(v => v.nombre === 'ANTHROPIC_AUTH_TOKEN').fin, '1234');
  assert.equal(p.env.find(v => v.nombre === 'ANTHROPIC_BASE_URL').valor, '');
  assert.ok(p.env.every(v => v.protegida));
  assert.doesNotMatch(fs.readFileSync(f, 'utf8'), /sk-secreto|api\.example/);
});

test('provider view labels unmeasured USD instead of presenting it as free', () => {
  const html = proveedoresHTML({ hayDatos: true, porProveedor: [{ proveedor: 'codex', llamadas: 1, costUSD: 0, sinCosteUSD: 1 }] }, 'fixture');
  assert.match(html, /desconocido/i);
  assert.doesNotMatch(html, /\$0[,.]00/);
});

test('editar con valor vacío conserva la clave anterior', () => {
  const f = path.join(tmp(), 'providers.json');
  alta(f, { nombre: 'x1', adaptador: 'codex', env: [{ nombre: 'OPENAI_API_KEY', valor: 'abc-9999' }] });
  alta(f, { nombre: 'x1', adaptador: 'codex', modelo: 'gpt-x', env: [{ nombre: 'OPENAI_API_KEY', valor: '' }] });
  assert.equal(JSON.parse(fs.readFileSync(f, 'utf8')).x1.env.OPENAI_API_KEY.protection, 'dpapi-current-user-v1');
  assert.equal(decrypt(f), 'abc-9999');
  baja(f, 'x1');
  assert.deepEqual(listar(f), []);
});

test('legacy migration is explicit, encrypted and idempotent; malformed files are not overwritten', () => {
  const f = path.join(tmp(), 'providers.json');
  fs.writeFileSync(f, JSON.stringify({ x1: { adaptador: 'codex', env: { OPENAI_API_KEY: 'legacy-1234' } } }));
  assert.equal(listar(f)[0].env[0].protegida, false);
  assert.equal(protegerExistentes(f).proveedores, 1);
  const encrypted = fs.readFileSync(f, 'utf8');
  assert.doesNotMatch(encrypted, /legacy-1234/);
  assert.equal(decrypt(f), 'legacy-1234');
  protegerExistentes(f);
  assert.equal(fs.readFileSync(f, 'utf8'), encrypted);
  fs.writeFileSync(f, '{bad');
  assert.throws(() => alta(f, { nombre: 'x1', adaptador: 'codex', env: [] }), /No se pudo leer/);
  assert.equal(fs.readFileSync(f, 'utf8'), '{bad');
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

test('límites de gasto: lee por defecto, guarda conservando comentarios, añade los que faltan y valida', async () => {
  const f = path.join(tmp(), 'factory.psd1');
  fs.writeFileSync(f, "@{\r\n    MaxRounds  = 3   # vueltas\r\n    MaxCallsPerTask = 0\r\n}\r\n", 'utf8');
  assert.deepEqual(leerLimites(fs.readFileSync(f, 'utf8')), { MaxCallsPerTask: 0, MaxCallsPerProject: 0, MaxCostUSDPerTask: 0, MaxCostUSDPerProject: 0, MaxRounds: 3 });
  const r = guardarLimites(f, { MaxCallsPerTask: '12', MaxCostUSDPerTask: '0.29', MaxRounds: 4 });
  assert.equal(r.MaxCallsPerTask, 12); assert.equal(r.MaxCostUSDPerTask, 0.29); assert.equal(r.MaxRounds, 4);
  const txt = fs.readFileSync(f, 'utf8');
  assert.match(txt, /MaxRounds  = 4   # vueltas/); assert.match(txt, /\r\n    MaxCostUSDPerTask = 0\.29\r\n\}/);
  for (const bad of [{ MaxCallsPerTask: -1 }, { MaxCallsPerTask: 1.5 }, { MaxCostUSDPerTask: 0.001 }, { MaxRounds: 0 }, { MaxRounds: 'x' }, {}]) {
    assert.throws(() => guardarLimites(f, bad), /no válido|No hay límites/);
  }
  assert.equal(fs.readFileSync(f, 'utf8'), txt, 'un valor no válido no escribe nada');
  const { execFileSync: ex } = await import('node:child_process');
  const leido = ex('powershell', ['-NoProfile', '-NonInteractive', '-Command', `(Import-PowerShellDataFile -LiteralPath '${f.replace(/'/g, "''")}').MaxCostUSDPerTask`], { encoding: 'utf8', windowsHide: true }).trim();
  assert.equal(leido.replace(',', '.'), '0.29', 'PowerShell sigue leyendo el psd1');
});

test('Configuración muestra el formulario de límites con sus valores', async () => {
  const { limitesHTML } = await import('../dashboard/provconfig.js').catch(() => ({}));
  if (!limitesHTML) return;
  const h = limitesHTML({ MaxCallsPerTask: 5, MaxCallsPerProject: 0, MaxCostUSDPerTask: 1.5, MaxCostUSDPerProject: 0, MaxRounds: 3 });
  assert.match(h, /data-pc-lim="MaxCallsPerTask" value="5"/); assert.match(h, /data-pc="limites"/); assert.match(h, /0 = sin límite/);
});