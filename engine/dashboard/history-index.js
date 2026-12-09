import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

const digest = buffer => crypto.createHash('sha256').update(buffer).digest('hex');
const MAX_LINE = 4 * 1024 * 1024;
const paging = (offset = 0, limit = 40) => {
  const o = Number(offset), l = Number(limit);
  if (!Number.isSafeInteger(o) || o < 0 || !Number.isSafeInteger(l) || l < 1 || l > 100) throw Object.assign(new Error('Paginación de historial no válida'), { status: 400 });
  return { offset: o, limit: l };
};
function slice(fd, start, length) {
  const bytes = Buffer.alloc(length);
  const read = fs.readSync(fd, bytes, 0, length, start);
  return bytes.subarray(0, read);
}
export class HistoryIndex {
  constructor(db, home) {
    this.db = db; this.home = home;
    db.exec(`CREATE TABLE IF NOT EXISTS history_sources(
      source TEXT PRIMARY KEY, position INTEGER NOT NULL, ordinal INTEGER NOT NULL,
      size INTEGER NOT NULL, mtime REAL NOT NULL, header_length INTEGER NOT NULL,
      header_hash TEXT NOT NULL, tail_hash TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS history_events(
        source TEXT NOT NULL, ordinal INTEGER NOT NULL, kind TEXT, ts TEXT, body TEXT NOT NULL,
        msg INTEGER, proposal INTEGER, PRIMARY KEY(source,ordinal));
      CREATE INDEX IF NOT EXISTS history_kind ON history_events(source,kind,ordinal);
      CREATE INDEX IF NOT EXISTS history_task ON history_events(source,json_extract(body,'$.task'),ordinal);
      CREATE INDEX IF NOT EXISTS history_applied ON history_events(source,kind,msg,proposal);`);
  }
  ingest(source) {
    if (!/^(chat\/[a-z0-9]{6,32}\.jsonl|usage\.jsonl|live\.jsonl)$/.test(source)) throw new Error('Origen de historial no válido');
    const root = path.join(this.home, '.factory'), file = path.join(root, ...source.split('/'));
    if (source.startsWith('chat/') && fs.existsSync(path.join(root, 'chat')) && fs.lstatSync(path.join(root, 'chat')).isSymbolicLink()) throw new Error('El historial no puede estar enlazado fuera del proyecto');
    let stat;
    try { stat = fs.lstatSync(file); }
    catch (e) {
      if (e.code !== 'ENOENT') throw e;
      this.db.exec('BEGIN IMMEDIATE');
      try {
        this.db.prepare('DELETE FROM history_events WHERE source=?').run(source);
        this.db.prepare('DELETE FROM history_sources WHERE source=?').run(source);
        this.db.exec('COMMIT');
      } catch (error) { this.db.exec('ROLLBACK'); throw error; }
      return;
    }
    if (!stat.isFile() || stat.isSymbolicLink()) throw new Error('El historial debe ser un archivo local normal');
    const previous = this.db.prepare('SELECT * FROM history_sources WHERE source=?').get(source);
    if (previous && previous.size === stat.size && previous.mtime === stat.mtimeMs && previous.position === stat.size) return;
    const fd = fs.openSync(file, 'r');
    this.db.exec('BEGIN IMMEDIATE');
    try {
      const reset = !previous || stat.size < previous.position
        || digest(slice(fd, 0, previous.header_length)) !== previous.header_hash
        || digest(slice(fd, Math.max(0, previous.position - 256), Math.min(previous.position, 256))) !== previous.tail_hash
        || (stat.size === previous.size && stat.mtimeMs !== previous.mtime);
      let position = reset ? 0 : previous.position, ordinal = reset ? 0 : previous.ordinal, committed = position;
      if (reset) this.db.prepare('DELETE FROM history_events WHERE source=?').run(source);
      let pending = Buffer.alloc(0);
      const insert = this.db.prepare('INSERT INTO history_events(source,ordinal,kind,ts,body,msg,proposal) VALUES(?,?,?,?,?,?,?)');
      while (position < stat.size) {
        const chunk = slice(fd, position, Math.min(65536, stat.size - position));
        if (!chunk.length) break;
        position += chunk.length; pending = Buffer.concat([pending, chunk]);
        let newline;
        while ((newline = pending.indexOf(10)) >= 0) {
          if (newline > MAX_LINE) throw new Error('Una línea del historial supera 4 MiB; archívala antes de continuar');
          const text = pending.subarray(0, newline).toString('utf8').replace(/^\uFEFF/, '').trim();
          committed += newline + 1; pending = pending.subarray(newline + 1);
          if (!text) continue;
          let record;
          try { record = JSON.parse(text); }
          catch { throw new Error(`Línea inválida en ${source}; el índice no avanzó sobre datos dañados`); }
          if (!record || typeof record !== 'object' || Array.isArray(record)) throw new Error(`Registro inválido en ${source}`);
          insert.run(source, ordinal++, String(record.rol || record.kind || ''), String(record.ts || ''), text, Number.isInteger(record.msg) ? record.msg : null, Number.isInteger(record.i) ? record.i : null);
        }
        if (pending.length > MAX_LINE) throw new Error('Una línea pendiente del historial supera 4 MiB');
      }
      if (pending.length) {
        let record;
        try { record = JSON.parse(pending.toString('utf8').replace(/^\uFEFF/, '').trim()); }
        catch { /* An incomplete final record is retried when more bytes arrive. */ }
        if (record && typeof record === 'object' && !Array.isArray(record)) {
          insert.run(source, ordinal++, String(record.rol || record.kind || ''), String(record.ts || ''), JSON.stringify(record), Number.isInteger(record.msg) ? record.msg : null, Number.isInteger(record.i) ? record.i : null);
          committed += pending.length;
        }
      }
      const headerLength = Math.min(committed, 4096);
      this.db.prepare('INSERT OR REPLACE INTO history_sources VALUES(?,?,?,?,?,?,?,?)').run(
        source, committed, ordinal, stat.size, stat.mtimeMs, headerLength,
        digest(slice(fd, 0, headerLength)), digest(slice(fd, Math.max(0, committed - 256), Math.min(committed, 256))),
      );
      this.db.exec('COMMIT');
    } catch (e) { this.db.exec('ROLLBACK'); throw e; }
    finally { fs.closeSync(fd); }
  }
  conversations(offset, limit = 30) {
    const p = paging(offset, limit), dir = path.join(this.home, '.factory', 'chat');
    let files;
    try { files = fs.readdirSync(dir).filter(f => /^[a-z0-9]{6,32}\.jsonl$/.test(f)); }
    catch (e) { if (e.code === 'ENOENT') files = []; else throw e; }
    const sources = new Set(files.map(f => `chat/${f}`));
    for (const row of this.db.prepare("SELECT source FROM history_sources WHERE source LIKE 'chat/%'").all()) sources.add(row.source);
    for (const source of sources) this.ingest(source);
    const total = this.db.prepare("SELECT count(*) AS n FROM history_sources WHERE source LIKE 'chat/%'").get().n;
    const rows = this.db.prepare(`SELECT s.source,
      (SELECT body FROM history_events e WHERE e.source=s.source AND kind='usuario' ORDER BY ordinal LIMIT 1) AS first,
      (SELECT ts FROM history_events e WHERE e.source=s.source ORDER BY ordinal DESC LIMIT 1) AS ts
      FROM history_sources s WHERE s.source LIKE 'chat/%'
      ORDER BY ts DESC,s.source LIMIT ? OFFSET ?`).all(p.limit, p.offset);
    return { conversaciones: rows.map(r => ({ id: r.source.slice(5, -6), titulo: r.first ? String(JSON.parse(r.first).texto).slice(0, 60) : '(vacía)', ts: r.ts || '' })), total, nextOffset: p.offset + rows.length < total ? p.offset + rows.length : null };
  }
  conversation(id, before, limit = 40) {
    if (!/^[a-z0-9]{6,32}$/.test(String(id))) throw Object.assign(new Error('Conversación no válida'), { status: 400 });
    const p = paging(0, limit), source = `chat/${id}.jsonl`;
    const bound = before === undefined || before === null ? Number.MAX_SAFE_INTEGER : Number(before);
    if (!Number.isSafeInteger(bound) || bound < 0) throw Object.assign(new Error('Cursor de conversación no válido'), { status: 400 });
    this.ingest(source);
    const rows = this.db.prepare("SELECT ordinal,body FROM history_events WHERE source=? AND kind IN ('usuario','asistente','error') AND ordinal<? ORDER BY ordinal DESC LIMIT ?").all(source, bound, p.limit + 1);
    const more = rows.length > p.limit;
    if (more) rows.pop();
    const records = rows.reverse().map(r => ({ idx: r.ordinal, record: JSON.parse(r.body) }));
    const applied = this.db.prepare("SELECT msg,proposal FROM history_events WHERE source=? AND kind='aplicado' AND msg>=? AND msg<?").all(source, records[0]?.idx ?? bound, bound);
    return {
      id, records, applied: applied.map(r => `${r.msg}:${r.proposal}`),
      before: more ? records[0].idx : null, historyVersion: this.historyVersion(source),
    };
  }
  historyVersion(source) {
    const hash = crypto.createHash('sha256');
    for (const row of this.db.prepare('SELECT ordinal,body FROM history_events WHERE source=? ORDER BY ordinal').iterate(source)) {
      hash.update(`${row.ordinal}\0${row.body}\n`, 'utf8');
    }
    return hash.digest('hex');
  }
  proposal(id, msg) {
    if (!/^[a-z0-9]{6,32}$/.test(String(id)) || !Number.isSafeInteger(msg) || msg < 0) throw Object.assign(new Error('Referencia de propuesta no válida'), { status: 400 });
    const source = `chat/${id}.jsonl`;
    this.ingest(source);
    const row = this.db.prepare("SELECT body FROM history_events WHERE source=? AND ordinal=? AND kind='asistente'").get(source, msg);
    const applied = this.db.prepare("SELECT proposal FROM history_events WHERE source=? AND kind='aplicado' AND msg=?").all(source, msg).map(r => r.proposal);
    const sourceVersion = this.db.prepare('SELECT size,mtime,position FROM history_sources WHERE source=?').get(source);
    return {
      record: row ? JSON.parse(row.body) : null, applied, sourceVersion: sourceVersion || null,
      historyVersion: this.historyVersion(source),
    };
  }
  usage() {
    this.ingest('usage.jsonl');
    const number = field => `coalesce(json_extract(body,'$.${field}'),0)`;
    const known = `coalesce(json_extract(body,'$.measured'),1)<>0
      AND json_type(body,'$.costUSD') IN ('real','integer') AND json_extract(body,'$.costUSD')>=0
      AND (json_extract(body,'$.usdKnown')=1 OR (json_extract(body,'$.usdKnown') IS NULL AND coalesce(nullif(json_extract(body,'$.provider'),''),'claude')='claude'))`;
    const summary = `count(*) AS llamadas,
      sum(${number('input')}) AS input, sum(${number('output')}) AS output,
      sum(${number('cacheRead')}) AS cacheRead, sum(${number('cacheWrite')}) AS cacheWrite,
      round(sum(CASE WHEN ${known} THEN ${number('costUSD')} ELSE 0 END),4) AS costUSD, sum(${number('wallMs')}) AS wallMs,
      sum(${number('turns')}) AS turnos, sum(${number('retry')}) AS reintentos,
      sum(CASE WHEN json_extract(body,'$.measured')=0 THEN 1 ELSE 0 END) AS sinMedir,
      sum(CASE WHEN ${known} THEN 0 ELSE 1 END) AS sinCosteUSD,
      sum(${number('timedOut')}) AS timeouts`;
    const base = " FROM history_events WHERE source='usage.jsonl'";
    const run = (columns, group, order = 'min(ordinal)') => this.db.prepare(`SELECT ${columns},${summary}${base} GROUP BY ${group} ORDER BY ${order}`).all().map(r => ({ ...r }));
    const total = { ...this.db.prepare(`SELECT ${summary}${base}`).get() };
    for (const k of Object.keys(total)) total[k] ??= 0;
    return {
      total, hayDatos: total.llamadas > 0,
      porTarea: run("coalesce(nullif(json_extract(body,'$.task'),''),'(sin tarea)') AS task", 'task'),
      porAgente: run("json_extract(body,'$.agent') AS agent,json_extract(body,'$.model') AS model", 'agent,model', 'costUSD DESC'),
      porModelo: run("coalesce(nullif(json_extract(body,'$.model'),''),'?') AS model", 'model', 'costUSD DESC'),
      porProveedor: run(`coalesce(nullif(json_extract(body,'$.provider'),''),'claude') AS proveedor,sum(${number('premiumRequests')}) AS premium`, 'proveedor', 'llamadas DESC'),
    };
  }
  live() {
    this.ingest('live.jsonl');
    return this.db.prepare("SELECT body FROM history_events WHERE source='live.jsonl' ORDER BY ordinal DESC LIMIT 600").all().reverse().map(r => JSON.parse(r.body));
  }
  taskRuns(id) {
    if (!/^T-\d+$/.test(id)) throw Object.assign(new Error('Tarea no válida'), { status: 400 });
    this.ingest('usage.jsonl');
    const where = "source='usage.jsonl' AND json_extract(body,'$.task')=?";
    const total = this.db.prepare(`SELECT count(*) AS n FROM history_events WHERE ${where}`).get(id).n;
    const rows = this.db.prepare(`SELECT body FROM history_events WHERE ${where} ORDER BY ordinal DESC LIMIT 100`).all(id).reverse().map(r => JSON.parse(r.body));
    return { rows, total };
  }
}
