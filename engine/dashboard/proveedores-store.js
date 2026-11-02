// Alta de proveedores de IA propios y de sus claves. Un proveedor propio es un alias de un adaptador conocido
// (CLI o API directa) con modelo y variables de entorno que el motor aplica solo al lanzar ese agente.
// Las claves viven en engine/providers.json (fuera de Git) y nunca se devuelven al navegador: solo si están puestas y sus 4 últimas cifras.
import fs from 'node:fs';
import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const INTEGRADOS = ['claude', 'copilot', 'codex'];
export const ADAPTADORES = [...INTEGRADOS, 'openai-api', 'anthropic-api', 'gemini-api', 'deepseek-api'];
const API_KEYS = {
  'openai-api': 'OPENAI_API_KEY',
  'anthropic-api': 'ANTHROPIC_API_KEY',
  'gemini-api': 'GEMINI_API_KEY',
  'deepseek-api': 'DEEPSEEK_API_KEY',
};
const API_BASE_URLS = {
  'openai-api': 'OPENAI_BASE_URL',
  'anthropic-api': 'ANTHROPIC_BASE_URL',
  'gemini-api': 'GEMINI_BASE_URL',
  'deepseek-api': 'DEEPSEEK_BASE_URL',
};
const NOMBRE = /^[a-z][a-z0-9_-]{1,23}$/, VAR = /^[A-Z_][A-Z0-9_]{1,63}$/;
export class StoreError extends Error { constructor(m, status = 400) { super(m); this.status = status; } }

export function leer(file) {
  try {
    const o = JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''));
    if (!o || typeof o !== 'object' || Array.isArray(o)) throw new Error('Formato no válido');
    return o;
  } catch (e) {
    if (e.code === 'ENOENT') return {};
    throw new StoreError('No se pudo leer providers.json; revisa su formato y permisos. No se han reemplazado sus datos.', 503);
  }
}
const isProtected = v => v && typeof v === 'object' && v.protection === 'dpapi-current-user-v1' && typeof v.data === 'string' && !!v.data;
// El arranque en frío de PowerShell + System.Security llegó a 14,3 s en este equipo (4–5 s en caliente):
// con 15 s fallaba de forma intermitente. 60 s deja margen sin colgar indefinidamente.
export const PROTECT_TIMEOUT_MS = 60000;
const runProtect = input => new Promise((resolve, reject) => {
  const child = execFile('powershell', ['-NoProfile', '-NonInteractive', '-File', fileURLToPath(new URL('../scripts/protect-provider-values.ps1', import.meta.url))],
    { encoding: 'utf8', windowsHide: true, timeout: PROTECT_TIMEOUT_MS, maxBuffer: 1024 * 1024 },
    (err, stdout) => { if (err) reject(err); else resolve(String(stdout)); });
  child.stdin.end(input);
});
async function proteger(o) {
  const pending = [];
  for (const p of Object.values(o)) for (const [name, value] of Object.entries(p.env || {})) {
    if (isProtected(value)) continue;
    if (typeof value !== 'string' || !value) throw new StoreError('Formato de credencial no compatible; revisa providers.json antes de guardar');
    pending.push({ env: p.env, name, value });
  }
  if (!pending.length) return o;
  let protectedValues;
  try {
    const output = await runProtect(JSON.stringify(pending.map(p => p.value)));
    protectedValues = JSON.parse(output.replace(/^\uFEFF/, ''));
    if (!Array.isArray(protectedValues) || protectedValues.length !== pending.length || protectedValues.some(v => typeof v !== 'string' || !v)) throw new Error('Respuesta inválida');
  } catch (e) {
    if (e.killed || e.signal) throw new StoreError(`Windows tardó más de ${PROTECT_TIMEOUT_MS / 1000} s en proteger las credenciales. No se han guardado cambios; vuelve a intentarlo.`, 504);
    throw new StoreError('Windows no pudo proteger las credenciales para tu usuario. No se han guardado cambios.');
  }
  pending.forEach((p, i) => { p.env[p.name] = { protection: 'dpapi-current-user-v1', data: protectedValues[i], hint: /URL|HOST|ENDPOINT/.test(p.name) ? '' : p.value.slice(-4) }; });
  return o;
}
async function guardar(file, o) {
  await proteger(o);
  const tmp = `${file}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(o, null, 2), { encoding: 'utf8', mode: 0o600 });
  fs.renameSync(tmp, file);
}
// Escrituras en serie: cada una lee providers.json dentro de su turno, así no se pisan mientras esperan a DPAPI
let cola = Promise.resolve();
const enCola = fn => { const p = cola.then(fn, fn); cola = p.catch(() => {}); return p; };

export function listar(file) {
  const o = leer(file);
  return Object.entries(o).map(([nombre, p]) => ({
    nombre, adaptador: p.adaptador, modelo: p.modelo || '',
    env: Object.entries(p.env || {}).map(([k, v]) => ({ nombre: k, puesta: !!v, fin: isProtected(v) ? v.hint || '' : v && !/URL|HOST|ENDPOINT/.test(k) ? String(v).slice(-4) : '', valor: '', protegida: isProtected(v) })),
  }));
}

export const alta = (file, b) => enCola(async () => {
  const nombre = String(b.nombre || '').trim().toLowerCase();
  if (!NOMBRE.test(nombre)) throw new StoreError('Nombre no válido: minúsculas, cifras, - o _ (2 a 24, empieza por letra)');
  if (ADAPTADORES.includes(nombre)) throw new StoreError(`«${nombre}» es un proveedor integrado; elige otro nombre`);
  if (!ADAPTADORES.includes(b.adaptador)) throw new StoreError(`Adaptador no válido (usa: ${ADAPTADORES.join(', ')})`);
  const todo = leer(file), previo = todo[nombre]?.env || {};
  if (!todo[nombre] && Object.keys(todo).length >= 20) throw new StoreError('Demasiados proveedores');
  const env = {};
  const vars = Array.isArray(b.env) ? b.env : [];
  if (vars.length > 12) throw new StoreError('Demasiadas variables');
  for (const v of vars) {
    const k = String(v?.nombre || '').trim();
    if (!VAR.test(k)) throw new StoreError(`Nombre de variable no válido: ${k || '(vacío)'} (MAYÚSCULAS, cifras y _)`);
    const val = String(v.valor ?? '');
    if (/[\r\n\0]/.test(val) || val.length > 4000) throw new StoreError(`Valor no válido en ${k}`);
    env[k] = val || previo[k] || '';          // valor vacío = conservar el que ya había
    if (!env[k]) throw new StoreError(`Falta el valor de ${k}`);
  }
  const requiredKey = API_KEYS[b.adaptador];
  if (requiredKey && !env[requiredKey]) throw new StoreError(`El adaptador ${b.adaptador} requiere la variable ${requiredKey}`);
  const baseUrl = API_BASE_URLS[b.adaptador];
  if (baseUrl && env[baseUrl]) {
    let url;
    try { url = new URL(env[baseUrl]); } catch { throw new StoreError(`${baseUrl} debe ser una URL válida`); }
    if (url.protocol !== 'https:' && !['localhost', '127.0.0.1', '::1'].includes(url.hostname)) throw new StoreError(`${baseUrl} debe usar HTTPS (HTTP solo se admite para pruebas locales)`);
  }
  todo[nombre] = { adaptador: b.adaptador, modelo: String(b.modelo || '').trim().slice(0, 120), env };
  await guardar(file, todo);
  return nombre;
});

export const baja = (file, nombre) => enCola(async () => {
  const todo = leer(file);
  if (!todo[nombre]) throw new StoreError('No existe ese proveedor');
  delete todo[nombre];
  await guardar(file, todo);
});
export const protegerExistentes = file => enCola(async () => {
  const o = leer(file);
  await guardar(file, o);
  return { ok: true, proveedores: Object.keys(o).length };
});

// Asignación por proyecto: escribe Providers (rol -> proveedor) y ProviderFallback en el factory.psd1 sustituyendo la línea o insertándola tras Models
export function asignar(psd1, b, validos) {
  const roles = ['spec_writer', 'builder', 'reviewer'];
  const ok = n => validos.includes(n);
  const porRol = {};
  for (const r of roles) { const p = b.porRol?.[r]; if (p) { if (!ok(p)) throw new StoreError(`Proveedor desconocido: ${p}`); porRol[r] = p; } }
  const resp = (Array.isArray(b.respaldo) ? b.respaldo : []).filter(Boolean);
  for (const p of resp) if (!ok(p)) throw new StoreError(`Proveedor desconocido: ${p}`);
  let t = fs.readFileSync(psd1, 'utf8');
  const nl = t.includes('\r\n') ? '\r\n' : '\n';
  const lineas = {
    Providers: `Providers = @{ ${roles.filter(r => porRol[r]).map(r => `${r} = '${porRol[r]}'`).join('; ')} }`,
    ProviderFallback: `ProviderFallback = @(${resp.map(p => `'${p}'`).join(', ')})`,
  };
  const pone = (k, vacia) => {
    const rx = new RegExp(`^([ \\t]*)${k}[ \\t]*=[ \\t]*@[{(][^})]*[})][^\\r\\n]*`, 'm');
    if (rx.test(t)) { t = vacia ? t.replace(new RegExp(`${rx.source}\\r?\\n?`, 'm'), '') : t.replace(rx, (_, sp) => sp + lineas[k]); return; }
    if (vacia) return;
    const m = t.match(/^[ \t]*Models[ \t]*=[^\r\n]*/m);
    if (m) t = t.replace(m[0], m[0] + nl + '    ' + lineas[k]);
    else { const i = t.lastIndexOf('}'); if (i < 0) throw new StoreError('factory.psd1 no tiene el formato esperado'); t = t.slice(0, i) + '    ' + lineas[k] + nl + t.slice(i); }
  };
  pone('Providers', !Object.keys(porRol).length);
  pone('ProviderFallback', !resp.length);
  fs.writeFileSync(psd1, t, 'utf8');
}

// Límites de gasto por proyecto (topes duros: el motor reserva antes de cada llamada y pausa la tarea al llegar al tope). 0 = sin límite.
export const LIMITES = {
  MaxCallsPerTask: { entero: true, max: 10000 },
  MaxCallsPerProject: { entero: true, max: 1000000 },
  MaxCostUSDPerTask: { entero: false, max: 100000 },
  MaxCostUSDPerProject: { entero: false, max: 1000000 },
  MaxRounds: { entero: true, max: 20, min: 1, defecto: 3 },
};
export function leerLimites(texto) {
  const o = {};
  for (const [k, d] of Object.entries(LIMITES)) {
    const m = String(texto).match(new RegExp(`^[ \\t]*${k}[ \\t]*=[ \\t]*([\\d.]+)`, 'm'));
    o[k] = m ? Number(m[1]) : (d.defecto ?? 0);
  }
  return o;
}
export function guardarLimites(psd1, b) {
  const vals = {};
  for (const [k, d] of Object.entries(LIMITES)) {
    if (b[k] === undefined || b[k] === '') continue;
    const n = Number(b[k]);
    if (!Number.isFinite(n) || n < (d.min ?? 0) || n > d.max || (d.entero && !Number.isInteger(n)) || (!d.entero && Math.abs(Math.round(n * 100) - n * 100) > 1e-6)) {
      throw new StoreError(`${k}: valor no válido (${d.entero ? 'entero' : 'importe con hasta 2 decimales'} entre ${d.min ?? 0} y ${d.max})`);
    }
    vals[k] = n;
  }
  if (!Object.keys(vals).length) throw new StoreError('No hay límites que guardar');
  let t = fs.readFileSync(psd1, 'utf8');
  const nl = t.includes('\r\n') ? '\r\n' : '\n';
  for (const [k, n] of Object.entries(vals)) {
    const rx = new RegExp(`^([ \\t]*${k}[ \\t]*=[ \\t]*)[^\\s#]+`, 'm');
    if (rx.test(t)) t = t.replace(rx, (_, pre) => pre + String(n));
    else { const i = t.lastIndexOf('}'); if (i < 0) throw new StoreError('factory.psd1 no tiene el formato esperado'); t = t.slice(0, i).replace(/[ \t]*$/, '') + `    ${k} = ${n}${nl}` + t.slice(i); }
  }
  fs.writeFileSync(psd1, t, 'utf8');
  return leerLimites(t);
}
