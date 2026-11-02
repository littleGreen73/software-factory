// Derived local index only. Markdown remains authoritative and can rebuild this database.
import fs from 'node:fs';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { listar, resolver, MAX_MD, MdError } from './mdstore.js';
import { traceability, objetos, specMetadata, taskMetadata, technicalAudit, technicalAuditAsync, parseTec, parseStatus, normPhase, docTitle, frDetalle, rfDefsDeTexto, dudaInfo } from './status-lib.js';

const SCHEMA = 2;
function recordKind(ruta) {
  if (/^02_Requisitos_y_Consultoria\/specs\/SPEC-\d+[^/]*\.md$/.test(ruta)) return 'spec';
  if (/^03_Arquitectura_y_Codigo\/tasks\/(pending|done|blocked|discarded|waiting)\/T-\d+[^/]*\.md$/.test(ruta)) return 'task';
  return null;
}
const page = (offset, limit) => {
  const o = Number(offset ?? 0), l = Number(limit ?? 200);
  if (!Number.isSafeInteger(o) || o < 0 || !Number.isSafeInteger(l) || l < 1 || l > 500) throw new MdError(400, 'Paginación no válida (límite entre 1 y 500)');
  return { offset: o, limit: l };
};
const queryText = q => String(q || '').trim().slice(0, 200);
const fold = s => s.normalize('NFC').toLowerCase();
const stem = s => s.replace(/\.md$/i, '').split('/').pop();

export class DocumentIndex {
  constructor(home) {
    if (path.resolve(home).startsWith('\\\\')) throw new Error('El índice requiere una ubicación en disco local, no una ruta UNC');
    this.home = home;
    const dir = path.join(home, '.factory');
    fs.mkdirSync(dir, { recursive: true });
    if (fs.lstatSync(dir).isSymbolicLink()) throw new Error('El índice debe estar en una carpeta local, no enlazada');
    this.filename = path.join(dir, 'documents.sqlite');
    if (fs.existsSync(this.filename) && fs.lstatSync(this.filename).isSymbolicLink()) throw new Error('El índice no puede ser un enlace');
    const db = this.db = new DatabaseSync(this.filename);
    try {
      db.exec('PRAGMA busy_timeout=5000; PRAGMA journal_mode=DELETE;');
      const current = db.prepare('PRAGMA user_version').get().user_version;
      if (current > SCHEMA) throw new Error('Índice creado con una versión más reciente; actualiza la aplicación');
      db.exec(`BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS documents (
          ruta TEXT PRIMARY KEY, mtime REAL NOT NULL, ctime REAL NOT NULL, bytes INTEGER NOT NULL,
          body TEXT NOT NULL, path_fold TEXT NOT NULL, body_fold TEXT NOT NULL, excluded INTEGER NOT NULL DEFAULT 0
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(id UNINDEXED, ruta, body, tokenize='trigram');
        CREATE TABLE IF NOT EXISTS links (source TEXT NOT NULL, target TEXT NOT NULL, PRIMARY KEY(source,target));
        CREATE INDEX IF NOT EXISTS links_target ON links(target);
        CREATE TABLE IF NOT EXISTS document_records(
          ruta TEXT PRIMARY KEY, kind TEXT NOT NULL, id TEXT NOT NULL, project TEXT NOT NULL, metadata TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS document_records_kind ON document_records(kind,id);
        CREATE INDEX IF NOT EXISTS document_records_project ON document_records(project,kind);
        PRAGMA user_version=2;
        COMMIT;`);
    } catch (e) { db.close(); throw e; }
    this.lastSync = null;
  }
  sync() {
    const db = this.db, old = new Map(db.prepare('SELECT ruta, mtime, ctime, bytes FROM documents').all().map(r => [r.ruta, r]));
    const indexedRecords = new Set(db.prepare('SELECT ruta FROM document_records').all().map(r => r.ruta));
    const files = listar(this.home), seen = new Set(files);
    let updated = 0, deleted = 0;
    db.exec('BEGIN IMMEDIATE');
    try {
      const write = db.prepare('INSERT OR REPLACE INTO documents(ruta,mtime,ctime,bytes,body,path_fold,body_fold,excluded) VALUES(?,?,?,?,?,?,?,?)');
      const removeFts = db.prepare('DELETE FROM documents_fts WHERE id=?');
      const writeFts = db.prepare('INSERT INTO documents_fts(id,ruta,body) VALUES(?,?,?)');
      const removeLinks = db.prepare('DELETE FROM links WHERE source=?');
      const link = db.prepare('INSERT OR IGNORE INTO links(source,target) VALUES(?,?)');
      const writeRecord = db.prepare('INSERT OR REPLACE INTO document_records VALUES(?,?,?,?,?)');
      for (const ruta of files) {
        const { abs } = resolver(this.home, ruta), stat = fs.statSync(abs), previous = old.get(ruta);
        const kind = recordKind(ruta);
        if (previous && previous.mtime === stat.mtimeMs && previous.ctime === stat.ctimeMs && previous.bytes === stat.size && (!kind || indexedRecords.has(ruta))) continue;
        const excluded = stat.size > MAX_MD * 4;
        const raw = excluded ? '' : fs.readFileSync(abs, 'utf8');
        const body = raw.length > MAX_MD ? '' : raw;
        write.run(ruta, stat.mtimeMs, stat.ctimeMs, stat.size, body, fold(ruta), fold(body), excluded || raw.length > MAX_MD ? 1 : 0);
        if (previous) { removeFts.run(ruta); removeLinks.run(ruta); }
        writeFts.run(ruta, fold(ruta), fold(body));
        for (const m of body.matchAll(/\[\[([^\]|#\n]+)(?:#[^\]\n]*)?(?:\|[^\]\n]*)?\]\]/g)) {
          link.run(ruta, fold(m[1].trim().replace(/\.md$/i, '')));
        }
        if (kind) {
          const text = body.replace(/^\uFEFF/, '');
          const record = kind === 'spec' ? specMetadata(path.basename(ruta), text) : taskMetadata(path.basename(ruta), text, ruta.split('/')[2]);
          writeRecord.run(ruta, kind, record.id, record.proyecto || '', JSON.stringify(record));
        }
        updated++;
      }
      for (const ruta of old.keys()) if (!seen.has(ruta)) {
        db.prepare('DELETE FROM documents WHERE ruta=?').run(ruta);
        db.prepare('DELETE FROM document_records WHERE ruta=?').run(ruta);
        removeFts.run(ruta); removeLinks.run(ruta); deleted++;
      }
      db.exec('COMMIT');
      this.lastSync = new Date().toISOString();
    } catch (e) { db.exec('ROLLBACK'); throw e; }
    return { updated, deleted, total: files.length, lastSync: this.lastSync, excluded: db.prepare('SELECT count(*) AS n FROM documents WHERE excluded=1').get().n };
  }
  list(offset, limit) {
    const p = page(offset, limit), total = this.db.prepare('SELECT count(*) AS n FROM documents').get().n;
    const ficheros = this.db.prepare('SELECT ruta FROM documents ORDER BY ruta COLLATE BINARY LIMIT ? OFFSET ?').all(p.limit, p.offset).map(r => r.ruta);
    return { ficheros, total, nextOffset: p.offset + ficheros.length < total ? p.offset + ficheros.length : null, lastSync: this.lastSync };
  }
  search(q, offset, limit) {
    const text = fold(queryText(q)), p = page(offset, limit);
    if (text.length < 2) return { resultados: [], total: 0, nextOffset: null };
    // FTS trigram narrows long literals; instr also handles punctuation and two-character queries.
    const literal = `"${text.replace(/"/g, '""')}"`;
    const useFts = [...text].length >= 3 && !/[\u0000-\u001f]/.test(text);
    const from = useFts ? 'documents d JOIN documents_fts f ON f.id=d.ruta' : 'documents d';
    const where = `${useFts ? 'documents_fts MATCH ? AND ' : ''}(instr(d.path_fold,?)>0 OR instr(d.body_fold,?)>0)`;
    const args = useFts ? [literal, text, text] : [text, text];
    const total = this.db.prepare(`SELECT count(*) AS n FROM ${from} WHERE ${where}`).get(...args).n;
    const rows = this.db.prepare(`SELECT d.ruta,d.body FROM ${from} WHERE ${where} ORDER BY d.ruta COLLATE BINARY LIMIT ? OFFSET ?`).all(...args, p.limit, p.offset);
    return {
      resultados: rows.map(r => ({ ruta: r.ruta, linea: r.body.split('\n').find(l => fold(l).includes(fold(text)))?.trim().slice(0, 160) || '' })),
      total, nextOffset: p.offset + rows.length < total ? p.offset + rows.length : null, lastSync: this.lastSync,
    };
  }
  backlinks(ruta, offset, limit) {
    const { rel } = resolver(this.home, ruta), p = page(offset, limit);
    const targets = [fold(rel.replace(/\.md$/i, '')), fold(stem(rel))];
    const sameName = this.db.prepare('SELECT ruta FROM documents').all().filter(r => fold(stem(r.ruta)) === targets[1]).length;
    const resolved = sameName > 1 ? [targets[0], targets[0]] : targets;
    const args = [...resolved, rel];
    const where = 'target IN (?,?) AND source<>?';
    const total = this.db.prepare(`SELECT count(DISTINCT source) AS n FROM links WHERE ${where}`).get(...args).n;
    const ficheros = this.db.prepare(`SELECT DISTINCT source FROM links WHERE ${where} ORDER BY source COLLATE BINARY LIMIT ? OFFSET ?`).all(...args, p.limit, p.offset).map(r => r.source);
    return { ficheros, total, nextOffset: p.offset + ficheros.length < total ? p.offset + ficheros.length : null, ambiguo: sameName > 1, lastSync: this.lastSync };
  }
  resolveWiki(name) {
    const n = fold(String(name).trim().replace(/\.md$/i, ''));
    const files = this.db.prepare('SELECT ruta FROM documents ORDER BY ruta').all().map(r => r.ruta);
    const exact = files.filter(f => fold(f.replace(/\.md$/i, '')) === n);
    const matches = exact.length ? exact : files.filter(f => fold(stem(f)) === n);
    return { ruta: matches.length === 1 ? matches[0] : null, candidatos: matches };
  }
  queue(scope = {}) {
    const compartida = !!(scope.shared && scope.project);
    const rows = this.db.prepare(`SELECT d.ruta,d.body,d.excluded FROM documents d
      WHERE d.ruta GLOB '03_Arquitectura_y_Codigo/tasks/*.md' ORDER BY d.ruta COLLATE BINARY`).all();
    const tasks = rows.flatMap(row => {
      const match = row.ruta.match(/^03_Arquitectura_y_Codigo\/tasks\/(pending|done|blocked)\/([^/]+\.md)$/);
      if (!match || match[2].startsWith('_')) return [];
      if (row.excluded) throw new MdError(503, `La tarea ${row.ruta} supera el límite indexable; no se puede mostrar una cola completa`);
      return [{ state: match[1], filename: match[2], owner: (row.body.match(/^proyecto:\s*"?([A-Za-z0-9_-]+)/m) || [])[1] || '', waiting: /^en_espera:\s*(true|si|sí)\b/mi.test(row.body) }];
    });
    const belongs = task => !compartida || task.owner === scope.project || (!task.owner && task.state !== 'pending');
    const names = state => tasks.filter(t => t.state === state && belongs(t)).map(t => t.filename);
    return {
      pendientes: names('pending'), hechas: names('done'), bloqueadas: names('blocked'), compartida,
      sinProyecto: compartida ? tasks.filter(t => t.state === 'pending' && !t.owner).map(t => t.filename) : [],
      enEspera: tasks.filter(t => t.state === 'pending' && t.waiting && belongs(t)).map(t => t.filename),
    };
  }
  designData(scope = {}) {
    const vault = path.join(this.home, 'vault'), source = this.projectSource(scope);
    const rows = this.db.prepare(`SELECT ruta,excluded,
      CASE WHEN ruta GLOB '02_Requisitos_y_Consultoria/REQ-*.md'
        OR ruta GLOB '02_Requisitos_y_Consultoria/specs/SPEC-*.md'
        OR ruta GLOB '03_Arquitectura_y_Codigo/TEC-*.md'
        OR (ruta GLOB '01_Comercial_y_Propuestas/*.md' AND ruta NOT GLOB '01_Comercial_y_Propuestas/*/*')
        OR (ruta GLOB 'revisar/*.md' AND ruta NOT GLOB 'revisar/*/*')
        OR ruta='00_STATUS_CLIENTE.md' THEN body ELSE '' END AS body
      FROM documents ORDER BY ruta COLLATE BINARY`).all();
    if (rows.some(r => r.ruta === '00_STATUS_CLIENTE.md' && r.excluded)) throw new MdError(503, 'El STATUS supera el límite indexable; no se puede calcular Diseño');
    const direct = dir => rows.filter(r => r.ruta.startsWith(dir + '/') && !r.ruta.slice(dir.length + 1).includes('/'));
    const doc = r => ({ nombre: path.basename(r.ruta), ruta: path.join(vault, ...r.ruta.split('/')), titulo: r.body ? docTitle(r.body, path.basename(r.ruta)) : path.basename(r.ruta).replace(/\.md$/i, '') });
    const reqs = direct('02_Requisitos_y_Consultoria').filter(r => /^REQ-.*\.md$/.test(path.basename(r.ruta)) && !/PLANTILLA/i.test(r.ruta)).map(r => ({
      ...doc(r), rf: new Set(r.body.match(/RF-\d+/g) || []).size, rfSinTitulo: rfDefsDeTexto(r.body).filter(x => !x.titulo).map(x => x.id),
      fase: normPhase((r.body.match(/^\*\*Fase(?::\*\*|\*\*:)\s*(.+)$/m) || [])[1]) || normPhase(path.basename(r.ruta).replace(/^REQ-/, '')),
    }));
    const specs = direct('02_Requisitos_y_Consultoria/specs').filter(r => /^SPEC-\d+/.test(path.basename(r.ruta))).map(r => {
      const metadata = specMetadata(path.basename(r.ruta), r.body.replace(/^\uFEFF/, ''));
      return {
        ...doc(r), id: metadata.id, titulo: metadata.titulo, estado: metadata.estado, aprobada: metadata.aprobada, factory: metadata.factory, fase: metadata.fase,
        fr: (r.body.match(/^- \*\*FR-\d+\*\*/gm) || []).length, sc: (r.body.match(/^- \*\*SC-\d+\*\*/gm) || []).length,
        frSinTitulo: frDetalle(r.body).filter(x => !x.titulo).map(x => x.id),
        aclaraciones: (r.body.match(/NECESITA ACLARACI/g) || []).length,
      };
    });
    const tecs = direct('03_Arquitectura_y_Codigo').filter(r => /^TEC-.*\.md$/.test(path.basename(r.ruta)) && !/PLANTILLA/i.test(r.ruta)).map(r => ({
      ...doc(r), fases: [...new Set([...r.body.matchAll(/^###\s+(F\d+\w?)\s*·/gm)].map(m => normPhase(m[1])).filter(Boolean))],
    }));
    const dudas = direct('revisar').filter(r => !r.ruta.endsWith('-bloqueada.md') && !path.basename(r.ruta).startsWith('_') && r.ruta.endsWith('.md'))
      .map(r => ({ ruta: path.join(vault, ...r.ruta.split('/')), nombre: path.basename(r.ruta), ...dudaInfo(r.body, path.basename(r.ruta)) }));
    return {
      propuestas: direct('01_Comercial_y_Propuestas').filter(r => !path.basename(r.ruta).startsWith('_') && !/PLANTILLA/i.test(r.ruta)).map(doc),
      wiki: Object.fromEntries(['contexto', 'reuniones', 'temas', 'lecciones'].map(d => [d, direct(`wiki/${d}`).filter(r => !path.basename(r.ruta).startsWith('_')).length])),
      dudas: dudas.length, dudasLista: dudas,
      reqs, specs, tec: parseTec(vault, source).filter(t => !source.excludedTaskIds.has(t.id)),
      tecs, tecFiles: tecs.map(t => t.nombre),
      tasks: source.taskRecords(),
      statusPlaceholder: /<Proyecto>/.test(rows.find(r => r.ruta === '00_STATUS_CLIENTE.md')?.body || ''),
      fases: parseStatus(rows.find(r => r.ruta === '00_STATUS_CLIENTE.md')?.body || '').fases,
    };
  }
  projectSource(scope = null) {
    const vault = path.join(this.home, 'vault'), files = new Map(), directories = new Map();
    const rows = this.db.prepare(`SELECT ruta,body,excluded FROM documents
      WHERE ruta GLOB '02_Requisitos_y_Consultoria/REQ-*.md'
        OR ruta GLOB '03_Arquitectura_y_Codigo/TEC-*.md'
      ORDER BY ruta COLLATE BINARY`).all();
    const excluded = this.db.prepare(`SELECT d.ruta FROM documents d JOIN document_records r ON r.ruta=d.ruta WHERE d.excluded=1 LIMIT 1`).get();
    if (excluded) throw new MdError(503, `El documento estructurado ${excluded.ruta} supera el límite indexable; no se puede calcular una trazabilidad completa`);
    for (const row of rows) {
      if (!/^(02_Requisitos_y_Consultoria\/REQ-[^/]*|03_Arquitectura_y_Codigo\/TEC-[^/]*)\.md$/.test(row.ruta)) continue;
      if (row.excluded) throw new MdError(503, `El documento estructurado ${row.ruta} supera el límite indexable; no se puede calcular una trazabilidad completa`);
      const absolute = path.join(vault, ...row.ruta.split('/'));
      files.set(absolute, row.body.replace(/^\uFEFF/, ''));
      const parent = path.dirname(absolute);
      if (!directories.has(parent)) directories.set(parent, []);
      directories.get(parent).push(path.basename(absolute));
    }
    const taskRows = this.db.prepare(`SELECT r.metadata,d.mtime FROM document_records r JOIN documents d ON d.ruta=r.ruta WHERE r.kind='task'
      ORDER BY CASE json_extract(r.metadata,'$.k') WHEN 'pending' THEN 0 WHEN 'done' THEN 1 WHEN 'blocked' THEN 2 WHEN 'discarded' THEN 3 ELSE 4 END,r.ruta COLLATE BINARY`).all();
    const records = taskRows.map(r => JSON.parse(r.metadata));
    const taskTimes = new Map(taskRows.map((r, i) => [`${records[i].k}/${records[i].archivo}`, new Date(Math.round(r.mtime))]));
    const excludedTaskIds = new Set(scope?.shared && scope.project ? records.filter(r => r.proyecto && r.proyecto !== scope.project).map(r => r.id) : []);
    return {
      readAll: filename => files.get(filename) || '',
      ls: directory => directories.get(directory) || [],
      specRecords: () => this.db.prepare("SELECT metadata FROM document_records WHERE kind='spec' ORDER BY ruta COLLATE BINARY").all().map(r => JSON.parse(r.metadata)),
      taskRecords: () => records.filter(r => !excludedTaskIds.has(r.id)),
      taskMtime: (state, filename) => taskTimes.get(`${state}/${filename}`) || null,
      excludedTaskIds,
    };
  }
  projectModel(status, consumption, state, scope = null) {
    const source = this.projectSource(scope), traza = traceability(this.home, status, source);
    return { traza, objetos: objetos(this.home, traza, consumption, state, source), auditoria: technicalAudit(this.home, source), lastSync: this.lastSync };
  }
  async projectModelAsync(status, consumption, state, scope = null) {
    const source = this.projectSource(scope), traza = traceability(this.home, status, source);
    const auditoria = await technicalAuditAsync(this.home, source);
    return { traza, objetos: objetos(this.home, traza, consumption, state, source), auditoria, lastSync: this.lastSync };
  }
  close() { this.db.close(); }
}
