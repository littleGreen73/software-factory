import { test } from 'node:test';
import assert from 'node:assert/strict';
import { recuperarMutacion } from '../dashboard/ui.js';

const transaction = 'abc01234'.repeat(4);
const pending = { pendiente: true, transaction, op: 'cerrar', efectos: { cerradas: [{ id: 'T-001' }], omitidas: [] } };

function setup(t, view, result = { cerradas: [{ id: 'T-001' }] }) {
  const original = globalThis.document;
  globalThis.document = { querySelector: () => ({ content: 'synthetic-token' }) };
  t.after(() => { if (original === undefined) delete globalThis.document; else globalThis.document = original; });
  const calls = [];
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    calls.push({ url, options });
    return { ok: true, json: async () => calls.length === 1 ? view : result };
  });
  return calls;
}

test('recuperación muestra efectos y envía solo la transacción revisada con confirmación', async t => {
  const calls = setup(t, pending);
  let review = '';
  const result = await recuperarMutacion('demo project', { confirm: text => { review = text; return true; } });
  assert.match(review, /T-001/);
  assert.match(review, /demo project/);
  assert.match(review, /cambios externos en conflicto/);
  assert.equal(result.cerradas[0].id, 'T-001');
  assert.equal(calls[0].url, '/api/tareas/recuperacion?project=demo%20project');
  assert.equal(calls[1].url, '/api/tareas/recuperar');
  assert.deepEqual(JSON.parse(calls[1].options.body), { project: 'demo project', transaction, confirmar: true });
  for (const { options } of calls) {
    assert.equal(options.headers['x-factory-token'], 'synthetic-token');
    assert.equal(options.redirect, 'error');
  }
});

test('cancelar revisión no aplica la acción', async t => {
  const calls = setup(t, pending);
  assert.equal(await recuperarMutacion('demo', { confirm: () => false }), null);
  assert.equal(calls.length, 1);
});

test('sin acción pendiente informa sin enviar POST', async t => {
  const calls = setup(t, { pendiente: false, motorBloqueado: false });
  let notice = '';
  assert.equal(await recuperarMutacion('demo', { alert: text => { notice = text; } }), null);
  assert.match(notice, /no tiene una acción pendiente/);
  assert.equal(calls.length, 1);
});

test('marca ajena y transacción inválida se rechazan antes de confirmar', async t => {
  for (const [view, message] of [
    [{ pendiente: false, motorBloqueado: true }, /otro proyecto/],
    [{ ...pending, transaction: 'changed' }, /no es válida/],
  ]) {
    await t.test(message.source, async child => {
      const calls = setup(child, view);
      await assert.rejects(recuperarMutacion('demo', { confirm: () => assert.fail('must not confirm') }), message);
      assert.equal(calls.length, 1);
    });
  }
});

test('conflicto del servidor no se convierte en éxito ni se reintenta a ciegas', async t => {
  const calls = setup(t, pending);
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    calls.push({ url, options });
    return calls.length === 1 ? { ok: true, json: async () => pending }
      : { ok: false, status: 503, json: async () => ({ error: 'Conflicto externo' }) };
  });
  await assert.rejects(recuperarMutacion('demo', { confirm: () => true }), /Conflicto externo/);
  assert.equal(calls.length, 2);
});
