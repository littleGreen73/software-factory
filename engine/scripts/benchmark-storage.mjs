// Synthetic local measurements only; no registry, provider, Git or real project is accessed.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { performance } from 'node:perf_hooks';
import { DocumentIndex } from '../dashboard/document-index.js';
import { HistoryIndex } from '../dashboard/history-index.js';
import { buscar } from '../dashboard/mdstore.js';

const counts = process.argv.slice(2).map(Number);
if (counts.some(n => !Number.isSafeInteger(n) || n < 1 || n > 20000)) throw new Error('Use document counts between 1 and 20000');
if (counts.length !== 1) {
  const results = [];
  for (const count of counts.length ? counts : [721, 2500, 10000]) {
    const child = spawnSync(process.execPath, ['--expose-gc', fileURLToPath(import.meta.url), String(count)], { encoding: 'utf8', timeout: 600000, maxBuffer: 1024 * 1024, windowsHide: true });
    if (child.error) throw child.error;
    if (child.status !== 0) throw new Error(child.stderr || `Benchmark failed (${child.status})`);
    results.push(JSON.parse(child.stdout));
  }
  console.log(JSON.stringify({ node: process.version, platform: `${process.platform}/${process.arch}`, cpus: os.cpus().length, results }, null, 2));
} else {
  const count = counts[0], home = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-storage-benchmark-'));
  let index;
  const realRead = fs.readFileSync;
  const measure = fn => {
    let readBytes = 0, readCalls = 0;
    fs.readFileSync = (...args) => {
      const value = realRead(...args);
      readBytes += typeof value === 'string' ? Buffer.byteLength(value) : value.length;
      readCalls++;
      return value;
    };
    const start = performance.now();
    try { return { result: fn(), ms: Number((performance.now() - start).toFixed(2)), readBytes, readCalls }; }
    finally { fs.readFileSync = realRead; }
  };
  try {
    fs.mkdirSync(path.join(home, 'vault'));
    let markdownBytes = 0;
    for (let i = 0; i < count; i++) {
      const body = `# Note ${i}\n\n[[note-000000]]\n\n${'Local synthetic knowledge with requirements and decisions. '.repeat(64)}\nunique-marker-${String(i).padStart(6, '0')}\n`;
      fs.writeFileSync(path.join(home, 'vault', `note-${String(i).padStart(6, '0')}.md`), body);
      markdownBytes += Buffer.byteLength(body);
    }
    global.gc?.();
    const initialMemory = process.memoryUsage();
    const query = `unique-marker-${String(count - 1).padStart(6, '0')}`, repetitions = 10;
    const scan = measure(() => { for (let i = 0; i < repetitions; i++) assert.equal(buscar(home, query).length, 1); });
    index = new DocumentIndex(home);
    const sync = measure(() => index.sync());
    assert.equal(sync.result.total, count);
    const warmSync = measure(() => index.sync());
    assert.equal(warmSync.result.updated, 0);
    const search = measure(() => { for (let i = 0; i < repetitions; i++) assert.equal(index.search(query).total, 1); });
    let next = 0, listed = 0;
    const list = measure(() => {
      do { const page = index.list(next, 200); listed += page.ficheros.length; next = page.nextOffset; } while (next !== null);
    });
    assert.equal(listed, count);
    const documentPayloadBytes = Buffer.byteLength(JSON.stringify(index.list(0, 200)));
    const chatDir = path.join(home, '.factory', 'chat'), records = count * 10;
    fs.mkdirSync(chatDir);
    const chatFile = path.join(chatDir, 'bench001.jsonl'), fd = fs.openSync(chatFile, 'wx');
    try {
      for (let i = 0; i < records; i++) fs.writeSync(fd, JSON.stringify({ rol: i % 2 ? 'asistente' : 'usuario', texto: `Synthetic message ${i} ${'context '.repeat(32)}`, ts: '2026-01-01T00:00:00.000Z' }) + '\n');
    } finally { fs.closeSync(fd); }
    const history = new HistoryIndex(index.db, home), start = performance.now();
    const conversation = history.conversation('bench001');
    const historyInitialMs = Number((performance.now() - start).toFixed(2));
    assert.equal(conversation.records.length, 40);
    const historyWarmStart = performance.now();
    for (let i = 0; i < repetitions; i++) assert.equal(history.conversation('bench001').records.length, 40);
    const historyWarmMs = Number((performance.now() - historyWarmStart).toFixed(2));
    global.gc?.();
    console.log(JSON.stringify({
      documents: count, markdownBytes, repetitions,
      fullScans: { ms: scan.ms, logicalReadBytes: scan.readBytes, readCalls: scan.readCalls },
      initialSync: { ms: sync.ms, logicalReadBytes: sync.readBytes },
      unchangedSync: { ms: warmSync.ms, logicalReadBytes: warmSync.readBytes },
      indexedSearches: { ms: search.ms, logicalReadBytes: search.readBytes },
      documentPagination: { ms: list.ms, pageSize: 200, firstPageBytes: documentPayloadBytes },
      history: { records, sourceBytes: fs.statSync(chatFile).size, initialMs: historyInitialMs, warmPagesMs: historyWarmMs, pageSize: 40, pageBytes: Buffer.byteLength(JSON.stringify(conversation)) },
      databaseBytes: fs.statSync(index.filename).size,
      memory: { initialRss: initialMemory.rss, finalRss: process.memoryUsage().rss, finalHeap: process.memoryUsage().heapUsed, maxRssKiB: process.resourceUsage().maxRSS },
      limitations: 'Direct local index queries, not HTTP end-to-end. Logical Markdown read bytes exclude SQLite native I/O and metadata syscalls. OS cache affects timings. No capacity guarantee.',
    }, null, 2));
  } finally {
    fs.readFileSync = realRead;
    index?.close();
    fs.rmSync(home, { recursive: true, force: true });
  }
}
