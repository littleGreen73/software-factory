import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { DocumentIndex } from '../dashboard/document-index.js';
import { HistoryIndex } from '../dashboard/history-index.js';
import { usageSummary } from '../dashboard/status-lib.js';

function fixture(t) {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-history-'));
  fs.mkdirSync(path.join(home, '.factory', 'chat'), { recursive: true });
  const index = new DocumentIndex(home), history = new HistoryIndex(index.db, home);
  t.after(() => { index.close(); fs.rmSync(home, { recursive: true, force: true }); });
  return { home, history, file: path.join(home, '.factory', 'chat', 'abc123.jsonl') };
}
const line = (texto, rol = 'usuario') => JSON.stringify({ rol, texto, ts: '2026-10-30T12:00:00Z' }) + '\n';

test('long chats paginate stable original ordinals and ingest appended messages once', t => {
  const { history, file } = fixture(t);
  fs.writeFileSync(file, '\uFEFF' + Array.from({ length: 205 }, (_, i) => line(`Mensaje ${i}`)).join(''));
  const seen = []; let before = null;
  do {
    const r = history.conversation('abc123', before, 40);
    seen.push(...r.records.map(m => m.idx)); before = r.before;
  } while (before !== null);
  assert.equal(new Set(seen).size, 205);
  assert.ok(seen.includes(0)); assert.ok(seen.includes(204));
  fs.appendFileSync(file, line('Respuesta', 'asistente'));
  fs.appendFileSync(file, JSON.stringify({ rol: 'aplicado', msg: 205, i: 0 }) + '\n');
  const r = history.conversation('abc123');
  assert.equal(r.records.at(-1).idx, 205); assert.deepEqual(r.applied, ['205:0']);
  assert.equal(history.conversations().total, 1);
  assert.equal(history.conversations().total, 1);
});

test('partial records, malformed committed lines, truncation and replacement', t => {
  const { history, file } = fixture(t);
  fs.writeFileSync(file, line('Uno') + '{"rol":"usuario","texto":"Do');
  assert.equal(history.conversation('abc123').records.length, 1);
  fs.appendFileSync(file, 's"}\n');
  assert.equal(history.conversation('abc123').records[1].record.texto, 'Dos');
  fs.appendFileSync(file, '{invalid}\n');
  assert.throws(() => history.conversation('abc123'), /Línea inválida/);
  fs.writeFileSync(file, line('Reemplazado'));
  const records = history.conversation('abc123').records;
  assert.equal(records.length, 1); assert.equal(records[0].idx, 0);
  fs.unlinkSync(file);
  assert.equal(history.conversations().total, 0);
  assert.throws(() => history.conversation('../x'), e => e.status === 400);
});

test('usage aggregation matches existing contracts and live events stay bounded', t => {
  const { history, home } = fixture(t);
  const rows = [
    { task: 'T-1', agent: 'builder', model: 'test', costUSD: 0.2, input: 20, provider: 'claude', measured: true },
    { task: 'T-1', agent: 'builder', model: 'test', costUSD: 0, output: 10, provider: 'copilot', premiumRequests: 2, retry: true, measured: false },
    { task: '', agent: 'assistant', model: 'test2', costUSD: 0.3, timedOut: true },
  ];
  fs.writeFileSync(path.join(home, '.factory', 'usage.jsonl'), rows.map(JSON.stringify).join('\n'));
  assert.deepEqual(history.usage(), usageSummary(home));
  assert.equal(history.usage().total.sinCosteUSD, 1);
  assert.equal(history.taskRuns('T-1').total, 2);
  assert.equal(history.taskRuns('T-1').rows[1].provider, 'copilot');
  assert.equal(history.taskRuns('T-2').total, 0);
  fs.writeFileSync(path.join(home, '.factory', 'live.jsonl'), Array.from({ length: 650 }, (_, i) => JSON.stringify({ kind: 'text', text: String(i) })).join('\n') + '\n');
  assert.equal(history.live().length, 600);
  assert.equal(history.live()[0].text, '50');
  fs.writeFileSync(path.join(home, '.factory', 'live.jsonl'), '{"kind":"step","text":"nuevo"}\n');
  assert.equal(history.live().length, 1);
});

test('task runs load only the latest hundred and expose the total without dropping source events', t => {
  const { history, home } = fixture(t);
  fs.writeFileSync(path.join(home, '.factory', 'usage.jsonl'), Array.from({ length: 205 }, (_, i) => JSON.stringify({ task: 'T-8', ts: String(i), provider: 'codex', costUSD: 0, measured: true })).join('\n') + '\n');
  const r = history.taskRuns('T-8');
  assert.equal(r.total, 205); assert.equal(r.rows.length, 100);
  assert.equal(r.rows[0].ts, '105'); assert.equal(r.rows.at(-1).ts, '204');
  assert.equal(history.usage().total.sinCosteUSD, 205);
  assert.equal(history.usage().total.costUSD, 0);
});
