import test from 'node:test';
import assert from 'node:assert/strict';
import { saludar } from '../src/saludo.js';

test('saludar devuelve el saludo', () => {
  assert.equal(saludar('Ana'), 'Hola, Ana');
});
