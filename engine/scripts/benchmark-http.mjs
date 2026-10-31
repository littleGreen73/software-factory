// Synthetic HTTP measurements; no real registry, credentials or provider calls.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { performance } from 'node:perf_hooks';
import { createServer } from '../dashboard/server.js';

const count = Number(process.argv[2] ?? 1000);
if (!Number.isSafeInteger(count) || count < 20 || count > 20000) throw new Error('Use between 20 and 20000 documents');
const root = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-http-benchmark-'));
let app;
try {
  const home = path.join(root, 'project'), vault = path.join(home, 'vault');
  const put = (relative, text) => {
    const target = path.join(home, ...relative.split('/'));
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, text);
  };
  put('factory.psd1', "@{\n ProjectName = 'benchmark'\n Provider = 'codex'\n}\n");
  const tasks = Math.floor(count / 10), specs = Math.floor(count / 20), notes = count - tasks - specs;
  const marker = 'http-benchmark-unique-marker';
  for (let i = 0; i < notes; i++) put(`vault/wiki/temas/note-${i}.md`,
    `# Note ${i}\n[[note-0]]\n${'Synthetic knowledge. '.repeat(128)}\n${i === notes - 1 ? marker : ''}`);
  for (let i = 1; i <= specs; i++) put(`vault/02_Requisitos_y_Consultoria/specs/SPEC-${i}.md`,
    `# SPEC-${i}\n**Estado**: Aprobada\n**Fase**: F1\n**Requisito**: RF-1\n- **FR-001**: Synthetic criterion\n`);
  for (let i = 1; i <= tasks; i++) put(`vault/03_Arquitectura_y_Codigo/tasks/pending/T-${i}.md`,
    `id: T-${i}\ntitulo: Synthetic task ${i}\nproyecto: benchmark\nspec: SPEC-${(i - 1) % specs + 1}\norigen: TEC-01 · F1\n`);
  const records = count * 10, chatId = 'bench001';
  const chatFile = path.join(home, '.factory', 'chat', `${chatId}.jsonl`);
  fs.mkdirSync(path.dirname(chatFile), { recursive: true });
  const fd = fs.openSync(chatFile, 'wx');
  try {
    for (let i = 0; i < records; i++) fs.writeSync(fd, JSON.stringify({
      rol: i % 2 ? 'asistente' : 'usuario', texto: `Message ${i} ${'synthetic '.repeat(32)}`, ts: '2026-01-01T00:00:00.000Z',
    }) + '\n');
  } finally { fs.closeSync(fd); }
  const target = path.join(home, 'target');
  fs.mkdirSync(target);
  const git = spawnSync('git', ['-C', target, 'init', '-q', '-b', 'main'], { encoding: 'utf8', windowsHide: true });
  if (git.error) throw git.error;
  if (git.status !== 0) throw new Error(git.stderr);
  const registryFile = path.join(root, 'projects.json'), providersFile = path.join(root, 'providers.json');
  fs.writeFileSync(registryFile, JSON.stringify({ benchmark: home }));
  fs.writeFileSync(providersFile, '{}');
  app = createServer({ registryFile, providersFile, consoleBuild: () => { throw new Error('Provider execution forbidden'); } });
  const base = `http://127.0.0.1:${await app.listen(0)}`;
  const get = async route => {
    const start = performance.now(), response = await fetch(base + route);
    const text = await response.text();
    assert.equal(response.status, 200, `${route}: ${text.slice(0, 300)}`);
    return { ms: Number((performance.now() - start).toFixed(2)), bytes: Buffer.byteLength(text), data: JSON.parse(text) };
  };
  const suffix = '?project=benchmark';
  const initial = await get('/api/md/indice' + suffix);
  assert.equal(initial.data.total, count);
  const samples = {};
  const sample = async (name, route, check) => {
    const first = await get(route); check(first.data);
    const warm = [];
    for (let i = 0; i < 5; i++) { const result = await get(route); check(result.data); warm.push(result.ms); }
    samples[name] = { firstMs: first.ms, responseBytes: first.bytes, warmMs: warm };
    return first.data;
  };
  await sample('search', '/api/md/buscar' + suffix + '&q=' + marker, data => assert.equal(data.total, 1));
  await sample('documents', '/api/md/lista' + suffix + '&limit=200', data => {
    assert.equal(data.total, count); assert.equal(data.ficheros.length, Math.min(count, 200));
  });
  let offset = 0, total = 0;
  const seen = new Set(), paginationStart = performance.now();
  do {
    const page = await get('/api/md/lista' + suffix + '&limit=200&offset=' + offset);
    for (const file of page.data.ficheros) { assert.ok(!seen.has(file)); seen.add(file); }
    total += page.data.ficheros.length; offset = page.data.nextOffset;
  } while (offset !== null);
  assert.equal(total, count);
  const paginationMs = Number((performance.now() - paginationStart).toFixed(2));
  await sample('design', '/api/design' + suffix, data => assert.ok(data && typeof data === 'object'));
  await sample('objects', '/api/objetos' + suffix, data => {
    assert.equal(data.tareas.length, tasks); assert.equal(data.specs.length, specs);
  });
  await sample('chat', '/api/chat' + suffix + '&id=' + chatId + '&limit=40', data => {
    assert.equal(data.mensajes.length, 40); assert.ok(data.before !== null);
  });
  const unchanged = await get('/api/md/indice' + suffix);
  assert.equal(unchanged.data.updated, 0);
  put(`vault/wiki/temas/note-${notes - 1}.md`, '# Changed externally\nhttp-new-marker');
  const refresh = await get('/api/md/indice' + suffix);
  assert.equal(refresh.data.updated, 1);
  assert.equal((await get('/api/md/buscar' + suffix + '&q=' + marker)).data.total, 0);
  assert.equal((await get('/api/md/buscar' + suffix + '&q=http-new-marker')).data.total, 1);
  console.log(JSON.stringify({
    node: process.version, platform: `${process.platform}/${process.arch}`, documents: count, tasks, specs, chatRecords: records,
    initialSyncMs: initial.ms, unchangedSyncMs: unchanged.ms, externalEditSyncMs: refresh.ms,
    pagination: { ms: paginationMs, listed: seen.size, duplicatePaths: 0 }, samples,
    databaseBytes: fs.statSync(path.join(home, '.factory', 'documents.sqlite')).size,
    memory: { mainRss: process.memoryUsage().rss, mainHeap: process.memoryUsage().heapUsed, maxRssKiB: process.resourceUsage().maxRSS },
    limitations: 'Synthetic HTTP on this host; warm timings include caches and possible reconciliation. No browser, real providers or compatibility certification. Objects are not paginated. Memory is sampled, not an isolated per-worker peak. No capacity guarantee.',
  }, null, 2));
} finally {
  if (app) await app.close();
  fs.rmSync(root, { recursive: true, force: true });
}
