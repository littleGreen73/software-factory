// Alta de proveedores de IA propios y de sus claves. Un proveedor propio es un alias de un adaptador conocido (claude, copilot, codex)
// con modelo y variables de entorno (claves, URL base) que el motor aplica solo al lanzar ese agente.
// Las claves viven en engine/providers.json (fuera de Git) y nunca se devuelven al navegador: solo si están puestas y sus 4 últimas cifras.
import fs from 'node:fs';

export const ADAPTADORES = ['claude', 'copilot', 'codex'];
const NOMBRE = /^[a-z][a-z0-9_-]{1,23}$/, VAR = /^[A-Z_][A-Z0-9_]{1,63}$/;
export class StoreError extends Error { constructor(m) { super(m); this.status = 400; } }

export function leer(file) {
  try { const o = JSON.parse(fs.readFileSync(file, 'utf8')); return o && typeof o === 'object' && !Array.isArray(o) ? o : {}; } catch { return {}; }
}
function guardar(file, o) {
  const tmp = `${file}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(o, null, 2), { encoding: 'utf8', mode: 0o600 });
  fs.renameSync(tmp, file);
}

export function listar(file) {
  const o = leer(file);
  return Object.entries(o).map(([nombre, p]) => ({
    nombre, adaptador: p.adaptador, modelo: p.modelo || '',
    env: Object.entries(p.env || {}).map(([k, v]) => ({ nombre: k, puesta: !!v, fin: v && !/URL|HOST|ENDPOINT/.test(k) ? String(v).slice(-4) : '', valor: /URL|HOST|ENDPOINT/.test(k) ? String(v) : '' })),
  }));
}

export function alta(file, b) {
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
  todo[nombre] = { adaptador: b.adaptador, modelo: String(b.modelo || '').trim().slice(0, 120), env };
  guardar(file, todo);
  return nombre;
}

export function baja(file, nombre) {
  const todo = leer(file);
  if (!todo[nombre]) throw new StoreError('No existe ese proveedor');
  delete todo[nombre];
  guardar(file, todo);
}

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
