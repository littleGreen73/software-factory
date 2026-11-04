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
  let abs = path.resolve(vault, raw);
  // Una ruta absoluta dentro de la bóveda REAL (vault es una unión a una bóveda adoptada) se traduce a la ruta por la unión.
  if (path.isAbsolute(raw) && fuera(path.relative(vault, abs))) {
    let rv = vault, ra = abs;
    try { rv = fs.realpathSync.native(vault); } catch { /* sin bóveda */ }
    // Normaliza también la ruta pedida (nombres cortos 8.3, mayúsculas, uniones intermedias)
    try { ra = fs.existsSync(abs) ? fs.realpathSync.native(abs) : path.join(fs.realpathSync.native(path.dirname(abs)), path.basename(abs)); } catch { /* no existe */ }
    for (const c of [abs, ra]) { const r = path.relative(rv, c); if (r && !fuera(r)) { abs = path.join(vault, r); break; } }
  }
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

const leerSeguro = abs => { try { const t = fs.readFileSync(abs, 'utf8'); return t.length > MAX_MD ? '' : t; } catch { return ''; } };
const WL = /\[\[([^\]|#\n]+)(?:#[^\]|\n]*)?(?:\|[^\]\n]*)?\]\]/g;
const stem = f => f.replace(/\.md$/i, '').split('/').pop().toLowerCase();

// Ficheros que enlazan con [[nombre]] al documento indicado
export function backlinks(home, ruta) {
  const { rel } = resolver(home, ruta), me = stem(rel), vault = vaultOf(home), out = [];
  for (const f of listar(home)) {
    if (f === rel) continue;
    const txt = leerSeguro(path.join(vault, f));
    for (const m of txt.matchAll(WL)) if (m[1].trim().toLowerCase() === me || m[1].trim().toLowerCase() === rel.replace(/\.md$/i, '').toLowerCase()) { out.push(f); break; }
  }
  return out;
}

export function buscar(home, q) {
  const needle = String(q || '').trim().toLowerCase();
  if (needle.length < 2) return [];
  const vault = vaultOf(home), out = [];
  for (const f of listar(home)) {
    if (f.toLowerCase().includes(needle)) { out.push({ ruta: f, linea: '' }); continue; }
    const hit = leerSeguro(path.join(vault, f)).split('\n').find(l => l.toLowerCase().includes(needle));
    if (hit) out.push({ ruta: f, linea: hit.trim().slice(0, 160) });
    if (out.length >= 50) break;
  }
  return out;
}

export function duplicar(home, { ruta }) {
  const { abs, rel } = resolver(home, ruta);
  const txt = leerSeguro(abs);
  if (!txt) throw new MdError(404, 'El documento no existe o está vacío');
  const base = rel.replace(/\.md$/i, '');
  for (let i = 1; i < 100; i++) {
    const dest = `${base}-copia${i > 1 ? `-${i}` : ''}.md`;
    const d = resolver(home, dest);
    try { fs.writeFileSync(d.abs, txt, { encoding: 'utf8', flag: 'wx' }); return { ruta: d.rel, version: version(txt) }; }
    catch (e) { if (e.code !== 'EEXIST') throw e; }
  }
  throw new MdError(409, 'Demasiadas copias');
}

// Renombra/mueve y reescribe los [[wikilinks]] que apuntaban al nombre antiguo
export function renombrar(home, { ruta, nuevaRuta }) {
  const a = resolver(home, ruta), b = resolver(home, nuevaRuta);
  if (!fs.existsSync(a.abs)) throw new MdError(404, 'El documento no existe');
  if (fs.existsSync(b.abs)) throw new MdError(409, 'Ya existe un documento con ese nombre');
  const viejo = stem(a.rel), nuevo = stem(b.rel), vault = vaultOf(home), tocados = [];
  fs.mkdirSync(path.dirname(b.abs), { recursive: true });
  fs.renameSync(a.abs, b.abs);
  if (viejo !== nuevo) for (const f of listar(home)) {
    const abs = path.join(vault, f), txt = leerSeguro(abs);
    const t2 = txt.replace(/\[\[([^\]|#\n]+)((?:#[^\]|\n]*)?(?:\|[^\]\n]*)?)\]\]/g, (m, n, rest) => n.trim().toLowerCase() === viejo ? `[[${nuevo}${rest}]]` : m);
    if (t2 !== txt) { fs.writeFileSync(abs, t2, 'utf8'); tocados.push(f); }
  }
  return { ruta: b.rel, enlacesActualizados: tocados };
}

export function nuevo(home, { ruta, markdown }) {
  const { abs, rel } = resolver(home, ruta);
  const txt = typeof markdown === 'string' ? markdown : '';
  if (txt.length > MAX_MD) throw new MdError(413, 'El documento es demasiado grande');
  fs.mkdirSync(path.dirname(abs), { recursive: true });
  try { fs.writeFileSync(abs, txt, { encoding: 'utf8', flag: 'wx' }); } catch (e) { if (e.code === 'EEXIST') throw new MdError(409, 'Ya existe un documento con ese nombre'); throw e; }
  return { ruta: rel, version: version(txt) };
}

// Marca una duda (nota directa de revisar/) como resuelta: añade «estado: resuelta» y la mueve a revisar/resueltas/ (no se borra nada)
export function resolverDuda(home, { ruta, confirmar }) {
  if (confirmar !== true) throw new MdError(400, 'Falta la confirmación expresa');
  const { abs, rel } = resolver(home, ruta);
  if (!/^revisar\/[^/]+\.md$/i.test(rel) || /-bloqueada\.md$/i.test(rel)) throw new MdError(403, 'Solo se pueden resolver dudas de revisar/');
  let txt;
  try { txt = fs.readFileSync(abs, 'utf8'); } catch { throw new MdError(404, 'La duda no existe'); }
  const hoy = new Date().toISOString().slice(0, 10), fm = txt.match(/^(\uFEFF?)---\r?\n([\s\S]*?)\r?\n---/);
  const out = fm
    ? `${fm[1]}---\n${fm[2].replace(/^estado:.*\r?\n?/mi, '').replace(/\s+$/, '')}\nestado: resuelta\nresuelta: ${hoy}\n---${txt.slice(fm[0].length)}`
    : `---\nestado: resuelta\nresuelta: ${hoy}\n---\n${txt}`;
  const dir = path.join(path.dirname(abs), 'resueltas'), base = path.basename(abs, '.md');
  fs.mkdirSync(dir, { recursive: true });
  for (let i = 1; i < 100; i++) {
    const name = `${base}${i > 1 ? `-${i}` : ''}.md`;
    try { fs.writeFileSync(path.join(dir, name), out, { encoding: 'utf8', flag: 'wx' }); fs.unlinkSync(abs); return { ruta: `revisar/resueltas/${name}` }; }
    catch (e) { if (e.code !== 'EEXIST') throw e; }
  }
  throw new MdError(409, 'Demasiadas dudas resueltas con ese nombre');
}

// Cambia solo el «**Estado**:» de una spec SPEC-nnn entre Borrador y Aprobada (el resto del documento no se toca)
export function cambiarEstadoSpec(home, { ruta, estado, confirmar }) {
  if (confirmar !== true) throw new MdError(400, 'Falta la confirmación expresa');
  if (!['Borrador', 'Aprobada'].includes(estado)) throw new MdError(400, 'El estado debe ser Borrador o Aprobada');
  const { abs, rel } = resolver(home, ruta);
  if (!/(^|\/)SPEC-\d+[^/]*\.md$/i.test(rel)) throw new MdError(403, 'Solo se puede cambiar el estado de specs SPEC-nnn');
  let txt;
  try { txt = fs.readFileSync(abs, 'utf8'); } catch { throw new MdError(404, 'La spec no existe'); }
  const m = txt.match(/^(\*\*Estado\*\*:[ \t]*)([^\r\n]*)/m);
  if (!m) throw new MdError(409, 'La spec no tiene línea «**Estado**:»; edítala a mano');
  const actual = (m[2].match(/\w+/) || [''])[0];
  if (!['Borrador', 'Aprobada'].includes(actual)) throw new MdError(409, `La spec está «${actual}»: ese estado lo gestiona la factory`);
  if (actual === estado) return { ruta: rel, estado, sinCambios: true };
  const nuevo = estado === 'Aprobada' ? `Aprobada (${new Date().toISOString().slice(0, 10)})` : 'Borrador';
  const out = txt.replace(m[0], `${m[1]}${nuevo}`);
  const bak = path.join(home, '.factory', 'md-backups');
  fs.mkdirSync(bak, { recursive: true });
  fs.writeFileSync(path.join(bak, `${new Date().toISOString().replace(/[:.]/g, '-')}__${rel.replace(/\//g, '__')}`), txt, 'utf8');
  fs.writeFileSync(abs, out, 'utf8');
  return { ruta: rel, estado, version: version(out) };
}

// Pone o quita «prioridad: urgente» / «tipo: hotfix» en el frontmatter de una tarea pendiente
const CAMPOS_TAREA = { prioridad: ['urgente'], tipo: ['hotfix'], riesgo: ['alto', 'bajo'] };
export function cambiarCampoTarea(home, { ruta, campo, valor, confirmar }) {
  if (confirmar !== true) throw new MdError(400, 'Falta la confirmación expresa');
  if (!Object.hasOwn(CAMPOS_TAREA, campo)) throw new MdError(400, 'Solo se pueden cambiar «prioridad», «tipo» y «riesgo»');
  const validos = CAMPOS_TAREA[campo];
  if (campo === 'riesgo' ? !validos.includes(valor) : (valor !== '' && valor !== validos[0])) throw new MdError(400, `El valor de «${campo}» debe ser «${validos.join('» o «')}»${campo === 'riesgo' ? '' : ' o vacío'}`);
  const { abs, rel } = resolver(home, ruta);
  if (!/(^|\/)tasks\/pending\/T-\d+[^/]*\.md$/i.test(rel)) throw new MdError(403, 'Solo se pueden editar tareas pendientes (tasks/pending/T-nnn)');
  let txt;
  try { txt = fs.readFileSync(abs, 'utf8'); } catch { throw new MdError(404, 'La tarea no existe'); }
  const fm = txt.match(/^(\uFEFF?)---\r?\n([\s\S]*?)\r?\n---/);
  if (!fm) throw new MdError(409, 'La tarea no tiene frontmatter; edítala a mano');
  const linea = new RegExp(`^${campo}:.*(?:\\r?\\n|$)`, 'mi');
  let cuerpo = fm[2].replace(linea, '').replace(/\s+$/, '');
  if (valor) cuerpo += `\n${campo}: ${valor}`;
  const out = `${fm[1]}---\n${cuerpo}\n---${txt.slice(fm[0].length)}`;
  if (out === txt) return { ruta: rel, campo, valor, sinCambios: true };
  const bak = path.join(home, '.factory', 'md-backups');
  fs.mkdirSync(bak, { recursive: true });
  fs.writeFileSync(path.join(bak, `${new Date().toISOString().replace(/[:.]/g, '-')}__${rel.replace(/\//g, '__')}`), txt, 'utf8');
  fs.writeFileSync(abs, out, 'utf8');
  return { ruta: rel, campo, valor, version: version(out) };
}

export function listar(home, max = Infinity) {
  const vault = vaultOf(home), out = [];
  const walk = dir => {
    if (out.length >= max) return;
    let ents = [];
    try { ents = fs.readdirSync(dir, { withFileTypes: true }); }
    catch (e) { if (e.code === 'ENOENT' && dir === vault) return; throw e; }
    for (const e of ents) {
      if (SKIP.has(e.name) || e.isSymbolicLink()) continue;
      const p = path.join(dir, e.name);
      if (e.isDirectory()) walk(p);
      else if (/\.md$/i.test(e.name) && out.length < max) out.push(path.relative(vault, p).split(path.sep).join('/'));
    }
  };
  walk(vault);
  return out.sort((a, b) => a.localeCompare(b, 'es'));
}
