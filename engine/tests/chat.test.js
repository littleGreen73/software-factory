// Pruebas del chat con la IA: propuestas de cambio, aplicación solo con confirmación y confinamiento a la bóveda.
// Uso: node --test engine/tests/chat.test.js
import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import * as chat from '../dashboard/chat.js';
import { diffLineas, bindChat, chatCargar, chatHTML } from '../dashboard/chat-ui.js';
import { listActions } from '../dashboard/console.js';
import { DocumentIndex } from '../dashboard/document-index.js';
import { HistoryIndex } from '../dashboard/history-index.js';

const home = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-chat-'));
fs.mkdirSync(path.join(home, 'vault'), { recursive: true });
fs.writeFileSync(path.join(home, 'vault', 'a.md'), 'uno\ndos\n');
fs.writeFileSync(path.join(home, 'secreto.md'), 'fuera');
const id = 'abc123xyz';
after(() => fs.rmSync(home, { recursive: true, force: true }));
const respuesta = rol => fs.appendFileSync(path.join(home, '.factory', 'chat', `${id}.jsonl`), JSON.stringify({ rol: 'asistente', texto: rol, ts: new Date().toISOString() }) + '\n');
const cod = f => { try { f(); return 0; } catch (e) { return e.status; } };

test('new chat sends exactly the conversation and message reviewed before confirmation', { timeout: 10000 }, async t => {
  const originalDocument = Object.getOwnPropertyDescriptor(globalThis, 'document');
  const originalConfirm = Object.getOwnPropertyDescriptor(globalThis, 'confirm');
  const input = { value: 'Reviewed question', focus() {} };
  const requests = [];
  let started = false, finish;
  const finished = new Promise(resolve => { finish = resolve; });
  globalThis.document = {
    getElementById: id => id === 'ch-in' ? input : null,
    querySelector: () => ({ content: 'synthetic-token' }),
  };
  globalThis.confirm = () => true;
  t.after(() => {
    if (originalDocument) Object.defineProperty(globalThis, 'document', originalDocument);
    else delete globalThis.document;
    if (originalConfirm) Object.defineProperty(globalThis, 'confirm', originalConfirm);
    else delete globalThis.confirm;
  });
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    let result;
    if (url === '/api/console/preview') {
      const body = JSON.parse(options.body); requests.push(body);
      result = { ...body, label: 'Chat', version: 'reviewed', providers: {},
        repository: 'synthetic', vault: 'synthetic', effects: 'read only', isolation: 'local',
        config: { fallback: [], limits: {}, autoPR: false, prRemote: 'origin' } };
    } else if (url === '/api/console/start') {
      requests.push(JSON.parse(options.body)); started = true; result = { id: 'native-job' };
    } else if (url.startsWith('/api/console/job')) result = { status: 'ok' };
    else if (url.startsWith('/api/chat?')) result = { mensajes: [], before: null };
    else {
      result = { conversaciones: [], nextOffset: null };
      if (started) finish();
    }
    return { ok: true, json: async () => result };
  });
  const listeners = {};
  bindChat({ addEventListener: (name, handler) => { listeners[name] = handler; } }, () => 'ui-demo', () => {});
  await chatCargar('ui-demo');
  await listeners.click({ target: { closest: () => ({ dataset: { ch: 'enviar' } }) } });
  await finished;
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(requests.length, 2);
  assert.deepEqual(requests[1].args, requests[0].args);
  assert.equal(requests[1].reviewedVersion, 'reviewed');
  assert.equal(requests[1].confirmar, true);
});

test('chat apply sends the history version shown with the proposal', async t => {
  const originalDocument = Object.getOwnPropertyDescriptor(globalThis, 'document');
  const originalConfirm = Object.getOwnPropertyDescriptor(globalThis, 'confirm');
  const historyVersion = 'a'.repeat(64), requests = [];
  const toast = { textContent: '', className: '' };
  globalThis.document = {
    getElementById: id => id === 'toast' ? toast : null,
    querySelector: () => ({ content: 'synthetic-token' }),
  };
  globalThis.confirm = () => true;
  t.after(() => {
    if (originalDocument) Object.defineProperty(globalThis, 'document', originalDocument);
    else delete globalThis.document;
    if (originalConfirm) Object.defineProperty(globalThis, 'confirm', originalConfirm);
    else delete globalThis.confirm;
  });
  t.mock.method(globalThis, 'fetch', async (url, options = {}) => {
    let result = {};
    if (url.startsWith('/api/chat?')) {
      result = { mensajes: [{ idx: 7, rol: 'asistente', texto: 'Propuesta', cambios: [{
        i: 0, ruta: 'nuevo.md', nuevo: '# Nuevo', actual: null, version: '',
        historyVersion, existe: false, error: '', aplicado: false,
      }] }], before: null };
    } else if (url === '/api/chat/aplicar') {
      requests.push(JSON.parse(options.body)); result = { ruta: 'nuevo.md' };
    } else if (url.startsWith('/api/chat/lista')) {
      result = { conversaciones: [], nextOffset: null };
    }
    return { ok: true, json: async () => result };
  });
  const listeners = {};
  bindChat({ addEventListener: (name, handler) => { listeners[name] = handler; } },
    () => 'ui-history', () => {});
  await chatCargar('ui-history');
  await listeners.change({ target: { id: 'ch-sel', value: 'ui-history' } });
  assert.match(chatHTML(), new RegExp(`data-history-version="${historyVersion}"`));
  await listeners.click({ target: { closest: () => ({ dataset: {
    ch: 'aplicar', msg: '7', i: '0', version: '', historyVersion,
  } }) } });
  assert.equal(requests.length, 1);
  assert.equal(requests[0].historyVersion, historyVersion);
  await new Promise(resolve => setTimeout(resolve, 1));
});

test('mensajes inválidos y parseo de bloques', () => {
  assert.equal(cod(() => chat.mensajeUsuario(home, '../x', 'hola')), 400);
  assert.equal(cod(() => chat.mensajeUsuario(home, id, '   ')), 400);
  assert.equal(cod(() => chat.mensajeUsuario(home, id, 'x'.repeat(2001))), 400);
  chat.mensajeUsuario(home, id, 'cambia a.md');
  const c = chat.parseCambios('Hecho.\n<<<CAMBIO a.md>>>\nuno\ndos\ntres\n<<<FIN>>>\n<<<CAMBIO nueva/b.md>>>\n# B\n<<<FIN>>>');
  assert.deepEqual(c.map(x => x.ruta), ['a.md', 'nueva/b.md']);
  assert.equal(c[0].markdown, 'uno\ndos\ntres');
  assert.equal(chat.sinBloques('Hecho.\n<<<CAMBIO a.md>>>\nx\n<<<FIN>>>'), 'Hecho.');
});

test('leer muestra el diff base; aplicar solo con petición explícita, una vez, y confinado', () => {
  respuesta('Propongo.\n<<<CAMBIO a.md>>>\nuno\ndos\ntres\n<<<FIN>>>\n<<<CAMBIO ../secreto.md>>>\nhack\n<<<FIN>>>\n<<<CAMBIO nueva/b.md>>>\n# B\n<<<FIN>>>');
  const l = chat.leer(home, id), m = l.mensajes[1];
  assert.equal(m.cambios.length, 3);
  assert.equal(m.cambios[0].actual, 'uno\ndos\n'); assert.ok(m.cambios[1].error);
  assert.equal(fs.readFileSync(path.join(home, 'vault', 'a.md'), 'utf8'), 'uno\ndos\n');   // leer no escribe
  assert.equal(cod(() => chat.aplicar(home, { id, msg: m.idx, i: 1 })), 403);
  assert.equal(fs.readFileSync(path.join(home, 'secreto.md'), 'utf8'), 'fuera');
  assert.equal(cod(() => chat.aplicar(home, { id, msg: m.idx, i: 0, version: 'outdated' })), 409);
  chat.aplicar(home, { id, msg: m.idx, i: 0, version: m.cambios[0].version });
  assert.equal(fs.readFileSync(path.join(home, 'vault', 'a.md'), 'utf8'), 'uno\ndos\ntres');
  assert.equal(cod(() => chat.aplicar(home, { id, msg: m.idx, i: 0 })), 409);
  chat.aplicar(home, { id, msg: m.idx, i: 2, version: '' });
  assert.equal(fs.readFileSync(path.join(home, 'vault', 'nueva', 'b.md'), 'utf8'), '# B');
  assert.equal(cod(() => chat.aplicar(home, { id, msg: 0, i: 0 })), 404);   // el mensaje 0 es de la persona
  assert.ok(chat.leer(home, id).mensajes[1].cambios[0].aplicado);
  assert.equal(chat.lista(home)[0].id, id);
});

test('diff por líneas y la acción de chat no aparece en la lista de la consola', () => {
  const d = diffLineas('a\nb\nc', 'a\nx\nc');
  assert.deepEqual(d.map(l => l.t), [' ', '-', '+', ' ']);
  assert.ok(!listActions('').some(a => a.id === 'chat'));
});

test('malformed history never shifts a proposal ordinal or hides failures', () => {
  const bad = 'broken1', filename = path.join(home, '.factory', 'chat', `${bad}.jsonl`);
  fs.writeFileSync(filename, '{"rol":"usuario","texto":"uno"}\n{bad}\n{"rol":"asistente","texto":"<<<CAMBIO intacto.md>>>\\n# No aplicar\\n<<<FIN>>>"}\n');
  assert.equal(cod(() => chat.aplicar(home, { id: bad, msg: 1, i: 0, version: '' })), 503);
  assert.equal(cod(() => chat.leer(home, '../x')), 400);
  assert.equal(cod(() => chat.aplicar(home, { id, msg: '1', i: 0 })), 400);
  assert.equal(fs.existsSync(path.join(home, 'vault', 'intacto.md')), false);
  fs.unlinkSync(filename);
});

test('indexed proposal selection is bounded and stale histories cannot be applied', () => {
  const conv = 'indexed1', filename = path.join(home, '.factory', 'chat', `${conv}.jsonl`);
  chat.mensajeUsuario(home, conv, 'Crea nota');
  fs.appendFileSync(filename, JSON.stringify({ rol: 'asistente', texto: '<<<CAMBIO indexada.md>>>\n# Indexada\n<<<FIN>>>' }) + '\n');
  const index = new DocumentIndex(home), history = new HistoryIndex(index.db, home);
  try {
    const selected = history.proposal(conv, 1);
    assert.equal(selected.record.rol, 'asistente');
    const historyVersion = selected.historyVersion;
    assert.equal(cod(() => chat.aplicar(home, { id: conv, msg: 1, i: 0, version: '', historyVersion: 'b'.repeat(64) }, selected)), 409);
    chat.aplicar(home, { id: conv, msg: 1, i: 0, version: '', historyVersion }, selected);
    assert.equal(cod(() => chat.aplicar(home, { id: conv, msg: 1, i: 0, version: '', historyVersion }, selected)), 409);
    assert.deepEqual(history.proposal(conv, 1).applied, [0]);
    assert.equal(history.proposal(conv, 0).record, null);
  } finally { index.close(); }
});

test('chat read/write reject linked history directories', () => {
  const project = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-chat-linked-'));
  try {
    fs.mkdirSync(path.join(project, '.factory'));
    fs.symlinkSync(path.join(home, '.factory', 'chat'), path.join(project, '.factory', 'chat'), 'junction');
    assert.equal(cod(() => chat.mensajeUsuario(project, id, 'No escribir fuera')), 403);
    assert.equal(cod(() => chat.leer(project, id)), 403);
  } finally { fs.rmSync(project, { recursive: true, force: true }); }
});

test('append preserves valid unterminated records and refuses a partial tail without changing it', () => {
  const conv = 'append01', filename = path.join(home, '.factory', 'chat', `${conv}.jsonl`);
  const initial = JSON.stringify({ rol: 'usuario', texto: 'anterior' });
  fs.writeFileSync(filename, initial);
  const index = new DocumentIndex(home), history = new HistoryIndex(index.db, home);
  try {
    assert.equal(history.conversation(conv).records.length, 1);
    chat.mensajeUsuario(home, conv, 'nuevo');
    assert.equal(chat.leer(home, conv).mensajes.length, 2);
    assert.deepEqual(history.conversation(conv).records.map(r => [r.idx, r.record.texto]), [[0, 'anterior'], [1, 'nuevo']]);
    fs.appendFileSync(filename, '{"rol":"asistente","texto":');
    const partial = fs.readFileSync(filename);
    assert.equal(cod(() => chat.mensajeUsuario(home, conv, 'no concatenar')), 409);
    assert.deepEqual(fs.readFileSync(filename), partial);
  } finally { index.close(); }
});
