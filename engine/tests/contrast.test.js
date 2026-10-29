// Comprueba el contraste WCAG de la paleta del dashboard en claro y oscuro (lee los tokens de factory.css). Sin dependencias.
// Uso: node --test engine/tests/contrast.test.js
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const css = fs.readFileSync(path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', 'dashboard', 'factory.css'), 'utf8');

function tokens(selectorRx) {
  const out = {};
  for (const m of css.matchAll(new RegExp(selectorRx + '\\{([^}]*)\\}', 'g'))) {
    for (const t of m[1].matchAll(/--([a-z-]+):\s*(#[0-9A-Fa-f]{6})\b/g)) out[t[1]] = t[2];
  }
  return out;
}
const light = tokens(':root');
const dark = { ...light, ...tokens(':root\\[data-theme="dark"\\]') };

const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const hex = c => '#' + c.map(v => Math.round(v).toString(16).padStart(2, '0')).join('');
const lum = h => { const [r, g, b] = rgb(h).map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
// color-mix(in srgb, A p%, B): mezcla directa de componentes sRGB, como hace el navegador
const mix = (a, p, b) => hex(rgb(a).map((v, i) => v * p + rgb(b)[i] * (1 - p)));

for (const [name, T] of [['claro', light], ['oscuro', dark]]) {
  test(`${name}: están todos los tokens`, () => {
    for (const k of ['bg', 'card', 'elev', 'text', 'muted', 'track', 'accent', 'accent-t', 'ok', 'ok-t', 'warn', 'warn-t', 'bad', 'bad-t', 'idle', 'on-fill']) assert.ok(T[k], `falta --${k}`);
  });

  test(`${name}: texto y texto atenuado ≥ 4,5:1 sobre sus fondos`, () => {
    for (const [fg, bg] of [['text', 'bg'], ['text', 'card'], ['text', 'elev'], ['muted', 'bg'], ['muted', 'card'], ['muted', 'elev'], ['muted', 'track']])
      assert.ok(ratio(T[fg], T[bg]) >= 4.5, `${fg} sobre ${bg}: ${ratio(T[fg], T[bg]).toFixed(2)}`);
  });

  test(`${name}: el texto de cada chip de estado ≥ 4,5:1 sobre su tinte`, () => {
    for (const [fg, base, pct] of [['accent-t', 'accent', 0.14], ['ok-t', 'ok', 0.15], ['warn-t', 'warn', 0.17], ['bad-t', 'bad', 0.14]]) {
      const tint = mix(T[base], pct, T.card);
      assert.ok(ratio(T[fg], tint) >= 4.5, `${fg} sobre su tinte: ${ratio(T[fg], tint).toFixed(2)}`);
      assert.ok(ratio(T[fg], T.card) >= 4.5, `${fg} sobre la tarjeta: ${ratio(T[fg], T.card).toFixed(2)}`);
    }
  });

  test(`${name}: botones y avisos (texto sobre relleno) ≥ 4,5:1`, () => {
    for (const k of ['accent', 'bad']) assert.ok(ratio(T['on-fill'], T[k]) >= 4.5, `on-fill sobre ${k}: ${ratio(T['on-fill'], T[k]).toFixed(2)}`);
  });

  test(`${name}: engranajes, anillos y barras ≥ 3:1 sobre la tarjeta y el fondo`, () => {
    for (const k of ['accent', 'ok', 'warn', 'bad', 'idle'])
      for (const bg of ['card', 'bg']) assert.ok(ratio(T[k], T[bg]) >= 3, `${k} sobre ${bg}: ${ratio(T[k], T[bg]).toFixed(2)}`);
  });

  test(`${name}: el glifo de las insignias (≥ 3:1) se distingue de su relleno`, () => {
    for (const k of ['ok', 'warn', 'bad']) assert.ok(ratio(T['on-fill'], T[k]) >= 3, `on-fill sobre ${k}: ${ratio(T['on-fill'], T[k]).toFixed(2)}`);
  });
}
