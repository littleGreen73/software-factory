// Lectura del panel de control del proyecto (00_STATUS_CLIENTE.md) y «auditoría dual» (paso 5 de la bóveda).
// - parseStatus: lee lo DECLARADO en el STATUS, tolerante a las dos variantes de tabla (por cabeceras, no por emojis).
// - technicalAudit: lo REAL según el TEC, la cola de tareas y los commits de Git (determinista, sin IA).
// - compare: declarado frente a real, con semáforo de desvío.
// Todo es de solo lectura; el STATUS lo modifica únicamente prompts/status_update.md.
import fs from 'node:fs';
import path from 'node:path';
import { execFile, execFileSync } from 'node:child_process';

const readAll = p => { try { return fs.readFileSync(p, 'utf8').replace(/^﻿/, ''); } catch { return ''; } };
const ls = d => { try { return fs.readdirSync(d); } catch { return []; } };
const fileRead = readAll, fileList = ls;
const norm = s => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const git = (cwd, ...a) => { try { return execFileSync('git', ['-C', cwd, ...a], { encoding: 'utf8', timeout: 8000, stdio: ['ignore', 'pipe', 'ignore'] }).trim(); } catch { return ''; } };
const num = s => { const n = parseFloat(String(s).replace(',', '.')); return Number.isFinite(n) ? n : 0; };

// Las consultas git de la auditoría cuestan ~1 s (4 procesos). Se reutilizan mientras no cambien los metadatos de .git
// (HEAD, index, refs, reflog); el tope de antigüedad cubre ediciones del árbol de trabajo sin indexar.
export const GIT_SNAPSHOT_MAX_AGE_MS = 30000;
const gitSnapshots = new Map();
function gitDirOf(cwd) {
  const p = path.join(cwd, '.git');
  try {
    if (fs.statSync(p).isDirectory()) return p;
    const m = fs.readFileSync(p, 'utf8').match(/^gitdir:\s*(.+)$/m);
    return m ? path.resolve(cwd, m[1].trim()) : null;
  } catch { return null; }
}
function gitSignature(cwd) {
  const dir = gitDirOf(cwd);
  if (!dir) return null;
  const st = p => { try { const s = fs.statSync(p); return `${s.mtimeMs}:${s.size}`; } catch { return '-'; } };
  const refs = [];
  const walk = d => { for (const e of (() => { try { return fs.readdirSync(d, { withFileTypes: true }); } catch { return []; } })()) { const p = path.join(d, e.name); if (e.isDirectory()) walk(p); else refs.push(`${p}=${st(p)}`); } };
  walk(path.join(dir, 'refs', 'heads'));
  return [dir, ...['HEAD', 'index', 'packed-refs', path.join('logs', 'HEAD'), 'ORIG_HEAD', 'MERGE_HEAD'].map(f => st(path.join(dir, f))), ...refs].join('|');
}
function gitSnapshot(target) {
  const sig = gitSignature(target);
  const prev = gitSnapshots.get(target);
  if (sig && prev && prev.sig === sig && Date.now() - prev.at < GIT_SNAPSHOT_MAX_AGE_MS) return prev.v;
  const log = git(target, 'log', '--all', '--format=%h|%cI|%s', '-n', '1000');
  const base = git(target, 'rev-parse', '--verify', 'main') ? 'main' : 'master';
  const ramas = git(target, 'branch', '--list', 'factory/*', '--no-merged', base);
  const status = git(target, 'status', '--porcelain');
  const v = { log, ramas, status };
  if (sig) gitSnapshots.set(target, { sig: gitSignature(target), at: Date.now(), v });
  return v;
}
const gitAsync = (cwd, ...args) => new Promise(resolve => {
  execFile('git', ['-C', cwd, ...args], { encoding: 'utf8', timeout: 8000, windowsHide: true }, (error, stdout) => {
    resolve(error ? '' : stdout.trim());
  });
});
const gitSnapshotInFlight = new Map();
async function gitSnapshotAsync(target) {
  const sig = gitSignature(target);
  const prev = gitSnapshots.get(target);
  if (sig && prev && prev.sig === sig && Date.now() - prev.at < GIT_SNAPSHOT_MAX_AGE_MS) return prev.v;
  const pending = gitSnapshotInFlight.get(target);
  if (pending?.sig === sig) return pending.promise;
  const promise = Promise.all([
    gitAsync(target, 'log', '--all', '--format=%h|%cI|%s', '-n', '1000'),
    (async () => {
      const base = await gitAsync(target, 'rev-parse', '--verify', 'main') ? 'main' : 'master';
      return gitAsync(target, 'branch', '--list', 'factory/*', '--no-merged', base);
    })(),
    gitAsync(target, 'status', '--porcelain'),
  ]).then(([log, ramas, status]) => {
    const snapshot = { log, ramas, status };
    const currentSig = gitSignature(target);
    if (currentSig) gitSnapshots.set(target, { sig: currentSig, at: Date.now(), v: snapshot });
    return snapshot;
  }).finally(() => {
    if (gitSnapshotInFlight.get(target)?.promise === promise) gitSnapshotInFlight.delete(target);
  });
  gitSnapshotInFlight.set(target, { sig, promise });
  return promise;
}
export function invalidateGitSnapshot(target) { if (target) gitSnapshots.delete(target); else gitSnapshots.clear(); }

export const normPhase = s => { const m = String(s || '').match(/\bF(?:ase)?\s*(\d+)\s*([a-z])?\b/i); return m ? `F${m[1]}${(m[2] || '').toLowerCase()}` : null; };
export function parseDate(s) {
  const t = String(s || '');
  let m = t.match(/(\d{4})-(\d{2})-(\d{2})/); if (m) return new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  m = t.match(/(\d{1,2})\/(\d{1,2})\/(\d{4})/); if (m) return new Date(Date.UTC(+m[3], +m[2] - 1, +m[1]));
  return null;
}
const dayOf = d => (d ? Math.floor(d.getTime() / 86400000) : null);

// ---------- tablas markdown ----------
const clean = c => c.replace(/\[\[[^\]|]*\\?\|([^\]]+)\]\]/g, '$1').replace(/\[\[([^\]]+)\]\]/g, '$1').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1').replace(/\*\*/g, '').replace(/`/g, '').trim();
const cells = line => line.trim().replace(/\\\|/g, '\u0001').replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => clean(c.replace(/\u0001/g, '|')));
const isSep = l => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(l) && l.includes('-');
function tables(lines) {
  const out = []; let heading = '';
  for (let i = 0; i < lines.length; i++) {
    if (/^#{1,6}\s/.test(lines[i])) heading = lines[i].replace(/^#+\s*/, '');
    if (lines[i].trim().startsWith('|') && i + 1 < lines.length && isSep(lines[i + 1])) {
      const header = cells(lines[i]); const rows = []; let j = i + 2;
      while (j < lines.length && lines[j].trim().startsWith('|')) rows.push(cells(lines[j++]));
      out.push({ heading, header, rows }); i = j - 1;
    }
  }
  return out;
}
const colIdx = (header, rx) => header.findIndex(h => rx.test(norm(h)));

// ---------- STATUS declarado ----------
export function parseStatus(text) {
  const lines = String(text || '').replace(/\r/g, '').split('\n');
  const plantilla = /<Proyecto>/.test(text || '');
  const cab = {};
  for (const l of lines.slice(0, 20)) {
    for (const m of l.matchAll(/\*\*([^*]+?)\*\*\s*(.*?)(?=\s*(?:·|\|)?\s*\*\*[^*]+?\*\*|$)/g)) {
      const k = norm(m[1]).replace(/[^a-z\s]/g, '').trim();
      if (k) cab[k] = clean(m[2]).replace(/[·|\s]+$/, '').trim();
    }
  }
  const titulo = (lines.find(l => /^#\s/.test(l)) || '').replace(/^#\s*/, '').replace(/^[^\p{L}]+/u, '').trim();
  const tbs = tables(lines);

  const fasesTb = tbs.find(t => colIdx(t.header, /^fase|modulo/) >= 0 && colIdx(t.header, /progreso/) >= 0);
  const fases = []; let total = null;
  if (fasesTb) {
    const h = fasesTb.header, iR = colIdx(h, /respons/), iE = colIdx(h, /^estado/), iP = colIdx(h, /progreso/), iH = colIdx(h, /horas/), iD = colIdx(h, /deadline|fecha/);
    for (const r of fasesTb.rows) {
      const nombre = r[0].replace(/^[^\p{L}\d]+/u, '').trim();
      const pct = (String(r[iP] || '').match(/\((\d+)\s*%\)/) || [])[1];
      const hh = String(r[iH] || '').match(/(\d+(?:[.,]\d+)?)\s*h\s*\/\s*(\d+(?:[.,]\d+)?|\?)/);
      const emoji = String(r[iE] || '');
      const item = {
        nombre, codigo: normPhase(nombre), responsable: r[iR] || '', pct: pct === undefined ? null : +pct,
        horasHechas: hh ? num(hh[1]) : null, horasTotal: hh && hh[2] !== '?' ? num(hh[2]) : null, deadline: r[iD] || '',
        estado: /✅/.test(emoji) || +pct === 100 ? 'done' : /🔄/.test(emoji) ? 'active' : /⏸/.test(emoji) ? 'paused' : 'pending',
      };
      if (/proyecto completo|🏁/i.test(r[0])) total = item; else fases.push(item);
    }
  }
  const specsTb = tbs.find(t => colIdx(t.header, /^spec/) >= 0 && colIdx(t.header, /^estado/) >= 0);
  const specs = specsTb ? specsTb.rows.map(r => ({ spec: r[colIdx(specsTb.header, /^spec/)], rf: r[colIdx(specsTb.header, /^rf/)] || '', fase: r[colIdx(specsTb.header, /^fase/)] || '', estado: r[colIdx(specsTb.header, /^estado/)] || '' })) : [];
  const audTb = tbs.find(t => /auditor/.test(norm(t.heading)) && t.header.length >= 3);
  const auditoria = audTb ? { fecha: (audTb.heading.match(/\(([^)]+)\)/) || [])[1] || '', filas: audTb.rows.map(r => ({ fuente: r[0], comprobado: r[1], resultado: r[2] })) } : { fecha: '', filas: [] };

  // secciones de listas por palabra clave del encabezado
  const secciones = { bloqueos: [], pendientes: [], riesgos: [], objetivos: [] };
  let cur = null;
  for (const l of lines) {
    if (/^#{1,6}\s/.test(l)) {
      const h = norm(l);
      cur = /bloqueos/.test(h) ? 'bloqueos' : /pendientes/.test(h) ? 'pendientes' : /riesgos/.test(h) ? 'riesgos' : /objetivos/.test(h) ? 'objetivos' : null;
      continue;
    }
    const m = cur && l.match(/^\s*(?:[-*]|\d+\.)\s+(?:\[( |x|X)\]\s*)?(.*)$/);
    if (m && m[2].trim() && !/^_?ninguno/i.test(m[2].trim())) secciones[cur].push({ texto: clean(m[2]), hecho: m[1] ? m[1] !== ' ' : null });
  }
  const upd = parseDate(cab['ultima actualizacion']);
  return {
    plantilla, titulo, tipo: cab.tipo || '', ultimaActualizacion: upd ? upd.toISOString().slice(0, 10) : '', deadlineFinal: cab['deadline final'] || '',
    faseActiva: (cab['fase activa actual'] || '').replace(/^[^\p{L}\d]+/u, ''), fases, total, specs, auditoria, ...secciones,
  };
}

// ---------- TEC (compartido con server.js) ----------
// Orden de ejecución sugerido de las tareas por enviar: por fase y, dentro de cada fase, primero las que no dependen de nadie
// y después las que dependen de otras (orden topológico por «Depende»); a igualdad, por número de tarea.
export function ordenPrioridad(items) {
  const num = id => Number((String(id).match(/\d+/) || [0])[0]);
  const faseNum = f => { const m = String(f || '').match(/^F(\d+)/i); return m ? Number(m[1]) : 99; };
  const ids = new Set(items.map(i => i.id));
  const deps = i => [...new Set(String(i.depende || '').match(/T-\d+/g) || [])].filter(d => ids.has(d) && d !== i.id);
  const out = [], hecho = new Set();
  for (const f of [...new Set(items.map(i => faseNum(i.fase)))].sort((a, b) => a - b)) {
    let resto = items.filter(i => faseNum(i.fase) === f).sort((a, b) => num(a.id) - num(b.id));
    while (resto.length) {
      const listos = resto.filter(i => deps(i).every(d => hecho.has(d) || !resto.some(r => r.id === d)));
      const paso = listos.length ? listos : [resto[0]];                    // ciclo de dependencias: se rompe por el número menor
      for (const i of paso) { out.push(i); hecho.add(i.id); }
      resto = resto.filter(r => !paso.includes(r));
    }
  }
  return out.map((i, k) => ({ ...i, prioridad: k + 1, dependeDe: deps(i) }));
}

export function parseTec(vault, source = null) {
  const { readAll: read = readAll, ls: list = ls } = source || {};
  const dir = path.join(vault, '03_Arquitectura_y_Codigo');
  const out = [];
  for (const f of list(dir).filter(x => /^TEC-.*\.md$/.test(x))) {
    let fase = '';
    for (const line of read(path.join(dir, f)).split(/\r?\n/)) {
      const h = line.match(/^###\s+(F\d+\w?)\s*·\s*(.+?)\s*(\(|$)/);
      if (h) { fase = `${h[1]} · ${h[2]}`; continue; }
      if (!/^\|\s*T-\d+\s*\|/.test(line)) continue;
      const c = line.split('|').slice(1, -1).map(s => s.trim());
      if (c.length !== 8) continue;
      out.push({ id: c[0], titulo: c[1], labels: c[2], horas: c[3], depende: c[4], rf: c[5], entorno: c[6], hecho: c[7], fase, tec: f, spec: (c[5].match(/SPEC-\d+/) || [])[0] || null });
    }
  }
  return out;
}

// ---------- auditoría técnica real ----------
function technicalAuditFromSnapshot(home, source, snap) {
  const vault = path.join(home, 'vault');
  const target = path.join(home, 'target');
  const tasksDir = path.join(vault, '03_Arquitectura_y_Codigo', 'tasks');
  const idOf = f => (f.match(/^(T-\d+)/) || [])[1];
  const cola = { pending: [], done: [], blocked: [] };
  let ultimaCierre = null;
  if (source) {
    for (const task of source.taskRecords()) {
      if (!Object.hasOwn(cola, task.k)) continue;
      cola[task.k].push(task.id);
      if (task.k === 'done') {
        const t = source.taskMtime(task.k, task.archivo);
        if (t && (!ultimaCierre || t > ultimaCierre)) ultimaCierre = t;
      }
    }
  } else for (const k of Object.keys(cola)) {
    for (const f of ls(path.join(tasksDir, k)).filter(x => x.endsWith('.md') && !x.startsWith('_'))) {
      const id = idOf(f); if (!id) continue;
      cola[k].push(id);
      if (k === 'done') { try { const t = fs.statSync(path.join(tasksDir, k, f)).mtime; if (!ultimaCierre || t > ultimaCierre) ultimaCierre = t; } catch { /* sin fecha */ } }
    }
  }
  const done = new Set(cola.done);
  const tec = parseTec(vault, source).filter(t => !source?.excludedTaskIds.has(t.id));

  // commits que citan T-xxx
  const ids = {}; let ultimo = null, totalCommits = 0;
  const log = snap.log;
  for (const line of log ? log.split('\n') : []) {
    const [hash, fecha, ...rest] = line.split('|'); const asunto = rest.join('|');
    totalCommits++;
    if (!ultimo) ultimo = { hash, fecha, asunto };
    for (const m of asunto.matchAll(/\bT-\d+\b/g)) if (!ids[m[0]]) ids[m[0]] = { hash, fecha, asunto };
  }
  const sinFusionar = snap.ramas.split('\n').map(s => s.replace(/^[*+\s]+/, '')).filter(Boolean);
  const limpio = snap.status === '';

  // fases del TEC (o la cola, si no hay TEC)
  const porFase = new Map();
  for (const t of tec) {
    const codigo = normPhase(t.fase) || 'F?';
    if (!porFase.has(codigo)) porFase.set(codigo, { codigo, nombre: t.fase, total: 0, hechas: 0, horasHechas: 0, horasTotal: 0 });
    const f = porFase.get(codigo); const h = num(t.horas);
    f.total++; f.horasTotal += h;
    if (done.has(t.id)) { f.hechas++; f.horasHechas += h; }
  }
  let fases = [...porFase.values()];
  const origen = tec.length ? 'TEC' : 'cola';
  if (!tec.length) {
    const total = cola.pending.length + cola.done.length + cola.blocked.length;
    fases = total ? [{ codigo: 'COLA', nombre: 'Cola de la factory', total, hechas: cola.done.length, horasHechas: 0, horasTotal: 0 }] : [];
  }
  fases.forEach(f => { f.pct = f.total ? Math.round((f.hechas / f.total) * 100) : 0; });
  const g = fases.reduce((a, f) => ({ total: a.total + f.total, hechas: a.hechas + f.hechas, horasHechas: a.horasHechas + f.horasHechas, horasTotal: a.horasTotal + f.horasTotal }), { total: 0, hechas: 0, horasHechas: 0, horasTotal: 0 });
  g.pct = g.total ? Math.round((g.hechas / g.total) * 100) : 0;

  const incoherencias = [];
  for (const id of cola.done) if (totalCommits && !ids[id]) incoherencias.push(`${id} está en «done» pero ningún commit la cita`);
  for (const id of Object.keys(ids)) if (!done.has(id) && !cola.pending.includes(id) && !cola.blocked.includes(id)) incoherencias.push(`${id} aparece en un commit pero no está en la cola de tareas`);
  if (sinFusionar.length) incoherencias.push(`${sinFusionar.length} rama(s) factory/* sin fusionar (a la espera de tu revisión): ${sinFusionar.join(', ')}`);
  if (!limpio) incoherencias.push('El repo de trabajo (target/) tiene cambios sin commitear');
  const unmatchedTec = [];

  return {
    origen, fases, global: g, cola: { pendientes: cola.pending.length, hechas: cola.done.length, bloqueadas: cola.blocked.length },
    commits: { total: totalCommits, ultimo, ids }, ramasSinFusionar: sinFusionar, limpio, incoherencias, unmatchedTec,
    ultimaActividad: [ultimo?.fecha && new Date(ultimo.fecha), ultimaCierre].filter(Boolean).sort((a, b) => b - a)[0]?.toISOString() || null,
  };
}
export function technicalAudit(home, source = null) {
  return technicalAuditFromSnapshot(home, source, gitSnapshot(path.join(home, 'target')));
}
export async function technicalAuditAsync(home, source = null) {
  return technicalAuditFromSnapshot(home, source, await gitSnapshotAsync(path.join(home, 'target')));
}

// ---------- declarado vs real ----------
export function compare(status, audit, hoy = new Date()) {
  const porCodigo = new Map(audit.fases.map(f => [f.codigo, f]));
  const fases = status.fases.map(f => {
    const t = f.codigo ? porCodigo.get(f.codigo) : null;
    const desvio = t && f.pct !== null ? t.pct - f.pct : null;
    const nivel = desvio === null ? 'na' : Math.abs(desvio) >= 25 ? 'bad' : Math.abs(desvio) >= 10 ? 'warn' : 'ok';
    const dl = parseDate(f.deadline);
    const vencida = !!dl && dayOf(dl) < dayOf(hoy) && f.estado !== 'done';
    return { ...f, tecnico: t ? { pct: t.pct, hechas: t.hechas, total: t.total, horasHechas: t.horasHechas, horasTotal: t.horasTotal } : null, desvio, nivel, vencida };
  });
  const sinFila = audit.origen === 'TEC' ? audit.fases.filter(f => !status.fases.some(s => s.codigo === f.codigo)).map(f => f.codigo) : [];
  const upd = parseDate(status.ultimaActualizacion);
  const act = audit.ultimaActividad ? new Date(audit.ultimaActividad) : null;
  const desactualizado = !!upd && !!act && dayOf(upd) < dayOf(act);

  let semaforo;
  if (status.plantilla) semaforo = { nivel: 'warn', texto: 'STATUS sin rellenar' };
  else if (fases.some(f => f.nivel === 'bad')) semaforo = { nivel: 'bad', texto: 'Desvío grande' };
  else if (fases.some(f => f.nivel === 'warn' || f.vencida)) semaforo = { nivel: 'warn', texto: fases.some(f => f.vencida) ? 'Deadline vencido' : 'Desvío' };
  else if (desactualizado) semaforo = { nivel: 'warn', texto: 'STATUS desactualizado' };
  else semaforo = { nivel: 'ok', texto: 'Sin desvíos' };
  return { fases, sinFila, desactualizado, semaforo };
}

// ---------- partes de avance (ficheros nuevos; nunca se editan desde el panel) ----------
export function listPartes(vault) {
  const dir = path.join(vault, '03_Arquitectura_y_Codigo', 'partes');
  return ls(dir).filter(f => /^\d{4}-\d{2}-\d{2}-parte.*\.md$/.test(f)).sort().map(f => {
    const txt = readAll(path.join(dir, f));
    return { nombre: f, ruta: path.join(dir, f), fecha: f.slice(0, 10), horas: num((txt.match(/^horas_anotadas:\s*([\d.,]+)/m) || [])[1] || 0), fase: (txt.match(/^fase:\s*(\S+)/m) || [])[1] || '', aplicado: /^\*\*Aplicado\*\*:/m.test(txt) };
  });
}

export function parteMarkdown({ fecha, notas, horas, fase }, status, audit, cmp) {
  const es = fecha.split('-').reverse().join('/');
  const fila = f => `| ${f.codigo || f.nombre} | ${f.tecnico ? `${f.tecnico.hechas}/${f.tecnico.total}` : '—'} | ${f.tecnico && f.tecnico.horasTotal ? `${f.tecnico.horasHechas}h / ${f.tecnico.horasTotal}h` : '—'} | ${f.tecnico ? f.tecnico.pct + '%' : '—'} | ${f.pct === null ? '—' : f.pct + '%'} | ${f.desvio === null ? '—' : (f.desvio > 0 ? '+' : '') + f.desvio} |`;
  const tabla = cmp.fases.length
    ? `| Fase | Tareas hechas | Horas TEC | % técnico | % declarado | Desvío |\n| :--- | :---: | :---: | :---: | :---: | :---: |\n${cmp.fases.map(fila).join('\n')}`
    : audit.fases.length
      ? `| Fase | Tareas hechas | % técnico |\n| :--- | :---: | :---: |\n${audit.fases.map(f => `| ${f.codigo} | ${f.hechas}/${f.total} | ${f.pct}% |`).join('\n')}`
      : '_Sin tareas que auditar._';
  const prop = cmp.fases.filter(f => f.nivel === 'warn' || f.nivel === 'bad');
  return `---\ntipo: parte-de-avance\nfecha: ${fecha}\nhoras_anotadas: ${horas}\nfase: ${fase || ''}\n---\n# Parte de avance · ${es}\n\n## Notas de negocio\n${notas.trim() || '_Sin notas de negocio._'}\n\n## Auditoría técnica (foto automática, ${es})\n${tabla}\n\n- Commits en \`target/\`: ${audit.commits.total}${audit.commits.ultimo ? ` (último: \`${audit.commits.ultimo.hash}\` · ${audit.commits.ultimo.fecha.slice(0, 10)} · ${audit.commits.ultimo.asunto})` : ''}\n- Tareas en la cola: ${audit.cola.hechas} hechas · ${audit.cola.pendientes} pendientes · ${audit.cola.bloqueadas} bloqueadas\n- Árbol de trabajo: ${audit.limpio ? 'limpio' : 'con cambios sin commitear'}\n${audit.incoherencias.length ? audit.incoherencias.map(i => `- ⚠ ${i}`).join('\n') : '- Sin incoherencias entre tareas y commits'}\n\n## Cambios propuestos al STATUS\n${prop.length ? `| Fase | Declarado | Propuesto (técnico) | Motivo |\n| :--- | :---: | :---: | :--- |\n${prop.map(f => `| ${f.codigo || f.nombre} | ${f.pct}% | ${f.tecnico.pct}% | desvío de ${f.desvio > 0 ? '+' : ''}${f.desvio} puntos entre el STATUS y Git/tareas |`).join('\n')}` : 'Ninguno: lo declarado coincide con lo real.'}\n${cmp.desactualizado ? '\n- El STATUS es anterior a la última actividad (commits o tareas cerradas).\n' : ''}\n> Para aplicarlo al STATUS: usa «Preguntar a la IA» con el prompt \`status_update.md\` en el panel (usará este parte y verificará los commits). El prompt marcará este parte como aplicado con una línea al final.\n`;
}

// ---------- trazabilidad por fase: Fase → RF → Spec → FR → Tarea (calculada; no hay que escribir nada nuevo) ----------
// RF: se leen del REQ; la spec declara su RF y su fase en la cabecera; la tarea del TEC declara su fase (sección) y su SPEC/FR (columna RF).
function rfTitle(rest) {
  return clean(rest.replace(/^[\s:·|\-–—.)*#]+/, '')).split(/\s\|\s|\s{2,}/)[0].slice(0, 90);
}
// Título legible de un documento: `titulo:`/`title:` del frontmatter, si no el primer «# H1», si no el nombre del fichero
export function docTitle(text, nombre = '') {
  const t = String(text || '').replace(/^\uFEFF/, '');
  const fm = t.match(/^---\r?\n([\s\S]*?)\r?\n---/);
  const f = fm && (fm[1].match(/^(?:titulo|title):\s*"?(.+?)"?\s*$/mi) || [])[1];
  if (f && f.trim()) return f.trim().slice(0, 140);
  const h = (t.match(/^#\s+(.+?)\s*#*\s*$/m) || [])[1];
  return (h && h.trim() ? h.trim() : String(nombre).replace(/\.md$/i, '')).slice(0, 140);
}
// Nota de revisar/ (duda): título, primera línea de texto y origen (frontmatter `origen:`/`fuente:`/`fuentes:`)
export function dudaInfo(text, nombre = '') {
  const t = String(text || '').replace(/^\uFEFF/, '');
  const fm = (t.match(/^---\r?\n([\s\S]*?)\r?\n---/) || [])[1] || '';
  const body = fm ? t.slice(t.indexOf('---', 3) + 3) : t;
  const descripcion = body.split(/\r?\n/).map(l => l.trim()).find(l => l && !l.startsWith('#') && !/^[-*_]{3,}$/.test(l)) || '';
  const origen = ((fm.match(/^(?:origen|fuentes?|source):\s*(.+)$/mi) || [])[1] || '').replace(/^["[\s]+|["\]\s]+$/g, '');
  return { titulo: docTitle(t, nombre), descripcion: clean(descripcion).slice(0, 220), origen: clean(origen).slice(0, 160) };
}
// FR de una spec con su título y su línea (1-based): «- **FR-001**: título…»
export function frDetalle(text) {
  const out = [], vistos = new Set();
  String(text || '').split(/\r?\n/).forEach((l, i) => {
    const m = l.match(/^- \*\*(FR-\d+)\*\*:?\s*(.*)$/);
    if (m && !vistos.has(m[1])) { vistos.add(m[1]); out.push({ id: m[1], titulo: rfTitle(m[2]).split(/\s[—–]\s/)[0].trim(), linea: i + 1 }); }
  });
  return out;
}
// Definición de cada RF en los REQ: { id, titulo, md (ruta relativa a la bóveda), linea }
export function rfDefsDeTexto(text) {
  const out = [], vistos = new Set();
  String(text || '').split(/\r?\n/).forEach((l, i) => {
    const m = l.match(/^\s*(?:#{1,6}\s*|[-*]\s*|\|\s*)?\**\s*(RF-\d+)\b\**(.*)$/);
    if (m && !vistos.has(m[1])) { vistos.add(m[1]); out.push({ id: m[1], titulo: rfTitle(m[2]), linea: i + 1 }); }
  });
  return out;
}
export function rfDefiniciones(home) {
  const dir = path.join(home, 'vault', '02_Requisitos_y_Consultoria'), defs = new Map();
  for (const f of ls(dir).filter(x => /^REQ-.*\.md$/.test(x) && !/PLANTILLA/i.test(x)).sort()) {
    for (const d of rfDefsDeTexto(readAll(path.join(dir, f)))) if (!defs.has(d.id)) defs.set(d.id, { ...d, md: `02_Requisitos_y_Consultoria/${f}` });
  }
  return defs;
}
export function specMetadata(filename, text) {
  const faseRaw = (text.match(/^\*\*Fase\*\*:\s*(.+)$/m) || [])[1] || '';
  const estado = (text.match(/^\*\*Estado\*\*:\s*(\w+)/m) || [])[1] || 'Borrador';
  return {
    id: filename.match(/^(SPEC-\d+)/)[1], titulo: ((text.match(/^#\s+SPEC-\d+\s*·\s*(.+)$/m) || [])[1] || filename).trim(), estado,
    aprobada: /^(Aprobada|Implementada)$/.test(estado), factory: /\[\[T-\d+/.test((text.match(/^\*\*Origen\*\*:\s*(.+)$/m) || [])[1] || ''),
    rf: [...new Set(((text.match(/^\*\*Requisito\*\*:\s*(.+)$/m) || [])[1] || '').match(/RF-\d+/g) || [])],
    fase: normPhase(faseRaw), faseRaw: faseRaw.trim(), frs: [...new Set([...text.matchAll(/^- \*\*(FR-\d+)\*\*/gm)].map(m => m[1]))],
  };
}
export function taskMetadata(filename, text, state) {
  const id = (filename.match(/^(T-\d+)/) || [])[1];
  if (!id) return null;
  const field = name => ((text.match(new RegExp(String.raw`^${name}:\s*"?(.*?)"?\s*$`, 'm')) || [])[1] || '').trim();
  return {
    id, k: state, archivo: filename, titulo: field('titulo') || id,
    motivo: field('motivo'), fecha: field('descartada'), origen: field('origen'), stub: /^stub:\s*true/m.test(text),
    espera: /^en_espera:\s*(true|si|sí)\b/mi.test(text), motivoEspera: field('en_espera_motivo'),
    riesgo: /^riesgo:\s*alto/m.test(text) ? 'alto' : 'bajo',
    proyecto: (text.match(/^proyecto:\s*"?([A-Za-z0-9_-]+)/m) || [])[1] || '',
    faseN: (() => { const m = text.match(/^origen:.*?\bF(\d+)/m); return m ? Number(m[1]) : null; })(),
    depende: [...new Set(((text.match(/Depende de:\s*([^\r\n]*)/i) || [])[1] || '').match(/T-\d+/g) || [])].filter(d => d !== id),
    urgente: /^prioridad:\s*"?urgente\b/mi.test(text) || /^tipo:\s*"?hotfix\b/mi.test(text),
    prioridadUrgente: /^prioridad:\s*"?urgente\b/mi.test(text), hotfix: /^tipo:\s*"?hotfix\b/mi.test(text),
    spec: (text.match(/^spec:\s*(SPEC-\d+)/m) || [])[1] || null,
  };
}
export function traceability(home, status = null, source = null) {
  const { readAll = fileRead, ls = fileList } = source || {};
  const vault = path.join(home, 'vault');
  const reqDir = path.join(vault, '02_Requisitos_y_Consultoria');
  const specDir = path.join(reqDir, 'specs');
  const tasksDir = path.join(vault, '03_Arquitectura_y_Codigo', 'tasks');

  // 1) requisitos (RF-nn): primero las líneas que los DEFINEN (encabezados, viñetas o primera celda), después cualquier mención
  const rfs = new Map();
  const reqLines = ls(reqDir).filter(f => /^REQ-.*\.md$/.test(f) && !/PLANTILLA/i.test(f)).flatMap(f => readAll(path.join(reqDir, f)).split(/\r?\n/));
  for (const l of reqLines) {
    const m = l.match(/^\s*(?:#{1,6}\s*|[-*]\s*|\|\s*)?\**\s*(RF-\d+)\b\**(.*)$/);
    if (m && !rfs.has(m[1])) rfs.set(m[1], { id: m[1], titulo: rfTitle(m[2]) });
  }
  for (const l of reqLines) for (const m of l.matchAll(/\bRF-\d+\b/g)) if (!rfs.has(m[0])) rfs.set(m[0], { id: m[0], titulo: '' });

  // 2) specs
  const specs = source?.specRecords ? source.specRecords() : ls(specDir).filter(f => /^SPEC-\d+.*\.md$/.test(f)).sort().map(f => specMetadata(f, readAll(path.join(specDir, f))));
  const specById = new Map(specs.map(s => [s.id, s]));

  // 3) tareas: las del TEC y las que solo existen en la cola (con `spec:` en su cabecera)
  const cola = new Map();
  if (source?.taskRecords) {
    for (const record of source.taskRecords()) if (['pending', 'done', 'blocked', 'discarded'].includes(record.k)) cola.set(record.id, { estado: record.k, metadata: record });
  } else for (const k of ['pending', 'done', 'blocked', 'discarded']) for (const f of ls(path.join(tasksDir, k)).filter(x => x.endsWith('.md') && !x.startsWith('_'))) {
    const id = (f.match(/^(T-\d+)/) || [])[1]; if (id) cola.set(id, { estado: k, archivo: path.join(tasksDir, k, f) });
  }
  // Las tareas descartadas (tasks/discarded/) salen de la trazabilidad: ni cuentan en sus specs y fases ni se señalan como huecos
  const descartadas = new Set([...cola].filter(([, c]) => c.estado === 'discarded').map(([id]) => id));
  const tec = parseTec(vault, source).filter(t => !descartadas.has(t.id) && !source?.excludedTaskIds?.has(t.id));
  const tareas = tec.map(t => ({
    id: t.id, titulo: t.titulo, fase: normPhase(t.fase), faseNombre: t.fase, origen: 'TEC', entorno: t.entorno,
    refs: [...t.rf.matchAll(/(SPEC-\d+)(?:\/(FR-\d+))?/g)].map(m => ({ spec: m[1], fr: m[2] || null })), rf: t.rf.match(/RF-\d+/g) || [],
    cola: cola.get(t.id)?.estado || 'sin enviar', depende: t.depende || '',
  }));
  const enTec = new Set(tec.map(t => t.id));
  for (const [id, c] of cola) {
    if (enTec.has(id) || descartadas.has(id)) continue;
    const record = c.metadata || taskMetadata(path.basename(c.archivo), readAll(c.archivo), c.estado);
    tareas.push({ id, titulo: record.titulo, fase: null, faseNombre: '', origen: 'cola', refs: record.spec ? [{ spec: record.spec, fr: null }] : [], rf: [], cola: c.estado });
  }
  for (const t of tareas) if (!t.fase && t.origen === 'cola' && t.refs[0]) t.fase = specById.get(t.refs[0].spec)?.fase || null;
  for (const t of tareas) t.hecha = t.cola === 'done';

  // 4) fases: las del STATUS, las del TEC y las de las specs
  const fases = new Map();
  const fase = (codigo, nombre = '') => {
    const k = codigo || 'SIN-FASE';
    if (!fases.has(k)) fases.set(k, { codigo: k, nombre: nombre || (k === 'SIN-FASE' ? 'Sin fase asignada' : k), rf: new Set(), specs: [], tareas: [] });
    const f = fases.get(k); if (nombre && f.nombre === k) f.nombre = nombre; return f;
  };
  for (const f of status?.fases || []) if (f.codigo) fase(f.codigo, f.nombre);
  for (const t of tareas) if (t.fase) fase(t.fase, t.faseNombre);
  for (const s of specs) if (s.fase && !s.factory) fase(s.fase, s.faseRaw);

  const tareasDeSpec = new Map();
  for (const t of tareas) for (const r of t.refs) { if (!tareasDeSpec.has(r.spec)) tareasDeSpec.set(r.spec, []); tareasDeSpec.get(r.spec).push({ t, fr: r.fr }); }

  const out = specs.map(s => {
    const ts = tareasDeSpec.get(s.id) || [];
    const frCubiertos = new Set(ts.map(x => x.fr).filter(Boolean));
    return { ...s, tareas: [...new Map(ts.map(x => [x.t.id, x.t])).values()].map(t => ({ id: t.id, titulo: t.titulo, hecha: t.hecha, cola: t.cola, fase: t.fase })), frSinTarea: s.frs.filter(fr => !frCubiertos.has(fr)) };
  });
  for (const s of out) if (!s.factory) {
    const f = fase(s.fase, s.faseRaw); f.specs.push(s.id);
    for (const r of s.rf) f.rf.add(r);
  }
  for (const t of tareas) fase(t.fase, t.faseNombre).tareas.push(t.id);

  // 5) huecos
  const huecos = [];
  const hay = (tipo, nivel, texto, ref) => huecos.push({ tipo, nivel, texto, ref });
  const rfConSpec = new Set(out.filter(s => !s.factory).flatMap(s => s.rf));
  for (const r of rfs.values()) if (!rfConSpec.has(r.id)) hay('rf-sin-spec', 'warn', `${r.id}${r.titulo ? ' · ' + r.titulo : ''} no tiene ninguna spec`, r.id);
  for (const s of out) {
    if (s.factory) continue;
    if (!s.rf.length) hay('spec-sin-rf', 'warn', `${s.id} · ${s.titulo} no declara su requisito (RF)`, s.id);
    for (const r of s.rf) if (rfs.size && !rfs.has(r)) hay('rf-inexistente', 'warn', `${s.id} cita ${r}, que no está en el REQ`, s.id);
    if (!s.fase) hay('spec-sin-fase', 'info', `${s.id} · ${s.titulo} no declara su fase`, s.id);
    if (s.aprobada && !s.tareas.length) hay('spec-sin-tareas', 'warn', `${s.id} · ${s.titulo} está aprobada pero no tiene tareas`, s.id);
    if (s.aprobada && s.tareas.length && s.frSinTarea.length) hay('fr-sin-tarea', 'info', `${s.id}: ${s.frSinTarea.join(', ')} sin tarea que los cite`, s.id);
    for (const t of s.tareas) if (s.fase && t.fase && t.fase !== s.fase) hay('tarea-fase-distinta', 'warn', `${t.id} está en la fase ${t.fase} pero su ${s.id} es de la ${s.fase}`, t.id);
  }
  for (const t of tareas) {
    if (!t.refs.length && !t.rf.length) hay('tarea-sin-rf', 'warn', `${t.id} · ${t.titulo} no cita ni RF ni spec`, t.id);
    else if (!t.refs.length) hay('tarea-sin-spec', 'info', `${t.id} cita ${t.rf.join(', ')} pero ninguna spec`, t.id);
    for (const r of t.refs) {
      const s = specById.get(r.spec);
      if (!s) hay('spec-inexistente', 'bad', `${t.id} cita ${r.spec}, que no existe`, t.id);
      else if (r.fr && !s.frs.includes(r.fr)) hay('fr-inexistente', 'warn', `${t.id} cita ${r.spec}/${r.fr}, que no existe en la spec`, t.id);
    }
  }
  const orden = { bad: 0, warn: 1, info: 2 };
  huecos.sort((a, b) => orden[a.nivel] - orden[b.nivel]);

  const resumenFase = f => {
    const ts = f.tareas.map(id => tareas.find(t => t.id === id));
    const ss = f.specs.map(id => out.find(s => s.id === id));
    return { codigo: f.codigo, nombre: f.nombre, rf: [...f.rf], specs: { total: ss.length, aprobadas: ss.filter(s => s.aprobada).length, ids: f.specs }, tareas: { total: ts.length, hechas: ts.filter(t => t.hecha).length, ids: f.tareas } };
  };
  const lista = [...fases.values()].filter(f => f.rf.size || f.specs.length || f.tareas.length || (status?.fases || []).some(s => s.codigo === f.codigo)).map(resumenFase);
  return {
    fases: lista, rf: [...rfs.values()].map(r => ({ ...r, specs: out.filter(s => !s.factory && s.rf.includes(r.id)).map(s => s.id) })),
    specs: out, tareas, huecos, autogeneradas: out.filter(s => s.factory).length,
    resumen: { rf: rfs.size, specs: out.filter(s => !s.factory).length, specsAprobadas: out.filter(s => !s.factory && s.aprobada).length, tareas: tareas.length, tareasHechas: tareas.filter(t => t.hecha).length, huecos: huecos.length },
  };
}

// ---------- consumo (fase G): lee .factory/usage.jsonl, una línea por llamada a claude ----------
export const costUSDConocido = r => r.measured !== false && typeof r.costUSD === 'number' && Number.isFinite(r.costUSD) && r.costUSD >= 0 && (r.usdKnown === true || r.usdKnown == null && (r.provider || 'claude') === 'claude');
const sumar = (acc, r) => {
  acc.llamadas++; acc.input += r.input || 0; acc.output += r.output || 0; acc.cacheRead += r.cacheRead || 0; acc.cacheWrite += r.cacheWrite || 0;
  if (costUSDConocido(r)) acc.costUSD += r.costUSD;
  else acc.sinCosteUSD++;
  acc.wallMs += r.wallMs || 0; acc.turnos += r.turns || 0;
  if (r.retry) acc.reintentos++;
  if (r.measured === false) acc.sinMedir++;
  if (r.timedOut) acc.timeouts++;
  return acc;
};
const vacio = () => ({ llamadas: 0, input: 0, output: 0, cacheRead: 0, cacheWrite: 0, costUSD: 0, wallMs: 0, turnos: 0, reintentos: 0, sinMedir: 0, sinCosteUSD: 0, timeouts: 0 });
const redondea = o => ({ ...o, costUSD: Math.round(o.costUSD * 10000) / 10000 });

export function usageSummary(home) {
  let txt = '';
  try { txt = fs.readFileSync(path.join(home, '.factory', 'usage.jsonl'), 'utf8').replace(/^﻿/, ''); } catch { /* sin datos todavía */ }
  const rows = [];
  for (const l of txt.split(/\r?\n/)) { if (!l.trim()) continue; try { rows.push(JSON.parse(l)); } catch { /* línea cortada: se ignora */ } }
  const agrupa = clave => {
    const m = new Map();
    for (const r of rows) { const k = clave(r); m.set(k, sumar(m.get(k) || vacio(), r)); }
    return m;
  };
  const porTarea = [...agrupa(r => r.task || '(sin tarea)')].map(([task, v]) => ({ task, ...redondea(v) }));
  const porAgente = [...agrupa(r => `${r.agent}\u0000${r.model}`)].map(([k, v]) => { const [agent, model] = k.split('\u0000'); return { agent, model, ...redondea(v) }; })
    .sort((a, b) => b.costUSD - a.costUSD);
  const porModelo = [...agrupa(r => r.model || '?')].map(([model, v]) => ({ model, ...redondea(v) })).sort((a, b) => b.costUSD - a.costUSD);
  const provs = new Map();
  for (const r of rows) {
    const k = r.provider || 'claude', v = provs.get(k) || { proveedor: k, premium: 0, ...vacio() };
    sumar(v, r); v.premium += r.premiumRequests || 0; provs.set(k, v);
  }
  const porProveedor = [...provs.values()].map(redondea).sort((a, b) => b.llamadas - a.llamadas);
  return { total: redondea(rows.reduce(sumar, vacio())), porTarea, porAgente, porModelo, porProveedor, hayDatos: rows.length > 0 };
}

// ---------- actividad en vivo (barra de estado): lee .factory/live.jsonl, que escriben agent-runner.ps1 y factory.ps1 ----------
const baseName = p => String(p || '').replace(/\\/g, '/').split('/').filter(Boolean).slice(-2).join('/');
export function humanizeLive(ev) {
  const t = ev.target || '';
  switch (ev.kind) {
    case 'tool': {
      const f = baseName(t);
      switch (ev.name) {
        case 'Read': return `Leyendo ${f}`;
        case 'Edit': case 'MultiEdit': case 'NotebookEdit': return `Editando ${f}`;
        case 'Write': return `Escribiendo ${f}`;
        case 'Glob': return `Buscando ficheros ${t}`;
        case 'Grep': return `Buscando «${t}»`;
        case 'Bash': return `Ejecutando ${t}`;
        case 'Task': return `Delegando: ${t}`;
        default: return `${ev.name} ${t}`.trim();
      }
    }
    case 'text': return `Razonando: ${ev.text || ''}`;
    case 'step': return ev.text || '';
    case 'start': return `Arranca ${ev.agent}${ev.model || ev.provider ? ` (${[ev.provider, ev.model].filter(Boolean).join(' · ')})` : ''}`;
    case 'end': return `${ev.agent} termina${ev.ok === false ? ' con error' : ''}`;
    case 'detail': return ev.text || '';
    default: return '';
  }
}

export function liveSummary(home, indexedEvents = null) {
  let state = null;
  try { state = JSON.parse(fs.readFileSync(path.join(home, '.factory', 'state.json'), 'utf8').replace(/^﻿/, '')); } catch { /* sin tarea en curso */ }
  let txt = '';
  if (!indexedEvents) try { txt = fs.readFileSync(path.join(home, '.factory', 'live.jsonl'), 'utf8').replace(/^﻿/, ''); } catch { /* aún no hay actividad */ }
  const ev = indexedEvents || [];
  for (const l of txt.split(/\r?\n/).slice(-600)) { if (!l.trim()) continue; try { ev.push(JSON.parse(l)); } catch { /* línea a medias */ } }
  const lastStart = ev.map(e => e.kind).lastIndexOf('start');
  const current = lastStart >= 0 ? ev.slice(lastStart) : ev;                  // la llamada al agente en curso (o la última)
  const acciones = current.filter(e => ['tool', 'text', 'step', 'start', 'end'].includes(e.kind));
  const tools = current.filter(e => e.kind === 'tool');
  const last = [...current].reverse().find(e => ['tool', 'text', 'step', 'end', 'start'].includes(e.kind)) || current[current.length - 1] || null;
  const q = [...ev].reverse().find(e => e.kind === 'quota');
  const fin = current.some(e => e.kind === 'end');
  return {
    estado: state ? (state.status || 'en curso') : null,
    tarea: state?.id || last?.task || '', etapa: state?.nextStage || '', vuelta: state?.round ?? null, motivo: [state?.pauseReason, state?.pauseDetail].filter(Boolean).join(': '),
    agente: last?.agent || '', modelo: current.find(e => e.kind === 'start')?.model || '', proveedor: current.find(e => e.kind === 'start')?.provider || '',
    inicio: current[0]?.ts || null, ultimaTs: last?.ts || null, terminada: fin,
    ultima: last ? humanizeLive(last) || humanizeLive({ kind: 'detail', text: current.filter(e => e.kind === 'detail').pop()?.text }) : '',
    herramientas: tools.length,
    recientes: acciones.slice(-8).reverse().map(e => ({ ts: e.ts, agente: e.agent, texto: humanizeLive(e) })).filter(e => e.texto),
    cuota: q ? { limite: q.limit, estado: q.status, uso: q.utilization, reinicio: q.resetsAt } : null,
  };
}

// ---------- objetos del panel (Specs y Tareas) ----------
// Une la trazabilidad, la cola, el estado del motor y el consumo en dos listas planas que el panel pinta como tablas.
// El TEC marca en «Entorno» dónde se hace cada tarea (🪟 Windows, 🍎 Mac…): lo que no es Windows no lo ejecuta un agente
export const esManual = e => /🍎|\bmac\b|\bios\b|manual/i.test(String(e || ''));
export const PATH_TAREA = ['En cola', 'Spec', 'Build', 'Review', 'Tests', 'Cierre', 'Hecha'];
export const PATH_SPEC = ['Borrador', 'Aprobada', 'En cola', 'En desarrollo', 'Implementada'];
const ETAPA_MOTOR = { spec: 'Spec', build: 'Build', review: 'Review', gate: 'Tests', finish: 'Cierre', block: 'Bloqueada' };

export function objetos(home, traza, consumo, state, source = null) {
  const { readAll = fileRead, ls = fileList } = source || {};
  const tasksDir = path.join(home, 'vault', '03_Arquitectura_y_Codigo', 'tasks');
  const cola = new Map(), descartadas = [];
  const records = source?.taskRecords ? source.taskRecords() : ['pending', 'done', 'blocked', 'discarded', 'waiting'].flatMap(k =>
    ls(path.join(tasksDir, k)).filter(f => f.endsWith('.md') && !f.startsWith('_')).map(f => taskMetadata(f, readAll(path.join(tasksDir, k, f)), k)).filter(Boolean));
  for (const record of records) {
    if (record.k === 'discarded') descartadas.push(record);
    else if (record.k !== 'waiting') cola.set(record.id, record);
  }
  // Fases con tareas aún abiertas (pending, blocked, waiting) y tareas ya cerradas (done, discarded): es la misma regla que aplica `next` del motor
  const fasesAbiertas = [];
  const cerradas = new Set();
  for (const [id, c] of cola) { if (c.k === 'done') cerradas.add(id); else if (c.faseN != null) fasesAbiertas.push({ id, n: c.faseN }); }
  for (const d of descartadas) cerradas.add(d.id);
  const esperando = new Map();
  for (const record of records.filter(r => r.k === 'waiting')) {
    esperando.set(record.id, record.motivoEspera);
    if (record.faseN != null) fasesAbiertas.push({ id: record.id, n: record.faseN });
  }
  const coste = new Map((consumo?.porTarea || []).map(t => [t.task, t]));
  const nombreFase = new Map((traza?.fases || []).map(f => [f.codigo, f.nombre]));
  const specById = new Map((traza?.specs || []).map(s => [s.id, s]));

  const tareas = (traza?.tareas || []).map(t => {
    const c = cola.get(t.id), activa = state?.id === t.id, spec = t.refs[0]?.spec || null;
    let etapa = 'Sin enviar';
    if (t.hecha) etapa = 'Hecha';
    else if (t.cola === 'blocked') etapa = 'Bloqueada';
    else if (activa) etapa = ETAPA_MOTOR[state.nextStage] || 'Build';
    else if (t.cola === 'pending') etapa = c?.espera ? 'En espera' : 'En cola';
    else if (esperando.has(t.id)) etapa = 'En espera';                  // del TEC y aún sin enviar, pero marcada para no ofrecerla de momento
    const specAprobada = spec ? !!specById.get(spec)?.aprobada : null;
    const u = coste.get(t.id);
    let esperaFase = '', esperaDepende = '';
    if (etapa === 'En cola' && c && !c.urgente) {
      const prev = c.faseN != null ? Math.min(...fasesAbiertas.filter(x => x.id !== t.id && x.n < c.faseN).map(x => x.n)) : Infinity;
      if (Number.isFinite(prev)) esperaFase = `Espera a que termine la fase F${prev}`;
      const pend = c.depende.filter(d => !cerradas.has(d));
      if (pend.length) esperaDepende = `Depende de ${pend.join(', ')}`;
    }
    return {
      id: t.id, titulo: t.titulo, fase: t.fase, faseNombre: nombreFase.get(t.fase) || t.faseNombre || '', origen: t.origen,
      spec, specs: [...new Set(t.refs.map(r => r.spec))], rf: t.rf, cola: t.cola, etapa, hecha: !!t.hecha,
      pausada: activa && ['pausada', 'interrumpida'].includes(state.status), vuelta: activa ? state.round ?? null : null,
      espera: etapa === 'En cola' && spec && specAprobada === false ? `Espera a que se apruebe ${spec}` : '', esperaFase, esperaDepende, urgente: !!c?.urgente, prioridadUrgente: !!c?.prioridadUrgente, hotfix: !!c?.hotfix,
      dependeDe: [...new Set(c?.depende?.length ? c.depende : String(t.depende || '').match(/T-\d+/g) || [])].filter(d => d !== t.id),
      entorno: t.entorno || '', manual: esManual(t.entorno), enEspera: etapa === 'En espera', motivoEspera: c?.motivoEspera || esperando.get(t.id) || '', sinEnviar: t.cola === 'sin enviar',
      riesgo: c?.riesgo || null, proyecto: c?.proyecto || '', costeUSD: u ? u.costUSD : 0, sinCosteUSD: u?.sinCosteUSD || 0, llamadas: u ? u.llamadas : 0, reintentos: u ? u.reintentos : 0,
    };
  });

  const porSpec = new Map();
  for (const t of tareas) for (const s of t.specs) { if (!porSpec.has(s)) porSpec.set(s, []); porSpec.get(s).push(t); }
  const specs = (traza?.specs || []).map(s => {
    const ts = porSpec.get(s.id) || [];
    let etapa = s.estado === 'Borrador' ? 'Borrador' : 'Aprobada';
    if (s.estado === 'Implementada' || (ts.length && ts.every(t => t.hecha))) etapa = 'Implementada';
    else if (s.aprobada && ts.some(t => ['Spec', 'Build', 'Review', 'Tests', 'Cierre', 'Hecha'].includes(t.etapa))) etapa = 'En desarrollo';
    else if (s.aprobada && ts.length) etapa = 'En cola';
    if (!s.aprobada) etapa = 'Borrador';
    return {
      id: s.id, titulo: s.titulo, estado: s.estado, etapa, aprobada: s.aprobada, autogenerada: s.factory, fase: s.fase, faseNombre: nombreFase.get(s.fase) || s.faseRaw || '',
      rf: s.rf, frs: s.frs.length, frSinTarea: s.frSinTarea.length,
      tareas: { total: ts.length, hechas: ts.filter(t => t.hecha).length, ids: ts.map(t => t.id) },
      costeUSD: Math.round(ts.reduce((a, t) => a + t.costeUSD, 0) * 10000) / 10000,
      sinCosteUSD: ts.reduce((a, t) => a + t.sinCosteUSD, 0),
    };
  });
  for (const d of descartadas) {
    const fase = (d.origen.match(/\bF\d+[a-z]?\b/i) || [''])[0].toUpperCase();
    tareas.push({ id: d.id, titulo: d.titulo, fase: fase || null, faseNombre: nombreFase.get(fase) || '', origen: d.stub ? 'TEC' : 'cola', spec: null, specs: [], rf: [], cola: 'discarded', etapa: 'Descartada', hecha: false, descartada: true, motivo: d.motivo, fechaDescarte: d.fecha, pausada: false, vuelta: null, espera: '', riesgo: null, proyecto: '', costeUSD: 0, llamadas: 0, reintentos: 0 });
  }
  const etapaDe = new Map(tareas.map(t => [t.id, t.etapa]));
  for (const t of tareas) t.dependencias = (t.dependeDe || []).map(d => ({ id: d, etapa: etapaDe.get(d) || 'Desconocida' }));
  const fases = (traza?.fases || []).map(f => ({ codigo: f.codigo, nombre: f.nombre }));
  return { specs, tareas, fases, pathTarea: PATH_TAREA, pathSpec: PATH_SPEC, compartida: false };
}

// ---------- fichas (panel lateral de una spec o una tarea) ----------
const gitLines = (cwd, args) => { try { return execFileSync('git', ['-C', cwd, ...args], { encoding: 'utf8', timeout: 8000, stdio: ['ignore', 'pipe', 'ignore'] }).split(/\r?\n/).filter(Boolean); } catch { return []; } };
const citaId = (texto, id) => new RegExp(`(^|[^0-9A-Za-z-])${id}(?![0-9])`).test(texto);

// Resumen de la última revisión con hallazgos (lo escribe el motor en .factory/logs/<id>-hallazgos.json)
export function hallazgosDe(home, id) {
  const txt = readAll(path.join(home, '.factory', 'logs', `${id}-hallazgos.json`));
  if (!txt.trim()) return null;
  let h; try { h = JSON.parse(txt); } catch { return null; }
  const n = v => Number.isFinite(+v) ? +v : 0, s = v => String(v ?? '').slice(0, 400);
  const lista = (Array.isArray(h.lista) ? h.lista : h.lista ? [h.lista] : []).slice(0, 50).map(x => ({
    severidad: s(x.severidad), confianza: n(x.confianza), ubicacion: s(x.ubicacion), defecto: s(x.defecto), evidencia: s(x.evidencia), arreglo: s(x.arreglo), estado: s(x.estado), motivo: s(x.motivo)
  }));
  return { reportados: n(h.reportados), unicos: n(h.unicos), confirmados: n(h.confirmados), refutados: n(h.refutados), verificado: !!h.verificado, veredicto: s(h.veredicto), veredictoReviewer: s(h.veredictoReviewer), ronda: n(h.ronda), fecha: s(h.fecha), lista };
}

export function ficha(home, kind, id, o, traza, indexedRuns = null) {
  const vault = path.join(home, 'vault');
  const arq = path.join(vault, '03_Arquitectura_y_Codigo');
  if (kind === 'task') {
    const t = o.tareas.find(x => x.id === id);
    if (!t) return null;
    const runs = [];
    for (const l of indexedRuns?.rows ?? readAll(path.join(home, '.factory', 'usage.jsonl')).split(/\r?\n/)) {
      if (typeof l === 'string' && !l.trim()) continue;
      try { const r = typeof l === 'string' ? JSON.parse(l) : l; if (r.task === id) runs.push({ ts: r.ts, agente: r.agent, modelo: r.model, proveedor: r.provider || 'claude', reintento: !!r.retry, seg: Math.round((r.wallMs || 0) / 1000), costeUSD: costUSDConocido(r) ? r.costUSD : null, entrada: (r.input || 0) + (r.cacheRead || 0) + (r.cacheWrite || 0), salida: r.output || 0, error: !!(r.isError || r.timedOut), medido: costUSDConocido(r) }); } catch { /* línea cortada */ }
    }
    const commits = gitLines(path.join(home, 'target'), ['log', '--all', '--date=short', '--format=%h\t%ad\t%s', `--grep=${id}`, '-n', '200'])
      .map(l => { const [hash, fecha, ...s] = l.split('\t'); return { hash, fecha, asunto: s.join('\t') }; }).filter(c => citaId(c.asunto, id)).slice(0, 12);
    const bit = readAll(path.join(arq, 'BITACORA.md')).split(/\r?\n/);
    const i0 = bit.findIndex(l => new RegExp(String.raw`^####\s*\[[^\]]*\]\s*-\s*${id}\b`).test(l));
    const bitacora = i0 < 0 ? [] : bit.slice(i0 + 1).filter((l, k, a) => !a.slice(0, k).some(x => x.startsWith('####')) && !l.startsWith('####') && l.trim()).slice(0, 6).map(l => l.trim());
    const nota = ls(path.join(vault, 'revisar')).find(f => f.includes(`-${id}-bloqueada`));
    const archivo = ['pending', 'done', 'blocked', 'discarded'].flatMap(k => ls(path.join(arq, 'tasks', k)).filter(f => f.startsWith(id + '-') || f === `${id}.md`).map(f => path.join(arq, 'tasks', k, f)))[0] || '';
    const spec = t.spec ? o.specs.find(s => s.id === t.spec) : null;
    const defs = rfDefiniciones(home), specDir = path.join(vault, '02_Requisitos_y_Consultoria', 'specs');
    const frCache = new Map();
    const frsDe = sid => {
      if (!frCache.has(sid)) {
        const f = ls(specDir).find(x => x.startsWith(sid + '-') || x === `${sid}.md`);
        frCache.set(sid, f ? { md: `02_Requisitos_y_Consultoria/specs/${f}`, frs: frDetalle(readAll(path.join(specDir, f))) } : { md: '', frs: [] });
      }
      return frCache.get(sid);
    };
    const refs = (traza?.tareas || []).find(x => x.id === id)?.refs || [];
    const frs = refs.filter(r => r.fr).map(r => { const s2 = frsDe(r.spec), d = s2.frs.find(x => x.id === r.fr); return { spec: r.spec, id: r.fr, titulo: d?.titulo || '', md: d ? s2.md : '', linea: d?.linea || 0, falta: !d }; });
    const rfs = (t.rf || []).map(r => defs.get(r) || { id: r, titulo: '', md: '', linea: 0, falta: true });
    return { kind, ...t, specTitulo: spec?.titulo || '', specEtapa: spec?.etapa || '', rfs, frs, runs, runsTotal: indexedRuns?.total ?? runs.length, commits, bitacora, bloqueo: nota ? readAll(path.join(vault, 'revisar', nota)).trim().slice(0, 700) : '', ruta: archivo, hallazgos: hallazgosDe(home, id) };
  }
  const s = o.specs.find(x => x.id === id);
  if (!s) return null;
  const z = (traza?.specs || []).find(x => x.id === id) || { frs: [], frSinTarea: [] };
  const specDir = path.join(vault, '02_Requisitos_y_Consultoria', 'specs');
  const fichero = ls(specDir).find(f => f.startsWith(id + '-') || f === `${id}.md`) || '';
  const txt = fichero ? readAll(path.join(specDir, fichero)) : '';
  const porque = (txt.match(/^##\s+Por qué\s*\r?\n+([\s\S]*?)(?=\r?\n##\s|$)/m) || [])[1] || '';
  const docs = [[path.join(vault, '02_Requisitos_y_Consultoria'), '02_Requisitos_y_Consultoria'], [arq, '03_Arquitectura_y_Codigo']].flatMap(([d, rel]) => ls(d).filter(f => /^(REQ|TEC)-.*\.md$/.test(f) && !/PLANTILLA/i.test(f)).map(f => {
    const texto = readAll(path.join(d, f));
    return { ruta: path.join(d, f), md: `${rel}/${f}`, nombre: f.replace(/\.md$/, ''), titulo: docTitle(texto, f), tipo: f.slice(0, 3), cita: citaId(texto, id) || s.rf.some(r => texto.includes(r)) };
  })).filter(d => d.cita).map(({ cita, ...d }) => d);
  const defs = rfDefiniciones(home), frDet = new Map(frDetalle(txt).map(f => [f.id, f])), specMd = fichero ? `02_Requisitos_y_Consultoria/specs/${fichero}` : '';
  const requisitos = z.frs.map(fr => { const d = frDet.get(fr); return { id: fr, titulo: d?.titulo || '', linea: d?.linea || 0, md: d ? specMd : '', cubierto: !z.frSinTarea.includes(fr) }; });
  const rfs = s.rf.map(r => defs.get(r) || { id: r, titulo: '', md: '', linea: 0, falta: true });
  return { kind, ...s, resumen: porque.trim().slice(0, 600), requisitos, rfs, tareas: o.tareas.filter(t => t.specs.includes(id)), docs, ruta: fichero ? path.join(specDir, fichero) : '' };
}
