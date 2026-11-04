import { test } from 'node:test';
import assert from 'node:assert/strict';
import { crearPoll } from '../dashboard/poll.js';

function entorno() {
  let t = 0, oculto = false; const cola = [];
  const env = {
    now: () => t, oculto: () => oculto,
    setT: (f, ms) => { const h = { f, at: t + ms }; cola.push(h); return h; },
    clearT: h => { const i = cola.indexOf(h); if (i >= 0) cola.splice(i, 1); },
  };
  const avanzar = async ms => {
    const fin = t + ms;
    for (;;) {
      cola.sort((a, b) => a.at - b.at);
      if (!cola.length || cola[0].at > fin) break;
      const h = cola.shift(); t = h.at; h.f();
      await Promise.resolve(); await Promise.resolve(); await Promise.resolve();
    }
    t = fin;
  };
  return { env, avanzar, ocultar: v => { oculto = v; }, pendientes: () => cola.length };
}

test('ejecuta cada tarea a su ritmo', async () => {
  const e = entorno(), p = crearPoll(e.env); let a = 0, b = 0;
  p.registrar('a', 2000, () => true, () => { a++; });
  p.registrar('b', 5000, () => true, () => { b++; });
  await e.avanzar(10000);
  assert.equal(a, 5); assert.equal(b, 2);
});

test('no solapa llamadas de una misma tarea', async () => {
  const e = entorno(), p = crearPoll(e.env); let en = 0, max = 0, n = 0;
  p.registrar('lenta', 1000, () => true, () => { n++; en++; max = Math.max(max, en); return new Promise(() => {}); });
  await e.avanzar(10000);
  assert.equal(n, 1); assert.equal(max, 1);
});

test('no corre con la pestaña oculta y no deja temporizadores', async () => {
  const e = entorno(), p = crearPoll(e.env); let n = 0;
  p.registrar('a', 1000, () => true, () => { n++; });
  e.ocultar(true); p.despertar();
  assert.equal(e.pendientes(), 0);
  await e.avanzar(5000); assert.equal(n, 0);
  e.ocultar(false); p.despertar(); await e.avanzar(2000); assert.ok(n >= 1);
});

test('tarea inactiva no se ejecuta; quitar y tocar', async () => {
  const e = entorno(), p = crearPoll(e.env); let on = false, n = 0;
  p.registrar('a', 1000, () => on, () => { n++; });
  await e.avanzar(4000); assert.equal(n, 0);
  on = true; await e.avanzar(2100); assert.ok(n >= 1);
  const antes = n; p.tocar('a'); await e.avanzar(500); assert.equal(n, antes);
  p.quitar('a'); assert.deepEqual(p.ids(), []); await e.avanzar(5000); assert.equal(n, antes);
});

test('un fallo en la tarea no detiene el bucle', async () => {
  const e = entorno(), p = crearPoll(e.env); let n = 0;
  p.registrar('x', 1000, () => true, () => { n++; throw new Error('boom'); });
  await e.avanzar(4000); assert.ok(n >= 3);
});
