import test from 'node:test';
import assert from 'node:assert/strict';
import { configHTML } from '../dashboard/provconfig.js';

test('provider configuration warns about Gemini unpaid-tier data use', () => {
  const html = configHTML({
    propios: [],
    adaptadores: ['gemini-api'],
    porRol: {},
    proveedor: 'claude',
    respaldo: [],
    limites: null,
  });
  assert.match(html, /Antes de usar Gemini API/);
  assert.match(html, /no envíes información sensible, confidencial ni personal/);
  assert.match(html, /https:\/\/ai\.google\.dev\/gemini-api\/terms/);
  assert.match(html, /no puede detectar tu modalidad de facturación o región/);
});
