// Lectura y escritura de documentos Markdown de la bóveda desde el panel. Todo queda confinado a <proyecto>/vault:
// solo ficheros .md, sin salir de la carpeta (ni con «..», ni con enlaces simbólicos), con tamaño máximo,
// control de versión (no pisa lo cambiado fuera, p. ej. en Obsidian) y copia previa fuera de la bóveda.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

export const MAX_MD = 400000;
export const DIR_IA = 'documentos-ia';
const SKIP = new Set(['.obsidian', '.git', 'node_modules', '.trash']);

export class MdError extends Error { constructor(status, msg) { super(msg); this.status = status; } }

const version = txt => crypto.createHash('sha1').update(txt).digest('hex').slice(0, 16);
const vaultOf = home => path.join(home, 'vault');
const fuera = rel => rel.startsWith('..') || path.isAbsolute(rel);

export function resolver(home, ruta) {
  const raw = String(ruta || '');
  if (!raw || raw.includes('\0') || !/\.md$/i.test(raw)) throw new MdError(400, 'Solo se pueden abrir ficheros .md de la bóveda');
  const vault = path.resolve(vaultOf(home));
  const abs = path.resolve(vault, raw);
  const rel = path.relative(vault, abs);
  if (!rel || fuera(rel)) throw new MdError(403, 'Esa ruta queda fuera de la bóveda');
  if (rel.split(path.sep).some(p => SKIP.has(p))) throw new MdError(403, 'Esa carpeta no es editable');
  let real = abs, rv = vault;
  try { real = fs.realpathSync(fs.existsSync(abs) ? abs : path.dirname(abs)); } catch { /* aún no existe */ }
  try { rv = fs.realpathSync(vault); } catch { /* sin bóveda */ }
  if (fuera(path.relative(rv, real))) throw new MdError(403, 'Esa ruta queda fuera de la bóveda');
  return { abs, rel: rel.split(path.sep).join('/') };
}

export function leer(home, ruta) {
  const { abs, rel } = resolver(home, ruta);
  let txt;
  try { txt = fs.readFileSync(abs, 'utf8'); } catch { throw new MdError(404, 'El documento no existe'); }
  if (txt.length > MAX_MD) throw new MdError(413, 'El documento es demasiado grande para el editor');
  return { ruta: rel, markdown: txt, version: version(txt) };
}

// Si el fichero cambió desde que se abrió, devuelve 409 y no escribe
export function guardar(home, { ruta, markdown, version: v }) {
  const { abs, rel } = resolver(home, ruta);
  if (typeof markdown !== 'string') throw new MdError(400, 'Falta el contenido');
  if (markdown.length > MAX_MD) throw new MdError(413, 'El documento es demasiado grande');
  let actual;
  try { actual = fs.readFileSync(abs, 'utf8'); } catch { throw new MdError(404, 'El documento ya no existe'); }
  if (version(actual) !== v) throw new MdError(409, 'El documento ha cambiado fuera del panel (¿Obsidian?). Recárgalo antes de guardar para no perder cambios.');
  if (actual === markdown) return { ruta: rel, version: v, sinCambios: true };
  const bak = path.join(home, '.factory', 'md-backups');
  fs.mkdirSync(bak, { recursive: true });
  fs.writeFileSync(path.join(bak, `${new Date().toISOString().replace(/[:.]/g, '-')}__${rel.replace(/\//g, '__')}`), actual, 'utf8');
  fs.writeFileSync(abs, markdown, 'utf8');
  return { ruta: rel, version: version(markdown) };
}

// Documento nuevo (borradores de la IA) solo en vault/documentos-ia; nunca sobrescribe: sufijo -2, -3…
export function crear(home, { nombre, markdown }) {
  if (typeof markdown !== 'string' || !markdown.trim()) throw new MdError(400, 'El documento está vacío');
  if (markdown.length > MAX_MD) throw new MdError(413, 'El documento es demasiado grande');
  const base = String(nombre || '').replace(/\.md$/i, '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60) || 'documento';
  const dir = path.join(vaultOf(home), DIR_IA);
  fs.mkdirSync(dir, { recursive: true });
  for (let i = 1; i < 100; i++) {
    const name = `${base}${i > 1 ? `-${i}` : ''}.md`;
    try { fs.writeFileSync(path.join(dir, name), markdown, { encoding: 'utf8', flag: 'wx' }); return { ruta: `${DIR_IA}/${name}`, version: version(markdown) }; }
    catch (e) { if (e.code !== 'EEXIST') throw e; }
  }
  throw new MdError(409, 'Demasiados documentos con ese nombre');
}

export function listar(home, max = 600) {
  const vault = vaultOf(home), out = [];
  const walk = (dir, depth) => {
    if (depth > 6 || out.length >= max) return;
    let ents = [];
    try { ents = fs.readdirSync(dir, { withFileTypes: true }); } catch { return; }
    for (const e of ents) {
      if (SKIP.has(e.name) || e.isSymbolicLink()) continue;
      const p = path.join(dir, e.name);
      if (e.isDirectory()) walk(p, depth + 1);
      else if (/\.md$/i.test(e.name) && out.length < max) out.push(path.relative(vault, p).split(path.sep).join('/'));
    }
  };
  walk(vault, 0);
  return out.sort((a, b) => a.localeCompare(b, 'es'));
}
