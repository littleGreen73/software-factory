// Chat con la IA acotado al proyecto y a su bóveda. El historial vive en <proyecto>/.factory/chat/<id>.jsonl.
// El agente solo lee; cuando propone cambiar un documento lo hace con bloques <<<CAMBIO ruta>>>…<<<FIN>>> que el panel
// muestra como diff. El contenido que se aplica sale SIEMPRE del historial guardado (nunca de la petición) y solo con confirmación.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import * as md from './mdstore.js';

export const ID_RX = /^[a-z0-9]{6,32}$/;
export const MAX_CAMBIOS = 5;
export const MAX_MENSAJE = 2000;
export class ChatError extends Error { constructor(status, msg) { super(msg); this.status = status; } }

const dir = home => path.join(home, '.factory', 'chat');
const recordsVersion = records => {
  const hash = crypto.createHash('sha256');
  for (const { idx, record } of records) hash.update(`${idx}\0${JSON.stringify(record)}\n`, 'utf8');
  return hash.digest('hex');
};
function historialLocal(home, id) {
  for (const component of ['.factory', path.join('.factory', 'chat'), ...(id ? [path.join('.factory', 'chat', `${id}.jsonl`)] : [])]) {
    try { if (fs.lstatSync(path.join(home, component)).isSymbolicLink()) throw new ChatError(403, 'El historial debe permanecer dentro del proyecto, sin enlaces'); }
    catch (e) { if (e.code !== 'ENOENT') throw e; }
  }
}
const file = (home, id) => {
  if (!ID_RX.test(String(id || ''))) throw new ChatError(400, 'Identificador de conversación no válido');
  historialLocal(home, id);
  return path.join(dir(home), `${id}.jsonl`);
};

function lineas(home, id) {
  const filename = file(home, id);
  let txt = '';
  try { txt = fs.readFileSync(filename, 'utf8').replace(/^\uFEFF/, ''); }
  catch (e) { if (e.code === 'ENOENT') return []; throw new ChatError(503, 'No se pudo leer el historial; revisa permisos y vuelve a intentarlo'); }
  return txt.split(/\r?\n/).filter(l => l.trim()).map(l => {
    let record;
    try { record = JSON.parse(l.replace(/^\uFEFF/, '')); }
    catch { throw new ChatError(503, 'Historial dañado o incompleto; no se puede aplicar una propuesta hasta recuperar su fuente'); }
    if (!record || typeof record !== 'object' || Array.isArray(record)) throw new ChatError(503, 'Registro de historial inválido');
    return record;
  });
}

export function parseCambios(texto) {
  const out = [], rx = /<<<CAMBIO\s+([^>\n]+?)\s*>>>\r?\n([\s\S]*?)\r?\n?<<<FIN>>>/g;
  let m;
  while ((m = rx.exec(String(texto || ''))) && out.length < MAX_CAMBIOS) out.push({ ruta: m[1].trim(), markdown: m[2].replace(/^\r?\n/, '') });
  return out;
}
export const sinBloques = texto => String(texto || '').replace(/<<<CAMBIO\s+[^>\n]+?\s*>>>[\s\S]*?<<<FIN>>>/g, '').trim();

function appendRecord(filename, record) {
  const fd = fs.openSync(filename, 'a+');
  try {
    const size = fs.fstatSync(fd).size;
    let separator = '';
    if (size) {
      const last = Buffer.alloc(1);
      if (fs.readSync(fd, last, 0, 1, size - 1) !== 1) throw new ChatError(409, 'El historial cambió mientras se comprobaba su final');
      if (last[0] !== 10) {
        const length = Math.min(size, 4 * 1024 * 1024 + 1), tail = Buffer.alloc(length);
        if (fs.readSync(fd, tail, 0, length, size - length) !== length) throw new ChatError(409, 'El historial cambió mientras se comprobaba su final');
        const newline = tail.lastIndexOf(10);
        if (newline < 0 && length < size) throw new ChatError(503, 'El último registro del historial es demasiado grande; revisa su fuente antes de continuar');
        const text = tail.subarray(newline + 1).toString('utf8').replace(/^\uFEFF/, '').trim();
        if (text) {
          let previous;
          try { previous = JSON.parse(text); }
          catch { throw new ChatError(409, 'El historial termina en un registro incompleto o dañado; recupera su fuente antes de enviar otro mensaje'); }
          if (!previous || typeof previous !== 'object' || Array.isArray(previous)) throw new ChatError(409, 'El último registro del historial no es válido');
        }
        separator = '\n';
      }
    }
    fs.writeSync(fd, separator + JSON.stringify(record) + '\n', null, 'utf8');
  } finally { fs.closeSync(fd); }
}

export function mensajeUsuario(home, id, texto) {
  const t = String(texto || '').trim();
  if (!t) throw new ChatError(400, 'El mensaje está vacío');
  if (t.length > MAX_MENSAJE) throw new ChatError(400, `El mensaje es demasiado largo (máximo ${MAX_MENSAJE} caracteres)`);
  const f = file(home, id);
  fs.mkdirSync(dir(home), { recursive: true });
  appendRecord(f, { rol: 'usuario', texto: t, ts: new Date().toISOString() });
}

// Mensajes listos para mostrar; cada cambio propuesto lleva el documento actual para pintar el diff
export function leer(home, id) {
  const ls = lineas(home, id), aplicados = new Set(ls.filter(l => l.rol === 'aplicado').map(l => `${l.msg}:${l.i}`));
  return prepararMensajes(home, id, ls.map((record, idx) => ({ idx, record })), aplicados);
}

export function prepararMensajes(home, id, records, aplicados = new Set(), historyVersion = '') {
  const mensajes = [];
  const reviewedHistoryVersion = historyVersion || recordsVersion(records);
  records.forEach(({ record: l, idx }) => {
    if (!['usuario', 'asistente', 'error'].includes(l.rol)) return;
    const m = { idx, rol: l.rol, texto: l.texto, ts: l.ts };
    if (l.rol === 'asistente') {
      m.texto = sinBloques(l.texto) || '(propuesta de cambios)';
      m.cambios = parseCambios(l.texto).map((c, i) => {
        let actual = null, version = '', error = '';
        try { const r = md.leer(home, c.ruta); actual = r.markdown; version = r.version; }
        catch (e) { if (e.status !== 404) error = e.message; }
        return { i, ruta: c.ruta, nuevo: c.markdown, actual, version, historyVersion: reviewedHistoryVersion, existe: actual !== null, error, aplicado: aplicados.has(`${idx}:${i}`) };
      });
    }
    mensajes.push(m);
  });
  return { id, mensajes };
}

export function lista(home) {
  historialLocal(home);
  let fs_ = [];
  try { fs_ = fs.readdirSync(dir(home)).filter(f => /^[a-z0-9]{6,32}\.jsonl$/.test(f)); }
  catch (e) { if (e.code === 'ENOENT') return []; throw new ChatError(503, 'No se pudo listar el historial; revisa permisos y vuelve a intentarlo'); }
  return fs_.map(f => {
    const id = f.replace(/\.jsonl$/, ''), ls = lineas(home, id), u = ls.find(l => l.rol === 'usuario');
    return { id, titulo: u ? String(u.texto).slice(0, 60) : '(vacía)', ts: ls.length ? ls[ls.length - 1].ts : '' };
  }).sort((a, b) => String(b.ts).localeCompare(String(a.ts))).slice(0, 30);
}

// Aplica UN cambio propuesto (msg = índice del mensaje, i = número de cambio). Solo .md de la bóveda; no borra nada.
export function aplicar(home, { id, msg, i, version, historyVersion }, indexed = null) {
  const filename = file(home, id);
  if (!Number.isSafeInteger(msg) || msg < 0 || !Number.isSafeInteger(i) || i < 0 || i >= MAX_CAMBIOS) throw new ChatError(400, 'Referencia de propuesta no válida');
  const ls = indexed ? null : lineas(home, id), m = indexed ? indexed.record : ls[msg];
  if (!m || m.rol !== 'asistente') throw new ChatError(404, 'Ese mensaje no existe');
  const c = parseCambios(m.texto)[Number(i)];
  if (!c) throw new ChatError(404, 'Ese cambio no existe');
  if (indexed) {
    const current = fs.statSync(filename), expected = indexed.sourceVersion;
    if (!expected || expected.position !== expected.size || current.size !== expected.size || current.mtimeMs !== expected.mtime) throw new ChatError(409, 'El historial cambió o está incompleto. Recarga la propuesta antes de confirmar.');
    if (historyVersion !== indexed.historyVersion) throw new ChatError(409, 'El historial cambió desde el diff revisado. Recarga la propuesta antes de confirmar.');
  }
  if (indexed ? indexed.applied.includes(i) : ls.some(l => l.rol === 'aplicado' && l.msg === msg && l.i === i)) throw new ChatError(409, 'Ese cambio ya se aplicó');
  let r;
  try {
    let actual = null;
    try { actual = md.leer(home, c.ruta); } catch (e) { if (!(e instanceof md.MdError) || e.status !== 404) throw e; }
    if (typeof version !== 'string' || version !== (actual?.version || '')) throw new ChatError(409, 'El documento cambió desde el diff que revisaste. Recarga la propuesta antes de confirmar.');
    r = actual ? md.guardar(home, { ruta: c.ruta, markdown: c.markdown, version: actual.version }) : md.nuevo(home, { ruta: c.ruta, markdown: c.markdown });
  } catch (e) { if (e instanceof md.MdError) throw new ChatError(e.status, e.message); throw e; }
  appendRecord(file(home, id), { rol: 'aplicado', msg: Number(msg), i: Number(i), ruta: r.ruta, ts: new Date().toISOString() });
  return { ruta: r.ruta };
}
